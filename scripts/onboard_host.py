"""One-line install: provision mTLS trust and install the daemon on a new host, in one command.

Workflow this implements (see docs/6-onboarding/6.1-onboarding-flow.md):
1. Refuse to run unless `itlc whoami` succeeds -- proves a real, Keycloak-authenticated human is
   performing this, not an unattended/anonymous script. The identity it reports is printed for
   the audit trail, not otherwise used: the actual Kubernetes operations below use the operator's
   existing `itl` kubectl context (the same one used throughout this project's live testing),
   because itlc's own `configure oidc` kubeconfig integration does not yet actually merge a
   working context (confirmed 2026-11-27, alpha-status bug) -- see docs/6-onboarding/6.2.
2. helm upgrade --install the per-host chart (charts/itl-dns-agent-host) with authStrategy=mtls.
3. Poll until cert-manager's Certificate for that host is Ready.
4. Extract the certificate, private key, and cluster CA.
5. Push the daemon's code and scripts/provision_credential.py to the target host over SSH.
6. On the target host: create a venv, install the kubernetes client library, write the
   certificate and cluster CA, encrypt the private key with systemd-creds (destroying the
   plaintext copy immediately -- see scripts/provision_credential.py), write the env file and a
   systemd unit, then enable and start the service and its timer (periodic re-check, interval
   configurable with --interval; see docs/5-operations/5.3-periodic-runs.md).

Does NOT make mTLS authentication itself work: kube-apiserver's --client-ca-file still needs to
trust itl-workload-ca (confirmed not the case as of 2026-11-27, see docs/2-authentication/2.2-mtls.md).
This script provisions and installs everything so that authentication starts working the moment
that cluster-level trust is configured, without anything else needing to change.

Usage:
    python3 scripts/onboard_host.py <hostname> <ssh_target>
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HELM_RELEASE_PREFIX = 'itl-dns-agent'
KUBECTL_CONTEXT = 'itl'
REPO_ROOT = Path(__file__).resolve().parent.parent
CHART_PATH = REPO_ROOT / 'charts' / 'itl-dns-agent-host'
CERTIFICATE_POLL_INTERVAL_SECONDS = 5
CERTIFICATE_POLL_TIMEOUT_SECONDS = 120
REMOTE_INSTALL_DIR = '/opt/itl-dns-agent'
REMOTE_CONFIG_DIR = '/etc/itl-dns-agent'

SYSTEMD_UNIT_TEMPLATE = """[Unit]
Description=ITL DNS Agent -- registers this host's own A record
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
EnvironmentFile={config_dir}/env
LoadCredentialEncrypted=client-key:{config_dir}/client-key.cred
Environment=CLIENT_KEY_PATH=%d/client-key
ExecStart={install_dir}/venv/bin/python -m itl_dns_agent.daemon
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
StateDirectory=itl-dns-agent

[Install]
WantedBy=multi-user.target
"""

SYSTEMD_TIMER_TEMPLATE = """[Unit]
Description=Periodically re-check and, if needed, re-register ITL DNS Agent's A record

[Timer]
OnBootSec=2min
OnUnitActiveSec={interval_minutes}min
Unit=itl-dns-agent.service

[Install]
WantedBy=timers.target
"""


def require_itlc_login() -> str:
    """Require that the operator running this script is logged in via itlc.

    Returns:
        The authenticated username, for the audit trail.

    Raises:
        SystemExit: If itlc reports no valid login.
    """
    result = subprocess.run(['itlc', 'whoami'], capture_output=True, text=True, check=False)
    if result.returncode != 0 or 'Username:' not in result.stdout:
        print('itlc whoami failed -- run `itlc login` first. Refusing to onboard a host anonymously.')
        sys.exit(1)

    username = next(line.split(':', 1)[1].strip() for line in result.stdout.splitlines() if line.startswith('Username:'))
    print(f'Onboarding authorized by: {username}')
    return username


def install_chart(hostname: str, namespace: str) -> None:
    """Install the per-host provisioning chart with authStrategy=mtls.

    Args:
        hostname: The host being onboarded.
        namespace: The namespace to install into.
    """
    subprocess.run(
        [
            'helm', '--kube-context', KUBECTL_CONTEXT, 'upgrade', '--install',
            f'{HELM_RELEASE_PREFIX}-{hostname}', str(CHART_PATH),
            '--namespace', namespace,
            '--set', f'hostname={hostname}',
            '--set', 'authStrategy=mtls',
        ],
        check=True,
    )


def wait_for_certificate_ready(hostname: str, namespace: str) -> None:
    """Poll until the host's Certificate resource is Ready.

    Args:
        hostname: The host being onboarded.
        namespace: The namespace the Certificate lives in.

    Raises:
        TimeoutError: If the Certificate does not become Ready within the timeout.
    """
    deadline = time.monotonic() + CERTIFICATE_POLL_TIMEOUT_SECONDS
    certificate_name = f'{HELM_RELEASE_PREFIX}-{hostname}'
    while time.monotonic() < deadline:
        result = subprocess.run(
            [
                'kubectl', '--context', KUBECTL_CONTEXT, '-n', namespace,
                'get', 'certificate', certificate_name, '-o', 'json',
            ],
            capture_output=True, text=True, check=False,
        )
        if result.returncode == 0:
            conditions = json.loads(result.stdout).get('status', {}).get('conditions', [])
            if any(c.get('type') == 'Ready' and c.get('status') == 'True' for c in conditions):
                return
        time.sleep(CERTIFICATE_POLL_INTERVAL_SECONDS)

    msg = f'Certificate {certificate_name} did not become Ready within {CERTIFICATE_POLL_TIMEOUT_SECONDS}s'
    raise TimeoutError(msg)


def extract_secret_key(namespace: str, secret_name: str, secret_key: str) -> str:
    """Extract one base64-decoded key from a Secret.

    Args:
        namespace: The namespace the Secret lives in.
        secret_name: The Secret's name.
        secret_key: Which key to extract, e.g. "tls.crt" or "tls.key".

    Returns:
        The decoded value.
    """
    escaped_key = secret_key.replace('.', '\\.')
    jsonpath = f'{{.data.{escaped_key}}}'
    result = subprocess.run(
        ['kubectl', '--context', KUBECTL_CONTEXT, '-n', namespace, 'get', 'secret', secret_name, '-o', f'jsonpath={jsonpath}'],
        capture_output=True, text=True, check=True,
    )
    decoded = subprocess.run(['base64', '-d'], input=result.stdout, capture_output=True, text=True, check=True)
    return decoded.stdout


def read_cluster_ca() -> str:
    """Read the ITL cluster's own CA certificate from the active kubeconfig.

    Returns:
        The decoded cluster CA certificate, PEM-encoded.
    """
    result = subprocess.run(
        ['kubectl', 'config', 'view', '--context', KUBECTL_CONTEXT, '--minify', '--raw',
         '-o', 'jsonpath={.clusters[0].cluster.certificate-authority-data}'],
        capture_output=True, text=True, check=True,
    )
    decoded = subprocess.run(['base64', '-d'], input=result.stdout, capture_output=True, text=True, check=True)
    return decoded.stdout


def read_api_server_url() -> str:
    """Read the ITL cluster's own API server URL from the active kubeconfig.

    Returns:
        The API server URL.
    """
    result = subprocess.run(
        ['kubectl', 'config', 'view', '--context', KUBECTL_CONTEXT, '--minify', '--raw',
         '-o', 'jsonpath={.clusters[0].cluster.server}'],
        capture_output=True, text=True, check=True,
    )
    return result.stdout.strip()


def ssh_pipe(ssh_target: str, remote_command: str, stdin_text: str = '') -> None:
    """Run a command on the target host over SSH, optionally piping text into its stdin.

    Args:
        ssh_target: The SSH destination, e.g. "user@host".
        remote_command: The command to run on the target host.
        stdin_text: Text to pipe into the remote command's stdin, if any.
    """
    subprocess.run(['ssh', ssh_target, remote_command], input=stdin_text, text=True, check=True)


def push_daemon_code(ssh_target: str) -> None:
    """Push the daemon's source code and the credential-provisioning script to the target host.

    Args:
        ssh_target: The SSH destination, e.g. "user@host".
    """
    ssh_pipe(ssh_target, f'sudo mkdir -p {REMOTE_INSTALL_DIR} && sudo chown $(whoami) {REMOTE_INSTALL_DIR}')
    tar_process = subprocess.Popen(
        ['tar', '-czf', '-', '-C', str(REPO_ROOT / 'src'), 'itl_dns_agent',
         '-C', str(REPO_ROOT / 'scripts'), 'provision_credential.py'],
        stdout=subprocess.PIPE,
    )
    subprocess.run(['ssh', ssh_target, f'tar -xzf - -C {REMOTE_INSTALL_DIR}'], stdin=tar_process.stdout, check=True)
    tar_process.wait()


def setup_venv(ssh_target: str) -> None:
    """Create a venv on the target host and install the kubernetes client library into it.

    Args:
        ssh_target: The SSH destination, e.g. "user@host".
    """
    ssh_pipe(
        ssh_target,
        f'cd {REMOTE_INSTALL_DIR} && python3 -m venv venv && ./venv/bin/pip install --quiet kubernetes',
    )


def deliver_and_encrypt_credentials(ssh_target: str, cert_pem: str, key_pem: str, ca_pem: str) -> None:
    """Deliver the certificate and cluster CA, and encrypt the private key, on the target host.

    The private key is piped directly over SSH stdin, never written to a local file on the
    operator's machine, and the plaintext copy on the remote host is destroyed immediately after
    encryption.

    Args:
        ssh_target: The SSH destination, e.g. "user@host".
        cert_pem: The host's own client certificate, PEM-encoded.
        key_pem: The private key matching cert_pem, PEM-encoded.
        ca_pem: The ITL cluster's own CA certificate, PEM-encoded (to verify the API server's TLS).
    """
    ssh_pipe(ssh_target, 'sudo mkdir -p ' + REMOTE_CONFIG_DIR)
    ssh_pipe(ssh_target, f'sudo tee {REMOTE_CONFIG_DIR}/client.crt > /dev/null', stdin_text=cert_pem)
    ssh_pipe(ssh_target, f'sudo tee {REMOTE_CONFIG_DIR}/cluster-ca.crt > /dev/null', stdin_text=ca_pem)
    ssh_pipe(ssh_target, 'mkdir -p /tmp/itl-dns-agent-onboarding && cat > /tmp/itl-dns-agent-onboarding/client.key.plain', stdin_text=key_pem)
    ssh_pipe(
        ssh_target,
        f'sudo python3 {REMOTE_INSTALL_DIR}/provision_credential.py client-key '
        f'/tmp/itl-dns-agent-onboarding/client.key.plain {REMOTE_CONFIG_DIR}/client-key.cred && '
        'shred -u /tmp/itl-dns-agent-onboarding/client.key.plain',
    )


def install_systemd_service(ssh_target: str, namespace: str, api_server_url: str, interval_minutes: int) -> None:
    """Write the env file, service unit, and timer on the target host, then enable and start both.

    Args:
        ssh_target: The SSH destination, e.g. "user@host".
        namespace: The namespace the DNSEndpoint resource lives in.
        api_server_url: The ITL Talos cluster's Kubernetes API server URL.
        interval_minutes: How often the timer re-runs the service -- see
            docs/5-operations/5.3-periodic-runs.md for why each run checks locally first whether
            anything actually changed before calling the Kubernetes API.
    """
    env_contents = (
        'AUTH_STRATEGY=mtls\n'
        f'KUBERNETES_API_URL={api_server_url}\n'
        f'KUBERNETES_CA_CERT_PATH={REMOTE_CONFIG_DIR}/cluster-ca.crt\n'
        f'DNS_ENDPOINT_NAMESPACE={namespace}\n'
        f'CLIENT_CERT_PATH={REMOTE_CONFIG_DIR}/client.crt\n'
    )
    ssh_pipe(ssh_target, f'sudo tee {REMOTE_CONFIG_DIR}/env > /dev/null', stdin_text=env_contents)
    unit_contents = SYSTEMD_UNIT_TEMPLATE.format(config_dir=REMOTE_CONFIG_DIR, install_dir=REMOTE_INSTALL_DIR)
    ssh_pipe(ssh_target, 'sudo tee /etc/systemd/system/itl-dns-agent.service > /dev/null', stdin_text=unit_contents)
    timer_contents = SYSTEMD_TIMER_TEMPLATE.format(interval_minutes=interval_minutes)
    ssh_pipe(ssh_target, 'sudo tee /etc/systemd/system/itl-dns-agent.timer > /dev/null', stdin_text=timer_contents)
    ssh_pipe(
        ssh_target,
        'sudo systemctl daemon-reload && '
        'sudo systemctl enable --now itl-dns-agent.service && '
        'sudo systemctl enable --now itl-dns-agent.timer',
    )


def main() -> None:
    """Parse arguments and run the full onboarding-and-install flow."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('hostname', help="The host's short hostname (must match its DNS search domain)")
    parser.add_argument('ssh_target', help='SSH destination for the host, e.g. user@10.99.2.192')
    parser.add_argument('--namespace', default='external-dns')
    parser.add_argument(
        '--interval', type=int, default=15, metavar='MINUTES',
        help='How often (minutes) the installed timer re-checks and, if needed, re-registers the record. Default: 15.',
    )
    args = parser.parse_args()

    require_itlc_login()
    install_chart(args.hostname, args.namespace)
    print('Waiting for cert-manager to issue the certificate...')
    wait_for_certificate_ready(args.hostname, args.namespace)

    secret_name = f'{HELM_RELEASE_PREFIX}-{args.hostname}-tls'
    cert_pem = extract_secret_key(args.namespace, secret_name, 'tls.crt')
    key_pem = extract_secret_key(args.namespace, secret_name, 'tls.key')
    ca_pem = read_cluster_ca()
    api_server_url = read_api_server_url()

    print('Pushing daemon code...')
    push_daemon_code(args.ssh_target)
    print('Setting up the venv...')
    setup_venv(args.ssh_target)
    print('Delivering and encrypting credentials...')
    deliver_and_encrypt_credentials(args.ssh_target, cert_pem, key_pem, ca_pem)
    print('Installing and starting the systemd service...')
    install_systemd_service(args.ssh_target, args.namespace, api_server_url, args.interval)

    print(f'Done. {args.hostname} is onboarded and the service is running (pending the mTLS cluster-trust fix, see docs/2-authentication/2.2-mtls.md).')


if __name__ == '__main__':
    main()
