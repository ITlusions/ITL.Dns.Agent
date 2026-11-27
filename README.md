# ITL.Dns.Agent

A local daemon that runs on a machine and uses workload-to-workload mTLS to authenticate to the
ITL Talos cluster's Kubernetes API, then -- within the scope that authentication grants -- creates
or updates a DNS A record for itself, based on its own hostname and the domain the machine is
configured in.

Status: **concept, not yet fully implemented.** This is a scaffold with an architecture choice
already made (see "Architecture" below) and open points still to resolve.

## Why this exists

Machines not managed by Kubernetes itself (standalone VMs, such as a Hyper-V VM with a fixed IP
outside any cluster) have no automatic DNS registration. `external-dns`
([`ITL.ExternalDNS`](https://github.com/ITlusions/ITL.ExternalDNS)) already does this for
Kubernetes Service/Ingress/Gateway objects, but has no notion of a "standalone machine" as a
source. This daemon fills that gap: the machine registers itself, authenticated and within a
limited scope (no blanket authority to set arbitrary records).

## Architecture

**Correction (after investigating what actually runs in the cluster):** `ITL.Operator.CoreDNS.Manager`
is not installed -- that was an assumption based on the repo name, not on what is actually
deployed. Confirmed: only `ITL.ExternalDNS` runs, and it is already configured for internal zones
via RFC2136 against BIND (`itl.externaldns/values.yaml`):

- Provider: `rfc2136`, against BIND on `192.168.1.241:5354` (`pandora`)
- Zone: only `k8s.int.itlusions.nl` (TSIG key `externaldns-int`, hmac-sha256) -- see
  [`ITL.Bind.Config`](https://github.com/ITlusions/ITL.Bind.Config)
- Sources: `service`, `ingress`, `gateway-httproute`, **`crd`** -- the last one reads
  `DNSEndpoint` custom resources (the `externaldns.k8s.io` CRD, bundled in the upstream chart) for
  records not tied to a Service/Ingress/Route.
- `policy: sync`, `registry: txt`, `txtOwnerId: itl-talos`

The `crd` source means `external-dns` itself already offers a mechanism to publish a standalone
record without the requester needing the TSIG secret or direct BIND access: just patch a
`DNSEndpoint` object in the cluster, and the already-running `external-dns` instance turns that
into the RFC2136 update.

```mermaid
flowchart LR
    Daemon["ITL.Dns.Agent\n(on the machine)"]
    K8sAPI["Kubernetes API\n(ITL Talos cluster)"]
    Daemon -->|mTLS: this host's own\nclient cert (itl-workload-ca)| K8sAPI
    K8sAPI --> ExternalDNS["external-dns\n(crd source, already running)"]
    ExternalDNS -->|RFC2136 + TSIG\n(externaldns-int)| Bind["BIND9 (pandora)\nzone k8s.int.itlusions.nl"]
```

### Authentication: workload-to-workload mTLS, not Keycloak

An earlier version of this design authenticated through Keycloak (client-credentials, later
`private_key_jwt`) to get a token for the Kubernetes API. That added an OIDC round trip and an
unconfirmed dependency: whether the Talos cluster's API server accepts OIDC tokens from Keycloak
for an out-of-cluster client at all. **Replaced** with workload-to-workload mTLS: each host gets
its own client certificate from [`ITL.CertManager.CA`](https://github.com/ITlusions/ITL.CertManager.CA)'s
`itl-workload-ca-issuer` intermediate (`commonName` = the host's hostname), and Kubernetes' own
native x509 client-certificate authentication maps that certificate directly to a Kubernetes
`User` -- the same CN-based mTLS pattern `ITL.CertManager.CA` already documents and has confirmed
working for CNPG's client-cert auth. No Keycloak, no OIDC, one less unconfirmed dependency.

### Only backend: DNSEndpoint CRD (read by the already-running external-dns)

The daemon patches a pre-provisioned `DNSEndpoint` custom resource via the Kubernetes API,
authenticated with its own mTLS client certificate. No RFC2136/TSIG code of its own is needed --
`external-dns` does the actual DNS work, with a credential (the TSIG secret) the daemon never
holds.

**Deliberately patch-only, never create.** Kubernetes RBAC's `resourceNames` restriction -- the
mechanism that actually confines a host to mutating only its own record -- only applies to
get/update/patch/delete, never to create (the API server authorizes create before the object
exists, so there is no name yet to restrict against). A Role granting unrestricted create on
`dnsendpoints` would let a compromised host create, and so later patch, an object named after any
*other* host in the same namespace. See the [`itl-dns-agent-host`](charts/itl-dns-agent-host) Helm
chart: whoever onboards a host installs it once, up front, creating that host's certificate,
`DNSEndpoint` object, and a Role scoped with `resourceNames: [<hostname>]` to only `get`/`patch`,
bound to a `User` subject matching the certificate's CN. This backend's `upsert_a_record` is
therefore an update-only operation; a missing object surfaces as an error (the host was never
provisioned), not as a silent create.

**No longer built:** a direct BIND/RFC2136 backend (would have to share the TSIG secret with every
host, exactly the problem the `DNSEndpoint` route avoids) and the Kubernetes DNSZone-CRD backend
(part of `ITL.Operator.CoreDNS.Manager`, which is not running).

## Layout

```
src/itl_dns_agent/
    config.py          Settings, built from environment variables (Settings.from_env())
    hostinfo.py        Reads hostname/domain (socket.getfqdn()) and this host's own IPv4 address
    daemon.py          Entry point: wires hostinfo + the backend together
    backends/
        base.py            Interface
        dns_endpoint.py    Patches a DNSEndpoint custom resource via mTLS to the Kubernetes API
tests/
charts/itl-dns-agent-host/   Per-host provisioning: certificate, DNSEndpoint object, RBAC
```

**Status: logic implemented, never run against a real cluster.** A host needs a DNS search domain
of `k8s.int.itlusions.nl` configured (so that `hostname -f`/`hostname -d` and `socket.getfqdn()`
return the right domain) before this daemon can run. The chart in `charts/itl-dns-agent-host` has
not been installed against a real cluster, and the host's certificate/key have not actually been
delivered to a host yet -- see the open points.

## Open points

1. Does the ITL Talos cluster's kube-apiserver's `--client-ca-file` (or equivalent aggregated
   trust bundle) actually trust the `itl-workload-ca` chain, so it will accept this certificate
   for client authentication at all? Still to confirm -- this is now the central question, since
   the whole architecture depends on it. `KUBERNETES_CA_CERT_PATH` in `Settings` also still needs
   to become a real path to the cluster's own CA (to verify the API server's TLS -- separate
   concern from whether the API server trusts *our* client certificate).
2. The certificate and private key cert-manager issues land in a Kubernetes `Secret`
   (`itl-dns-agent-<hostname>-tls`) -- but this host is not a pod that can mount that Secret. How
   does the private key actually get from that in-cluster Secret onto the standalone host? This is
   a manual, unresolved step today (e.g. `kubectl get secret ... -o jsonpath` by whoever onboards
   the host, copied over once), and it recurs on every renewal (`certManager.renewBeforeHours` in
   the chart), not just at first provisioning.
3. Which namespace should the `DNSEndpoint` resource go into (`DNS_ENDPOINT_NAMESPACE` /
   `charts/itl-dns-agent-host`'s `namespace` value)?
4. Does this run as a systemd service that re-registers periodically (in case the IP or hostname
   changes, or the certificate renews), or once at boot/install time? `daemon.py` currently does a
   single run.
5. `external-dns` runs with `policy: sync`, which also *deletes* records no longer supplied by any
   source. If this daemon stops running (machine off, service broken) without cleanly removing its
   `DNSEndpoint` object, does `sync` remove the record on its own, or does an orphaned
   `DNSEndpoint` persist indefinitely? Relevant to how reliable this mechanism is.
