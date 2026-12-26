# Multi-Cluster GitOps with Flux CD

Declarative GitOps configuration for the two homelab Talos Kubernetes clusters (`k8s-talos-1` and `k8s-talos-2`).

Flux reconciles the public repository over HTTPS. Initial installation uses `kubectl` with a cluster context obtained from Omni.

---

## Table of Contents

- [Topology](#topology)
- [Directory Structure](#directory-structure)
- [Staged Reconciliation Architecture](#staged-reconciliation-architecture)
- [Bootstrap](#bootstrap)
- [Secretless GitOps & Dynamic Variable Substitution](#secretless-gitops--dynamic-variable-substitution)
- [Day-to-Day Operations](#day-to-day-operations)

---

## Topology

```text
               +-------------------------------------------------+
               |            Public GitHub Repository             |
               |      https://github.com/GabrielJean/HomeLab     |
               +-----------------------+-------------------------+
                                       |
                   (Public HTTPS Clone | No Tokens or Keys)
                                       |
               +-----------------------+-------------------------+
               |                                                 |
               v                                                 v
      +-------------------+                             +-------------------+
      | Cluster 1         |                             | Cluster 2         |
      | k8s-talos-1       |                             | k8s-talos-2       |
      | (Home 1 / pve-1)  |                             | (Home 2 / pve-2)  |
      |                   |                             |                   |
      | Path:             |                             | Path:             |
      | K8s/clusters/     |                             | K8s/clusters/     |
      |   k8s-talos-1     |                             |   k8s-talos-2     |
      +-------------------+                             +-------------------+
               |                                                 |
               +---> Reconciles:                                 +---> Reconciles:
                     1. infra-controllers (CRDs & Helm releases)       1. infra-controllers (CRDs & Helm releases)
                     2. infra-configs (Home 1 configs + Samba/Vault)   2. infra-configs (Home 2 configs)
                     3. apps (Local Home 1 workloads)                  3. apps (Local Home 2 workloads)
```

Each cluster runs its own **independent, pull-based Flux instance**. Each keeps its local control plane when the inter-site link is down. Cross-site dashboards, queries, and replication depend on the services and links they use.

---

## Directory Structure

```text
K8s/clusters/
├── README.md                      # Operational guide
├── k8s-talos-1/                   # Cluster 1 (Home 1 / pve-1 / talos-1)
│   ├── kustomization.yaml         # Cluster entrypoint
│   ├── infra-controllers.yaml     # Reconciles K8s/infrastructure/controllers
│   ├── infra-configs.yaml         # Reconciles K8s/infrastructure/overlays/k8s-talos-1/flux (dependsOn: infra-controllers)
│   ├── apps.yaml                  # Reconciles K8s/apps/k8s-talos-1/flux (dependsOn: infra-configs)
│   └── flux-system/
│       ├── gotk-components.yaml   # Generated Flux controller manifests
│       ├── gotk-sync.yaml         # Public HTTPS GitRepository & root sync
│       └── kustomization.yaml
└── k8s-talos-2/                   # Cluster 2 (Home 2 / pve-2 / talos-2)
    ├── kustomization.yaml         # Cluster entrypoint
    ├── infra-controllers.yaml     # Reconciles K8s/infrastructure/controllers
    ├── infra-configs.yaml         # Reconciles K8s/infrastructure/overlays/k8s-talos-2/flux (dependsOn: infra-controllers)
    ├── apps.yaml                  # Reconciles K8s/apps/k8s-talos-2/flux (dependsOn: infra-configs)
    └── flux-system/
        ├── gotk-components.yaml   # Generated Flux controller manifests
        ├── gotk-sync.yaml         # Public HTTPS GitRepository & root sync
        └── kustomization.yaml
```

---

## Staged Reconciliation Architecture

To avoid race conditions and eliminate manual CRD pre-installation steps, infrastructure and applications reconcile in three deterministic stages:

1. **Stage 1 (`infra-controllers`)**:
   - Deploys core operators, Helm releases, and CRDs (Gateway API, cert-manager, External Secrets Operator, Traefik, Local Path Provisioner, Metrics Server, Tailscale, VolSync).
   - Flux uses server-side apply. This Kustomization waits for readiness before dependent stages proceed.
2. **Stage 2 (`infra-configs`)**:
   - `dependsOn: [infra-controllers]` ensures all CRDs and controllers are fully ready.
   - Deploys cluster resources that instantiate CRDs: `ClusterIssuer`, `ClusterSecretStore`, Traefik Gateway, wildcard certificates, and Headlamp.
   - Includes cluster-specific overlays (e.g. Samba and VirtioFS PVs on `k8s-talos-1` only).
3. **Stage 3 (`apps`)**:
   - `dependsOn: [infra-configs]` ensures storage classes, wildcard certificates, and secrets stores are live before workload pods start.
   - The parent applies the group definitions in `K8s/apps/<site>/flux/`. Each group independently checks `infra-configs` and waits for its own workloads. Check the children even when the parent reports Ready.
   - Add workloads to the appropriate group directory. The site-level `kustomization.yaml` combines the groups for local rendering. For a new group, register both its local directory and its Flux definition.
   - Follow the [ownership handoff runbook](../runbooks/flux-apps.md) when migrating or retiring a group.

---

## Bootstrap

Use the named Omni contexts and two-step Flux installation in the [bootstrap guide](../Bootstrap.md#step-7-bootstrap-flux-gitops--platform-stack). It installs the Flux CRDs before applying the cluster entrypoint. Flux then pulls the public repository over HTTPS and reconciles the platform and applications in dependency order.

---

## Secretless GitOps & Dynamic Variable Substitution

To keep the repository completely public and free of secrets or personal identity information:

1. **External Secrets Operator** connects to **Azure Key Vault** using passwordless **Workload Identity Federation**.
2. ESO writes sensitive configuration (such as `headlamp-admin-email`) into Secret `cluster-secrets` in the `flux-system` namespace.
3. The cluster `infra-configs.yaml` Kustomization uses `postBuild.substituteFrom` to dynamically substitute variables into manifests at deployment time:
   ```yaml
   postBuild:
     substitute:
       CLUSTER_NAME: k8s-talos-1
       CLUSTER_DOMAIN: talos-1
     substituteFrom:
       - kind: Secret
         name: cluster-secrets
         optional: true
   ```
4. Manifests reference variables like `${OIDC_ADMIN_EMAIL:=admin@example.com}`, keeping all personal data completely outside Git.

---

## Day-to-Day Operations

1. Make changes under `K8s/infrastructure/` or `K8s/apps/` and run the [local render checks](../../AGENTS.md#local-kubernetes-validation).
2. Publish the reviewed changes to `main`, the branch both clusters track.
3. Monitor sync status in the **Headlamp UI** Flux tab or query the intended cluster:
   ```bash
   kubectl --context admin@k8s-talos-1 -n flux-system get kustomizations
   ```
