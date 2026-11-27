"""Patch a pre-provisioned DNSEndpoint custom resource, read by the already-running external-dns.

external-dns itself performs the RFC2136 update against BIND using its own TSIG secret; this
backend never needs that secret, only Kubernetes RBAC to patch one specific DNSEndpoint object.

Deliberately patch-only, never create: Kubernetes RBAC's `resourceNames` restriction -- which is
what actually confines a host's identity to mutating only its own record -- only applies to
get/update/patch/delete, never to create (the API server authorizes create before the object
exists, so there is no name yet to restrict against). Letting a host create its own DNSEndpoint
would therefore mean its RBAC role has to grant unrestricted create on the whole resource type,
which lets a compromised host create (and so also, on a future run, patch) an object named after
any other host. Each host's DNSEndpoint object must instead be provisioned once by whoever
onboards the host (see manifests/dnsendpoint-rbac.yaml.example), before this backend ever runs for
it; this backend only patches that already-existing object.

Open point 1 in the README (whether the Talos cluster's API server accepts OIDC tokens from this
Keycloak instance as authentication for an out-of-cluster client) is proven or disproven the first
time this backend actually runs against the real cluster, not before.
"""
from kubernetes import client as k8s_client

from itl_dns_agent.auth import ScopedToken
from itl_dns_agent.backends.base import DnsBackend

GROUP = 'externaldns.k8s.io'
VERSION = 'v1alpha1'
PLURAL = 'dnsendpoints'
RECORD_TTL_SECONDS = 300


class DnsEndpointBackend(DnsBackend):
    """Updates an A record by patching a pre-provisioned DNSEndpoint custom resource."""

    def __init__(self, api_server_url: str, ca_cert_path: str, namespace: str) -> None:
        """Configure the backend with how to reach the Kubernetes API.

        Args:
            api_server_url: The ITL Talos cluster's Kubernetes API server URL.
            ca_cert_path: Path to the cluster's CA certificate, to verify the API server's TLS.
            namespace: The namespace the DNSEndpoint resource lives in.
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
        """Update the A record for hostname.domain, pointing at ip_address.

        Args:
            token: The scoped Keycloak token authorizing this mutation.
            hostname: The host part of the record name; must match the pre-provisioned object's name.
            domain: The zone the record belongs to; must match token.allowed_zone.
            ip_address: The IPv4 address to publish.

        Raises:
            PermissionError: If domain does not match the zone the token is scoped to.
            ApiException: If the Kubernetes API call fails, including a 404 if this host's
                DNSEndpoint object has not been provisioned yet (see the module docstring).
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
        api.patch_namespaced_custom_object(
            group=GROUP, version=VERSION, namespace=self._namespace, plural=PLURAL, name=hostname, body=body,
        )
