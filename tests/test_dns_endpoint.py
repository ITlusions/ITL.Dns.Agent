"""Tests for the DNSEndpoint backend's record body and patch logic."""
import pytest
from kubernetes.client.rest import ApiException

from itl_dns_agent.auth import ScopedToken
from itl_dns_agent.backends.dns_endpoint import DnsEndpointBackend


class FakeCustomObjectsApi:
    """Records patch calls instead of talking to a real cluster."""

    def __init__(self, fail_patch_with_not_found: bool = False) -> None:
        self.fail_patch_with_not_found = fail_patch_with_not_found
        self.patched_bodies: list[dict] = []

    def patch_namespaced_custom_object(
        self, group: str, version: str, namespace: str, plural: str, name: str, body: dict,
    ):
        """Record the patch call, or raise a 404 if configured to simulate a missing object."""
        if self.fail_patch_with_not_found:
            raise ApiException(status=404)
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


def test_upsert_a_record_patches_the_hosts_own_dns_endpoint() -> None:
    """Test that a host's A record is patched onto the DNSEndpoint object named after it."""
    fake_api = FakeCustomObjectsApi()
    backend = make_backend(fake_api)
    token = ScopedToken(access_token='test-token', allowed_zone='k8s.int.itlusions.nl')

    backend.upsert_a_record(token, 'test-host', 'k8s.int.itlusions.nl', '10.99.2.192')

    assert len(fake_api.patched_bodies) == 1
    endpoint = fake_api.patched_bodies[0]['spec']['endpoints'][0]
    assert endpoint['dnsName'] == 'test-host.k8s.int.itlusions.nl'
    assert endpoint['recordType'] == 'A'
    assert endpoint['targets'] == ['10.99.2.192']
    assert fake_api.patched_bodies[0]['metadata']['name'] == 'test-host'


def test_upsert_a_record_raises_when_the_object_was_never_provisioned() -> None:
    """Test that a missing DNSEndpoint object surfaces as an error instead of being created.

    This backend deliberately never creates the object itself -- see the module docstring on why
    create cannot be safely scoped by Kubernetes RBAC the way patch can.
    """
    fake_api = FakeCustomObjectsApi(fail_patch_with_not_found=True)
    backend = make_backend(fake_api)
    token = ScopedToken(access_token='test-token', allowed_zone='k8s.int.itlusions.nl')

    with pytest.raises(ApiException):
        backend.upsert_a_record(token, 'test-host', 'k8s.int.itlusions.nl', '10.99.2.192')


def test_upsert_a_record_rejects_a_domain_outside_the_tokens_scope() -> None:
    """Test that a domain not matching the token's allowed zone is rejected before any API call."""
    fake_api = FakeCustomObjectsApi()
    backend = make_backend(fake_api)
    token = ScopedToken(access_token='test-token', allowed_zone='k8s.int.itlusions.nl')

    with pytest.raises(PermissionError, match='k8s.int.itlusions.nl'):
        backend.upsert_a_record(token, 'test-host', 'int.itlusions.nl', '10.99.2.192')

    assert len(fake_api.patched_bodies) == 0
