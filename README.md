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

```mermaid
flowchart LR
    Daemon["ITL.Dns.Agent\n(op de machine)"]
    KC["Keycloak\n(ITL Talos cluster IdP)"]
    Daemon -->|1. authenticeert, client-credentials\nof device-code flow| KC
    KC -->|2. scoped token\n(welk domein/zone mag deze host)| Daemon
    Daemon -->|3a. K8s-backend:\npatch/create DNSZone CR| K8sAPI["Kubernetes API\n(ITL Talos cluster)"]
    Daemon -->|3b. BIND-backend:\nRFC2136 dynamic update, TSIG| Bind["BIND9 (pandora)"]
    K8sAPI --> CoreDNSOperator["ITL.Operator.CoreDNS.Manager\n(aggregeert DNSZone CR's naar CoreDNS)"]
```

De daemon kent twee mogelijke backends voor het daadwerkelijk zetten van het record. Welke van de
twee wordt gebruikt is **nog niet besloten** (zie Open punten) -- de code is daarom opgezet met een
backend-interface (`backends/`) zodat dit later gekozen of zelfs per omgeving verschillend kan zijn,
in plaats van die keuze nu al hard te coderen.

### Backend A: Kubernetes (DNSZone CRD)

Gebruikt de `DNSZone`-CRD die [`ITL.Operator.CoreDNS.Manager`](https://github.com/ITlusions/ITL.Operator.CoreDNS.Manager)
al in de ITL Talos cluster beheert (die operator aggregeert alle `DNSZone`-resources, cluster-wide,
naar één CoreDNS Corefile/ConfigMap). De daemon zou hier een A-record-entry aan toevoegen via de
Kubernetes API, geauthenticeerd met het Keycloak-token (de Talos cluster's Kubernetes API accepteert
OIDC-tokens van deze Keycloak-instantie als identity provider -- te bevestigen, zie open punten).

**Voordeel:** hergebruikt bestaande infrastructuur (de operator draait al), geen nieuwe
DNS-server-afhankelijkheid.
**Nadeel:** CoreDNS (in-cluster) is niet noodzakelijk het DNS-pad dat machines buiten het cluster
daadwerkelijk resolven -- te bevestigen of dit voor deze use-case (een losse VM) het juiste
resolutiepad is.

### Backend B: BIND (RFC2136 dynamic update)

Gebruikt hetzelfde mechanisme als `ITL.ExternalDNS`: een RFC2136 dynamic update met een TSIG-key,
rechtstreeks tegen BIND op `pandora` (zie [`ITL.Bind.Config`](https://github.com/ITlusions/ITL.Bind.Config)
voor de zones en hun `update-policy`-grants). De enige dynamische zone daar is momenteel
`k8s.int.itlusions.nl`, met TSIG-key `externaldns-int`.

**Voordeel:** bewezen, al live patroon; geen onzekerheid over of het record daadwerkelijk resolvt.
**Nadeel:** de TSIG-secret is een breed, niet per-host scoped geheim -- zie open punt 2 over hoe
Keycloak-auth zich daar precies tot verhoudt (het idee is dat Keycloak bepaalt *of* en *welk*
record deze specifieke host mag zetten, niet dat elke geauthenticeerde host de volledige
TSIG-secret in handen krijgt).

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
    auth.py          Keycloak OIDC-authenticatie (client-credentials of device-code flow)
    config.py         Instellingen: hostname, domein, Keycloak-realm/client, gekozen backend
    daemon.py         Entry point: authenticeren, hostname+domein bepalen, backend aanroepen
    backends/
        base.py       Gedeelde interface die beide backends implementeren
        kubernetes.py  Backend A
        bind.py        Backend B
tests/
```

## Open punten

1. Welke backend wordt het eerste doelwit om daadwerkelijk te bouwen: Kubernetes (DNSZone CRD) of
   BIND (RFC2136)? Beide, met een configuratie-switch?
2. Hoe krijgt de daemon een TSIG-secret (backend B) of een Kubernetes-ServiceAccount-achtige
   autorisatie (backend A) op basis van het Keycloak-token, zonder dat elke host de volledige,
   brede TSIG-secret of volledige cluster-RBAC in handen krijgt? Is er een tussenlaag (een kleine
   API die het Keycloak-token valideert en dan zelf, met zijn eigen bredere credential, de
   daadwerkelijke update uitvoert) nodig, in plaats van de host rechtstreeks met BIND/K8s te laten
   praten?
3. Accepteert de ITL Talos cluster's Kubernetes API-server daadwerkelijk OIDC-tokens van deze
   Keycloak-instantie als authenticatiemethode voor losse, niet-in-cluster clients? Nog te
   bevestigen.
4. In welk domein/zone registreert een machine als deze (`ilt-spotinfo`, `10.99.2.192`) zichzelf --
   is dat `int.itlusions.nl`, een subzone daarvan, of iets anders? En hoe wordt "het domein waarin
   de machine is geconfigureerd" (uit het verzoek) precies afgeleid -- uit `/etc/resolv.conf`, een
   los configuratiebestand, of een parameter die bij het installeren van de daemon wordt gezet?
5. Draait dit als een systemd-service die periodiek herregistreert (voor het geval het IP of de
   hostname wijzigt), of eenmalig bij boot/installatie?
