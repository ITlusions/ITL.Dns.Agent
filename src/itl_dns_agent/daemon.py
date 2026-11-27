"""Entry point: read this host's identity, then patch its DNSEndpoint resource."""
from itl_dns_agent import hostinfo
from itl_dns_agent.auth_strategies import build_auth_strategy
from itl_dns_agent.backends.dns_endpoint import DnsEndpointBackend
from itl_dns_agent.config import Settings


def main() -> None:
    """Read hostname/domain/IP, then upsert this host's A record via the configured auth strategy."""
    settings = Settings.from_env()
    hostname, domain = hostinfo.read_hostname_and_domain()
    ip_address = hostinfo.read_primary_ipv4_address()

    backend = DnsEndpointBackend(
        api_server_url=settings.kubernetes_api_url,
        ca_cert_path=settings.kubernetes_ca_cert_path,
        auth_strategy=build_auth_strategy(settings),
        namespace=settings.dns_endpoint_namespace,
    )
    backend.upsert_a_record(hostname, domain, ip_address)


if __name__ == '__main__':
    main()
