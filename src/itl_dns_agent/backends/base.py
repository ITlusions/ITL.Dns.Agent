"""Shared interface the DNSEndpoint backend implements."""
from abc import ABC, abstractmethod


class DnsBackend(ABC):
    """A backend that can update the A record for this host."""

    @abstractmethod
    def upsert_a_record(self, hostname: str, domain: str, ip_address: str) -> None:
        """Create or update the A record for hostname.domain, pointing at ip_address.

        Args:
            hostname: The host part of the record name.
            domain: The zone the record belongs to.
            ip_address: The IPv4 address to publish.
        """
        raise NotImplementedError
