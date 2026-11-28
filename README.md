# ITL.Dns.Agent

A local daemon that runs on a machine and authenticates to the ITL Talos cluster's Kubernetes API
through a pluggable strategy.

Then - within the scope that authentication grants - it creates or updates a DNS A record for
itself, based on its own hostname and the domain the machine is configured in.

**Status: confirmed working end-to-end against the real cluster (2026-11-27)**, via the
`service_account_token` auth strategy - see "Authentication" below for why there are two
strategies and which one actually works today.

The `charts/itl-dns-agent-host` chart was installed for host `example-host`, the daemon ran on
that real host (via a venv, not yet the systemd unit in `systemd/`), patched its `DNSEndpoint`
object, and `external-dns` synced the change to BIND - confirmed by a direct DNS query against
`the-bind-host` returning the new IP.

See [`docs/`](docs/README.md) for the full numbered documentation (architecture, authentication,
RBAC, credential storage, live-test results). This README stays a shorter overview.

## Why this exists

Machines not managed by Kubernetes itself (standalone VMs, such as a Hyper-V VM with a fixed IP
outside any cluster) have no automatic DNS registration.

`external-dns` ([`ITL.ExternalDNS`](https://github.com/ITlusions/ITL.ExternalDNS)) already does
this for Kubernetes Service/Ingress/Gateway objects, but has no notion of a "standalone machine"
as a source.

This daemon fills that gap: the machine registers itself, authenticated and within a limited
scope (no blanket authority to set arbitrary records).

## Architecture

**Correction (after investigating what actually runs in the cluster):**
`ITL.Operator.CoreDNS.Manager` is not installed - that was an assumption based on the repo name,
not on what is actually deployed.

Confirmed: only `ITL.ExternalDNS` runs, and it is already configured for internal zones via
RFC2136 against BIND (`itl.externaldns/values.yaml`):

- Provider: `rfc2136`, against BIND on `203.0.113.10:5354` (`the-bind-host`)
- Zone: only `k8s.int.itlusions.nl` (TSIG key `externaldns-int`, hmac-sha256) - see
  [`ITL.Bind.Config`](https://github.com/ITlusions/ITL.Bind.Config)
- Sources: `service`, `ingress`, `gateway-httproute`, **`crd`** - the last one reads
  `DNSEndpoint` custom resources (the `externaldns.k8s.io` CRD, bundled in the upstream chart) for
  records not tied to a Service/Ingress/Route.
- `policy: sync`, `registry: txt`, `txtOwnerId: itl-talos`

The `crd` source means `external-dns` itself already offers a mechanism to publish a standalone
record without the requester needing the TSIG secret or direct BIND access.

Just patch a `DNSEndpoint` object in the cluster, and the already-running `external-dns` instance
turns that into the RFC2136 update.

```mermaid
flowchart LR
    Daemon["ITL.Dns.Agent\n(on the machine)"]
    K8sAPI["Kubernetes API\n(ITL Talos cluster)"]
    Daemon -->|"ServiceAccount token\n(confirmed working)\nor mTLS (not yet)"| K8sAPI
    K8sAPI --> ExternalDNS["external-dns\n(crd source, already running)"]
    ExternalDNS -->|"RFC2136 + TSIG\n(externaldns-int)"| Bind["BIND9 (the-bind-host)\nzone k8s.int.itlusions.nl"]
```

### Authentication: a pluggable strategy, not a single fixed one

An earlier version of this design authenticated through Keycloak (client-credentials, later
`private_key_jwt`) to get a token for the Kubernetes API.

That added an OIDC round trip and an unconfirmed dependency: whether the Talos cluster's API
server accepts OIDC tokens from Keycloak for an out-of-cluster client at all.

**Replaced** with `src/itl_dns_agent/auth_strategies/`, two implementations behind one
`AuthStrategy` interface, selected by the `AUTH_STRATEGY` setting:

- **`mtls`** ([`mtls.py`](src/itl_dns_agent/auth_strategies/mtls.py)): each host gets its own
  client certificate from [`ITL.CertManager.CA`](https://github.com/ITlusions/ITL.CertManager.CA)'s
  `itl-workload-ca-issuer` intermediate (`commonName` = the host's hostname), and Kubernetes'
  native x509 client-certificate authentication maps that certificate directly to a Kubernetes
  `User` - the same CN-based mTLS pattern `ITL.CertManager.CA` already documents for CNPG's
  client-cert auth. **Confirmed NOT working yet** (2026-11-27): a real request with a certificate
  from this issuer got back `HTTP 401 Unauthorized`, not `403 Forbidden` - the TLS handshake
  succeeds, but kube-apiserver's `--client-ca-file` does not trust the `itl-workload-ca` chain.
  This is the intended long-term design, kept for when that cluster-level trust is configured.
- **`service_account_token`** ([`service_account_token.py`](src/itl_dns_agent/auth_strategies/service_account_token.py)):
  a long-lived ServiceAccount bearer token, from a manually created Secret (Kubernetes 1.24+ no
  longer auto-creates these). Every cluster trusts its own ServiceAccount tokens automatically -
  no CA-trust change needed. **Confirmed working** end-to-end 2026-11-27. The chart's
  `authStrategy` value defaults to this.

### Only backend: DNSEndpoint CRD (read by the already-running external-dns)

The daemon creates and maintains its own `DNSEndpoint` custom resource via the Kubernetes API,
authenticated through whichever `AuthStrategy` is configured.

No RFC2136/TSIG code of its own is needed - `external-dns` does the actual DNS work, with a
credential (the TSIG secret) the daemon never holds.

**The chart grants permissions; the daemon creates its own resource.** The
[`itl-dns-agent-host`](charts/itl-dns-agent-host) Helm chart does *not* create a `DNSEndpoint` -
it only grants RBAC and an identity (a ServiceAccount+token, or a certificate for `mtls`).

The daemon itself calls `create`, and falls back to `patch` on a 409 conflict if the object
already exists from a previous run.

Kubernetes RBAC's `resourceNames` restriction never applies to `create` (the API server
authorizes `create` before the object exists, so there is no name yet to restrict against) -
only to `get`/`update`/`patch`/`delete`.

This backend's RBAC role therefore grants `create` unscoped by name, and `get`/`patch` scoped to
`resourceNames: [<hostname>]`.

The accepted trade-off: a compromised host could create a `DNSEndpoint` under a name nobody has
claimed yet, but can never overwrite an *existing* record belonging to another host -
`get`/`patch` still blocks that unconditionally. See
[3.1 RBAC design](docs/3-authorization/3.1-rbac-design.md).

**No longer built:** a direct BIND/RFC2136 backend (would have to share the TSIG secret with every
host, exactly the problem the `DNSEndpoint` route avoids) and the Kubernetes DNSZone-CRD backend
(part of `ITL.Operator.CoreDNS.Manager`, which is not running).

### Target architecture: the agent must always speak to an API in front of Kubernetes (goal, not yet built)

Everything above describes hosts calling the Kubernetes API directly, with `create` granted
unscoped by name (the accepted trade-off above). **Required**: that direct access goes away
entirely - the agent must always speak to a broker API in front of Kubernetes, never to the
Kubernetes API itself. Two designs satisfy this, neither built yet:

- **A broker API**: hosts authenticate to a broker, never to the Kubernetes API itself, and the
  broker - holding the one genuinely create-authorized credential - is what actually calls
  `create`/`patch`. Crucially, the broker *derives* the record name from the host's verified
  identity rather than reading a client-supplied name field, so there is no code path left where
  a bug could let the name and the identity drift apart. See
  [7.1 Broker API](docs/7-target-architecture/7.1-broker-api.md).
- **The same broker, plus an independent admission webhook**: the broker still makes every
  `create`/`patch` call (the same identity-derived name, same as 7.1), but also signs a
  short-lived claim it attaches to each write, and a `ValidatingWebhookConfiguration`
  independently verifies that claim on every write - including the broker's own - as
  defense-in-depth against a bug or partial compromise in the broker itself. See
  [7.2](docs/7-target-architecture/7.2-signed-admission.md).

A third design - a native `ValidatingAdmissionPolicy`, no new service at all - was considered and
**rejected**: it enforces the same per-identity guarantee, but keeps hosts talking directly to
the Kubernetes API, which the requirement above rules out regardless of how clean the enforcement
mechanism otherwise is. Kept documented at
[7.3](docs/7-target-architecture/7.3-validating-admission-policy.md) for the technique, not as a
candidate. Nothing in 7.1 or 7.2 is decided or built yet.

## Layout

```
src/itl_dns_agent/
    config.py          Settings, built from environment variables (Settings.from_env())
    hostinfo.py        Reads hostname/domain (socket.getfqdn()) and this host's own IPv4 address
    daemon.py          Entry point: wires hostinfo + an AuthStrategy + the backend together
    auth_strategies/
        base.py                     Interface
        mtls.py                     Not usable yet - see "Authentication" above
        service_account_token.py    Confirmed working
    backends/
        base.py            Interface
        dns_endpoint.py    Patches a DNSEndpoint custom resource via the configured AuthStrategy
tests/
charts/itl-dns-agent-host/   Per-host provisioning: ServiceAccount/certificate, DNSEndpoint object, RBAC
systemd/                     Unit + encrypted-credential provisioning for running this as a service
scripts/provision_credential.py   Encrypts a secret with systemd-creds (TPM2-bound if available)
```

**Status:** see the confirmation at the top of this file.

What has NOT yet been done: a systemd service install (the daemon so far only ran manually, via
a venv), and the `mtls` strategy's cluster-level trust (see "Authentication" above).

## Open points

1. ~~Does kube-apiserver trust `itl-workload-ca`?~~ **Resolved (confirmed no)**, 2026-11-27 - see
   "Authentication" above. The `mtls` strategy stays unusable until that cluster-level change is
   made; `service_account_token` is the working strategy until then.
2. The ServiceAccount token (or, for `mtls`, the certificate's private key) needs to get from an
   in-cluster `Secret` onto the standalone host - this host is not a pod that can mount it. Today
   this is a manual, one-time extraction (`kubectl get secret ... -o jsonpath=...`, then
   `scripts/provision_credential.py` to encrypt it for systemd, per `systemd/README.md`). The
   ServiceAccount token itself never expires (it is the legacy-style Secret-based token, not a
   `TokenRequest`-API token with a TTL) - a leaked token stays valid until the Secret is deleted.
   Rotating to a short-lived, periodically-reminted token is a further improvement, not done yet.
3. Which namespace should the `DNSEndpoint` resource go into (`DNS_ENDPOINT_NAMESPACE` /
   `charts/itl-dns-agent-host`'s `namespace` value)? `external-dns` (used in the live test) works;
   whether that is the *right* namespace long-term, rather than just a convenient one, is unresolved.
4. ~~Does this run periodically, or once?~~ **Resolved** - `daemon.py` checks locally first
   (`state.py`) whether anything changed, skipping the Kubernetes API call when it hasn't, and
   `systemd/itl-dns-agent.timer` runs it on a configurable interval. See
   [5.3 Periodic runs](docs/5-operations/5.3-periodic-runs.md). Not yet installed against the
   real cluster, though - the live test ran the daemon manually, once.
5. `external-dns` runs with `policy: sync`, which also *deletes* records no longer supplied by any
   source. If this daemon stops running (machine off, service broken) without cleanly removing its
   `DNSEndpoint` object, does `sync` remove the record on its own, or does an orphaned
   `DNSEndpoint` persist indefinitely? Relevant to how reliable this mechanism is.
