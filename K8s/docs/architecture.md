# Kubernetes architecture

This guide describes the Kubernetes platform defined in Git and how its pieces work together. The [bootstrapping and recovery guide](../Bootstrap.md), [networking guide](networking.md), and [storage guide](storage.md) provide operational procedures. Future work lives in the [backlog](../PLAN.md).

## Contents

- [Sites and failure boundaries](#sites-and-failure-boundaries)
- [Cluster management](#cluster-management)
- [GitOps and deployment ownership](#gitops-and-deployment-ownership)
  - [Application placement](#application-placement)
- [Networking and traffic](#networking-and-traffic)
  - [Web ingress, certificates, and DNS](#web-ingress-certificates-and-dns)
  - [Tailnet and LAN routing](#tailnet-and-lan-routing)
- [Identity, access, and secrets](#identity-access-and-secrets)
- [Persistent data and recovery](#persistent-data-and-recovery)
- [Observability and notification paths](#observability-and-notification-paths)
- [Images and change boundaries](#images-and-change-boundaries)

## Sites and failure boundaries

| | Home 1 | Home 2 |
|---|---|---|
| Proxmox host | `pve-1` | `pve-2` |
| Kubernetes cluster | `k8s-talos-1` | `k8s-talos-2` |
| Talos node | `talos-1` | `talos-2` |
| LAN and node address | `192.168.10.0/24`, node `192.168.10.15` | `192.168.15.0/24`, node `192.168.15.15` |
| Web hostname format | `<app>.talos-1.gwebs.ca` | `<app>.talos-2.gwebs.ca` |
| Hardware attached to the VM | NVIDIA GPU and VirtioFS Vault mapping | Zigbee USB coordinator |
| Site-specific roles | Media, SMB storage, development tools, games, Grafana, active Termix | Home Assistant, local utilities, Termix recovery target |

Each site has its own single-node control plane and runs workloads on that node. Each cluster has its own etcd, scheduler, API server, and Flux instance. The site-to-site link carries routed traffic between the homes. Local scheduling and reconciliation do not depend on a remote Kubernetes control plane. A node outage takes down that site's pods and access to its node-local volumes until recovery. AdGuard Home and Proxmox services operate outside Kubernetes. Ansible manages the remaining Ubuntu and Docker Compose workloads.

```mermaid
flowchart LR
    Omni["Sidero Omni"] ---|SideroLink| H1["Home 1 · talos-1"]
    Omni ---|SideroLink| H2["Home 2 · talos-2"]
    H1 <-->|Tailscale LAN routing| H2
    Git["GitHub · main"] -->|Flux pulls| H1
    Git -->|Flux pulls| H2
    Vault["pve-1 · ZFS Vault"] -->|VirtioFS| H1
    Zigbee["USB Zigbee coordinator"] --> H2
```

## Cluster management

Omni manages machine enrollment, installation media, Talos and Kubernetes versions, control-plane configuration, and the SideroLink tunnel. The cluster templates reference the shared patches for control-plane scheduling, image garbage collection, Flannel network policies, host routing, and Kubernetes authentication. Site-specific patches declare each node's route and service-account issuer. Home 1 additionally declares the NVIDIA runtime and Vault mount. Installation media and machine classes are version-controlled with the templates. [Omni operations](../Omni/README.md)

Use `omnictl` for cluster lifecycle and kubeconfig generation, and use the named Kubernetes context for workload inspection. The Omni workflow reconciles Home 2 first on version changes and waits for it to become ready before moving on to Home 1. Routine app deployments go through Flux. [Omni workflow](../../.github/workflows/omni-gitops.yml)

| Interface | Purpose |
|---|---|
| Omni and `omnictl` | Machine enrollment, cluster templates, OS and Kubernetes upgrades, administrative kubeconfigs |
| `kubectl` and K9s | Kubernetes API operations and live diagnostics for an explicitly selected site |
| Headlamp | Browser-based workload inspection and Flux views on either cluster |
| Git and Flux | Desired state, normal application rollouts, and reconciliation history |
| Prometheus and Grafana | Metrics collection at each site and consolidated dashboard queries from Home 1 |
| Proxmox and Ansible | Hypervisor operations and the VMs and workloads managed outside Kubernetes |

## GitOps and deployment ownership

Both Flux instances pull the public repository over HTTPS. Home 1 starts at [its cluster entrypoint](../clusters/k8s-talos-1/) and Home 2 starts at [its own entrypoint](../clusters/k8s-talos-2/). Changes on `main` can deploy as soon as Flux fetches the new revision.

1. **`infra-controllers`** installs the shared controllers and CRDs. This includes cert-manager, External Secrets Operator, Local Path Provisioner, Metrics Server, the Tailscale operator, Traefik and its Gateway, and VolSync.
2. **`infra-configs`** applies shared controller configuration, including DNS issuers, wildcard certificates, the Key Vault secret store, Headlamp, Flux notifications, and site-to-site gateways. Site overlays add the Vault and Samba resources on Home 1.
3. **`apps`** applies the Flux application group definitions. Each group depends on `infra-configs` and reports its own readiness. A ready parent is only a check on the group definitions, so inspect the relevant child when verifying a rollout.

Workload bases hold reusable manifests. Each site's app groups determine which workloads Flux owns there. The site-level app `kustomization.yaml` combines those groups for local rendering. The child Kustomizations are the live ownership boundaries. Moving a workload between them changes which Flux inventory can prune it. [Flux architecture](../clusters/README.md) · [Ownership handoff and rollback](../runbooks/flux-apps.md)

`CLUSTER_NAME` identifies the site in metrics, notifications, and kubeconfig settings. `CLUSTER_DOMAIN` substitutes the site portion of hostnames. Stage-specific sensitive substitutions come from the ESO-managed `flux-system/cluster-secrets`. Kubernetes CI renders both sites, exercises Flux substitutions, validates built-in schemas, and checks for storage removals and ownership changes on PRs. [Kubernetes validation workflow](../../.github/workflows/k8s-validate.yml)

### Application placement

| Flux group | Home 1 | Home 2 |
|---|---|---|
| `apps-critical` | Gitea, Homepage, UpSnap, active Termix and replication source | Home Assistant, Homepage, UpSnap, Termix standby and replication destination |
| `apps-automation` | Discord bots, gaming DNS updater, FinGlass, Hermes, Stirling PDF, StockBot, Windmill | |
| `apps-media` | Plex, Seerr, Sonarr, Radarr, Prowlarr, FlareSolverr, Transmission, qBittorrent and Gluetun | |
| `apps-games` | Satisfactory and Project Zomboid | |
| `apps-monitoring` | Prometheus, exporters, Grafana, external heartbeat jobs | Prometheus, exporters, private Prometheus proxy, external heartbeat jobs |

Hermes, Zomboid, and the Home 2 Termix Deployment declare zero replicas. Satisfactory is manually scaled because the games Kustomization ignores its live replica count. The Home 2 Home Assistant overlay places the workload on the node with the Zigbee adapter and mounts the device explicitly. [Home 1 app definitions](../apps/k8s-talos-1/) · [Home 2 app definitions](../apps/k8s-talos-2/) · [Home Assistant operations](../apps/base/homeassistant/README.md)

Many single-instance apps use `Recreate` to avoid concurrent access to local state, a duplicate Discord connection, or a host port conflict. Control-plane scheduling is enabled on both nodes. Priority classes express preference under scheduling pressure, with higher priority for infrastructure and Plex than for background media tasks. [Priority classes](../infrastructure/configs/priority-classes/priority-classes.yaml)

## Networking and traffic

Flannel provides the pod network, kube-proxy implements Kubernetes Service routing, and Talos enforces NetworkPolicies. Apps normally use ClusterIP Services. Workloads that need a node port, LAN broadcast, device, or host routing use explicit host ports or host networking. Namespace security settings and workload policies define the permissions needed for those exceptions. [Networking and ingress](networking.md)

### Web ingress, certificates, and DNS

The web request path is **site DNS → Talos node → Traefik Gateway → HTTPRoute → Service → pod**. Traefik binds node ports 80 and 443 with `hostPort`, redirects HTTP to HTTPS, and serves the `traefik/traefik-gateway` listeners. The Gateway controller uses the Standard Gateway API bundle. Standard web routes target Services; the chart manages the Gateway and GatewayClass. [Traefik release](../infrastructure/controllers/traefik/helmrelease.yaml) · [Gateway API bundle](../infrastructure/controllers/gateway-api/)

cert-manager uses Let's Encrypt DNS-01 and Azure DNS to issue a certificate for each site apex and its wildcard. The certificate is written to the `wildcard-cluster-tls` Secret in the Traefik namespace and attached to the HTTPS listener. Shared routes take their site hostname from Flux rather than duplicating a route per cluster. [Certificate management](../infrastructure/controllers/cert-manager/README.md)

The Home 1 DNS updater checks the residential WAN address on a schedule and updates the Azure DNS gaming record and its aliases. The game servers use their own host ports and network policies. Samba serves SMB on the Home 1 node. Plex uses host networking and also has an HTTPS route through Traefik. Home Assistant and UpSnap use host networking for their LAN integrations. [DNS updater](../apps/base/dns-updater/README.md) · [Game manifests](../apps/base/) · [Samba manifests](../infrastructure/overlays/k8s-talos-1/samba/)

### Tailnet and LAN routing

The Tailscale operator manages Kubernetes-specific Tailnet endpoints. The separate host-network Tailscale gateway on each node forwards traffic between the LANs. LAN clients route the other site's subnet to the local Talos node. The gateway advertises its local subnet, accepts the remote subnet routes, uses subnet SNAT, and persists its own machine state in a Kubernetes Secret. Omni supplies the host forwarding and static route configuration. The operator and the LAN gateway serve distinct traffic paths. [Tailscale routing and verification](../infrastructure/configs/tailscale/README.md)

## Identity, access, and secrets

- **Omni access.** Enroll machines and obtain administrative kubeconfigs through Omni. SideroLink carries management traffic. Keep local recovery credentials available for the documented emergency procedure.
- **Kubernetes identity.** Both Talos clusters use Kubernetes structured authentication with Microsoft Entra ID. An explicit RBAC binding grants operator access using Flux's private substitution for the administrator identity.
- **Headlamp.** Each site exposes its own Headlamp UI with Entra sign-in and a site-specific OAuth callback. ESO renders a kubeconfig with both cluster contexts. Headlamp broadcasts compatible OIDC tokens between those contexts when switching sites. Kubernetes still applies the RBAC of the destination cluster.
- **Grafana.** Home 1 Grafana uses Entra sign-in. New users receive the Viewer role by default; organization roles are administered in Grafana.
- **Application secrets.** ESO authenticates with Entra Workload Identity through `ClusterSecretStore/azure-keyvault`. Each cluster has its own service-account issuer and federated credential. `ExternalSecret` objects map Vault values to application Secrets, TLS and DNS credentials, and notification configuration. Keep identity and credential values in the private credential stores.

[Headlamp authentication and recovery](../infrastructure/configs/headlamp/README.md) · [External Secrets setup](../infrastructure/controllers/external-secrets/README.md) · [Emergency access](../Bootstrap.md#emergency-breakglass-token-offline--recovery)

## Persistent data and recovery

| Layer | Implementation | Recovery or ownership boundary |
|---|---|---|
| App and monitoring volumes | `local-path` creates directories under `/var/local-path-provisioner/<namespace>/<claim>` | Node-local state, tied to the owning Talos node |
| Vault datasets | Proxmox ZFS on `pve-1` → VirtioFS → `/var/mnt/vault` on `talos-1` → static `vault-storage` PVs | Host ZFS and the Home 1 VM mount are required |
| SMB | Samba mounts `samba-vault-pvc` and serves selected Vault shares from Home 1 | Data remains on the Vault |
| Termix | Home 1 VolSync source and Home 2 VolSync destination share a Restic repository in Azure Blob | Home 2 has a recovery copy and starts serving only after a failover |
| Kubernetes control-plane state | Daily Omni etcd backups | Cluster API objects, including their state at backup time |
| VM recovery | Proxmox Backup Server | VM-level recovery for each Talos guest |
| Desired configuration | Git and Flux | Rebuilds declared resources; application data has separate backup coverage |

Local Path uses `WaitForFirstConsumer` and a default reclaim policy of `Retain`. A retained PV or directory can survive the deletion of its claim. The Flux storage protection component protects selected claims and namespaces against pruning. Review both Flux ownership and PV reclaim policy before changing the names or deleting resources. Storage requests provide a size reference for this provisioner. [Local Path storage and reclaim behavior](../infrastructure/controllers/local-path/README.md)

Plex and its companion apps mount the shared media dataset through their respective claims. Downloads and library paths must stay on the same filesystem for hardlinks. The media containers use the existing media user and group mapping, and Plex uses the NVIDIA runtime for hardware transcoding. Gluetun handles VPN traffic for both torrent clients in the shared pod. [Plex deployment](../apps/base/plex/deployment.yaml) · [Media stack](../apps/base/plexapps/)

Termix uses VolSync `copyMethod: Direct` with its Local Path PVC. The source runs at the top of each hour and retains 24 hourly and seven daily snapshots. The destination runs at minute 15 and restores into the standby claim while the app remains scaled to zero. This is asynchronous recovery. Validate the restored data before bringing up the standby, and coordinate which site serves writes during failover. [Home 1 replication source](../apps/k8s-talos-1/termix/replication-source.yaml) · [Home 2 replication destination](../apps/k8s-talos-2/termix/replication-destination.yaml) · [Storage and backup guide](storage.md)

## Observability and notification paths

Each site runs its own Prometheus with a 60-second default scrape interval, a 12 GiB Local Path claim, and retention bounded by 30 days and 8 GB. Local collection can continue when the cross-site link is unavailable. Grafana runs on Home 1 and queries the Home 1 service locally and the Home 2 service through a private Tailscale proxy. Home 2 keeps collecting locally during a link outage, and its history becomes queryable again when connectivity returns. Keep the private Prometheus endpoint restricted to trusted Tailnet users and services. [Prometheus Helm values](../apps/base/monitoring/prometheus.yaml) · [Grafana datasources](../apps/base/monitoring/grafana/grafana.yaml)

| Signal | Source and path |
|---|---|
| Filesystem, CPU, memory, and network at the node | node-exporter on each node |
| Desired and current Kubernetes object state | kube-state-metrics |
| Container resource use and kubelet metrics | Prometheus connects to its node's LAN kubelet endpoint, verifies TLS with the site's Talos serving CA, and authenticates with its service account |
| Liveness checks | Kubelet probe counters are grouped by workload and shown as the share of successful probes over five minutes |
| PVC usage | The node-exporter sidecar publishes local allocated blocks and Vault usage through its textfile collector. Shared media claims can represent the same backing filesystem |
| Ingress and certificate status | The local Prometheus scrapes Traefik and cert-manager |
| Cluster reachability | Each cluster sends an independent Healthchecks.io heartbeat every minute |
| Cross-site reachability | Each cluster checks the remote node's API port over the routed LAN and reports its result to the shared Healthchecks.io check |
| GitOps failures | Flux notification-controller sends selected reconciliation errors to Pushover |

The liveness graph represents Kubernetes probe results. A workload without a liveness probe or running replica produces no results, and an error limited to ingress or DNS may be invisible to an in-cluster probe. Healthchecks.io can detect missed heartbeats independently when the affected site cannot run Prometheus or send alerts. The shared cross-site check measures the path between sites; read the individual cluster checks alongside it when isolating a failure. [Monitoring operations](../apps/base/monitoring/README.md) · [Flux notifications](../infrastructure/configs/notifications/README.md)

## Images and change boundaries

The PIA helper and Hermes utility image build in GitHub Actions and publish to GHCR. Both rebuild weekly to refresh OS packages. Their Deployments use pinned digests, so publishing a new tag alone does not roll the pods. Renovate proposes digest updates and Flux deploys a merged update. A separate retention workflow protects Git pins and live workloads. [Image builds, promotion, and cleanup](../images/README.md)

| Path | Meaning |
|---|---|
| [`clusters/`](../clusters/) | Flux bootstrap and top-level reconciliation stages |
| [`infrastructure/controllers/`](../infrastructure/controllers/) | Shared operators, charts, and CRDs |
| [`infrastructure/configs/`](../infrastructure/configs/) | Shared controller configuration and platform resources |
| [`infrastructure/overlays/`](../infrastructure/overlays/) | Site-specific platform resources |
| [`apps/base/`](../apps/base/) and [`apps/components/`](../apps/components/) | Reusable workload definitions and cross-app patches |
| [Home 1 apps](../apps/k8s-talos-1/) and [Home 2 apps](../apps/k8s-talos-2/) | Site app groups, overlays, and Flux ownership |
| [`Omni/`](../Omni/) | Talos machine classes, version templates, patches, and installation media |
| [`images/`](../images/) | Utility images and publishing policy |
