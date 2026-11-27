"""Tracks the last successfully registered hostname/domain/IP, to skip redundant API calls.

Run periodically (see systemd/itl-dns-agent.timer), most runs find nothing has changed. Checking
that locally, before touching the Kubernetes API at all, avoids a create/patch call -- and the
RBAC/auth round trip it needs -- on every single run when the host's IP and hostname are, as is
normal, unchanged since the last run.
"""
import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class RegisteredState:
    """The hostname/domain/IP that were last successfully registered.

    Args:
        hostname: The short hostname that was registered.
        domain: The domain it was registered into.
        ip_address: The IPv4 address that was published.
    """

    hostname: str
    domain: str
    ip_address: str


def read_last_registered_state(state_file_path: str) -> RegisteredState | None:
    """Read the last registered state from disk, if any.

    Args:
        state_file_path: Path to the state file.

    Returns:
        The last registered state, or None if the file does not exist or cannot be parsed (e.g.
        first run ever, or a corrupted/partial write).
    """
    path = Path(state_file_path)
    if not path.exists():
        return None

    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return RegisteredState(**data)
    except (json.JSONDecodeError, TypeError):
        return None


def write_registered_state(state_file_path: str, state: RegisteredState) -> None:
    """Write the given state to disk, creating parent directories if needed.

    Args:
        state_file_path: Path to the state file.
        state: The state that was just successfully registered.
    """
    path = Path(state_file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(state)), encoding='utf-8')


def needs_update(state_file_path: str, hostname: str, domain: str, ip_address: str) -> bool:
    """Decide whether the current hostname/domain/IP differ from what was last registered.

    Args:
        state_file_path: Path to the state file.
        hostname: The current short hostname.
        domain: The current domain.
        ip_address: The current IPv4 address.

    Returns:
        True if an update is needed (no prior state, or something changed), False if the last
        registered state already matches exactly.
    """
    last_state = read_last_registered_state(state_file_path)
    if last_state is None:
        return True

    current_state = RegisteredState(hostname=hostname, domain=domain, ip_address=ip_address)
    return last_state != current_state
