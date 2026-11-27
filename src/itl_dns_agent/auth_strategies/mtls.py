"""Workload-to-workload mTLS: this host's own client certificate (see the main README).

Confirmed NOT working yet against the real ITL Talos cluster (2026-11-27): a direct mTLS request
with a certificate issued by ITL.CertManager.CA's itl-workload-ca-issuer got back
HTTP 401 Unauthorized (not 403 Forbidden), meaning kube-apiserver's --client-ca-file does not
currently trust the itl-workload-ca chain at all -- the TLS handshake succeeds, but the API server
never recognizes the certificate as an identity. This strategy is kept because it is the right
long-term design (see the README), but needs that cluster-level trust configured before it will
actually authenticate; see ServiceAccountTokenAuthStrategy for a strategy that works today.
"""
from kubernetes import client as k8s_client

from itl_dns_agent.auth_strategies.base import AuthStrategy


class MtlsAuthStrategy(AuthStrategy):
    """Authenticates with this host's own client certificate."""

    def __init__(self, cert_path: str, key_path: str) -> None:
        """Configure the strategy with the certificate and key to present.

        Args:
            cert_path: Path to this host's mTLS client certificate.
            key_path: Path to the private key matching cert_path.
        """
        self._cert_path = cert_path
        self._key_path = key_path

    def configure(self, configuration: k8s_client.Configuration) -> None:
        """Set the client certificate and key on configuration.

        Args:
            configuration: The Kubernetes client Configuration to set credentials on.
        """
        configuration.cert_file = self._cert_path
        configuration.key_file = self._key_path
