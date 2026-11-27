"""Settings for the DNS agent."""
import os
from dataclasses import dataclass

REQUIRED_ENV_VARS = (
    'KEYCLOAK_URL',
    'KEYCLOAK_REALM',
    'KEYCLOAK_CLIENT_ID',
    'KEYCLOAK_CLIENT_PRIVATE_KEY_PATH',
    'KUBERNETES_API_URL',
    'KUBERNETES_CA_CERT_PATH',
    'DNS_ENDPOINT_NAMESPACE',
)


@dataclass
class Settings:
    """Settings the daemon needs to authenticate and register a DNS record.

    Args:
        keycloak_url: Base URL of the Keycloak instance that is the ITL Talos cluster's identity provider.
        keycloak_realm: The Keycloak realm to authenticate against.
        keycloak_client_id: The client id for this host or host group.
        keycloak_client_private_key_path: Path to the PEM private key this host signs its short-lived
            client assertion with (private_key_jwt client authentication, RFC 7523) -- never a shared
            secret transmitted to Keycloak, only a signature it can verify against the client's
            registered public key.
        kubernetes_api_url: The ITL Talos cluster's Kubernetes API server URL.
        kubernetes_ca_cert_path: Path to the cluster's CA certificate, to verify the API server's TLS.
        dns_endpoint_namespace: The namespace to create the DNSEndpoint resource in (open point 3 in
            the README: which namespace this should be is still undecided).
    """

    keycloak_url: str
    keycloak_realm: str
    keycloak_client_id: str
    keycloak_client_private_key_path: str
    kubernetes_api_url: str
    kubernetes_ca_cert_path: str
    dns_endpoint_namespace: str

    @classmethod
    def from_env(cls) -> 'Settings':
        """Build Settings by reading each required environment variable.

        Returns:
            A Settings instance populated from the environment.

        Raises:
            ValueError: If any required environment variable is unset.
        """
        missing = [name for name in REQUIRED_ENV_VARS if name not in os.environ]
        if missing:
            msg = f'Missing required environment variables: {", ".join(missing)}'
            raise ValueError(msg)

        return cls(
            keycloak_url=os.environ['KEYCLOAK_URL'],
            keycloak_realm=os.environ['KEYCLOAK_REALM'],
            keycloak_client_id=os.environ['KEYCLOAK_CLIENT_ID'],
            keycloak_client_private_key_path=os.environ['KEYCLOAK_CLIENT_PRIVATE_KEY_PATH'],
            kubernetes_api_url=os.environ['KUBERNETES_API_URL'],
            kubernetes_ca_cert_path=os.environ['KUBERNETES_CA_CERT_PATH'],
            dns_endpoint_namespace=os.environ['DNS_ENDPOINT_NAMESPACE'],
        )
