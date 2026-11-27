# itl-dns-agent-host

Per-host provisioning chart for [`ITL.Dns.Agent`](../../README.md). One install provisions
exactly one host: the `DNSEndpoint` object the daemon patches, and an RBAC Role/RoleBinding scoped
to only that one object (`get`/`patch`, `resourceNames: [<hostname>]` -- never `create`; see the
main README for why).

## Install (once per host, before that host's daemon runs for the first time)

```bash
helm install itl-dns-agent-<hostname> . \
  --namespace external-dns \
  --set hostname=<hostname> \
  --set rbac.subjectName=<the OIDC subject this cluster maps to a Kubernetes user for this host>
```

## Known gap: reconciliation would reset the record

If this chart is installed via a GitOps controller that reconciles it on a schedule (e.g. ArgoCD
auto-sync), every reconcile re-applies `spec.endpoints[0].targets` from `values.yaml`'s
`initialTarget`, overwriting whatever real IP the daemon's last run actually wrote. This chart
does not solve that yet -- install it once, manually, outside of auto-sync, or leave it
unreconciled after the first apply, until this is addressed.
