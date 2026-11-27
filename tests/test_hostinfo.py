"""Tests for reading this machine's own hostname, domain and IPv4 address."""
import socket

import pytest

from itl_dns_agent.hostinfo import read_hostname_and_domain, read_primary_ipv4_address


def test_read_hostname_and_domain_splits_fqdn(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that a configured domain is split off the short hostname correctly."""
    monkeypatch.setattr(socket, 'gethostname', lambda: 'ilt-spotinfo')
    monkeypatch.setattr(socket, 'getfqdn', lambda: 'ilt-spotinfo.k8s.int.itlusions.nl')

    hostname, domain = read_hostname_and_domain()

    assert hostname == 'ilt-spotinfo'
    assert domain == 'k8s.int.itlusions.nl'


def test_read_hostname_and_domain_raises_when_no_domain_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that a host with no configured domain raises instead of returning an empty domain."""
    monkeypatch.setattr(socket, 'gethostname', lambda: 'ilt-spotinfo')
    monkeypatch.setattr(socket, 'getfqdn', lambda: 'ilt-spotinfo')

    with pytest.raises(ValueError, match='no configured domain'):
        read_hostname_and_domain()


def test_read_primary_ipv4_address_returns_a_dotted_quad() -> None:
    """Test that the primary IPv4 address can be read and looks like a real address.

    This only exercises a local routing-table lookup (see the function's docstring - UDP
    connect() sends no packets), so it is safe to run without real network access.
    """
    address = read_primary_ipv4_address()

    assert address.count('.') == 3
