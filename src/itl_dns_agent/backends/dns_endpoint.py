"""Create or patch this host's own DNSEndpoint custom resource, read by the already-running
external-dns.

external-dns itself performs the RFC2136 update against BIND using its own TSIG secret; this
backend never needs that secret, only Kubernetes RBAC to create/patch one specific DNSEndpoint
object. The daemon creates and maintains the object itself -- the provisioning chart
(charts/itl-dns-agent-host) only grants the permissions, it does not create a DNSEndpoint.

Authenticates to the Kubernetes API through a pluggable AuthStrategy (see auth_strategies/) --
either workload-to-workload mTLS or a ServiceAccount bearer token. See the README and
auth_strategies/mtls.py for why both exist: mTLS is the intended long-term design, but needs a
cluster-level CA-trust change that is not in place yet.

Create, then patch on conflict: Kubernetes RBAC's `resourceNames` restriction -- the only thing
that actually confines a host's identity to mutating its own *existing* record -- never applies
to `create` (the API server authorizes create before the object exists, so there is no name yet
to restrict against). This backend's RBAC role (charts/itl-dns-agent-host/templates/rbac.yaml)
therefore grants `create` unscoped by name, accepting the resulting, narrower residual risk (a
compromised host could create a DNSEndpoint under a name nobody has claimed yet) in exchange for
not needing the object pre-provisioned. `get`/`patch` stay resourceNames-scoped, so an *existing*
record -- the thing that actually resolves and could mislead something -- can never be
overwritten by any host other than the one it already belongs to.
"""
from kubernetes import client as k8s_client
from kubernetes.client.rest import ApiException

from itl_dns_agent.auth_strategies.base import AuthStrategy
from itl_dns_agent.backends.base import DnsBackend

GROUP = 'externaldns.k8s.io'
VERSION = 'v1alpha1'
PLURAL = 'dnsendpoints'
RECORD_TTL_SECONDS = 300


class DnsEndpointBackend(DnsBackend):
    """Creates or updates an A record via this host's own DNSEndpoint custom resource."""

    def __init__(self, api_server_url: str, ca_cert_path: str, auth_strategy: AuthStrategy, namespace: str) -> None:
        """Configure the backend with how to reach the Kubernetes API.

        Args:
            api_server_url: The ITL Talos cluster's Kubernetes API server URL.
            ca_cert_path: Path to the cluster's CA certificate, to verify the API server's TLS.
            auth_strategy: How to authenticate this host to the Kubernetes API.
            namespace: The namespace the DNSEndpoint resource lives in.
        """
        self._api_server_url = api_server_url
        self._ca_cert_path = ca_cert_path
        self._auth_strategy = auth_strategy
        self._namespace = namespace

    def _build_api(self) -> k8s_client.CustomObjectsApi:
        """Build a Kubernetes API client authenticated via this backend's AuthStrategy.

        Returns:
            A CustomObjectsApi client configured to reach the cluster, authenticated as this host.
        """
        configuration = k8s_client.Configuration()
        configuration.host = self._api_server_url
        configuration.ssl_ca_cert = self._ca_cert_path
        self._auth_strategy.configure(configuration)
        return k8s_client.CustomObjectsApi(k8s_client.ApiClient(configuration))

    def upsert_a_record(self, hostname: str, domain: str, ip_address: str) -> None:
        """Create or update the A record for hostname.domain, pointing at ip_address.

        Args:
            hostname: The host part of the record name; also the DNSEndpoint object's own name.
            domain: The zone the record belongs to.
            ip_address: The IPv4 address to publish.

        Raises:
            ApiException: If the Kubernetes API call fails for a reason other than the object
                already existing (handled by patching it instead), e.g. a 403 if this host's
                identity has neither the create nor the get/patch grant it needs.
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
        try:
            api.create_namespaced_custom_object(group=GROUP, version=VERSION, namespace=self._namespace, plural=PLURAL, body=body)
        except ApiException as exc:
            if exc.status != 409:
                raise
            api.patch_namespaced_custom_object(
                group=GROUP, version=VERSION, namespace=self._namespace, plural=PLURAL, name=hostname, body=body,
            )
