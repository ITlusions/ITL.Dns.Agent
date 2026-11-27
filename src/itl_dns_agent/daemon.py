"""Entry point: read this host's identity, then create/update its DNSEndpoint resource.

Checks locally first (state.py) whether the current hostname/domain/IP differ from what was last
successfully registered, before touching the Kubernetes API at all. Run periodically (see
systemd/itl-dns-agent.timer), most runs find nothing has changed; skipping the API call (and the
auth round trip it needs) on those runs is the whole point of checking first.
"""
from itl_dns_agent import hostinfo, state
from itl_dns_agent.auth_strategies import build_auth_strategy
from itl_dns_agent.backends.dns_endpoint import DnsEndpointBackend
from itl_dns_agent.config import Settings


def main() -> None:
    """Read hostname/domain/IP; update the DNSEndpoint resource only if something changed."""
    settings = Settings.from_env()
    hostname, domain = hostinfo.read_hostname_and_domain()
    ip_address = hostinfo.read_primary_ipv4_address()

    if not state.needs_update(settings.state_file_path, hostname, domain, ip_address):
        print(f'{hostname}.{domain} already registered as {ip_address}; nothing to do.')
        return

    backend = DnsEndpointBackend(
        api_server_url=settings.kubernetes_api_url,
        ca_cert_path=settings.kubernetes_ca_cert_path,
        auth_strategy=build_auth_strategy(settings),
        namespace=settings.dns_endpoint_namespace,
    )
    backend.upsert_a_record(hostname, domain, ip_address)

    state.write_registered_state(
        settings.state_file_path,
        state.RegisteredState(hostname=hostname, domain=domain, ip_address=ip_address),
    )
    print(f'Registered {hostname}.{domain} as {ip_address}.')


if __name__ == '__main__':
    main()
