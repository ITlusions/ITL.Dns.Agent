"""One-time onboarding: provision mTLS trust for a new host, gated by a human Keycloak login.

Workflow this implements (see docs/6-onboarding/6.1-onboarding-flow.md):
1. Refuse to run unless `itlc whoami` succeeds -- proves a real, Keycloak-authenticated human is
   performing this, not an unattended/anonymous script. The identity it reports is printed for
   the audit trail, not otherwise used: the actual Kubernetes operations below use the operator's
   existing `itl` kubectl context (the same one used throughout this project's live testing),
   because itlc's own `configure oidc` kubeconfig integration does not yet actually merge a
   working context (confirmed 2026-11-27, alpha-status bug) -- see that same doc for detail.
2. helm upgrade --install the per-host chart (charts/itl-dns-agent-host) with authStrategy=mtls.
3. Poll until cert-manager's Certificate for that host is Ready.
4. Extract the certificate and private key from the resulting Secret.
5. Stream them to the target host over SSH, encrypt the key there with systemd-creds (TPM2-bound
   if the host has one, host-key-bound otherwise -- see scripts/provision_credential.py), then
   destroy the plaintext copy.
6. Install the systemd unit and env file on the target host.

Does NOT make mTLS authentication itself work: kube-apiserver's --client-ca-file still needs to
trust itl-workload-ca (confirmed not the case as of 2026-11-27, see docs/2-authentication/2.2-mtls.md).
This script provisions everything so that authentication starts working the moment that
cluster-level trust is configured, without anything else needing to change.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HELM_RELEASE_PREFIX = 'itl-dns-agent'
KUBECTL_CONTEXT = 'itl'
CHART_PATH = Path(__file__).resolve().parent.parent / 'charts' / 'itl-dns-agent-host'
CERTIFICATE_POLL_INTERVAL_SECONDS = 5
CERTIFICATE_POLL_TIMEOUT_SECONDS = 120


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


def extract_secret_key(hostname: str, namespace: str, secret_key: str) -> str:
    """Extract one base64-decoded key from the host's TLS Secret.

    Args:
        hostname: The host being onboarded.
        namespace: The namespace the Secret lives in.
        secret_key: Which key to extract, e.g. "tls.crt" or "tls.key".

    Returns:
        The decoded value.
    """
    secret_name = f'{HELM_RELEASE_PREFIX}-{hostname}-tls'
    escaped_key = secret_key.replace('.', '\\.')
    jsonpath = f'{{.data.{escaped_key}}}'
    result = subprocess.run(
        ['kubectl', '--context', KUBECTL_CONTEXT, '-n', namespace, 'get', 'secret', secret_name, '-o', f'jsonpath={jsonpath}'],
        capture_output=True, text=True, check=True,
    )
    decoded = subprocess.run(['base64', '-d'], input=result.stdout, capture_output=True, text=True, check=True)
    return decoded.stdout


def deliver_and_encrypt_on_host(ssh_target: str, cert_pem: str, key_pem: str) -> None:
    """Stream the certificate and private key to the target host, then encrypt the key there.

    The private key is piped directly over SSH stdin, never written to a local file, and the
    plaintext copy on the remote host is destroyed immediately after encryption.

    Args:
        ssh_target: The SSH destination, e.g. "user@host".
        cert_pem: The certificate, PEM-encoded.
        key_pem: The private key, PEM-encoded.
    """
    subprocess.run(
        ['ssh', ssh_target, 'mkdir -p /tmp/itl-dns-agent-onboarding && cat > /tmp/itl-dns-agent-onboarding/client.crt'],
        input=cert_pem, text=True, check=True,
    )
    subprocess.run(
        ['ssh', ssh_target, 'cat > /tmp/itl-dns-agent-onboarding/client.key.plain'],
        input=key_pem, text=True, check=True,
    )
    subprocess.run(
        [
            'ssh', ssh_target,
            'sudo mkdir -p /etc/itl-dns-agent && '
            'sudo mv /tmp/itl-dns-agent-onboarding/client.crt /etc/itl-dns-agent/client.crt && '
            'python3 /opt/itl-dns-agent/scripts/provision_credential.py client-key '
            '/tmp/itl-dns-agent-onboarding/client.key.plain /etc/itl-dns-agent/client-key.cred && '
            'shred -u /tmp/itl-dns-agent-onboarding/client.key.plain',
        ],
        check=True,
    )


def main() -> None:
    """Parse arguments and run the full onboarding flow."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('hostname', help="The host's short hostname (must match its DNS search domain)")
    parser.add_argument('ssh_target', help='SSH destination for the host, e.g. user@10.99.2.192')
    parser.add_argument('--namespace', default='external-dns')
    args = parser.parse_args()

    require_itlc_login()
    install_chart(args.hostname, args.namespace)
    print('Waiting for cert-manager to issue the certificate...')
    wait_for_certificate_ready(args.hostname, args.namespace)
    cert_pem = extract_secret_key(args.hostname, args.namespace, 'tls.crt')
    key_pem = extract_secret_key(args.hostname, args.namespace, 'tls.key')
    deliver_and_encrypt_on_host(args.ssh_target, cert_pem, key_pem)
    print(f'Onboarded {args.hostname}. Install the systemd unit next -- see systemd/README.md.')


if __name__ == '__main__':
    main()
