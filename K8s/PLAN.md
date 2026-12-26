# Kubernetes Migration Plan: Multi-Home Single-Node Clusters with Talos Linux and Sidero Omni

## Table of Contents

- [Improvement roadmap](#improvement-roadmap)
- [Current Status & Implementation Checklist](#current-status--implementation-checklist)
- [Platform architecture](docs/architecture.md)
- [Networking and ingress](docs/networking.md)
- [Storage and backup](docs/storage.md)
- [Flux group migration and rollback](runbooks/flux-apps.md)
- [Utility image builds and promotion](images/README.md)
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
- [Stateful Application Data Migration Runbook](runbooks/migrate-compose-app.md)
- [Workloads Remaining Outside Kubernetes Initially](#workloads-remaining-outside-kubernetes-initially)
- [Validation And Exit Criteria](#validation-and-exit-criteria)
- [Confirmed Decisions & Remaining Implementation Choices](#confirmed-decisions--remaining-implementation-choices)

---

## Improvement roadmap

The phase numbers here refer to the project review. The migration checklist below tracks the original rollout separately.

### Active work in recommended order

**Phase 1 — Protect existing infrastructure (repository changes)**

- [x] Protect critical PVCs and their namespaces from Flux pruning using the Home Assistant pattern. Keep the existing storage classes. Review reclaim policies on bound PVs individually before proposing changes.
- [x] Replace the temporary HTTP server in the migration runbook with authenticated transfer, checksum verification and a rollback copy.
- [x] Test emergency access on both clusters without Entra ID before retiring the static Headlamp admin tokens.
- [x] Pin the Samba, Alpine init container and kubectl CronJob images to reviewed versions or digests.
- [x] Flag namespace, PVC and PV removals in pull requests by comparing rendered resources against the base branch.

The PR check warns about removals and stage moves. It also tracks the Grafana, Prometheus and Windmill releases because their charts manage storage. Flux prune protection on directly declared claims and namespaces cannot prevent manual deletion or Helm uninstall cleanup. For intentional decommissioning, verify backups and reclaim policies before deleting retained objects.

In December 2026 both clusters switched the existing default `local-path` class to `Retain`. Home 1 retained 21 bound data PVs and Home 2 retained four. The two existing Termix VolSync caches kept `Delete`. All volume bindings and Vault policies were preserved. Home 2 also had a Released Samba PV. Investigate its history before cleanup. See the [retention and recovery notes](infrastructure/controllers/local-path/README.md#volume-paths-and-reclaim-behavior).

Both Omni service-account contexts authorized administration and token requests without interactive Entra login. This check did not simulate a WAN outage. After rollout, follow the [Headlamp recovery checks](Bootstrap.md#emergency-breakglass-token-offline--recovery).

**Phase 4 — Kubernetes CI validation only**

- [x] Lint YAML syntax and duplicate keys.
- [x] Validate built-in resources with strict Kubeconform schemas matching each Omni template. Skip CRDs and known custom resources.
- [x] Test Flux substitutions with stage-specific variables and dummy values for ExternalSecret keys.

**Phase 5 — Refactoring**

- [x] Share media identity settings and PVC protection. Compare rendered workloads with the previous overlays.
- [x] Define independent Flux application groups and keep the old parent from pruning workloads during transfer.
- [x] Build the PIA and Hermes images locally and prepare the GHCR workflow.
- [x] Separate architecture references and operational runbooks from the migration checklist.
- [x] Verified all 166 workload inventory IDs after the handoff on both sites and restored parent pruning in `1750e73`.
- [x] Pin the published images by digest and configure weekly rebuilds and Renovate promotion PRs.

### Deferred work

- **Phase 2 — Disaster recovery.** Expand VolSync coverage, add database-consistent backups, document recovery objectives, test isolated restores and monitor backup freshness.
- **Phase 3 — Observability and readiness.** Revisit Alertmanager, Loki, Alloy and missing startup and readiness probes. Leave Blackbox Exporter and new Grafana dashboards on hold.

The remaining Phase 4 proposals are outside the current scope.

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
- [x] **Headlamp Dashboard**: Deployed Headlamp with Flux UI plugin, Gateway API routing (`headlamp.talos-1.gwebs.ca`), Entra ID OIDC SSO, and emergency ServiceAccount access.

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
- [x] **Media Companion Stack (Part 1)**: Migrated the media request app, Prowlarr, and FlareSolverr. The request app now runs [Seerr](apps/base/plexapps/overseerr/deployment.yaml) with the existing `overseerr` resource names and PVC.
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
- **Media Companions**: Seerr, Prowlarr, FlareSolverr, Sonarr, and Radarr.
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
   - Blackbox probes for cross-site connectivity are on hold.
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
5. Leave Blackbox Exporter and new reachability dashboards on hold.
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

Keep existing dashboards. New dashboards are on hold. The following catalog is for future reference:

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
2. Use Grafana Explore for log queries. A dedicated dashboard is on hold.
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
