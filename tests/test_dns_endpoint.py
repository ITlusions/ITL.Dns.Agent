"""Tests for the DNSEndpoint backend's record body and create/patch logic."""
import pytest
from kubernetes.client.rest import ApiException

from itl_dns_agent.auth import ScopedToken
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
        namespace='external-dns',
    )
    backend._build_api = lambda token: fake_api  # noqa: SLF001
    return backend


def test_upsert_a_record_creates_a_dns_endpoint_for_the_host() -> None:
    """Test that a new host's A record is created as a DNSEndpoint naming it correctly."""
    fake_api = FakeCustomObjectsApi()
    backend = make_backend(fake_api)
    token = ScopedToken(access_token='test-token', allowed_zone='k8s.int.itlusions.nl')

    backend.upsert_a_record(token, 'ilt-spotinfo', 'k8s.int.itlusions.nl', '10.99.2.192')

    assert len(fake_api.created_bodies) == 1
    endpoint = fake_api.created_bodies[0]['spec']['endpoints'][0]
    assert endpoint['dnsName'] == 'ilt-spotinfo.k8s.int.itlusions.nl'
    assert endpoint['recordType'] == 'A'
    assert endpoint['targets'] == ['10.99.2.192']
    assert fake_api.created_bodies[0]['metadata']['name'] == 'ilt-spotinfo'


def test_upsert_a_record_patches_an_existing_dns_endpoint_on_conflict() -> None:
    """Test that re-registering an already-existing host patches instead of failing."""
    fake_api = FakeCustomObjectsApi(fail_create_with_conflict=True)
    backend = make_backend(fake_api)
    token = ScopedToken(access_token='test-token', allowed_zone='k8s.int.itlusions.nl')

    backend.upsert_a_record(token, 'ilt-spotinfo', 'k8s.int.itlusions.nl', '10.99.2.192')

    assert len(fake_api.created_bodies) == 0
    assert len(fake_api.patched_bodies) == 1


def test_upsert_a_record_rejects_a_domain_outside_the_tokens_scope() -> None:
    """Test that a domain not matching the token's allowed zone is rejected before any API call."""
    fake_api = FakeCustomObjectsApi()
    backend = make_backend(fake_api)
    token = ScopedToken(access_token='test-token', allowed_zone='k8s.int.itlusions.nl')

    with pytest.raises(PermissionError, match='k8s.int.itlusions.nl'):
        backend.upsert_a_record(token, 'ilt-spotinfo', 'int.itlusions.nl', '10.99.2.192')

    assert len(fake_api.created_bodies) == 0
