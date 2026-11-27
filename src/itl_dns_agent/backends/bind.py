"""Backend B: RFC2136 dynamic update against BIND (same pattern as ITL.ExternalDNS).

Not yet implemented: open point 2 in the README (how the Keycloak token maps to a TSIG secret
without handing every host the same broad secret) is unresolved, so this backend has no real
implementation yet.
"""
from itl_dns_agent.auth import ScopedToken
from itl_dns_agent.backends.base import DnsBackend


class BindBackend(DnsBackend):
    """Upserts an A record via an RFC2136 dynamic update, authenticated with a TSIG key."""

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
        msg = 'RFC2136 dynamic update against BIND is not implemented yet'
        raise NotImplementedError(msg)
