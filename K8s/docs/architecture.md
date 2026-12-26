# Platform architecture

[Networking](networking.md) · [Storage](storage.md) · [Flux ownership](../runbooks/flux-apps.md) · [Migration plan](../PLAN.md)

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

Prometheus and Grafana are defined in [the monitoring manifests](../apps/base/monitoring/). The topology below includes the planned Alertmanager, Healthchecks.io, Loki, and Alloy rollout.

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

## Authentication And Authorization

### Omni Control Plane Access

- Protect Omni SaaS with MFA and single sign-on.
- Store the `omnictl` API token securely outside Git.

### Kubernetes API Access

- Generate kubeconfig with `omnictl kubeconfig -c <cluster>`.
- Route API access through Omni's SideroLink proxy; do not expose Kubernetes API ports publicly.
- Use Microsoft Entra ID OIDC authentication. The current [administrator binding](../infrastructure/configs/headlamp/oidc-rbac.yaml) grants access to the user supplied through `OIDC_ADMIN_EMAIL`.
- Group-based Kubernetes RBAC remains a planned option.

### Headlamp and Grafana Access

- Expose Headlamp separately on each cluster through Gateway API and wildcard TLS.
- Protect Headlamp and Grafana with Microsoft Entra ID OIDC.
- Grafana assigns new users `Viewer` by default and keeps organization roles managed in Grafana. [Grafana Helm values](../apps/base/monitoring/grafana/grafana.yaml)

---

## Secrets Management

Use Azure Key Vault as the runtime secret source of truth:

1. **Azure Key Vault** stores application passwords, API tokens, database credentials, OAuth credentials, Pushover credentials, and Healthchecks.io ping URLs/UUIDs.
2. **External Secrets Operator (ESO)** runs in both clusters and synchronizes secrets into Kubernetes `Secret` resources.
3. **Entra Workload Identity** lets ESO exchange service-account tokens for Azure access. Each cluster has its own issuer and federated credential.
4. Keep recovery material such as Talos credentials and breakglass access in private storage outside Git.

Never commit plaintext credentials, Pushover tokens, Healthchecks.io ping UUIDs, Entra client secrets, or Restic passwords.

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
│   ├── components/
│   ├── k8s-talos-1/  # flux/ and workload groups
│   └── k8s-talos-2/  # flux/ and workload groups
├── images/
└── Omni/
    ├── classes/
    ├── clusters/
    │   └── patches/
    └── media/
```

Implementation notes:
- The shared Prometheus Helm release enables `node-exporter` and `kube-state-metrics`. Both cluster app overlays include that release and a cluster-specific kubelet CA.
- The Home 1 monitoring overlay adds Grafana. The Home 2 overlay exposes its Prometheus to Grafana through a Tailscale service.
- Both sites run heartbeat CronJobs. Alertmanager, Loki and Alloy remain deferred.
- Do not introduce Prometheus Operator solely to manage this initial single-Prometheus setup; use declarative ConfigMaps/Secrets and standard Deployments/Services.
