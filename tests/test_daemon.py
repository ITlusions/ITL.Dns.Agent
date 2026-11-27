"""Tests for the DNS agent's daemon entry point."""
import pytest

from itl_dns_agent.daemon import main


def test_main_raises_when_settings_are_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that main() fails fast with a clear error when required settings are missing."""
    for name in (
        'KEYCLOAK_URL', 'KEYCLOAK_REALM', 'KEYCLOAK_CLIENT_ID', 'KEYCLOAK_CLIENT_PRIVATE_KEY_PATH',
        'KUBERNETES_API_URL', 'KUBERNETES_CA_CERT_PATH', 'DNS_ENDPOINT_NAMESPACE',
    ):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ValueError, match='Missing required environment variables'):
        main()
