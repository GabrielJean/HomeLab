# Kubernetes architecture

[Bootstrap and recovery](../Bootstrap.md) · [Networking](networking.md) · [Storage and backups](storage.md) · [Planned work](../PLAN.md)

## Sites

| Site | Cluster | Node | Workloads |
|---|---|---|---|
| Home 1, `pve-1` | `k8s-talos-1` | `talos-1`, `192.168.10.15` | Media, Samba, developer tools, games, Grafana |
| Home 2, `pve-2` | `k8s-talos-2` | `talos-2`, `192.168.15.15` | Home Assistant with USB Zigbee, local services, Termix standby |

Each site runs an independent single-node Talos cluster. Control-plane nodes also run workloads. Tailscale links the sites for LAN routes and selected services. A site can keep running its local workloads when the other site is down. Each site still has a single node for compute and local storage.

Omni manages Talos and Kubernetes versions, machine configuration, SideroLink access, and daily etcd backups. GitHub Actions upgrades Home 2 first and waits for readiness before upgrading Home 1. AdGuard Home and hypervisor services run outside Kubernetes. Ansible manages the remaining Ubuntu and Compose workloads. [Omni operations](../Omni/README.md)

## Deployment and access

Flux pulls `main` from each cluster's own entrypoint. The reconciliation order is `infra-controllers` → `infra-configs` → `apps`. Each application group reconciles independently within the apps stage. For a rollout, check the affected child Kustomization as well as the parent. [Flux architecture](../clusters/README.md) · [Ownership and rollback](../runbooks/flux-apps.md)

Traefik listens on node ports 80 and 443 and routes web traffic through standard Gateway API HTTPRoutes. cert-manager issues a wildcard certificate for each site's hostnames using Azure DNS DNS-01. The [networking guide](networking.md) covers Tailscale routing, DNS, and exposed services.

Headlamp and Grafana use Microsoft Entra ID OIDC. Kubernetes API access uses the named Omni contexts. External Secrets Operator uses Entra Workload Identity to sync secrets from Azure Key Vault. [Headlamp operations](../infrastructure/configs/headlamp/README.md) · [External Secrets operations](../infrastructure/controllers/external-secrets/README.md)

## Storage and workload placement

- `local-path` PVCs use node-local directories on `/var`. Retained volumes require a reclaim review before cleanup.
- The Vault is ZFS on `pve-1`, mounted in `talos-1` through VirtioFS. Plex and its companion apps share the media dataset. Samba serves the Vault from Home 1.
- Termix runs on Home 1. VolSync backs it up via Restic to Azure Blob and restores to the Home 2 standby claim. The standby stays scaled to zero until failover.
- Satisfactory scales manually. Zomboid and Hermes are currently configured at zero replicas.

See the [storage and backup guide](storage.md) before replacing a live claim or migrating stored data.

## Monitoring

- Each cluster runs Prometheus with node-exporter and kube-state-metrics. Prometheus scrapes kubelet metrics through the Kubernetes API. The PVC usage collector measures local directories and Vault usage that kubelet does not report.
- Grafana runs on Home 1 and queries both Prometheus instances. Its Home 2 datasource uses a private Tailscale service.
- Healthchecks.io receives site and cross-site heartbeats from both clusters. Pushover receives the external heartbeat notifications and Flux reconciliation errors.

See [monitoring operations](../apps/base/monitoring/README.md) for verification and dashboard details.

## Where changes belong

| Path | Contents |
|---|---|
| [`clusters/`](../clusters/) | Flux entrypoints and stage definitions |
| [`infrastructure/controllers/`](../infrastructure/controllers/) | Shared controllers and CRDs |
| [`infrastructure/configs/`](../infrastructure/configs/) and [`infrastructure/overlays/`](../infrastructure/overlays/) | Shared and site-specific platform resources |
| [`apps/base/`](../apps/base/) and site app directories | Reusable workloads and the app groups each site deploys |
| [`images/`](../images/) | Utility image builds, publishing, and retention |
| [`Omni/`](../Omni/) | Talos lifecycle, machine classes, and media presets |
