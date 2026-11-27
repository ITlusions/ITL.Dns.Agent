# itl-dns-agent-host

Per-host provisioning chart for [`ITL.Dns.Agent`](../../README.md). One install provisions
exactly one host's **permissions** - RBAC (`create` unscoped, plus `get`/`patch` scoped to
`resourceNames: [<hostname>]`) and an identity (a ServiceAccount+token, or a certificate for
`authStrategy: mtls`). It does not create a `DNSEndpoint` object; the daemon creates and
maintains its own via the Kubernetes API. See the main README and
[`docs/3-authorization`](../../docs/3-authorization) for why.

## Install (once per host, before that host's daemon runs for the first time)

```bash
helm upgrade --install itl-dns-agent-<hostname> . \
  --namespace external-dns \
  --set hostname=<hostname>
```

`authStrategy` defaults to `serviceAccountToken` (confirmed working - see
[`docs/2-authentication/2.3`](../../docs/2-authentication/2.3-service-account-token.md)). Set
`--set authStrategy=mtls` for the alternative, not usable yet until a cluster-level trust change
is made (see [`docs/2-authentication/2.2`](../../docs/2-authentication/2.2-mtls.md)).

See [`docs/6-onboarding/6.1`](../../docs/6-onboarding/6.1-onboarding-flow.md) for the full
one-line install that wraps this chart install, certificate/token delivery, and the daemon's
own systemd setup into a single command.
