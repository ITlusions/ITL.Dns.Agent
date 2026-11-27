"""Reads this machine's own hostname and domain, as configured via the DNS search domain.

Confirmed on ilt-spotinfo (2026-11-27): the DNS search domain is set to k8s.int.itlusions.nl via
NetworkManager (ipv4.dns-search), which both /etc/resolv.conf's `search` line and `hostname -d`
reflect. socket.getfqdn() combines the short hostname with that search domain the same way.
"""
import socket


def read_hostname_and_domain() -> tuple[str, str]:
    """Read this machine's short hostname and its configured domain.

    Returns:
        A tuple of (short hostname, domain), e.g. ("ilt-spotinfo", "k8s.int.itlusions.nl").

    Raises:
        ValueError: If the machine has no configured domain (socket.getfqdn() returns just the
            short hostname), since a DNSEndpoint record needs a full domain to register into.
    """
    short_hostname = socket.gethostname()
    fqdn = socket.getfqdn()

    if fqdn == short_hostname:
        msg = (
            f'Host {short_hostname} has no configured domain (socket.getfqdn() returned the short '
            'hostname unchanged) -- set a DNS search domain before running this agent'
        )
        raise ValueError(msg)

    domain = fqdn.removeprefix(f'{short_hostname}.')
    return short_hostname, domain


def read_primary_ipv4_address() -> str:
    """Read the IPv4 address this machine's default route would use.

    Opens a UDP socket and connects it to an arbitrary off-host address; UDP connect() only
    performs a local routing-table lookup and sends no packets, so this works without real
    network access to that address, and returns the local address the kernel would route from.

    Returns:
        The IPv4 address of the interface the default route uses.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(('8.8.8.8', 80))
        return sock.getsockname()[0]
