"""Create a DNSEndpoint custom resource, read by the already-running external-dns (crd source).

external-dns itself performs the RFC2136 update against BIND using its own TSIG secret; this
backend never needs that secret, only Kubernetes RBAC to create a DNSEndpoint object.

Open point 1 in the README (whether the Talos cluster's API server accepts OIDC tokens from this
Keycloak instance as authentication for an out-of-cluster client) is proven or disproven the first
time this backend actually runs against the real cluster, not before.
"""
from kubernetes import client as k8s_client
from kubernetes.client.rest import ApiException

from itl_dns_agent.auth import ScopedToken
from itl_dns_agent.backends.base import DnsBackend

GROUP = 'externaldns.k8s.io'
VERSION = 'v1alpha1'
PLURAL = 'dnsendpoints'
RECORD_TTL_SECONDS = 300


class DnsEndpointBackend(DnsBackend):
    """Upserts an A record by creating a DNSEndpoint custom resource for external-dns to pick up."""

    def __init__(self, api_server_url: str, ca_cert_path: str, namespace: str) -> None:
        """Configure the backend with how to reach the Kubernetes API.

        Args:
            api_server_url: The ITL Talos cluster's Kubernetes API server URL.
            ca_cert_path: Path to the cluster's CA certificate, to verify the API server's TLS.
            namespace: The namespace to create the DNSEndpoint resource in.
        """
        self._api_server_url = api_server_url
        self._ca_cert_path = ca_cert_path
        self._namespace = namespace

    def _build_api(self, token: ScopedToken) -> k8s_client.CustomObjectsApi:
        """Build a Kubernetes API client authenticated with the given Keycloak token.

        Args:
            token: The scoped Keycloak token to present as a bearer token.

        Returns:
            A CustomObjectsApi client configured to reach the cluster, authenticated as token.
        """
        configuration = k8s_client.Configuration()
        configuration.host = self._api_server_url
        configuration.ssl_ca_cert = self._ca_cert_path
        configuration.api_key = {'authorization': f'Bearer {token.access_token}'}
        configuration.api_key_prefix = {'authorization': ''}
        return k8s_client.CustomObjectsApi(k8s_client.ApiClient(configuration))

    def upsert_a_record(self, token: ScopedToken, hostname: str, domain: str, ip_address: str) -> None:
        """Create or update the A record for hostname.domain, pointing at ip_address.

        Args:
            token: The scoped Keycloak token authorizing this mutation.
            hostname: The host part of the record name; also used as the DNSEndpoint object's name.
            domain: The zone the record belongs to; must match token.allowed_zone.
            ip_address: The IPv4 address to publish.

        Raises:
            PermissionError: If domain does not match the zone the token is scoped to.
            ApiException: If the Kubernetes API call fails for a reason other than the object
                already existing (handled by patching it instead).
        """
        if domain != token.allowed_zone:
            msg = f'Token for this host is scoped to zone {token.allowed_zone}, not {domain}'
            raise PermissionError(msg)

        body = {
            'apiVersion': f'{GROUP}/{VERSION}',
            'kind': 'DNSEndpoint',
            'metadata': {'name': hostname, 'namespace': self._namespace},
            'spec': {
                'endpoints': [
                    {
                        'dnsName': f'{hostname}.{domain}',
                        'recordTTL': RECORD_TTL_SECONDS,
                        'recordType': 'A',
                        'targets': [ip_address],
                    },
                ],
            },
        }

        api = self._build_api(token)
        try:
            api.create_namespaced_custom_object(
                group=GROUP, version=VERSION, namespace=self._namespace, plural=PLURAL, body=body,
            )
        except ApiException as exc:
            if exc.status != 409:
                raise
            api.patch_namespaced_custom_object(
                group=GROUP, version=VERSION, namespace=self._namespace, plural=PLURAL, name=hostname, body=body,
            )
