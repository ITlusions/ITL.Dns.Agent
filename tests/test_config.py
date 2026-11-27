"""Tests for building Settings from the environment."""
import pytest

from itl_dns_agent.config import DEFAULT_STATE_FILE_PATH, Settings

MTLS_ENV_VARS = {
    'AUTH_STRATEGY': 'mtls',
    'CLIENT_CERT_PATH': '/etc/itl-dns-agent/client.crt',
    'CLIENT_KEY_PATH': '/etc/itl-dns-agent/client.key',
    'KUBERNETES_API_URL': 'https://talos-api.example.invalid:6443',
    'KUBERNETES_CA_CERT_PATH': '/etc/itl-dns-agent/ca.pem',
    'DNS_ENDPOINT_NAMESPACE': 'external-dns',
}
SERVICE_ACCOUNT_TOKEN_ENV_VARS = {
    'AUTH_STRATEGY': 'service_account_token',
    'SERVICE_ACCOUNT_TOKEN_PATH': '/etc/itl-dns-agent/token',
    'KUBERNETES_API_URL': 'https://talos-api.example.invalid:6443',
    'KUBERNETES_CA_CERT_PATH': '/etc/itl-dns-agent/ca.pem',
    'DNS_ENDPOINT_NAMESPACE': 'external-dns',
}
ALL_STRATEGY_SPECIFIC_VARS = ('CLIENT_CERT_PATH', 'CLIENT_KEY_PATH', 'SERVICE_ACCOUNT_TOKEN_PATH')


def set_only(monkeypatch: pytest.MonkeyPatch, env_vars: dict[str, str]) -> None:
    """Set exactly env_vars, clearing any strategy-specific variable not in it.

    Args:
        monkeypatch: pytest's monkeypatch fixture.
        env_vars: The environment variables this test wants set.
    """
    for name in ALL_STRATEGY_SPECIFIC_VARS:
        monkeypatch.delenv(name, raising=False)
    for name, value in env_vars.items():
        monkeypatch.setenv(name, value)


def test_from_env_builds_mtls_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that Settings.from_env() reads the mtls-specific variables when AUTH_STRATEGY=mtls."""
    set_only(monkeypatch, MTLS_ENV_VARS)

    settings = Settings.from_env()

    assert settings.auth_strategy == 'mtls'
    assert settings.client_cert_path == MTLS_ENV_VARS['CLIENT_CERT_PATH']
    assert settings.client_key_path == MTLS_ENV_VARS['CLIENT_KEY_PATH']
    assert settings.service_account_token_path == ''


def test_from_env_builds_service_account_token_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that Settings.from_env() reads the token path when AUTH_STRATEGY=service_account_token."""
    set_only(monkeypatch, SERVICE_ACCOUNT_TOKEN_ENV_VARS)

    settings = Settings.from_env()

    assert settings.auth_strategy == 'service_account_token'
    assert settings.service_account_token_path == SERVICE_ACCOUNT_TOKEN_ENV_VARS['SERVICE_ACCOUNT_TOKEN_PATH']
    assert settings.client_cert_path == ''
    assert settings.client_key_path == ''


def test_from_env_raises_when_a_strategy_specific_variable_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that a missing strategy-specific variable raises, naming the missing variable."""
    set_only(monkeypatch, {k: v for k, v in MTLS_ENV_VARS.items() if k != 'CLIENT_KEY_PATH'})

    with pytest.raises(ValueError, match='CLIENT_KEY_PATH'):
        Settings.from_env()


def test_from_env_raises_when_always_required_variable_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that a missing always-required variable raises, naming the missing variable."""
    set_only(monkeypatch, MTLS_ENV_VARS)
    monkeypatch.delenv('KUBERNETES_CA_CERT_PATH', raising=False)

    with pytest.raises(ValueError, match='KUBERNETES_CA_CERT_PATH'):
        Settings.from_env()


def test_from_env_raises_on_unknown_auth_strategy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that an unrecognized AUTH_STRATEGY raises, naming the invalid value."""
    set_only(monkeypatch, {**MTLS_ENV_VARS, 'AUTH_STRATEGY': 'unknown-strategy'})

    with pytest.raises(ValueError, match='Unknown AUTH_STRATEGY'):
        Settings.from_env()


def test_from_env_defaults_state_file_path_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that STATE_FILE_PATH is optional, defaulting to DEFAULT_STATE_FILE_PATH."""
    set_only(monkeypatch, MTLS_ENV_VARS)
    monkeypatch.delenv('STATE_FILE_PATH', raising=False)

    settings = Settings.from_env()

    assert settings.state_file_path == DEFAULT_STATE_FILE_PATH


def test_from_env_reads_state_file_path_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that an explicit STATE_FILE_PATH overrides the default."""
    set_only(monkeypatch, MTLS_ENV_VARS)
    monkeypatch.setenv('STATE_FILE_PATH', '/custom/state.json')

    settings = Settings.from_env()

    assert settings.state_file_path == '/custom/state.json'
