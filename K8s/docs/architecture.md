# Kubernetes architecture

This guide starts with the two-site topology. The linked guides describe the current deployment in detail.

## Contents

- [Sites and failure boundaries](#sites-and-failure-boundaries)
- [Platform guides](#platform-guides)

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

## Platform guides

| Guide | Scope |
|---|---|
| [Cluster and GitOps operations](platform-operations.md) | Omni, Flux stages, workload placement, and utility images |
| [Networking and ingress](networking.md) | Flannel, network policies, Traefik, DNS, TLS, and Tailscale |
| [Identity, access, and secrets](identity.md) | Omni, Kubernetes RBAC, Headlamp, Grafana, and Azure Key Vault |
| [Storage and backup](storage.md) | Local PVCs, the Vault, Samba, Termix replication, and recovery |
| [Observability and notifications](observability.md) | Prometheus, Grafana, liveness data, heartbeats, and Flux notifications |

See the [bootstrap guide](../Bootstrap.md) for installation and recovery and the [backlog](../PLAN.md) for planned work.
