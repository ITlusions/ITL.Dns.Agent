"""Entry point: authenticate, then register this host's own A record via a DNSEndpoint resource."""
from itl_dns_agent import hostinfo
from itl_dns_agent.auth import authenticate
from itl_dns_agent.backends.dns_endpoint import DnsEndpointBackend
from itl_dns_agent.config import Settings


def main() -> None:
    """Authenticate against Keycloak, then upsert this host's A record via a DNSEndpoint resource."""
    settings = Settings.from_env()
    hostname, domain = hostinfo.read_hostname_and_domain()
    ip_address = hostinfo.read_primary_ipv4_address()

    token = authenticate(settings)
    backend = DnsEndpointBackend(
        api_server_url=settings.kubernetes_api_url,
        ca_cert_path=settings.kubernetes_ca_cert_path,
        namespace=settings.dns_endpoint_namespace,
    )
    backend.upsert_a_record(token, hostname, domain, ip_address)


if __name__ == '__main__':
    main()
