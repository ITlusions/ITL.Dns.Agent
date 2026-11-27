"""Patch a pre-provisioned DNSEndpoint custom resource, read by the already-running external-dns.

external-dns itself performs the RFC2136 update against BIND using its own TSIG secret; this
backend never needs that secret, only Kubernetes RBAC to patch one specific DNSEndpoint object.

Authenticates to the Kubernetes API with workload-to-workload mTLS: this host's own client
certificate, issued by ITL.CertManager.CA's itl-workload-ca-issuer (commonName = this host's
hostname). Kubernetes' x509 client-certificate authentication needs no OIDC round trip through
Keycloak, and RBAC binds directly to the certificate's CN -- the same CN-based mTLS pattern
ITL.CertManager.CA already uses for CNPG. This replaces an earlier design that fetched a Keycloak
token first; see the README's history for why that added a round trip and an unconfirmed OIDC
dependency this design does not need.

Deliberately patch-only, never create: Kubernetes RBAC's `resourceNames` restriction -- which is
what actually confines a host's identity to mutating only its own record -- only applies to
get/update/patch/delete, never to create (the API server authorizes create before the object
exists, so there is no name yet to restrict against). Each host's DNSEndpoint object must instead
be provisioned once by whoever onboards the host (see charts/itl-dns-agent-host), before this
backend ever runs for it; this backend only patches that already-existing object.

Open point in the README (whether the Talos cluster's kube-apiserver's --client-ca-file actually
trusts the itl-workload-ca chain, so it will accept this certificate at all) is proven or
disproven the first time this backend actually runs against the real cluster, not before.
"""
from kubernetes import client as k8s_client

from itl_dns_agent.backends.base import DnsBackend

GROUP = 'externaldns.k8s.io'
VERSION = 'v1alpha1'
PLURAL = 'dnsendpoints'
RECORD_TTL_SECONDS = 300


class DnsEndpointBackend(DnsBackend):
    """Updates an A record by patching a pre-provisioned DNSEndpoint custom resource."""

    def __init__(self, api_server_url: str, ca_cert_path: str, client_cert_path: str, client_key_path: str,
                 namespace: str) -> None:
        """Configure the backend with how to reach the Kubernetes API.

        Args:
            api_server_url: The ITL Talos cluster's Kubernetes API server URL.
            ca_cert_path: Path to the cluster's CA certificate, to verify the API server's TLS.
            client_cert_path: Path to this host's mTLS client certificate.
            client_key_path: Path to the private key matching client_cert_path.
            namespace: The namespace the DNSEndpoint resource lives in.
        """
        self._api_server_url = api_server_url
        self._ca_cert_path = ca_cert_path
        self._client_cert_path = client_cert_path
        self._client_key_path = client_key_path
        self._namespace = namespace

    def _build_api(self) -> k8s_client.CustomObjectsApi:
        """Build a Kubernetes API client authenticated with this host's mTLS client certificate.

        Returns:
            A CustomObjectsApi client configured to reach the cluster, authenticated as this host.
        """
        configuration = k8s_client.Configuration()
        configuration.host = self._api_server_url
        configuration.ssl_ca_cert = self._ca_cert_path
        configuration.cert_file = self._client_cert_path
        configuration.key_file = self._client_key_path
        return k8s_client.CustomObjectsApi(k8s_client.ApiClient(configuration))

    def upsert_a_record(self, hostname: str, domain: str, ip_address: str) -> None:
        """Update the A record for hostname.domain, pointing at ip_address.

        Args:
            hostname: The host part of the record name; must match the pre-provisioned object's
                name, which in turn must match this host's certificate CN -- RBAC enforces both.
            domain: The zone the record belongs to.
            ip_address: The IPv4 address to publish.

        Raises:
            ApiException: If the Kubernetes API call fails, including a 404 if this host's
                DNSEndpoint object has not been provisioned yet (see the module docstring), or a
                403 if this host's certificate CN does not match the RBAC resourceNames grant.
        """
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

        api = self._build_api()
        api.patch_namespaced_custom_object(
            group=GROUP, version=VERSION, namespace=self._namespace, plural=PLURAL, name=hostname, body=body,
        )
