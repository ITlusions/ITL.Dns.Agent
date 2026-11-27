# ITL.Dns.Agent

A local daemon that runs on a machine, authenticates against Keycloak (the ITL Talos cluster's
identity provider), and then -- within the scope that authentication grants -- creates or updates
a DNS A record for itself, based on its own hostname and the domain the machine is configured in.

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

**This changes the architecture fundamentally.** The `crd` source means `external-dns` itself
already offers a mechanism to publish a standalone record without the requester needing the TSIG
secret or direct BIND access: just create a `DNSEndpoint` object in the cluster, and the
already-running `external-dns` instance turns that into the RFC2136 update. That is exactly the
gap between "authenticated" and "authorized to mutate" that an earlier open point described, and
it is already solved by existing infrastructure.

```mermaid
flowchart LR
    Daemon["ITL.Dns.Agent\n(on the machine)"]
    KC["Keycloak\n(ITL Talos cluster IdP)"]
    Daemon -->|1. authenticates, client-credentials\nor device-code flow| KC
    KC -->|2. scoped token\n(RBAC: only allowed to create\nDNSEndpoint in one namespace)| Daemon
    Daemon -->|3. create DNSEndpoint CR| K8sAPI["Kubernetes API\n(ITL Talos cluster)"]
    K8sAPI --> ExternalDNS["external-dns\n(crd source, already running)"]
    ExternalDNS -->|RFC2136 + TSIG\n(externaldns-int)| Bind["BIND9 (pandora)\nzone k8s.int.itlusions.nl"]
```

### Only backend: DNSEndpoint CRD (read by the already-running external-dns)

The daemon creates a `DNSEndpoint` custom resource via the Kubernetes API, authenticated with the
Keycloak token. No RFC2136/TSIG code of its own is needed -- `external-dns` does the actual DNS
work, with a credential (the TSIG secret) the daemon never holds. Scope becomes Kubernetes RBAC:
the token may only create `DNSEndpoint` objects, in a fixed namespace (e.g. `external-dns` itself,
or a dedicated namespace `external-dns` also reads), not arbitrary other resources.

**No longer built:** a direct BIND/RFC2136 backend (would have to share the TSIG secret with every
host, exactly the problem the `DNSEndpoint` route avoids) and the Kubernetes DNSZone-CRD backend
(part of `ITL.Operator.CoreDNS.Manager`, which is not running).

## Scope model (design, not yet implemented)

The Keycloak token must determine: which domain/zone this specific host identity may mutate, and
that the host may only register its **own** hostname (not an arbitrary other record). The obvious
mechanism is a Keycloak client-credentials grant per host (or per host group), with a custom claim
(e.g. `allowed_dns_zone`) that the backend validates before performing an update -- similar to how
`infra` ([`SPOTinfo/infra`](https://github.com/SPOTinfo/infra)) uses realm roles to bound scope for
ArgoCD/Argo Workflows.

## Layout

```
src/itl_dns_agent/
    auth.py            Keycloak client-credentials flow; reads the allowed_dns_zone claim
    config.py          Settings, built from environment variables (Settings.from_env())
    hostinfo.py        Reads hostname/domain (socket.getfqdn()) and this host's own IPv4 address
    daemon.py          Entry point: wires auth + hostinfo + the backend together
    backends/
        base.py            Interface
        dns_endpoint.py    Creates/patches a DNSEndpoint custom resource via the Kubernetes API
tests/
```

**Status: logic implemented, never run against a real cluster.** A host needs a DNS search domain
of `k8s.int.itlusions.nl` configured (so that `hostname -f`/`hostname -d` and `socket.getfqdn()`
return the right domain) before this daemon can run. The Keycloak side (client, `allowed_dns_zone`
claim) and the Kubernetes side (OIDC acceptance, RBAC) have not been created/confirmed yet -- see
the open points.

## Open points

1. Does the ITL Talos cluster's Kubernetes API server actually accept OIDC tokens from this
   Keycloak instance as an authentication method for out-of-cluster clients? Still to confirm --
   this is the central question, since the whole architecture depends on it.
   `kubernetes_ca_cert_path` in `Settings` also still needs to become a real path to the cluster CA.
2. No Keycloak client with an `allowed_dns_zone` protocol mapper (the claim `auth.py` expects)
   exists yet -- it still needs to be created, per host or host group, with the value
   `k8s.int.itlusions.nl`.
3. Which namespace should the `DNSEndpoint` resource go into (`DNS_ENDPOINT_NAMESPACE`), and how
   is the Keycloak token mapped to RBAC that allows *only* `DNSEndpoint` objects in that namespace?
   Does an OIDC-to-RBAC binding for Keycloak realm roles already exist in this cluster, or does it
   still need to be built?
4. Does this run as a systemd service that re-registers periodically (in case the IP or hostname
   changes), or once at boot/install time? `daemon.py` currently does a single run.
5. `external-dns` runs with `policy: sync`, which also *deletes* records no longer supplied by any
   source. If this daemon stops running (machine off, service broken) without cleanly removing its
   `DNSEndpoint` object, does `sync` remove the record on its own, or does an orphaned
   `DNSEndpoint` persist indefinitely? Relevant to how reliable this mechanism is.
