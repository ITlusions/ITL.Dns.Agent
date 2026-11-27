"""Keycloak authentication for the DNS agent.

Not yet implemented: open point 2 in the README (how a Keycloak token maps to the authority a
backend actually needs - a TSIG secret for BIND, or Kubernetes RBAC for the DNSZone CRD) is
unresolved, so this only defines the shape of the token the rest of the agent needs.
"""
from dataclasses import dataclass

from itl_dns_agent.config import Settings


@dataclass
class ScopedToken:
    """A Keycloak access token, together with the DNS scope it grants.

    Args:
        access_token: The raw Keycloak access token.
        allowed_zone: The single zone this token's claims authorize the holder to mutate.
    """

    access_token: str
    allowed_zone: str


def authenticate(settings: Settings) -> ScopedToken:
    """Authenticate against Keycloak using the client-credentials grant.

    Args:
        settings: The agent's settings, including the Keycloak realm and client id.

    Returns:
        A token scoped to the single DNS zone this host is authorized to mutate.

    Raises:
        NotImplementedError: Always; see the module docstring.
    """
    msg = 'Keycloak client-credentials flow and the allowed_dns_zone claim are not implemented yet'
    raise NotImplementedError(msg)
