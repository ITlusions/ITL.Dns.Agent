# Running ITL.Dns.Agent as a systemd service

## Install

```bash
sudo mkdir -p /opt/itl-dns-agent /etc/itl-dns-agent
sudo cp -r src/itl_dns_agent /opt/itl-dns-agent/
cd /opt/itl-dns-agent && sudo python3 -m venv venv && sudo ./venv/bin/pip install kubernetes

sudo cp systemd/env.example /etc/itl-dns-agent/env
sudo $EDITOR /etc/itl-dns-agent/env   # fill in the real values

sudo cp systemd/itl-dns-agent.service /etc/systemd/system/
sudo systemctl daemon-reload
```

## Provision the credential (encrypted, never a permanent plaintext file)

For `AUTH_STRATEGY=service_account_token` (the strategy confirmed working today - see the main
README):

```bash
# The plaintext token, as extracted once from the ServiceAccount token Secret the
# charts/itl-dns-agent-host chart created.
python3 scripts/provision_credential.py sa-token /path/to/plaintext-token /etc/itl-dns-agent/sa-token.cred
shred -u /path/to/plaintext-token   # the plaintext copy is no longer needed
```

For `AUTH_STRATEGY=mtls` (not usable yet - see the main README's open points): the same script,
naming the credential `client-key` and pointing at the private key half of the certificate
instead.

`provision_credential.py` checks `systemd-analyze has-tpm2` itself and binds the encrypted
credential to a TPM2 key (`--with-key=tpm2+host`) if this host has one, or to a host-only key
(`--with-key=host`, `/var/lib/systemd/...`) if it does not - see
[docs/4.1](../docs/4-credential-storage/4.1-systemd-creds.md) for why `--with-key=auto` turned
out not to do this reliably on its own. Either way, the plaintext only ever exists transiently in
`$CREDENTIALS_DIRECTORY` while the service is running, never on disk permanently and never in the
process environment.

## Enable and run

```bash
sudo systemctl enable --now itl-dns-agent.service
sudo systemctl status itl-dns-agent.service
sudo journalctl -u itl-dns-agent.service
```

`Type=oneshot` - this unit does a single run, not a long-lived loop (see the main README's open
point on whether periodic re-registration is needed). Re-run it with
`sudo systemctl start itl-dns-agent.service`, or add a `.timer` unit for periodic re-registration.
