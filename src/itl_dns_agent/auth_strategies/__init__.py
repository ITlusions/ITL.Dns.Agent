"""Factory for building the configured AuthStrategy."""
from itl_dns_agent.auth_strategies.base import AuthStrategy
from itl_dns_agent.auth_strategies.mtls import MtlsAuthStrategy
from itl_dns_agent.auth_strategies.service_account_token import ServiceAccountTokenAuthStrategy
from itl_dns_agent.config import AUTH_STRATEGY_MTLS, AUTH_STRATEGY_SERVICE_ACCOUNT_TOKEN, Settings


def build_auth_strategy(settings: Settings) -> AuthStrategy:
    """Build the AuthStrategy named by settings.auth_strategy.

    Args:
        settings: The agent's settings; settings.auth_strategy selects the strategy, and
            Settings.from_env() has already validated that the strategy-specific fields it needs
            are populated.

    Returns:
        The configured AuthStrategy instance.

    Raises:
        ValueError: If settings.auth_strategy names neither known strategy. Settings.from_env()
            already rejects this, so this only matters when a Settings is built another way.
    """
    if settings.auth_strategy == AUTH_STRATEGY_MTLS:
        return MtlsAuthStrategy(cert_path=settings.client_cert_path, key_path=settings.client_key_path)
    if settings.auth_strategy == AUTH_STRATEGY_SERVICE_ACCOUNT_TOKEN:
        return ServiceAccountTokenAuthStrategy(token_path=settings.service_account_token_path)
    msg = f'Unknown auth_strategy: {settings.auth_strategy}'
    raise ValueError(msg)
