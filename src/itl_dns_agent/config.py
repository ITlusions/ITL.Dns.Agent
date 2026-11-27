"""Settings for the DNS agent.

Not yet implemented: how the domain is derived (open point 4 in the README) and which backend is
selected by default (open point 1) are both undecided, so this only defines the shape of the
settings, not real defaults.
"""
from dataclasses import dataclass


@dataclass
class Settings:
    """Settings the daemon needs to authenticate and register a DNS record.

    Args:
        hostname: This machine's own hostname, used as the record name.
        domain: The zone this host registers into (open point 4: how this is derived is undecided).
        keycloak_url: Base URL of the Keycloak instance that is the ITL Talos cluster's identity provider.
        keycloak_realm: The Keycloak realm to authenticate against.
        keycloak_client_id: The client-credentials client id for this host or host group.
        backend: Which backend to use: "kubernetes" or "bind" (open point 1: undecided which is the default).
    """

    hostname: str
    domain: str
    keycloak_url: str
    keycloak_realm: str
    keycloak_client_id: str
    backend: str
