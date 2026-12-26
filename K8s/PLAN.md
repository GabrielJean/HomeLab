# Kubernetes Migration Plan: Multi-Home Single-Node Clusters with Talos Linux and Sidero Omni

## Table of Contents

- [Current Status & Implementation Checklist](#current-status--implementation-checklist)
- [Purpose](#purpose)
- [Current Environment Summary](#current-environment-summary)
- [Target Architecture](#target-architecture)
  - [Cluster Topology: Independent Single-Node Clusters](#cluster-topology-independent-single-node-clusters)
  - [Management Layer: Sidero Omni SaaS & omnictl](#management-layer-sidero-omni-saas--omnictl)
  - [Dashboard & Workload Visibility: Headlamp](#dashboard--workload-visibility-headlamp)
  - [Observability Architecture: Prometheus, Centralized Logs & Alerting](#observability-architecture-prometheus-centralized-logs--alerting)
  - [GitOps Engine: Flux CD](#gitops-engine-flux-cd)
  - [Operational Tooling Separation](#operational-tooling-separation)
- [Networking And Ingress](#networking-and-ingress)
  - [Omni Default CNI (Flannel) & Network Policies](#omni-default-cni-flannel--network-policies)
  - [Ingress Controller, TLS, and DNS Automation](#ingress-controller-tls-and-dns-automation)
- [Authentication And Authorization](#authentication-and-authorization)
- [Secrets Management](#secrets-management)
- [Storage And Backup](#storage-and-backup)
  - [Storage Architecture & Volume Providers](#storage-architecture--volume-providers)
  - [Backup Strategy & Disaster Recovery](#backup-strategy--disaster-recovery)
- [GitOps Repository Layout](#gitops-repository-layout)
- [Migration Sequence](#migration-sequence)
  - [Phase 0: Prerequisites & Omni Account Setup](#phase-0-prerequisites--omni-account-setup)
  - [Phase 1: Home 1 Cluster Bootstrap](#phase-1-home-1-cluster-bootstrap)
  - [Phase 2: Home 2 Cluster Bootstrap](#phase-2-home-2-cluster-bootstrap)
  - [Phase 3: Platform Ingress TLS & Disaster Recovery](#phase-3-platform-ingress-tls--disaster-recovery)
  - [Phase 4: Lower-Risk Application Migration](#phase-4-lower-risk-application-migration)
  - [Phase 5: Stateful & Media Workloads](#phase-5-stateful--media-workloads)
  - [Phase 6: Edge & Hardware-Bound Workloads](#phase-6-edge--hardware-bound-workloads)
  - [Phase 7: Observability Stack](#phase-7-observability-stack)
    - [Phase 7A: Prometheus, Grafana & Alerting](#phase-7a-prometheus-grafana--alerting)
    - [Phase 7B: Centralized Logging with Loki & Grafana Alloy](#phase-7b-centralized-logging-with-loki--grafana-alloy)
- [Stateful Application Data Migration Runbook](#stateful-application-data-migration-runbook)
- [Workloads Remaining Outside Kubernetes Initially](#workloads-remaining-outside-kubernetes-initially)
- [Validation And Exit Criteria](#validation-and-exit-criteria)
- [Confirmed Decisions & Remaining Implementation Choices](#confirmed-decisions--remaining-implementation-choices)

---

## Current Status & Implementation Checklist

> [!NOTE]
> **Active Branch**: `main`
> **Overall Progress**: **Phases 0–4 and 6 Complete** | **Phases 5 and 7A In Progress** | **Phase 7B Pending**
> This status reflects the project state recorded in this plan; update the checkboxes as implementation changes.

```mermaid
flowchart LR
    P0["Phase 0: Omni & GitOps<br/>(Complete)"] --> P1["Phase 1: talos-1 Core<br/>(Complete)"]
    P1 --> P2["Phase 2: talos-2 Core<br/>(Complete)"]
    P2 --> P3["Phase 3: TLS & Backups<br/>(Complete)"]
    P3 --> P4["Phase 4: Web Apps<br/>(Complete)"]
    P4 --> P5["Phase 5: Media & Storage<br/>(In Progress)"]
    P5 --> P6["Phase 6: Edge & Hardware<br/>(Complete)"]
    P6 --> P7A["Phase 7A: Metrics & Alerts<br/>(In Progress)"]
    P7A --> P7B["Phase 7B: Centralized Logs<br/>(Pending)"]
```

### Phase 0: Prerequisites & Automation — COMPLETE

- [x] **Omni SaaS Setup**: Provisioned account and established encrypted SideroLink tunnels.
- [x] **Administrative Tooling**: Configured `omnictl`, downloaded admin credentials, and verified WireGuard proxies.
- [x] **Dynamic Omni GitOps Pipeline**: Built `.github/workflows/omni-gitops.yml` with automated `omnictl` download, template validation, and no hardcoded secrets.
- [x] **Installation Media**: Generated declarative media presets (`Omni/media/talos-1.yaml`, `Omni/media/talos-2.yaml`) with QEMU guest agent extensions.
- [x] **Machine Classes & Auto-Labeling**: Configured Omni machine selectors for `pve-1` and `pve-2`.

### Phase 1: Home 1 Cluster Bootstrap (`k8s-talos-1`) — COMPLETE

- [x] **VM Provisioning**: Booted `talos-1` on Proxmox `pve-1` and registered via SideroLink.
- [x] **Cluster Template Sync**: Applied `Omni/clusters/k8s-talos-1.yaml` with single-node scheduling and Flannel native NetworkPolicies.
- [x] **Automated etcd Backups**: Scheduled daily S3 backups via Omni backup controller; retain snapshots according to the configured object-storage lifecycle policy.
- [x] **Inter-Site Networking**: Configured site-to-site static routes via the Tailscale router (`192.168.10.7`).
- [x] **Flux CD Bootstrap**: Deployed Flux CD toolkit reconciling from `clusters/k8s-talos-1`.
- [x] **Ingress & Gateway API**: Deployed Traefik with Gateway API CRDs and `traefik-gateway` listening on `hostPort: 80/443`.
- [x] **Persistent Storage**: Deployed Rancher Local Path Provisioner as the default StorageClass (`local-path`).
- [x] **Secrets Management**: Deployed External Secrets Operator connected to Azure Key Vault via Microsoft Entra Workload Identity Federation.
- [x] **Structured Authentication (OIDC)**: Applied `Omni/clusters/patches/oidc-azure-ad.yaml` to enable Microsoft Entra ID authentication on `kube-apiserver`.
- [x] **Control Plane RBAC**: Deployed `infrastructure/system-rbac/apiserver-kubelet.yaml` to authorize `apiserver-kubelet-client` for kubelet webhook authorization.
- [x] **Headlamp Dashboard**: Deployed Headlamp with Flux UI plugin, Gateway API routing (`headlamp.talos-1.gwebs.ca`), Entra ID OIDC SSO, and a static breakglass token secret.

### Phase 2: Home 2 Cluster Bootstrap (`k8s-talos-2`) — COMPLETE

- [x] **VM Provisioning**: Booted `talos-2` on Proxmox `pve-2` and registered via SideroLink.
- [x] **Cluster Template Sync**: Applied `Omni/clusters/k8s-talos-2.yaml` with single-node scheduling, Flannel NetworkPolicies, and daily etcd backups.
- [x] **Structured Authentication**: Synchronized the `KubeAuthenticationConfig` patch to the `k8s-talos-2` control plane.
- [x] **Control Plane RBAC**: Applied `ClusterRoleBinding/apiserver-kubelet-admin` on `k8s-talos-2`.
- [x] **Bootstrap Flux CD**: Installed Flux controllers on `k8s-talos-2` with `kubectl apply -k K8s/clusters/k8s-talos-2`.
- [x] **Reconcile Platform Infrastructure**: Reconciled Traefik, Local Path Storage, External Secrets Operator, and Headlamp on `k8s-talos-2`.
- [x] **Verify Headlamp SSO**: Tested Microsoft Entra ID sign-in on `https://headlamp.talos-2.gwebs.ca`.
- [x] **Multi-Cluster Federation in Headlamp**: Enabled cross-cluster management and OIDC token broadcasting using an ESO-templated kubeconfig without committing credentials to Git.

### Phase 3: Platform Ingress TLS & Disaster Recovery — COMPLETE

- [x] **cert-manager Deployment**: Deployed cert-manager via Flux with CRDs enabled.
- [x] **Azure DNS Credentials**: Configured Azure DNS credentials through External Secrets Operator.
- [x] **Let's Encrypt ClusterIssuers**: Deployed staging and production `ClusterIssuer` resources using Azure DNS DNS-01 for `gwebs.ca`.
- [x] **Wildcard TLS Certificates**: Deployed `*.talos-1.gwebs.ca` and `*.talos-2.gwebs.ca` certificates and attached them to each Traefik Gateway.
- [x] **VolSync Operator Deployment**: Deployed VolSync via Flux on both clusters.
- [x] **Cloud Storage Secrets**: Configured Azure Blob Storage (`gjtalossa`) and Restic credentials through ESO.
- [x] **Data Replication & Standby Verification**: Validated asynchronous PVC replication and offsite snapshots for the Termix workload.

### Phase 4: Lower-Risk Application Migration — COMPLETE

- [x] **Stirling-PDF**: Migrated PDF manipulation suite with Local Path PVC and TLS Gateway route on `k8s-talos-1`.
- [x] **FinGlass / StockBot**: Migrated financial tracking and alerting tools to `local-path` persistent storage.
- [x] **Discord Bots**: Migrated JokeBot and MusicBot as a multi-container deployment.
- [x] **Termix**: Migrated web-based SSH terminal with VolSync cross-cluster replication.
- [x] **Homepage**: Deployed unified multi-home dashboard statelessly on both clusters.
- [x] **UpSnap**: Deployed independent Wake-on-LAN instances with host networking and `NET_RAW` on both clusters.
- [x] **Azure DNS DDNS Updater**: Deployed a CronJob on `k8s-talos-1` to synchronize the residential WAN IP to Azure DNS records.

### Phase 5: Stateful & Media Workloads — IN PROGRESS

- [x] **VirtioFS Storage on talos-1**: Attached the Proxmox VirtioFS `Vault` mapping and mounted it at `/var/mnt/vault` through Talos `ExternalVolumeConfig`.
- [x] **In-Cluster Samba Service**: Deployed Samba on `k8s-talos-1`, mounting the VirtioFS volume and serving SMB on the node.
- [x] **Developer Stack**: Migrated Gitea with SQLite and the Hermes AI agent gateway with Local Path storage.
- [x] **Media Companion Stack (Part 1)**: Migrated the media request app, Prowlarr/Jackett, and FlareSolverr. The request app now runs [Seerr](apps/base/plexapps/overseerr/deployment.yaml) with the existing `overseerr` resource names and PVC.
- [x] **VPN & Download Stack**: Deployed Gluetun with qBittorrent and verified the kill switch and ZFS write path.
- [x] **Media Companion Stack (Part 2)**: Migrated Sonarr and Radarr and validated hardlinking between downloads and library datasets.
- [x] **Plex Media Server**: Configured NVIDIA extensions/GPU passthrough and mounted media storage through VirtioFS.
- [ ] **OneDrive Rclone Sync CronJob**: Deploy scheduled rclone sync mounting `vault-pv` at `/mnt/Vault/OneDrive`, with credentials managed by ESO.
- [x] **Gaming Servers (Zomboid & Satisfactory)**: Validated both servers and their data. Both workloads are declared in the `k8s-talos-1` app overlay with host ports, Local Path PVCs, and network policies. Zomboid declares zero replicas. Flux ignores Satisfactory's replica count for manual scaling.

### Phase 6: Edge & Hardware-Bound Workloads — COMPLETE

- [x] **Home Assistant**: Migrated to `k8s-talos-2` with host networking and USB Zigbee passthrough. [Operations](apps/base/homeassistant/README.md)

### Phase 7: Observability Stack — IN PROGRESS

- [x] **Phase 7A — Metrics and Dashboards**: Both cluster overlays include Prometheus with node-exporter and kube-state-metrics. Grafana on Home 1 queries both clusters.
- [ ] **Phase 7A — Workload Alerting**: Add Alertmanager, Prometheus alert rules, and Healthchecks.io heartbeats. Flux reconciliation error notifications already use Pushover.
- [ ] **Phase 7B — Centralized Logging**: Deploy Loki on `k8s-talos-1` and Grafana Alloy DaemonSets on both clusters.

---

## Purpose

Migrate suitable homelab Docker Compose workloads running across two physical homes to **Talos Linux Kubernetes**, centrally managed through **Sidero Omni SaaS**.

The architecture establishes **one independent single-node cluster in each home**, providing failure isolation and avoiding cross-WAN control-plane dependencies while maintaining a unified management and deployment model:

- **Sidero Omni SaaS** provides the management plane for Talos lifecycle, OS upgrades, Kubernetes version management, and secure remote SideroLink tunnels.
- **`omnictl`** provides administrative CLI access for machine registration, cluster templates, and credential provisioning.
- **`kubectl` and K9s** provide day-to-day Kubernetes management through Omni's secure proxy.
- **Headlamp** provides a user-friendly in-cluster Kubernetes dashboard for application monitoring, pod inspection, logs, and resource visibility.
- **Flux CD** reconciles declarative infrastructure and application manifests from this monorepo.
- **Ansible** configures Ubuntu VM baselines and remaining Docker Compose workloads. It also contains a playbook for standalone Tailscale router VMs.

---

## Current Environment Summary

- **Home 1 (`pve-1`)**: Primary VM infrastructure, including `Docker-1`, `DNS-1`, `Plex-1`, `Gaming-1`, and the native Proxmox ZFS storage pool.
- **Home 2 (`pve-2`)**: Secondary VM infrastructure, including `Docker-2` and `DNS-2`.
- **Inter-Site Networking**: The cluster configs deploy standalone Tailscale gateways on the Talos nodes. Omni also declares static routes through the Ubuntu router VMs.
- **Kubernetes Nodes**:
  - `k8s-talos-1`: node `192.168.10.15`, Home 1.
  - `k8s-talos-2`: node `192.168.15.15`, Home 2.
- **Application State**: Legacy workloads use host-local `/Apps/...` bind mounts.
- **Storage**:
  - Native Proxmox ZFS on `pve-1`.
  - VirtioFS shares the `Vault` mapping directly with `talos-1`, mounted at `/var/mnt/vault`.
  - In-cluster Samba on `k8s-talos-1` mounts the VirtioFS volume and serves SMB on node port 445.
- **Ingress & TLS**: Traefik Gateway API with Let's Encrypt DNS-01 challenges through Azure DNS.
- **Identity & Secrets**: Microsoft Entra ID provides identity; Azure Key Vault stores sensitive configuration.

---

## Target Architecture

### Cluster Topology: Independent Single-Node Clusters

A stretched Kubernetes cluster across residential WAN links would introduce etcd latency, quorum-loss, and split-brain risks. Instead, run **two independent single-node clusters**:

```text
               +-------------------------------------------+
               |             Sidero Omni (SaaS)            |
               |       https://omni.siderolabs.com         |
               +---------------------+---------------------+
                                     |
                         SideroLink WireGuard
                                     |
                +--------------------+--------------------+
                |                                         |
        +-------v-------------+                  +--------v------------+
        | Home 1 / pve-1      |                  | Home 2 / pve-2      |
        | k8s-talos-1          |                  | k8s-talos-2          |
        | 192.168.10.15        |                  | 192.168.15.15        |
        | Traefik, Flux,       |                  | Traefik, Flux,       |
        | Headlamp, apps,      |                  | Headlamp, apps,      |
        | central observability|                  | local services      |
        +----------+----------+                  +----------+----------+
                   ^                                        ^
                   |                                        |
                   +========== Tailscale site-to-site =====+
```

| Node | Cluster | Location | Role | Scheduling | Primary Workload Scope |
|---|---|---|---|---|---|
| `talos-1` | `k8s-talos-1` | Home 1 (`pve-1`) | Control plane | Workloads enabled | Web apps, developer tools, media, central observability |
| `talos-2` | `k8s-talos-2` | Home 2 (`pve-2`) | Control plane | Workloads enabled | Home services, secondary tooling, standby workloads |

Benefits:
1. **Failure isolation**: If either home loses power or internet, the other cluster continues running.
2. **Simple storage**: Local volumes avoid distributed-storage complexity and WAN locking.
3. **Efficient scheduling**: Control-plane nodes are schedulable, avoiding dedicated worker VMs in this small environment.
4. **Independent maintenance**: Either cluster can be rebooted or upgraded without taking down the other.

### Management Layer: Sidero Omni SaaS & omnictl

- Talos VMs boot using Omni-generated media configured with the Omni registration URL and secure token.
- Each machine establishes an outbound SideroLink WireGuard tunnel to Omni; Kubernetes and Talos API ports are not exposed publicly.
- Clusters are defined declaratively with Omni Cluster Templates.
- Single-node cluster templates enable workload scheduling on control-plane nodes.
- `omnictl cluster template sync -f ...` applies declarative specifications.
- `omnictl cluster upgrade ...` manages OS and Kubernetes upgrades.
- `omnictl kubeconfig -c <cluster>` generates a kubeconfig routed through the Omni proxy.
- `omnictl talosconfig` generates client configuration for Talos API operations.

### Dashboard & Workload Visibility: Headlamp

- Headlamp is deployed through Flux in each cluster.
- It is exposed through Gateway API hostnames such as `headlamp.talos-1.gwebs.ca` and `headlamp.talos-2.gwebs.ca`.
- Microsoft Entra ID OIDC protects the UI.
- RBAC limits users to authorized Kubernetes resources.
- Omni remains the tool for Talos machine lifecycle; Headlamp is for workload inspection; Flux remains the authoritative deployment mechanism.

### Observability Architecture: Prometheus, Centralized Logs & Alerting

Observability is designed around the small scale of the environment and the single-node failure model. The chosen metrics architecture is **self-hosted Prometheus**, not Azure Managed Prometheus, vmagent, or a remote-write pipeline.

Prometheus and Grafana are defined in [the monitoring manifests](apps/base/monitoring/). The topology below includes the planned Alertmanager, Healthchecks.io, Loki, and Alloy rollout.

#### Metrics and alerting topology

- Run **one Prometheus per home** so collection continues independently during link outages.
- Grafana queries Home 1 locally and Home 2 through the Tailscale Kubernetes operators. Restrict tailnet access to prometheus-talos-2 on TCP 9090 to trusted clients. The API has no separate login.
- Deploy `node-exporter` and `kube-state-metrics` on both clusters.
- Scrape kubelet/cAdvisor and selected application endpoints, including Traefik, cert-manager, and VolSync, after verifying endpoint reachability and authentication.
- Add a stable `cluster` label to every target: `k8s-talos-1` or `k8s-talos-2`.
- Start with a 60-second scrape interval and tune only after observing real ingestion and resource use.
- Begin with 30 days of local Prometheus retention on a persistent `local-path` PVC.
- Run Grafana and a separate Alertmanager instance on `k8s-talos-1`.
- Store Prometheus scrape configuration, rule files, Alertmanager configuration, Grafana datasources, dashboards, and routing resources declaratively in Git.
- Use the Healthchecks.io external heartbeat mechanism for out-of-band node and cross-site failure detection.

```mermaid
flowchart TD
    subgraph Home1["Home 1 — k8s-talos-1"]
        N1["node-exporter + kube-state-metrics"]
        P["Prometheus<br/>30-day local retention"]
        A["Alertmanager"]
        G["Grafana"]
        L["Loki (Phase 7B)"]
        N1 --> P
        P --> A
        P --> G
        G --> L
    end

    subgraph Home2["Home 2 — k8s-talos-2"]
        P2["Home 2 Prometheus"]
        N2["node-exporter + kube-state-metrics"]
    end

    N2 --> P2
    P2 -- "Queries via Tailscale" --> G
    P -- "Alert notifications" --> A
    A -- "Pushover" --> PUSH["Pushover"]
    H1["Healthchecks.io"] --> PUSH
    C1["Heartbeat CronJob<br/>on each cluster"] --> H1
```

#### Prometheus and Alertmanager responsibilities

- **Prometheus** scrapes metrics, stores time series, evaluates alert rules, and exposes PromQL.
- **Alertmanager** groups, deduplicates, silences, and routes alerts from Prometheus to Pushover.
- **Grafana** provides dashboards and metric/log exploration. Grafana's built-in alerting is not the primary alert evaluator in this design.
- **Healthchecks.io** is the external watcher for failures that would also take down the local monitoring stack.

#### Single-node failure model and limitations

- Prometheus, Grafana, and Alertmanager on `k8s-talos-1` are unavailable if Home 1 or its cluster is down.
- Healthchecks.io heartbeat checks continue to detect missed cluster heartbeats without relying on either local monitoring stack.
- The Home 2 heartbeat job also checks cross-site reachability to Home 1, so a Tailscale site-to-site failure can be detected independently of Prometheus.
- During a link outage Home 2 retains its own history. Grafana can query it again when connectivity returns.
- Back up the Prometheus PVC where practical, and size its storage based on observed ingestion and retention requirements.
- Omni's SideroLink connection status is supplementary operational information. Do not assume it automatically sends Pushover notifications unless a separate integration is explicitly configured.

#### Cost and resource profile

- Prometheus, Alertmanager, and Grafana OSS are self-hosted software; this design does not incur Azure Monitor metrics-ingestion charges.
- There is no per-sample Azure ingestion bill in this architecture.
- Local CPU, RAM, disk, electricity, and backup capacity remain the relevant costs.
- Plan an initial combined budget of roughly 1–2 GiB RAM for local Prometheus, Grafana, Alertmanager, and related monitoring components on `talos-1`; validate with actual usage before enforcing resource limits.
- Do not deploy VictoriaMetrics, vmagent, Azure Monitor Workspace, a remote-write pipeline, or Prometheus Operator solely for the initial implementation.

#### Centralized logging

- Deploy single-binary Grafana Loki on `k8s-talos-1`.
- Deploy Grafana Alloy as a DaemonSet on both clusters to collect container logs from `/var/log/pods`.
- Enrich logs with `cluster`, `namespace`, `pod`, `container`, and stream labels.
- Send Home 2 logs to Loki on Home 1 over Tailscale.
- Start with 14–30 days of log retention and a persistent local volume.
- Grafana uses Prometheus for metrics and Loki for logs.

### GitOps Engine: Flux CD

Flux runs inside each cluster and continuously reconciles desired state from the Git repository:

- One monorepo shares common infrastructure and application definitions.
- Each cluster has its own root `Kustomization` and overlay.
- Cluster-specific storage, replicas, node selectors, and environment settings remain in overlays.
- Renovate can propose Helm chart and image updates.
- GitHub Actions validates YAML/Kustomize changes before merge.

Bootstrap ordering:
1. Apply the Flux namespace, CRDs, and controllers.
2. Apply cluster root GitOps resources once the CRDs are registered.
3. After bootstrap, make desired-state changes through Git rather than manual UI edits.

Use server-side apply where required by CRD ownership, validate chart values against their upstream schema, and keep control-plane schedulability declarative in Omni/Talos configuration.

### Operational Tooling Separation

| Tool / Layer | Responsibility | Interface |
|---|---|---|
| **Sidero Omni** | Talos provisioning, machine state, OS and Kubernetes upgrades | Omni SaaS UI / `omnictl` |
| **Flux CD** | Declarative reconciliation of infrastructure, observability, and apps | Git commits / PRs |
| **Headlamp** | Live Kubernetes workload inspection and diagnostics | `headlamp.<cluster>.gwebs.ca` |
| **Prometheus** | Metrics scraping, time-series storage, PromQL, alert-rule evaluation | `prometheus.monitoring.svc:9090` |
| **Alertmanager** | Alert grouping, deduplication, silencing, and Pushover routing | `alertmanager.monitoring.svc:9093` |
| **Grafana** | Metrics and logs dashboards / exploration | `grafana.talos-1.gwebs.ca` |
| **Grafana Alloy** | Kubernetes container log collection | DaemonSet on both clusters |
| **Grafana Loki** | Centralized log storage and LogQL query engine | `loki.monitoring.svc:3100` |
| **Healthchecks.io** | Out-of-band dead-man's switch and site-to-site heartbeat checks | External service / Pushover |
| **Pushover** | Mobile and desktop alert delivery | Pushover app |
| **Ansible** | Proxmox host layer, PBS jobs, and Tailscale routing | SSH / playbooks |

---

## Networking And Ingress

### Omni Default CNI (Flannel) & Network Policies

The clusters use the Talos/Omni default Flannel CNI with native NetworkPolicy enforcement enabled:

- Flannel provides lightweight pod networking without a heavier eBPF CNI stack.
- Standard `kube-proxy` remains enabled.
- Each cluster is single-node, so pod-to-pod traffic is host-local.
- Native NetworkPolicies enforce both ingress and egress restrictions.
- Restrict workloads from reaching private LAN infrastructure unless explicitly required.
- Allow only necessary DNS, HTTPS, and application-specific egress.
- Use explicit namespace security labels where privileged or host-level access is required.

Example egress policy pattern (adjust DNS selectors and CIDR exclusions to the actual cluster networks before applying):

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: isolate-from-lan
  namespace: default
spec:
  podSelector:
    matchLabels:
      security: restricted-egress
  policyTypes:
    - Egress
  egress:
    - to:
        - namespaceSelector: {}
          podSelector:
            matchLabels:
              k8s-app: kube-dns
      ports:
        - protocol: UDP
          port: 53
        - protocol: TCP
          port: 53
    - to:
        - ipBlock:
            cidr: 0.0.0.0/0
            except:
              - 192.168.0.0/16
              - 10.0.0.0/8
              - 172.16.0.0/12
      ports:
        - protocol: TCP
          port: 443
        - protocol: TCP
          port: 80
```

### Ingress Controller, TLS, and DNS Automation

Traffic enters each cluster on its fixed node IP and is routed by Traefik:

- Traefik is deployed using the official Helm chart through Flux.
- Traefik binds ports `80` and `443` using `hostPort`.
- Gateway API (`GatewayClass`, `Gateway`, `HTTPRoute`) is the primary routing standard.
- cert-manager obtains wildcard certificates through Let's Encrypt DNS-01 challenges using Azure DNS.
- `external-dns` may be used later for DNS synchronization if required.

Hostname separation is strict:

- Home 1: `<app>.talos-1.gwebs.ca`
- Home 2: `<app>.talos-2.gwebs.ca`

Shared routes use the local cluster's hostname through Flux `CLUSTER_DOMAIN` substitution. `CLUSTER_NAME` identifies the cluster in kubeconfig contexts, metrics, and notifications.

Wildcard certificates:
- `k8s-talos-1`: `*.talos-1.gwebs.ca`
- `k8s-talos-2`: `*.talos-2.gwebs.ca`

The certificates are stored in the Traefik namespace and attached to each cluster's `traefik-gateway` HTTPS listener.

---

## Authentication And Authorization

### Omni Control Plane Access

- Protect Omni SaaS with MFA and single sign-on.
- Store the `omnictl` API token securely outside Git.

### Kubernetes API Access

- Generate kubeconfig with `omnictl kubeconfig -c <cluster>`.
- Route API access through Omni's SideroLink proxy; do not expose Kubernetes API ports publicly.
- Use Microsoft Entra ID OIDC authentication. The current [administrator binding](infrastructure/configs/headlamp/oidc-rbac.yaml) grants access to the user supplied through `OIDC_ADMIN_EMAIL`.
- Group-based Kubernetes RBAC remains a planned option.

### Headlamp and Grafana Access

- Expose Headlamp separately on each cluster through Gateway API and wildcard TLS.
- Protect Headlamp and Grafana with Microsoft Entra ID OIDC.
- Grafana assigns new users `Viewer` by default and keeps organization roles managed in Grafana. [Grafana Helm values](apps/base/monitoring/grafana/grafana.yaml)

---

## Secrets Management

Use Azure Key Vault as the runtime secret source of truth:

1. **Azure Key Vault** stores application passwords, API tokens, database credentials, OAuth credentials, Pushover credentials, and Healthchecks.io ping URLs/UUIDs.
2. **External Secrets Operator (ESO)** runs in both clusters and synchronizes secrets into Kubernetes `Secret` resources.
3. **Entra Workload Identity** lets ESO exchange service-account tokens for Azure access. Each cluster has its own issuer and federated credential.
4. Keep recovery material such as Talos credentials and breakglass access in private storage outside Git.

Never commit plaintext credentials, Pushover tokens, Healthchecks.io ping UUIDs, Entra client secrets, or Restic passwords.

---

## Storage And Backup

### Storage Architecture & Volume Providers

| Storage Type | Purpose | Implementation |
|---|---|---|
| Node-local PVCs | Databases, app configs, SQLite, monitoring data | Rancher Local Path Provisioner (`local-path`) |
| Native host ZFS | Media, Lightroom, downloads, bulk files | Proxmox ZFS shared to `talos-1` through VirtioFS |
| Volume replication | Offsite and cross-cluster PVC copies | VolSync with Restic |
| LAN SMB | Desktop and client file access | In-cluster Samba on `k8s-talos-1` |
| VM backups | Recovery of Talos VMs | Proxmox Backup Server |
| Offsite archives | Encrypted recovery data | Azure Blob Storage (`gjtalossa`) |

### Native Proxmox ZFS & VirtioFS Integration on `talos-1`

- Proxmox ZFS pool resides on `pve-1`.
- Directory mapping `Vault` points to `/mnt/Vault`.
- VirtioFS shares the mapping with `talos-1`; Talos mounts it at `/var/mnt/vault`.
- Kubernetes exposes the dataset through `vault-storage` PVs and PVCs.
- Media workloads use claims backed by the shared media path for downloads, libraries, and Plex.
- Samba binds `samba-vault-pvc` to `vault-pv` and exports the relevant folders to LAN clients.

Benefits:
1. POSIX filesystem semantics support atomic hardlinks between download and media library paths.
2. VirtioFS avoids routing bulk data through a separate SMB VM.
3. Samba runs as a GitOps-managed workload rather than a dedicated Ubuntu VM.
4. The stack uses standard PV/PVC resources rather than requiring an additional SMB CSI driver.

### Backup Strategy & Disaster Recovery

1. **Talos and etcd state**: Omni-managed etcd snapshots with suitable object-storage retention.
2. **Proxmox Backup Server**: Nightly image-level backups of both Talos VMs.
3. **Application state**: VolSync with Restic for important PVCs, uploading encrypted repositories to Azure Blob Storage and optionally replicating to warm-standby PVCs.
4. **GitOps desired state**: Flux manifests are the source of truth for rebuilding cluster configuration and applications.
5. **Monitoring state**: Back up the Prometheus PVC and Grafana configuration/dashboard state where practical. Rebuildable configuration should remain in Git.

For Local Path volumes, VolSync uses `copyMethod: Direct` where configured so the data mover accesses the PVC without requiring a CSI snapshot driver. Store Azure credentials and the Restic repository password in Key Vault and synchronize them via ESO.

---

## GitOps Repository Layout

The following shows the checked-in layout for shared infrastructure, per-cluster entrypoints, and monitoring.

```text
K8s/
├── clusters/
│   ├── k8s-talos-1/
│   │   ├── flux-system/
│   │   ├── infra-controllers.yaml
│   │   ├── infra-configs.yaml
│   │   ├── apps.yaml
│   │   └── kustomization.yaml
│   └── k8s-talos-2/
│       ├── flux-system/
│       ├── infra-controllers.yaml
│       ├── infra-configs.yaml
│       ├── apps.yaml
│       └── kustomization.yaml
├── infrastructure/
│   ├── controllers/
│   │   ├── cert-manager/
│   │   ├── external-secrets/
│   │   ├── gateway-api/
│   │   ├── local-path/
│   │   ├── metrics-server/
│   │   ├── tailscale/
│   │   ├── traefik/
│   │   └── volsync/
│   ├── configs/
│   │   ├── cert-manager/
│   │   ├── external-secrets/
│   │   ├── headlamp/
│   │   ├── notifications/
│   │   ├── priority-classes/
│   │   ├── system-rbac/
│   │   ├── tailscale/
│   │   └── traefik/
│   └── overlays/
│       ├── k8s-talos-1/
│       │   ├── samba/
│       │   └── storage-vault/
│       └── k8s-talos-2/
├── apps/
│   ├── base/
│   │   └── monitoring/
│   │       ├── prometheus.yaml
│   │       ├── grafana/
│   │       ├── k8s-talos-1/
│   │       └── k8s-talos-2/
│   ├── k8s-talos-1/
│   └── k8s-talos-2/
└── Omni/
    ├── classes/
    ├── clusters/
    │   └── patches/
    └── media/
```

Implementation notes:
- The shared Prometheus Helm release enables `node-exporter` and `kube-state-metrics`. Both cluster app overlays include that release and a cluster-specific kubelet CA.
- The Home 1 monitoring overlay adds Grafana. The Home 2 overlay exposes its Prometheus to Grafana through a Tailscale service.
- Planned work includes Alertmanager and Loki in Home 1, plus Healthchecks.io heartbeat CronJobs and Grafana Alloy in both clusters.
- Do not introduce Prometheus Operator solely to manage this initial single-Prometheus setup; use declarative ConfigMaps/Secrets and standard Deployments/Services.

---

## Migration Sequence

### Phase 0: Prerequisites & Omni Account Setup

1. Access the Sidero Omni SaaS account and authenticate `omnictl`.
2. Reserve static IP addresses:
   - `talos-1`: `192.168.10.15`
   - `talos-2`: `192.168.15.15`
3. Verify Pod and Service CIDRs do not conflict with residential LANs or Tailscale networks.
4. Initialize the `K8s/` repository layout and Omni template specifications.
5. Store bootstrap and recovery credentials securely.

### Phase 1: Home 1 Cluster Bootstrap

1. Provision VM `talos-1` on `pve-1` and boot from Omni Talos media.
2. Register `talos-1` in Omni.
3. Apply `K8s/Omni/clusters/k8s-talos-1.yaml` with schedulable control plane and native NetworkPolicies.
4. Fetch kubeconfig with `omnictl kubeconfig -c k8s-talos-1`.
5. Verify `kubectl get nodes` reports the node as `Ready`.
6. Bootstrap Flux.
7. Deploy Traefik, Local Path Provisioner, cert-manager, ESO, and Headlamp.

### Phase 2: Home 2 Cluster Bootstrap

1. Provision VM `talos-2` on `pve-2` and register it in Omni.
2. Apply `K8s/Omni/clusters/k8s-talos-2.yaml`.
3. Bootstrap Flux on `k8s-talos-2`.
4. Reconcile Traefik, storage, cert-manager, ESO, and Headlamp.
5. Verify Entra ID authentication and cluster context switching.
6. Verify inter-site Tailscale routes in both directions.

### Phase 3: Platform Ingress TLS & Disaster Recovery

1. Deploy cert-manager with CRDs.
2. Synchronize Azure DNS credentials from Key Vault through ESO.
3. Create staging and production `ClusterIssuer` resources using DNS-01.
4. Issue wildcard certificates for each cluster and bind them to the Traefik Gateway HTTPS listener.
5. Deploy VolSync on both clusters.
6. Synchronize Azure Blob and Restic credentials through ESO.
7. Create `ReplicationSource` and `ReplicationDestination` resources for selected stateful workloads.
8. Test snapshot upload and restoration to the secondary cluster.

### Phase 4: Lower-Risk Application Migration

Migrate stateless and lower-risk services such as Stirling-PDF, FinGlass, StockBot, Discord bots, Termix, Homepage, UpSnap, and the Azure DNS DDNS updater:

1. Create Kubernetes manifests/HelmReleases under `apps/`.
2. Configure Gateway API `HTTPRoute` resources with the local cluster hostname.
3. Validate startup, health probes, and persistent volumes.
4. Perform DNS cutover in AdGuard Home / Azure DNS.
5. Decommission the corresponding Docker Compose service from Ansible playbooks after validation.

### Phase 5: Stateful & Media Workloads

Migrate stateful services and media workloads onto `k8s-talos-1`:

- **VirtioFS**: Enable Proxmox NUMA/shared memory as required, attach the `Vault` directory mapping, apply Talos `ExternalVolumeConfig`, and expose it with PV/PVC resources.
- **Developer Stack**: Gitea with SQLite and Hermes AI gateway on `local-path`.
- **Media Companions**: Seerr, Prowlarr/Jackett, FlareSolverr, Sonarr, and Radarr.
- **VPN & Downloads**: Gluetun with qBittorrent sidecar, mounted to the media dataset and protected by a verified kill switch.
- **Plex**: NVIDIA system extensions, GPU passthrough, media mount, and NVENC validation.
- **Samba**: Serve SMB shares from the in-cluster Samba workload using `vault-pv`.
- **OneDrive Sync**: Scheduled rclone CronJob with OAuth credentials in Key Vault.
- **Gaming Servers**: Project Zomboid and Satisfactory have workload manifests on `k8s-talos-1`. Keep Zomboid at zero replicas until enabled and manage Satisfactory's runtime replica count manually.

Validate ownership and permissions for the media UID/GID (`950:950`) and the OneDrive UID/GID (`1000:1000`) against the host datasets.

### Phase 6: Edge & Hardware-Bound Workloads

The Home 2 overlay deploys Home Assistant with host networking and direct access to the passed-through Zigbee coordinator. The [operations guide](apps/base/homeassistant/README.md) covers the device path, PVC, and Docker rollback.

### Phase 7: Observability Stack

Phase 7 is split into two stages:

1. **Phase 7A**: Metrics, dashboards, alert rules, Pushover routing, and out-of-band liveness checks.
2. **Phase 7B**: Centralized Loki log storage and Grafana Alloy log collection from both clusters.

---

### Phase 7A: Prometheus, Grafana & Alerting (Priority 1)

#### 7A.1: Deploy Metrics Exporters on Both Clusters

1. Deploy `node-exporter` as a DaemonSet on `k8s-talos-1` and `k8s-talos-2` to expose host CPU, memory, filesystem, and network metrics.
2. Deploy `kube-state-metrics` on both clusters to expose Kubernetes object state and workload health.
3. Scrape kubelet/cAdvisor metrics for container CPU and memory usage. Confirm kubelet endpoint TLS and authorization requirements before enabling the scrape.
4. Enable metrics endpoints for Traefik, cert-manager, and VolSync where supported and where exposing the endpoint is appropriate.
5. Keep exporters private to the cluster/LAN/Tailscale network. Do not expose metrics ports through public Gateway routes.

#### 7A.2: Deploy Prometheus in each home

1. Deploy the shared Flux HelmRelease in `apps/base/monitoring` with a 12 GiB PVC and 8 GB retention cap per home. Refresh the public CA in each overlay’s `kubelet-ca.yaml` when Talos rotates the kubelet CA. Verify the new CA against the node before trusting it.
2. Use a persistent `local-path` PVC for the TSDB.
3. Start with **30 days of retention**. Set retention by time and size so the disk cannot be consumed without bound.
4. Start with a **60-second scrape interval**. Adjust after measuring ingestion rate, CPU, RAM, and disk use.
5. Configure scrape jobs for:
   - `node-exporter` on both clusters.
   - `kube-state-metrics` on both clusters.
   - kubelet/cAdvisor on both clusters, after validating secure access.
   - Traefik metrics on each cluster.
   - cert-manager and VolSync metrics where enabled.
   - Optional blackbox/TCP probes for cross-site connectivity.
6. Add a stable `cluster` label to every target:
   - `cluster="k8s-talos-1"`
   - `cluster="k8s-talos-2"`
7. Use DNS/service discovery for local endpoints where practical. For cross-cluster endpoints, use stable node/service addresses that are reachable only through the Tailscale site-to-site network.
8. Verify that Prometheus can reach every target from its local cluster before finalizing scrape configuration.
9. Do not use remote write to Azure Monitor Workspace. Do not deploy vmagent.

#### 7A.3: Deploy Grafana and Alertmanager on `k8s-talos-1`

1. Deploy Grafana through Flux and persist its state where needed. Prefer declarative provisioning for datasources, dashboards, and core settings.
2. Expose Grafana at `https://grafana.talos-1.gwebs.ca` through Traefik Gateway API and the existing wildcard TLS certificate.
3. Configure Microsoft Entra ID OIDC. Grafana gives new users the `Viewer` role and preserves organization roles assigned locally.
4. Provision Prometheus as the default Grafana datasource:
   - URL: `http://prometheus.monitoring.svc:9090`
5. Deploy a separate Alertmanager instance alongside Prometheus. Configure Prometheus to send alerts to Alertmanager at its in-cluster service endpoint.
6. Configure Alertmanager Pushover receiver settings using ESO-synchronized credentials from Key Vault (`pushover-token`, `pushover-user-key`).
7. Route Critical alerts as Pushover Emergency priority (`priority: 2`) where appropriate. Use normal priority (`priority: 0`) for warnings.
8. Keep the Alertmanager configuration and routing tree in Git, with credentials supplied through Kubernetes Secrets.

#### 7A.4: Healthchecks.io Out-of-Band Dead-Man's Switch

1. Create separate Healthchecks.io checks for:
   - `k8s-talos-1` cluster heartbeat.
   - `k8s-talos-2` cluster heartbeat.
2. Deploy a lightweight CronJob in each cluster to ping its corresponding check every minute.
3. Configure the external check's grace period to tolerate brief scheduling or WAN delays (initial target: 2–3 minutes; tune after observing normal behavior).
4. Configure Healthchecks.io to send Pushover notifications when a heartbeat is missed.
5. Store ping UUIDs or full ping URLs in Azure Key Vault and sync them through ESO. Never put ping URLs in Git.
6. This out-of-band mechanism is required because Prometheus, Grafana, and Alertmanager on `k8s-talos-1` cannot report their own host's outage.

#### 7A.5: Tailscale Site-to-Site Monitoring

1. On `k8s-talos-1`, test reachability to `192.168.15.15` through the site-to-site tunnel.
2. On `k8s-talos-2`, test reachability to `192.168.10.15` through the tunnel.
3. Ping the corresponding Healthchecks.io site-to-site check only when the connectivity test succeeds.
4. Configure the external checks to notify Pushover when cross-site heartbeats stop.
5. Optionally add an in-cluster blackbox exporter or equivalent Prometheus probe for reachability and latency dashboards.
6. Monitor the Tailscale gateway workload's readiness, restart count, CPU, and memory where metrics are available.
7. Omni SideroLink status is supplementary; it is not a substitute for the explicit LAN site-to-site heartbeat checks.

#### 7A.6: Initial Prometheus Alert Rules

Store alert rules declaratively in Git. Tune thresholds after collecting baseline data.

| Category | Alert | Initial condition / signal | Severity |
|---|---|---|---|
| Cluster | `TargetDown` | Required scrape target remains unavailable for 5 minutes | Critical |
| Node | `NodeMemoryPressure` | Available memory remains below 15% for 15 minutes | Warning |
| Node | `NodeDiskSpaceFillingFast` | Filesystem forecast indicates exhaustion within 24 hours | Critical |
| Node | `NodeFilesystemLow` | Relevant filesystem free space below 15% | Warning |
| Workload | `PodCrashLooping` | Container restart increase exceeds 3 over 10 minutes | Critical |
| Workload | `PodNotReady` | Expected workload remains unavailable for 10 minutes | Warning |
| Workload | `PodOOMKilled` | Container's last termination reason is OOMKilled | Warning |
| Workload | `JobFailed` | A monitored Kubernetes Job fails | Warning |
| Storage | `PersistentVolumeFillingFast` | PVC usage exceeds 85% or projected capacity is exhausted | Warning / Critical |
| Storage | `VolSyncReplicationFailed` | Replication/backup has not succeeded within the expected window | Critical |
| Storage | `VirtioFSMountDown` | Required VirtioFS mount or corresponding application check is absent | Critical |
| Ingress | `TraefikHigh5xxErrorRate` | 5xx response ratio exceeds the agreed threshold for 5 minutes | Critical |
| TLS | `CertExpiringSoon` | Certificate expires in less than 14 days | Warning |
| Network | `TailscaleSiteToSiteDown` | Cross-site probe fails for 3 minutes | Critical |
| Network | `TailscaleSiteToSiteHighLatency` | Round-trip time exceeds the chosen threshold for 10 minutes | Warning |

Implementation guidance:
- Confirm exact metric names and label dimensions from the deployed exporter versions before committing PromQL rules.
- Avoid alert expressions that assume a metric exists before the corresponding exporter is enabled.
- Use `for` durations to reduce noise from transient restarts or scrape failures.
- Keep Healthchecks.io as the authoritative out-of-band signal for complete cluster/node failure.

#### 7A.7: Initial Grafana Dashboard Catalog

Provision dashboards with a top-level `$cluster` variable:

- Multi-Cluster Overview and Resource Headroom.
- Kubernetes Workloads and Pod Health.
- Node Exporter hardware, disks, and network.
- Persistent Volumes and ZFS Storage Capacity.
- Traefik Ingress traffic, latencies, and HTTP error codes.
- Tailscale Site-to-Site VPN reachability and latency.
- Prometheus self-monitoring: scrape health, TSDB size, ingestion rate, and retention headroom.

#### 7A.8: End-to-End Metrics and Alert Testing

1. Verify Prometheus scrapes every intended target in both clusters.
2. Run PromQL queries for node, pod, PVC, Traefik, and certificate metrics.
3. Confirm the `cluster` label allows filtering each site independently.
4. Trigger a temporary test alert and verify Prometheus → Alertmanager → Pushover delivery.
5. Verify alert grouping, repeat interval, resolved notifications, and silence behavior.
6. Stop or disable a test heartbeat job and verify Healthchecks.io sends the expected external notification.
7. Test the cross-site check by temporarily blocking the test destination port or otherwise safely simulating tunnel failure.
8. Simulate a Home 2 exporter outage and verify the local Prometheus target alert.
9. Review Prometheus disk and memory use after a representative collection period; adjust scrape intervals, retention, and resource requests based on actual measurements.

---

### Phase 7B: Centralized Logging with Loki & Grafana Alloy (Priority 2)

> **Collector choice:** Use Grafana Alloy, not Promtail. Promtail reached end of life on March 2, 2026.

#### 7B.1: Deploy Single-Binary Grafana Loki

1. Deploy Loki in single-binary mode on `k8s-talos-1`, for example under `infrastructure/overlays/k8s-talos-1/loki/`.
2. Back Loki with a persistent `local-path` PVC.
3. Configure TSDB indexing and compaction as required by the selected Loki release.
4. Start with 14–30 days of retention and set a disk/retention limit appropriate to the available storage.
5. Keep Loki's push and query endpoints private; do not publish its ingestion port through public ingress.

#### 7B.2: Deploy Grafana Alloy on Both Clusters

1. Deploy Grafana Alloy as a DaemonSet on `k8s-talos-1` and `k8s-talos-2`.
2. Mount the required host log directory read-only (initial target: `/var/log/pods`) and any additional runtime log path required by Talos' current layout.
3. Configure Kubernetes metadata enrichment for `cluster`, `namespace`, `pod`, `container`, and stream.
4. Apply the minimum Pod Security Admission and hostPath permissions required for log collection; do not grant broad privilege unless the selected collection method requires it.
5. Persist Alloy positions/state if required by the chosen source component and restart behavior.

#### 7B.3: Cross-Cluster Log Transport

1. Configure the Home 1 Alloy DaemonSet to push to the local Loki service.
2. Configure the Home 2 Alloy DaemonSet to push to Loki on Home 1 over the Tailscale site-to-site network.
3. Restrict Loki ingestion to the cluster/LAN/Tailscale network.
4. Validate retry and queue behavior during temporary network interruption; do not assume that log delivery during extended outages is lossless without explicitly configuring and sizing the queue.

#### 7B.4: Grafana Loki Integration and LogQL

1. Provision Loki as a Grafana datasource.
2. Add a Loki Log Explorer dashboard.
3. Provide useful label filters for cluster, namespace, pod, container, and stream.
4. Add selected LogQL alert rules only where the signal is actionable and low-noise.
5. Keep labels bounded; do not use unbounded values such as request IDs or arbitrary user identifiers as Loki labels.

#### 7B.5: Log Ingestion Validation

1. Verify log delivery from workloads on `k8s-talos-1`.
2. Verify log delivery from workloads on `k8s-talos-2`.
3. Confirm correct cluster and Kubernetes metadata labels.
4. Simulate a short Tailscale interruption and verify Alloy resumes shipping after connectivity returns.
5. Confirm Loki compaction and retention remove expired data.
6. Verify Grafana can query Prometheus and Loki side by side.

---

## Stateful Application Data Migration Runbook

When migrating stateful workloads from Docker Compose VMs to Kubernetes Local Path PVCs, prefer direct LAN streaming rather than routing large data transfers through the Kubernetes API proxy.

### Why LAN Direct Streaming?

1. Preserves SQLite databases, configuration files, blobs, and application state as files.
2. Avoids large `kubectl cp` or `kubectl exec` streams through remote API proxies.
3. Uses the local LAN between Docker VMs and Talos nodes for high-throughput transfer.

### End-to-End Migration Procedure

#### Step 1: Quiesce the Source Container

```bash
sudo docker stop <app_name>
sudo docker update --restart=no <app_name>
```

#### Step 2: Archive and Expose Over LAN

```bash
sudo rm -f /tmp/<app_name>_backup.tar
sudo tar -C /Apps/<App_Folder> -cf /tmp/<app_name>_backup.tar .
sudo chmod 644 /tmp/<app_name>_backup.tar
nohup python3 -m http.server 9999 --directory /tmp > /tmp/http.log 2>&1 &
ss -tulpn | grep 9999
```

#### Step 3: Deploy the PVC and Scale the Workload to Zero

```bash
kubectl apply -k K8s/apps/base/<app_name>
kubectl scale deploy/<app_name> --replicas=0 -n <app_name>
```

#### Step 4: Launch an Ephemeral Transfer Pod

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: <app_name>-transfer
  namespace: <app_name>
spec:
  securityContext:
    fsGroup: 1000
  containers:
    - name: transfer
      image: <app_image>
      command: ["sh", "-c", "sleep 3600"]
      volumeMounts:
        - name: data
          mountPath: /data
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: <app_name>-data
```

Wait for the pod to become ready before transferring data.

#### Step 5: Stream and Extract Over the Local LAN

```bash
kubectl exec -n <app_name> <app_name>-transfer -- sh -c "find /data -mindepth 1 -delete"
kubectl exec -n <app_name> <app_name>-transfer -- sh -c \
  "curl -fsS http://<DOCKER_VM_IP>:9999/<app_name>_backup.tar | tar -C /data -xpf -"
kubectl exec -n <app_name> <app_name>-transfer -- du -sh /data
```

Verify transfer integrity and extracted files before starting the workload.

#### Step 6: Fix Permissions and Configuration

Update hostnames and URLs that refer to the old Docker VM, then set the expected UID/GID:

```bash
kubectl exec -n <app_name> <app_name>-transfer -- \
  chown -R 1000:1000 /data
```

Use the UID/GID required by the specific workload, not a blanket value where it does not apply.

#### Step 7: Clean Up and Start the Workload

```bash
kubectl delete pod <app_name>-transfer -n <app_name> --now
ssh <user>@<DOCKER_VM_IP> \
  'sudo pkill -f "python3 -m http.server 9999" || true; sudo rm -f /tmp/<app_name>_backup.tar'
kubectl scale deploy/<app_name> --replicas=1 -n <app_name>
kubectl logs -n <app_name> deploy/<app_name> -f
```

Verify application health and access through the new cluster hostname.

#### Step 8: GitOps Decommissioning

1. Move the legacy Docker Compose folder into the archive.
2. Remove the old container from the relevant Ansible playbook.
3. Update Homepage bookmarks and service URLs.
4. Keep a verified backup until the Kubernetes workload has passed its acceptance checks.

---

## Workloads Remaining Outside Kubernetes Initially

- **AdGuard Home (`DNS-1` and `DNS-2`)**: Keep DNS/DHCP independent of Kubernetes maintenance.
- **Proxmox infrastructure services**: Continue managing hypervisor-level services through Proxmox and Ansible.

---

## Validation And Exit Criteria

A phase is complete only after its changes are reconciled by Flux and the relevant operational checks pass.

1. **Omni Management**
   - Both machines register cleanly with Omni through SideroLink.
   - `omnictl` generates valid kubeconfigs and applies cluster templates.
2. **Cluster Autonomy**
   - Severing the Tailscale link does not stop local workloads in either cluster.
3. **GitOps & Reconciliation**
   - Changes to either cluster's GitOps paths reconcile without manual intervention.
   - Custom Resource definitions are installed before dependent custom resources.
4. **Ingress & TLS**
   - Traefik routes to local services with valid wildcard certificates.
   - ESO pulls and synchronizes secrets from Azure Key Vault.
5. **Storage & Disaster Recovery**
   - Local Path PVCs retain data through pod restarts.
   - VirtioFS exposes the Proxmox ZFS dataset on `talos-1`.
   - Media hardlinks work across downloads and library paths without duplicating data.
   - VolSync snapshots reach Azure Blob and restore to the standby target where configured.
   - PBS can restore both Talos VMs.
6. **Metrics**
   - Each Prometheus scrapes its local cluster and labels all targets with the correct `cluster`.
   - PromQL queries return node, workload, ingress, certificate, and storage metrics.
   - Prometheus retention and PVC usage are within the intended limits.
7. **Alerting**
   - Prometheus alert rules fire and route through Alertmanager to Pushover.
   - Healthchecks.io detects a missed cluster heartbeat independently of the clusters.
   - Cross-site checks detect Tailscale site-to-site loss.
8. **Logging**
   - Loki receives logs from both clusters through Grafana Alloy.
   - Logs are queryable in Grafana with cluster/namespace/pod/container filters.
   - Retention and compaction remove expired data.
9. **Access Control**
   - Headlamp and Grafana use Entra ID OIDC.
   - Verify the intended Kubernetes administrator binding and locally managed Grafana organization roles.
   - Exporters and Loki ingestion are not exposed publicly.

---

## Confirmed Decisions & Remaining Implementation Choices

### Confirmed Architectural Decisions

- **Two Single-Node Clusters**: `k8s-talos-1` on `pve-1` and `k8s-talos-2` on `pve-2`.
- **Talos Linux**: Immutable, API-driven operating system.
- **Sidero Omni SaaS**: Management plane for machine registration, SideroLink tunnels, and cluster lifecycle.
- **Administrative Tooling**: `omnictl` for Omni lifecycle; `kubectl` / K9s for Kubernetes; Headlamp for workload dashboard.
- **GitOps**: Flux CD monorepo managing both clusters independently.
- **Networking**: Flannel with native NetworkPolicies and Traefik Gateway API using `hostPort: 80/443`.
- **TLS**: cert-manager with Azure DNS DNS-01 and per-cluster wildcard certificates.
- **Secrets**: Azure Key Vault and External Secrets Operator using Entra Workload Identity.
- **Storage**: Local Path Provisioner for local PVCs; Proxmox ZFS through Talos VirtioFS; Samba on `k8s-talos-1`.
- **Disaster Recovery**: VolSync/Restic to Azure Blob, selected cross-cluster warm standbys, and PBS VM backups.
- **Metrics**: One local Prometheus per cluster, queried by Grafana in Home 1; 60-second initial scrape interval; 30-day initial retention.
- **Alerting design**: Route planned Prometheus alerts through a separate Alertmanager to Pushover. Use Healthchecks.io for out-of-band cluster and site-to-site heartbeat detection.
- **Dashboards**: Self-hosted Grafana on `k8s-talos-1`, protected with Entra ID OIDC.
- **Logging design**: Single-binary Loki on `k8s-talos-1` and Grafana Alloy DaemonSets on both clusters.
- **Hostname Isolation**: `<app>.talos-1.gwebs.ca` and `<app>.talos-2.gwebs.ca` remain cluster-specific.

### Explicitly Not Part of the Initial Observability Design

- Azure Monitor Workspace / Azure Managed Prometheus.
- Azure Prometheus remote-write authentication and ingestion-cost optimization.
- vmagent.
- VictoriaMetrics.
- Prometheus Operator / kube-prometheus-stack solely for the initial single-server deployment.
- Grafana built-in alerting as the primary alert routing/evaluation system.
- Promtail (use Grafana Alloy instead).

### Remaining Implementation Choices to Confirm

- **Prometheus PVC Sizing**: Start with 30-day retention, observe actual disk consumption, then adjust PVC and retention limits.
- **Prometheus Scrape Security**: Use service account authentication and the node DNS name with the local kubelet CA for both Talos clusters.
- **Traefik and cert-manager Metrics**: Confirm their metrics endpoints and service monitor/scrape configuration.
- **Alert Thresholds**: Tune PromQL thresholds after collecting baseline data.
- **Healthchecks.io Grace Periods**: Tune heartbeat grace periods to avoid false positives during normal cluster upgrades.
- **Loki Storage Sizing**: Estimate log volume before fixing the PVC size; start with 14–30 days of retention and monitor disk use.
- **Grafana Alloy Configuration**: Confirm the Talos container log paths, required mounts, and minimum PSA permissions.
- **Proxmox VirtioFS Configuration**: Confirm NUMA/shared memory and the `vault` mount tag on the `talos-1` VM.
- **Media Dataset Layout**: Keep downloads and media libraries on the same ZFS filesystem to preserve atomic hardlink behavior.
- **VPN Provider Credentials**: Verify PIA WireGuard credentials in Azure Key Vault.
- **NVIDIA Passthrough**: Verify GPU PCI mapping and Talos NVIDIA system extensions.
