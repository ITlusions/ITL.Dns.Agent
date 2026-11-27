"""Tests for building Settings from the environment."""
import pytest

from itl_dns_agent.config import Settings

ALL_ENV_VARS = {
    'KEYCLOAK_URL': 'https://keycloak.example.invalid',
    'KEYCLOAK_REALM': 'itlusions',
    'KEYCLOAK_CLIENT_ID': 'test-host',
    'KEYCLOAK_CLIENT_PRIVATE_KEY_PATH': '/etc/itl-dns-agent/client.key',
    'KUBERNETES_API_URL': 'https://talos-api.example.invalid:6443',
    'KUBERNETES_CA_CERT_PATH': '/etc/itl-dns-agent/ca.pem',
    'DNS_ENDPOINT_NAMESPACE': 'external-dns',
}


def test_from_env_builds_settings_from_all_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that Settings.from_env() reads every variable into the matching field."""
    for name, value in ALL_ENV_VARS.items():
        monkeypatch.setenv(name, value)

    settings = Settings.from_env()

    assert settings.keycloak_url == ALL_ENV_VARS['KEYCLOAK_URL']
    assert settings.keycloak_realm == ALL_ENV_VARS['KEYCLOAK_REALM']
    assert settings.keycloak_client_id == ALL_ENV_VARS['KEYCLOAK_CLIENT_ID']
    assert settings.keycloak_client_private_key_path == ALL_ENV_VARS['KEYCLOAK_CLIENT_PRIVATE_KEY_PATH']
    assert settings.kubernetes_api_url == ALL_ENV_VARS['KUBERNETES_API_URL']
    assert settings.kubernetes_ca_cert_path == ALL_ENV_VARS['KUBERNETES_CA_CERT_PATH']
    assert settings.dns_endpoint_namespace == ALL_ENV_VARS['DNS_ENDPOINT_NAMESPACE']


def test_from_env_raises_when_a_variable_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that a missing required environment variable raises, naming the missing variable."""
    for name, value in ALL_ENV_VARS.items():
        if name != 'KUBERNETES_CA_CERT_PATH':
            monkeypatch.setenv(name, value)
    monkeypatch.delenv('KUBERNETES_CA_CERT_PATH', raising=False)

    with pytest.raises(ValueError, match='KUBERNETES_CA_CERT_PATH'):
        Settings.from_env()
