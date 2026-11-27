"""Keycloak authentication for the DNS agent.

Uses private_key_jwt client authentication (RFC 7523) instead of a static client secret: the host
signs a short-lived JWT assertion with its own private key and presents that to Keycloak's token
endpoint. No shared secret is ever transmitted, and a leaked assertion is only valid for a couple
of minutes -- unlike a static client_secret, which stays valid until someone manually revokes it.

Open point 1 in the README (whether the Talos cluster's Kubernetes API server actually accepts
OIDC tokens from this Keycloak instance for an out-of-cluster client) is still unconfirmed -- this
module only gets the token from Keycloak; whether the Kubernetes API server will accept it is
proven or disproven in the dns_endpoint backend, against a real cluster.
"""
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import jwt
import requests

from itl_dns_agent.config import Settings

ALLOWED_ZONE_CLAIM = 'allowed_dns_zone'
CLIENT_ASSERTION_TYPE = 'urn:ietf:params:oauth:client-assertion-type:jwt-bearer'
ASSERTION_LIFETIME_SECONDS = 120


@dataclass
class ScopedToken:
    """A Keycloak access token, together with the DNS scope it grants.

    Args:
        access_token: The raw Keycloak access token.
        allowed_zone: The single zone this token's claims authorize the holder to mutate.
    """

    access_token: str
    allowed_zone: str


def build_client_assertion(settings: Settings, token_url: str) -> str:
    """Build a short-lived, freshly-signed client assertion JWT.

    Args:
        settings: The agent's settings, including the client id and its private key path.
        token_url: Keycloak's token endpoint, used as the assertion's audience.

    Returns:
        A JWT, valid for ASSERTION_LIFETIME_SECONDS, signed with the client's private key.
    """
    private_key = Path(settings.keycloak_client_private_key_path).read_text(encoding='utf-8')
    now = int(time.time())
    claims = {
        'iss': settings.keycloak_client_id,
        'sub': settings.keycloak_client_id,
        'aud': token_url,
        'iat': now,
        'exp': now + ASSERTION_LIFETIME_SECONDS,
        'jti': str(uuid.uuid4()),
    }
    return jwt.encode(claims, private_key, algorithm='RS256')


def authenticate(settings: Settings) -> ScopedToken:
    """Authenticate against Keycloak using private_key_jwt client authentication.

    The client's token must carry an `allowed_dns_zone` claim (a custom protocol mapper on the
    Keycloak client, not yet configured anywhere -- see README open point 2) naming the single
    zone that client is authorized to register records in. This function only reads that claim
    from the token it already has; it does not verify the token's signature, because the
    Kubernetes API server is the party that actually has to trust this token, and verifying it
    here first would need Keycloak's signing key fetched over a second round trip for no benefit.

    Args:
        settings: The agent's settings, including the Keycloak realm, client id and private key.

    Returns:
        A token scoped to the single DNS zone this host is authorized to mutate.

    Raises:
        ValueError: If the token Keycloak issued has no allowed_dns_zone claim.
    """
    token_url = f'{settings.keycloak_url}/realms/{settings.keycloak_realm}/protocol/openid-connect/token'
    client_assertion = build_client_assertion(settings, token_url)

    response = requests.post(
        token_url,
        data={
            'grant_type': 'client_credentials',
            'client_assertion_type': CLIENT_ASSERTION_TYPE,
            'client_assertion': client_assertion,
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
