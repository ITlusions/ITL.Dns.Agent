"""Tests for the local last-registered-state tracking that lets the daemon skip redundant calls."""
from itl_dns_agent.state import RegisteredState, needs_update, read_last_registered_state, write_registered_state


def test_needs_update_is_true_when_no_state_file_exists(tmp_path) -> None:
    """Test that a first-ever run (no state file yet) always needs an update."""
    state_path = str(tmp_path / 'state.json')

    assert needs_update(state_path, 'test-host', 'k8s.int.itlusions.nl', '203.0.113.50') is True


def test_needs_update_is_false_when_nothing_changed(tmp_path) -> None:
    """Test that a run with the exact same hostname/domain/IP as last time needs no update."""
    state_path = str(tmp_path / 'state.json')
    write_registered_state(state_path, RegisteredState('test-host', 'k8s.int.itlusions.nl', '203.0.113.50'))

    assert needs_update(state_path, 'test-host', 'k8s.int.itlusions.nl', '203.0.113.50') is False


def test_needs_update_is_true_when_the_ip_changed(tmp_path) -> None:
    """Test that a changed IP address is detected as needing an update."""
    state_path = str(tmp_path / 'state.json')
    write_registered_state(state_path, RegisteredState('test-host', 'k8s.int.itlusions.nl', '203.0.113.50'))

    assert needs_update(state_path, 'test-host', 'k8s.int.itlusions.nl', '10.99.2.200') is True


def test_read_last_registered_state_returns_none_for_a_corrupted_file(tmp_path) -> None:
    """Test that a corrupted or partially-written state file is treated as no prior state."""
    state_path = tmp_path / 'state.json'
    state_path.write_text('not valid json', encoding='utf-8')

    assert read_last_registered_state(str(state_path)) is None


def test_write_registered_state_creates_parent_directories(tmp_path) -> None:
    """Test that writing state creates its parent directory if it doesn't exist yet."""
    state_path = tmp_path / 'nested' / 'dir' / 'state.json'
    write_registered_state(str(state_path), RegisteredState('test-host', 'k8s.int.itlusions.nl', '203.0.113.50'))

    assert state_path.exists()
    assert read_last_registered_state(str(state_path)) == RegisteredState('test-host', 'k8s.int.itlusions.nl', '203.0.113.50')
