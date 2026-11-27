"""Tests for the private_key_jwt client assertion the agent builds for Keycloak."""
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from itl_dns_agent.auth import ASSERTION_LIFETIME_SECONDS, build_client_assertion
from itl_dns_agent.config import Settings


@pytest.fixture
def settings_with_private_key(tmp_path) -> Settings:
    """Build Settings pointing at a freshly generated, throwaway RSA private key.

    Args:
        tmp_path: pytest's per-test temporary directory.

    Returns:
        A Settings instance whose keycloak_client_private_key_path is a real, readable PEM file.
    """
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    key_path = tmp_path / 'client.key'
    key_path.write_bytes(pem)

    return Settings(
        keycloak_url='https://keycloak.example.invalid',
        keycloak_realm='itlusions',
        keycloak_client_id='test-host',
        keycloak_client_private_key_path=str(key_path),
        kubernetes_api_url='https://talos-api.example.invalid:6443',
        kubernetes_ca_cert_path='/etc/itl-dns-agent/ca.pem',
        dns_endpoint_namespace='external-dns',
    )


def test_build_client_assertion_carries_expected_claims(settings_with_private_key: Settings) -> None:
    """Test that the assertion names the client as issuer/subject and the token endpoint as audience."""
    token_url = 'https://keycloak.example.invalid/realms/itlusions/protocol/openid-connect/token'

    assertion = build_client_assertion(settings_with_private_key, token_url)
    claims = jwt.decode(assertion, options={'verify_signature': False})

    assert claims['iss'] == 'test-host'
    assert claims['sub'] == 'test-host'
    assert claims['aud'] == token_url


def test_build_client_assertion_is_short_lived(settings_with_private_key: Settings) -> None:
    """Test that the assertion expires within ASSERTION_LIFETIME_SECONDS, not some longer lifetime."""
    assertion = build_client_assertion(settings_with_private_key, 'https://keycloak.example.invalid/token')
    claims = jwt.decode(assertion, options={'verify_signature': False})

    assert claims['exp'] - claims['iat'] == ASSERTION_LIFETIME_SECONDS
    assert claims['exp'] <= time.time() + ASSERTION_LIFETIME_SECONDS + 5


def test_build_client_assertion_gets_a_fresh_jti_each_time(settings_with_private_key: Settings) -> None:
    """Test that two assertions built back-to-back are not replays of each other."""
    token_url = 'https://keycloak.example.invalid/token'

    first = jwt.decode(build_client_assertion(settings_with_private_key, token_url), options={'verify_signature': False})
    second = jwt.decode(build_client_assertion(settings_with_private_key, token_url), options={'verify_signature': False})

    assert first['jti'] != second['jti']
