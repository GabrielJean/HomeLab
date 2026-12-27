# Cluster and GitOps operations

[Architecture overview](architecture.md)

## Contents

- [Cluster management](#cluster-management)
- [GitOps and deployment ownership](#gitops-and-deployment-ownership)
  - [Application placement](#application-placement)
- [Images and change boundaries](#images-and-change-boundaries)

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
