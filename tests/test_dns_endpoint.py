"""Tests for the DNSEndpoint backend's record body, create, and patch-on-conflict logic."""
from kubernetes.client.rest import ApiException

from itl_dns_agent.backends.dns_endpoint import DnsEndpointBackend


class FakeCustomObjectsApi:
    """Records create/patch calls instead of talking to a real cluster."""

    def __init__(self, fail_create_with_conflict: bool = False) -> None:
        self.fail_create_with_conflict = fail_create_with_conflict
        self.created_bodies: list[dict] = []
        self.patched_bodies: list[dict] = []

    def create_namespaced_custom_object(self, group: str, version: str, namespace: str, plural: str, body: dict):
        """Record the create call, or raise a 409 if configured to simulate an existing object."""
        if self.fail_create_with_conflict:
            raise ApiException(status=409)
        self.created_bodies.append(body)

    def patch_namespaced_custom_object(
        self, group: str, version: str, namespace: str, plural: str, name: str, body: dict,
    ):
        """Record the patch call."""
        self.patched_bodies.append(body)


def make_backend(fake_api: FakeCustomObjectsApi) -> DnsEndpointBackend:
    """Build a DnsEndpointBackend whose _build_api returns the given fake.

    Args:
        fake_api: The fake CustomObjectsApi the backend should use.

    Returns:
        A DnsEndpointBackend configured with placeholder connection details.
    """
    backend = DnsEndpointBackend(
        api_server_url='https://talos-api.example.invalid:6443',
        ca_cert_path='/etc/itl-dns-agent/ca.pem',
        auth_strategy=object(),  # never used: _build_api is replaced below
        namespace='external-dns',
    )
    backend._build_api = lambda: fake_api  # noqa: SLF001
    return backend


def test_upsert_a_record_creates_a_dns_endpoint_for_a_new_host() -> None:
    """Test that a new host's A record is created as a DNSEndpoint naming it correctly."""
    fake_api = FakeCustomObjectsApi()
    backend = make_backend(fake_api)

    backend.upsert_a_record('test-host', 'k8s.int.itlusions.nl', '203.0.113.50')

    assert len(fake_api.created_bodies) == 1
    assert len(fake_api.patched_bodies) == 0
    endpoint = fake_api.created_bodies[0]['spec']['endpoints'][0]
    assert endpoint['dnsName'] == 'test-host.k8s.int.itlusions.nl'
    assert endpoint['recordType'] == 'A'
    assert endpoint['targets'] == ['203.0.113.50']
    assert fake_api.created_bodies[0]['metadata']['name'] == 'test-host'


def test_upsert_a_record_patches_an_already_existing_dns_endpoint() -> None:
    """Test that re-registering an already-existing host patches instead of failing."""
    fake_api = FakeCustomObjectsApi(fail_create_with_conflict=True)
    backend = make_backend(fake_api)

    backend.upsert_a_record('test-host', 'k8s.int.itlusions.nl', '203.0.113.50')

    assert len(fake_api.created_bodies) == 0
    assert len(fake_api.patched_bodies) == 1
    endpoint = fake_api.patched_bodies[0]['spec']['endpoints'][0]
    assert endpoint['targets'] == ['203.0.113.50']
