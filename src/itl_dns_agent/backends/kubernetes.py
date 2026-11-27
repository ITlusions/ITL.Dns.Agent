"""Backend A: patch the ITL Talos cluster's DNSZone CRD (see ITL.Operator.CoreDNS.Manager).

Not yet implemented: open point 3 in the README (whether the Talos cluster's Kubernetes API
actually accepts OIDC tokens from this Keycloak instance for an out-of-cluster client) is
unconfirmed, so this backend has no real implementation yet.
"""
from itl_dns_agent.auth import ScopedToken
from itl_dns_agent.backends.base import DnsBackend


class KubernetesBackend(DnsBackend):
    """Upserts an A record by patching a DNSZone custom resource."""

    def upsert_a_record(self, token: ScopedToken, hostname: str, domain: str, ip_address: str) -> None:
        """Create or update the A record for hostname.domain, pointing at ip_address.

        Args:
            token: The scoped Keycloak token authorizing this mutation.
            hostname: The host part of the record name.
            domain: The zone the record belongs to; must match token.allowed_zone.
            ip_address: The IPv4 address to publish.

        Raises:
            NotImplementedError: Always; see the module docstring.
        """
        msg = 'Patching the DNSZone CRD via the Kubernetes API is not implemented yet'
        raise NotImplementedError(msg)
