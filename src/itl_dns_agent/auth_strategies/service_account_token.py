"""ServiceAccount bearer-token authentication to the Kubernetes API.

Unlike mTLS (see mtls.py), this needs no cluster-level CA-trust change: every Kubernetes cluster
trusts its own ServiceAccount tokens out of the box, because the API server issues and verifies
them itself. Confirmed as the strategy that works today against the real ITL Talos cluster, while
mTLS's required --client-ca-file change is still outstanding. The RBAC subject is then the
ServiceAccount itself, not a certificate CN -- see charts/itl-dns-agent-host's authStrategy value.

The token this strategy reads is a long-lived ServiceAccount token from a manually created Secret
(Kubernetes 1.24+ no longer auto-creates these), not the auto-rotated projected token a pod would
get -- this host is not a pod. See the chart's serviceaccount.yaml for how that Secret is created.
"""
from pathlib import Path

from kubernetes import client as k8s_client

from itl_dns_agent.auth_strategies.base import AuthStrategy


class ServiceAccountTokenAuthStrategy(AuthStrategy):
    """Authenticates with a long-lived ServiceAccount token read from a file."""

    def __init__(self, token_path: str) -> None:
        """Configure the strategy with where to read the token from.

        Args:
            token_path: Path to a file containing this host's ServiceAccount token.
        """
        self._token_path = token_path

    def configure(self, configuration: k8s_client.Configuration) -> None:
        """Set the bearer token on configuration.

        Args:
            configuration: The Kubernetes client Configuration to set credentials on.
        """
        token = Path(self._token_path).read_text(encoding='utf-8').strip()
        configuration.api_key = {'authorization': f'Bearer {token}'}
        configuration.api_key_prefix = {'authorization': ''}
