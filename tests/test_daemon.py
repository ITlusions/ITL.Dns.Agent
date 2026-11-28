"""Tests for the DNS agent's daemon entry point."""
import pytest

from itl_dns_agent import daemon, hostinfo
from itl_dns_agent.backends.dns_endpoint import DnsEndpointBackend
from itl_dns_agent.state import RegisteredState, write_registered_state


def test_main_raises_when_settings_are_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that main() fails fast with a clear error when required settings are missing."""
    for name in (
        'AUTH_STRATEGY', 'CLIENT_CERT_PATH', 'CLIENT_KEY_PATH', 'SERVICE_ACCOUNT_TOKEN_PATH',
        'KUBERNETES_API_URL', 'KUBERNETES_CA_CERT_PATH', 'DNS_ENDPOINT_NAMESPACE',
    ):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ValueError, match='Missing required environment variables'):
        daemon.main()


def test_main_skips_the_api_call_when_nothing_changed(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """Test that main() never touches the backend when the state file already matches."""
    state_path = tmp_path / 'state.json'
    write_registered_state(str(state_path), RegisteredState('test-host', 'k8s.int.itlusions.nl', '203.0.113.50'))

    monkeypatch.setenv('AUTH_STRATEGY', 'service_account_token')
    monkeypatch.setenv('SERVICE_ACCOUNT_TOKEN_PATH', '/etc/itl-dns-agent/token')
    monkeypatch.setenv('KUBERNETES_API_URL', 'https://talos-api.example.invalid:6443')
    monkeypatch.setenv('KUBERNETES_CA_CERT_PATH', '/etc/itl-dns-agent/ca.pem')
    monkeypatch.setenv('DNS_ENDPOINT_NAMESPACE', 'external-dns')
    monkeypatch.setenv('STATE_FILE_PATH', str(state_path))
    monkeypatch.setattr(hostinfo, 'read_hostname_and_domain', lambda: ('test-host', 'k8s.int.itlusions.nl'))
    monkeypatch.setattr(hostinfo, 'read_primary_ipv4_address', lambda: '203.0.113.50')

    def fail_if_called(self, hostname, domain, ip_address):
        msg = 'upsert_a_record should not have been called'
        raise AssertionError(msg)

    monkeypatch.setattr(DnsEndpointBackend, 'upsert_a_record', fail_if_called)

    daemon.main()
