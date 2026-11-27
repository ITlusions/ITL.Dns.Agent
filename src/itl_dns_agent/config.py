"""Settings for the DNS agent."""
import os
from dataclasses import dataclass

AUTH_STRATEGY_MTLS = 'mtls'
AUTH_STRATEGY_SERVICE_ACCOUNT_TOKEN = 'service_account_token'
KNOWN_AUTH_STRATEGIES = (AUTH_STRATEGY_MTLS, AUTH_STRATEGY_SERVICE_ACCOUNT_TOKEN)

ALWAYS_REQUIRED_ENV_VARS = (
    'AUTH_STRATEGY',
    'KUBERNETES_API_URL',
    'KUBERNETES_CA_CERT_PATH',
    'DNS_ENDPOINT_NAMESPACE',
)
REQUIRED_ENV_VARS_BY_STRATEGY = {
    AUTH_STRATEGY_MTLS: ('CLIENT_CERT_PATH', 'CLIENT_KEY_PATH'),
    AUTH_STRATEGY_SERVICE_ACCOUNT_TOKEN: ('SERVICE_ACCOUNT_TOKEN_PATH',),
}
DEFAULT_STATE_FILE_PATH = '/var/lib/itl-dns-agent/state.json'


@dataclass
class Settings:
    """Settings the daemon needs to authenticate and register a DNS record.

    Which of client_cert_path/client_key_path vs. service_account_token_path is populated depends
    on auth_strategy; the other is left as an empty string.

    Args:
        auth_strategy: Either "mtls" or "service_account_token" -- see the README for why both
            exist: mTLS is the intended long-term design, but needs a cluster-level CA-trust
            change (ITL Talos's kube-apiserver does not trust itl-workload-ca yet, confirmed
            2026-11-27: a real request got HTTP 401, not 403). The ServiceAccount token strategy
            needs no such change and is what actually works against the cluster today.
        client_cert_path: Path to this host's mTLS client certificate (auth_strategy == "mtls").
        client_key_path: Path to the private key matching client_cert_path (auth_strategy == "mtls").
        service_account_token_path: Path to a file containing this host's ServiceAccount token
            (auth_strategy == "service_account_token").
        kubernetes_api_url: The ITL Talos cluster's Kubernetes API server URL.
        kubernetes_ca_cert_path: Path to the cluster's CA certificate, to verify the API server's TLS.
        dns_endpoint_namespace: The namespace the DNSEndpoint resource lives in.
        state_file_path: Path to the local file tracking the last registered hostname/domain/IP
            (see state.py), so a periodic run (systemd/itl-dns-agent.timer) can skip the API call
            entirely when nothing has changed. Optional -- defaults to DEFAULT_STATE_FILE_PATH.
    """

    auth_strategy: str
    client_cert_path: str
    client_key_path: str
    service_account_token_path: str
    kubernetes_api_url: str
    kubernetes_ca_cert_path: str
    dns_endpoint_namespace: str
    state_file_path: str

    @classmethod
    def from_env(cls) -> 'Settings':
        """Build Settings by reading each required environment variable.

        Which variables are required beyond the always-required ones depends on AUTH_STRATEGY.

        Returns:
            A Settings instance populated from the environment.

        Raises:
            ValueError: If any required environment variable is unset, or AUTH_STRATEGY names
                neither known strategy.
        """
        missing = [name for name in ALWAYS_REQUIRED_ENV_VARS if name not in os.environ]
        if missing:
            msg = f'Missing required environment variables: {", ".join(missing)}'
            raise ValueError(msg)

        auth_strategy = os.environ['AUTH_STRATEGY']
        if auth_strategy not in KNOWN_AUTH_STRATEGIES:
            msg = f'Unknown AUTH_STRATEGY: {auth_strategy} (expected one of {KNOWN_AUTH_STRATEGIES})'
            raise ValueError(msg)

        strategy_specific = REQUIRED_ENV_VARS_BY_STRATEGY[auth_strategy]
        missing = [name for name in strategy_specific if name not in os.environ]
        if missing:
            msg = f'Missing required environment variables: {", ".join(missing)}'
            raise ValueError(msg)

        return cls(
            auth_strategy=auth_strategy,
            client_cert_path=os.environ.get('CLIENT_CERT_PATH', ''),
            client_key_path=os.environ.get('CLIENT_KEY_PATH', ''),
            service_account_token_path=os.environ.get('SERVICE_ACCOUNT_TOKEN_PATH', ''),
            kubernetes_api_url=os.environ['KUBERNETES_API_URL'],
            kubernetes_ca_cert_path=os.environ['KUBERNETES_CA_CERT_PATH'],
            dns_endpoint_namespace=os.environ['DNS_ENDPOINT_NAMESPACE'],
            state_file_path=os.environ.get('STATE_FILE_PATH', DEFAULT_STATE_FILE_PATH),
        )
