"""Entry point: authenticate, then register this host's own A record.

Not yet implemented: depends on auth.authenticate and on a chosen backend, neither of which is
implemented yet (see the README's open points).
"""
from itl_dns_agent.backends.base import DnsBackend
from itl_dns_agent.backends.bind import BindBackend
from itl_dns_agent.backends.kubernetes import KubernetesBackend
from itl_dns_agent.config import Settings


def select_backend(settings: Settings) -> DnsBackend:
    """Select the configured backend.

    Args:
        settings: The agent's settings, including which backend to use.

    Returns:
        The backend instance to use for this run.

    Raises:
        ValueError: If settings.backend names neither known backend.
    """
    if settings.backend == 'kubernetes':
        return KubernetesBackend()
    if settings.backend == 'bind':
        return BindBackend()
    msg = f'Unknown backend: {settings.backend}'
    raise ValueError(msg)


def main() -> None:
    """Authenticate against Keycloak, then upsert this host's A record via the configured backend."""
    msg = 'Reading real Settings (hostname/domain/ip detection) is not implemented yet'
    raise NotImplementedError(msg)


if __name__ == '__main__':
    main()
