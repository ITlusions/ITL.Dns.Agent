"""Tests for the backend-selection logic in daemon.py."""
import pytest

from itl_dns_agent.backends.bind import BindBackend
from itl_dns_agent.backends.kubernetes import KubernetesBackend
from itl_dns_agent.config import Settings
from itl_dns_agent.daemon import select_backend


def make_settings(backend: str) -> Settings:
    """Build minimal Settings for a backend-selection test.

    Args:
        backend: The backend name to put in the settings.

    Returns:
        A Settings instance with placeholder values except for backend.
    """
    return Settings(
        hostname='test-host',
        domain='example.invalid',
        keycloak_url='https://keycloak.example.invalid',
        keycloak_realm='itlusions',
        keycloak_client_id='test-host',
        backend=backend,
    )


def test_select_backend_returns_kubernetes_backend_for_kubernetes() -> None:
    """Test that settings.backend == 'kubernetes' selects the Kubernetes backend."""
    settings = make_settings('kubernetes')

    backend = select_backend(settings)

    assert isinstance(backend, KubernetesBackend)


def test_select_backend_returns_bind_backend_for_bind() -> None:
    """Test that settings.backend == 'bind' selects the BIND backend."""
    settings = make_settings('bind')

    backend = select_backend(settings)

    assert isinstance(backend, BindBackend)


def test_select_backend_raises_value_error_for_unknown_backend() -> None:
    """Test that an unrecognized backend name raises ValueError."""
    settings = make_settings('unknown-backend')

    with pytest.raises(ValueError, match='Unknown backend'):
        select_backend(settings)
