"""Tests for the pluggable Kubernetes authentication strategies and their factory."""
import pytest
from kubernetes import client as k8s_client

from itl_dns_agent.auth_strategies import build_auth_strategy
from itl_dns_agent.auth_strategies.mtls import MtlsAuthStrategy
from itl_dns_agent.auth_strategies.service_account_token import ServiceAccountTokenAuthStrategy
from itl_dns_agent.config import Settings


def make_settings(auth_strategy: str, **overrides: str) -> Settings:
    """Build minimal Settings for an auth-strategy test.

    Args:
        auth_strategy: The strategy name to put in the settings.
        **overrides: Fields to override on top of the defaults.

    Returns:
        A Settings instance with placeholder values except for auth_strategy and overrides.
    """
    defaults = {
        'auth_strategy': auth_strategy,
        'client_cert_path': '',
        'client_key_path': '',
        'service_account_token_path': '',
        'kubernetes_api_url': 'https://talos-api.example.invalid:6443',
        'kubernetes_ca_cert_path': '/etc/itl-dns-agent/ca.pem',
        'dns_endpoint_namespace': 'external-dns',
        'state_file_path': '/var/lib/itl-dns-agent/state.json',
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_build_auth_strategy_returns_mtls_strategy_for_mtls() -> None:
    """Test that auth_strategy == 'mtls' selects MtlsAuthStrategy."""
    settings = make_settings('mtls', client_cert_path='/etc/cert.pem', client_key_path='/etc/key.pem')

    strategy = build_auth_strategy(settings)

    assert isinstance(strategy, MtlsAuthStrategy)


def test_build_auth_strategy_returns_service_account_token_strategy() -> None:
    """Test that auth_strategy == 'service_account_token' selects ServiceAccountTokenAuthStrategy."""
    settings = make_settings('service_account_token', service_account_token_path='/etc/token')

    strategy = build_auth_strategy(settings)

    assert isinstance(strategy, ServiceAccountTokenAuthStrategy)


def test_build_auth_strategy_raises_for_unknown_strategy() -> None:
    """Test that an unrecognized strategy name raises ValueError."""
    settings = make_settings('unknown-strategy')

    with pytest.raises(ValueError, match='Unknown auth_strategy'):
        build_auth_strategy(settings)


def test_mtls_strategy_sets_cert_and_key_on_configuration() -> None:
    """Test that MtlsAuthStrategy sets cert_file/key_file, not a bearer token."""
    strategy = MtlsAuthStrategy(cert_path='/etc/cert.pem', key_path='/etc/key.pem')
    configuration = k8s_client.Configuration()

    strategy.configure(configuration)

    assert configuration.cert_file == '/etc/cert.pem'
    assert configuration.key_file == '/etc/key.pem'
    assert configuration.api_key == {}


def test_service_account_token_strategy_sets_bearer_token(tmp_path) -> None:
    """Test that ServiceAccountTokenAuthStrategy reads the token file and sets it as a bearer token."""
    token_path = tmp_path / 'token'
    token_path.write_text('a-test-token\n', encoding='utf-8')
    strategy = ServiceAccountTokenAuthStrategy(token_path=str(token_path))
    configuration = k8s_client.Configuration()

    strategy.configure(configuration)

    assert configuration.api_key['authorization'] == 'Bearer a-test-token'
    assert configuration.cert_file is None
