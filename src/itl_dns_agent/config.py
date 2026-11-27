"""Settings for the DNS agent."""
import os
from dataclasses import dataclass

REQUIRED_ENV_VARS = (
    'CLIENT_CERT_PATH',
    'CLIENT_KEY_PATH',
    'KUBERNETES_API_URL',
    'KUBERNETES_CA_CERT_PATH',
    'DNS_ENDPOINT_NAMESPACE',
)


@dataclass
class Settings:
    """Settings the daemon needs to authenticate and register a DNS record.

    Args:
        client_cert_path: Path to this host's client certificate, issued by ITL.CertManager.CA's
            itl-workload-ca-issuer (commonName = this host's hostname), used for mTLS to the
            Kubernetes API. Workload-to-workload mTLS replaces the earlier Keycloak-token design:
            Kubernetes' own x509 client-certificate authentication needs no OIDC round trip, and
            RBAC binds directly to the certificate's CN, matching the same CN-based mTLS pattern
            ITL.CertManager.CA already uses for CNPG.
        client_key_path: Path to the private key matching client_cert_path.
        kubernetes_api_url: The ITL Talos cluster's Kubernetes API server URL.
        kubernetes_ca_cert_path: Path to the cluster's CA certificate, to verify the API server's TLS.
        dns_endpoint_namespace: The namespace the DNSEndpoint resource lives in (open point in the
            README: which namespace this should be is still undecided).
    """

    client_cert_path: str
    client_key_path: str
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
            client_cert_path=os.environ['CLIENT_CERT_PATH'],
            client_key_path=os.environ['CLIENT_KEY_PATH'],
            kubernetes_api_url=os.environ['KUBERNETES_API_URL'],
            kubernetes_ca_cert_path=os.environ['KUBERNETES_CA_CERT_PATH'],
            dns_endpoint_namespace=os.environ['DNS_ENDPOINT_NAMESPACE'],
        )
