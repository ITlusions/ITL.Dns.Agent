# ITL.Dns.Agent

Een lokale daemon die op een machine draait, authenticeert tegen Keycloak (ITL Talos cluster's
identity provider), en vervolgens -- binnen de scope die die authenticatie toestaat -- een DNS
A-record voor zichzelf aanmaakt of bijwerkt, op basis van de eigen hostname en het domein waarin
de machine is geconfigureerd.

Status: **concept, nog niet geïmplementeerd.** Dit is een scaffold met een architectuurkeuze die
nog niet is gemaakt (zie "Backends" hieronder) en open punten.

## Waarom dit bestaat

Machines die niet door Kubernetes zelf worden beheerd (losse VM's, zoals een Hyper-V-VM met een
vast IP buiten een cluster) hebben geen automatische DNS-registratie. `external-dns`
([`ITL.ExternalDNS`](https://github.com/ITlusions/ITL.ExternalDNS)) doet dit al voor
Kubernetes Service/Ingress/Gateway-objecten, maar kent geen "losse machine" als bron. Deze daemon
vult dat gat: de machine registreert zichzelf, geauthenticeerd en binnen een beperkte scope (geen
blanco volmacht om willekeurige records te zetten).

## Architectuur

**Correctie (na onderzoek in de cluster):** `ITL.Operator.CoreDNS.Manager` staat niet geïnstalleerd
-- dat was een aanname op basis van de repo-naam, niet op wat er echt draait. Geverifieerd: alleen
`ITL.ExternalDNS` draait, en die is al geconfigureerd voor interne zones via RFC2136 tegen BIND
(`itl.externaldns/values.yaml`):

- Provider: `rfc2136`, tegen BIND op `192.168.1.241:5354` (`pandora`)
- Zone: alleen `k8s.int.itlusions.nl` (TSIG-key `externaldns-int`, hmac-sha256) -- zie
  [`ITL.Bind.Config`](https://github.com/ITlusions/ITL.Bind.Config)
- Sources: `service`, `ingress`, `gateway-httproute`, **`crd`** -- die laatste leest
  `DNSEndpoint`-custom-resources (de `externaldns.k8s.io` CRD, gebundeld in de upstream chart) voor
  records die niet aan een Service/Ingress/Route hangen.
- `policy: sync`, `registry: txt`, `txtOwnerId: itl-talos`

**Dit verandert de architectuur fundamenteel.** De `crd`-source betekent dat `external-dns` zelf al
een mechanisme biedt om een los record te publiceren zonder dat de aanvrager de TSIG-secret of
rechtstreekse BIND-toegang nodig heeft: gewoon een `DNSEndpoint`-object aanmaken in de cluster, en
de al-draaiende `external-dns`-instantie zet dat om in de RFC2136-update. Dat is precies het gat
tussen "geauthenticeerd" en "mag muteren" dat open punt 2 beschreef, en het is al opgelost door
bestaande infrastructuur.

```mermaid
flowchart LR
    Daemon["ITL.Dns.Agent\n(op de machine)"]
    KC["Keycloak\n(ITL Talos cluster IdP)"]
    Daemon -->|1. authenticeert, client-credentials\nof device-code flow| KC
    KC -->|2. scoped token\n(RBAC: alleen DNSEndpoint\naanmaken in één namespace)| Daemon
    Daemon -->|3. create DNSEndpoint CR| K8sAPI["Kubernetes API\n(ITL Talos cluster)"]
    K8sAPI --> ExternalDNS["external-dns\n(crd source, al draaiend)"]
    ExternalDNS -->|RFC2136 + TSIG\n(externaldns-int)| Bind["BIND9 (pandora)\nzone k8s.int.itlusions.nl"]
```

### Enige backend: DNSEndpoint CRD (gelezen door de al-draaiende external-dns)

De daemon maakt een `DNSEndpoint`-custom-resource aan via de Kubernetes API, geauthenticeerd met
het Keycloak-token. Geen eigen RFC2136/TSIG-code nodig -- `external-dns` doet het daadwerkelijke
DNS-werk, met een credential (de TSIG-secret) die de daemon nooit in handen krijgt. Scope wordt
Kubernetes-RBAC: het token mag alleen `DNSEndpoint`-objecten aanmaken, in een vaste namespace
(bijvoorbeeld `external-dns` zelf, of een eigen namespace die `external-dns` ook leest), niet
willekeurige andere resources.

**Niet meer gebouwd:** een directe BIND/RFC2136-backend (zou de TSIG-secret moeten delen met elke
host, exact het probleem dat de `DNSEndpoint`-route vermijdt) en de Kubernetes-DNSZone-CRD-backend
(onderdeel van `ITL.Operator.CoreDNS.Manager`, dat niet draait).

## Scope-model (ontwerp, nog niet geïmplementeerd)

Het Keycloak-token moet bepalen: welk domein/zone deze specifieke host-identiteit mag muteren, en
dat de host alleen zijn **eigen** hostname mag registreren (geen willekeurig ander record). Het
voor de hand liggende mechanisme is een Keycloak client-credentials-grant per host (of per
hostgroep), met een custom claim (bijv. `allowed_dns_zone`) die de backend valideert voordat een
update wordt uitgevoerd -- vergelijkbaar met hoe `infra`
([`SPOTinfo/infra`](https://github.com/SPOTinfo/infra)) realm-rollen gebruikt om scope te
begrenzen voor ArgoCD/Argo Workflows.

## Layout

```
src/itl_dns_agent/
    auth.py            Keycloak client-credentials-flow; leest de allowed_dns_zone-claim
    config.py          Settings, opgebouwd uit environment variables (Settings.from_env())
    hostinfo.py        Leest hostname/domein (socket.getfqdn()) en het eigen IPv4-adres
    daemon.py           Entry point: koppelt auth + hostinfo + de backend aan elkaar
    backends/
        base.py            Interface
        dns_endpoint.py    Maakt/patcht een DNSEndpoint custom resource via de Kubernetes API
tests/
```

**Status: logica geïmplementeerd, nooit tegen een echte cluster gedraaid.** Een host moet een
DNS-search-domain `k8s.int.itlusions.nl` geconfigureerd hebben (zodat `hostname -f`/`hostname -d`
en `socket.getfqdn()` het juiste domein teruggeven) voordat deze daemon kan draaien. De
Keycloak-kant (client, `allowed_dns_zone`-claim) en de Kubernetes-kant (OIDC-acceptatie, RBAC)
zijn nog niet aangemaakt/bevestigd -- zie open punten.

## Open punten

1. Accepteert de ITL Talos cluster's Kubernetes API-server daadwerkelijk OIDC-tokens van deze
   Keycloak-instantie als authenticatiemethode voor losse, niet-in-cluster clients? Nog te
   bevestigen -- dit is de centrale vraag, want zonder dit werkt de hele architectuur niet.
   `kubernetes_ca_cert_path` in `Settings` moet ook nog een echt pad naar de cluster-CA worden.
2. Er bestaat nog geen Keycloak-client met een `allowed_dns_zone`-protocol-mapper (de claim die
   `auth.py` verwacht) -- die moet nog aangemaakt worden, per host of hostgroep, met als waarde
   `k8s.int.itlusions.nl`.
3. In welke namespace moet de `DNSEndpoint`-resource komen (`DNS_ENDPOINT_NAMESPACE`), en hoe wordt
   het Keycloak-token vertaald naar RBAC die *alleen* `DNSEndpoint`-objecten in die namespace
   toestaat? Bestaat er al een Kubernetes OIDC-RBAC-koppeling voor Keycloak-realm-rollen in deze
   cluster, of moet die nog gebouwd worden?
4. Draait dit als een systemd-service die periodiek herregistreert (voor het geval het IP of de
   hostname wijzigt), of eenmalig bij boot/installatie? `daemon.py` is nu een eenmalige run.
5. `external-dns` draait met `policy: sync`, wat ook *verwijdert* records die niet meer door een
   bron worden geleverd. Als deze daemon stopt met draaien (machine uit, service kapot) zonder het
   `DNSEndpoint`-object netjes op te ruimen, verwijdert `sync` het record dan vanzelf, of blijft
   een "wees"-`DNSEndpoint` oneindig bestaan? Relevant voor hoe betrouwbaar dit mechanisme is.
