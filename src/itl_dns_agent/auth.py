"""Keycloak authentication for the DNS agent.

Open point 1 in the README (whether the Talos cluster's Kubernetes API server actually accepts
OIDC tokens from this Keycloak instance for an out-of-cluster client) is still unconfirmed -- this
module only gets the token from Keycloak; whether the Kubernetes API server will accept it is
proven or disproven in the dns_endpoint backend, against a real cluster.
"""
from dataclasses import dataclass

import jwt
import requests

from itl_dns_agent.config import Settings

ALLOWED_ZONE_CLAIM = 'allowed_dns_zone'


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

    The client's token must carry an `allowed_dns_zone` claim (a custom protocol mapper on the
    Keycloak client, not yet configured anywhere -- see README open point 2) naming the single
    zone that client is authorized to register records in. This function only reads that claim
    from the token it already has; it does not verify the token's signature, because the
    Kubernetes API server is the party that actually has to trust this token, and verifying it
    here first would need Keycloak's signing key fetched over a second round trip for no benefit.

    Args:
        settings: The agent's settings, including the Keycloak realm, client id and secret.

    Returns:
        A token scoped to the single DNS zone this host is authorized to mutate.

    Raises:
        ValueError: If the token Keycloak issued has no allowed_dns_zone claim.
    """
    token_url = f'{settings.keycloak_url}/realms/{settings.keycloak_realm}/protocol/openid-connect/token'
    response = requests.post(
        token_url,
        data={
            'grant_type': 'client_credentials',
            'client_id': settings.keycloak_client_id,
            'client_secret': settings.keycloak_client_secret,
        },
        timeout=10,
    )
    response.raise_for_status()
    access_token = response.json()['access_token']

    claims = jwt.decode(access_token, options={'verify_signature': False})
    allowed_zone = claims.get(ALLOWED_ZONE_CLAIM)
    if allowed_zone is None:
        msg = f'Keycloak token for client {settings.keycloak_client_id} has no {ALLOWED_ZONE_CLAIM} claim'
        raise ValueError(msg)

    return ScopedToken(access_token=access_token, allowed_zone=allowed_zone)
