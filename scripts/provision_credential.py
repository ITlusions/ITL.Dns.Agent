"""Encrypt a plaintext secret file with systemd-creds, for use with LoadCredentialEncrypted=.

Uses --with-key=auto: systemd itself picks a TPM2-bound key when a TPM is present on this host,
and transparently falls back to a host-only key (bound to this machine's own key material in
/var/lib/systemd) when it is not. No TPM-detection logic needed here -- systemd already does this.

Confirmed 2026-11-27 on ilt-spotinfo: systemd 257 is present with +TPM2 support compiled in, but
`systemd-analyze has-tpm2` reported "partial" (-firmware -driver) -- no TPM device on this
particular Hyper-V VM. --with-key=auto therefore falls back to the host key there today; enabling
a vTPM in Hyper-V and re-running this script picks up TPM2 binding automatically, with no code
change.

Usage:
    python3 provision_credential.py <credential-name> <plaintext-secret-file> <output .cred path>
"""
import subprocess
import sys
from pathlib import Path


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
    subprocess.run(
        [
            'systemd-creds', 'encrypt', '--with-key=auto',
            f'--name={credential_name}',
            str(plaintext_path), str(output_path),
        ],
        check=True,
    )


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
