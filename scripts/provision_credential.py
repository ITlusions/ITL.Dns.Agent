"""Encrypt a plaintext secret file with systemd-creds, for use with LoadCredentialEncrypted=.

Detects TPM2 support itself and picks --with-key=tpm2+host when available, or --with-key=host
otherwise. --with-key=auto was tried first and does NOT do this reliably: confirmed 2026-11-28 on
a host with full TPM2 support (`systemd-analyze has-tpm2` reporting "yes", `--with-key=tpm2`
encrypting and decrypting correctly on its own), `--with-key=auto` still silently chose the host
key, printing the host-key-specific warning ("Credential secret file ... is not located on
encrypted media") rather than using the TPM. The explicit detection below is the only way
confirmed to actually get TPM2 binding on this systemd version (257).

`tpm2+host`, not `tpm2` alone, once TPM2 is available: this needs both the TPM and this host's
own key material to decrypt, not just physical possession of the TPM.

Confirmed 2026-11-27 on example-host (before a vTPM was added in Hyper-V): `systemd-analyze
has-tpm2` reported "partial" (-firmware -driver) - no TPM device present, so this falls back to
`--with-key=host`. Confirmed 2026-11-28, after enabling a vTPM: `has-tpm2` reports "yes", and this
module now correctly selects `tpm2+host`.

Usage:
    python3 provision_credential.py <credential-name> <plaintext-secret-file> <output .cred path>
"""
import subprocess
import sys
from pathlib import Path


def host_has_tpm2() -> bool:
    """Check whether this host has full TPM2 support, per systemd-analyze.

    Returns:
        True only if `systemd-analyze has-tpm2` reports "yes" (full support: firmware, driver,
        system, subsystem and libraries all present) - "partial" or "no" are both treated as no
        TPM2, since a partial result (confirmed on a Hyper-V VM with no TPM device passed through)
        means there is no actual device to bind to.
    """
    result = subprocess.run(['systemd-analyze', 'has-tpm2'], capture_output=True, text=True, check=False)
    return result.stdout.splitlines()[:1] == ['yes']


def select_with_key() -> str:
    """Select the --with-key value to use: tpm2+host if available, host otherwise.

    Returns:
        "tpm2+host" or "host".
    """
    return 'tpm2+host' if host_has_tpm2() else 'host'


def encrypt_credential(credential_name: str, plaintext_path: Path, output_path: Path) -> None:
    """Encrypt plaintext_path into output_path, bound to this host (TPM2 if present, else host key).

    Args:
        credential_name: The name systemd-creds embeds in the encrypted blob; must match the name
            used in the systemd unit's LoadCredentialEncrypted=<credential_name>:<output_path>.
        plaintext_path: Path to the plaintext secret to encrypt.
        output_path: Where to write the encrypted credential.

    Raises:
        subprocess.CalledProcessError: If systemd-creds itself fails.
    """
    with_key = select_with_key()
    subprocess.run(
        [
            'systemd-creds', 'encrypt', f'--with-key={with_key}',
            f'--name={credential_name}',
            str(plaintext_path), str(output_path),
        ],
        check=True,
    )
    print(f'Encrypted with --with-key={with_key}.')


def main() -> None:
    """Parse arguments and encrypt the given plaintext secret file."""
    if len(sys.argv) != 4:
        print(f'Usage: {sys.argv[0]} <credential-name> <plaintext-secret-file> <output .cred path>')
        sys.exit(1)

    credential_name, plaintext_path, output_path = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    encrypt_credential(credential_name, plaintext_path, output_path)
    print(f'Encrypted credential written to {output_path}. Delete {plaintext_path} now.')


if __name__ == '__main__':
    main()
