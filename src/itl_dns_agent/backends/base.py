"""Shared interface both DNS backends implement."""
from abc import ABC, abstractmethod

from itl_dns_agent.auth import ScopedToken


class DnsBackend(ABC):
    """A backend that can create or update a single A record for this host."""

    @abstractmethod
    def upsert_a_record(self, token: ScopedToken, hostname: str, domain: str, ip_address: str) -> None:
        """Create or update the A record for hostname.domain, pointing at ip_address.

        Args:
            token: The scoped Keycloak token authorizing this mutation.
            hostname: The host part of the record name.
            domain: The zone the record belongs to; must match token.allowed_zone.
            ip_address: The IPv4 address to publish.
        """
        raise NotImplementedError
