# Rancher Local Path Provisioner

In-cluster dynamic local volume provisioner for the Homelab Talos Kubernetes clusters.

The **Local Path Provisioner** provides dynamic persistent storage using node-local directories. It serves as the primary **Default StorageClass** (`local-path`) for databases, configuration files, and stateful applications such as Gitea, Prometheus, and Grafana.

---

## Component Details

| Property | Value | Notes |
| :--- | :--- | :--- |
| **Project** | [rancher/local-path-provisioner](https://github.com/rancher/local-path-provisioner) | Official Rancher CNCF project |
| **Version** | `v0.0.39` | Pinned by the Flux source and Helm release |
| **Namespace** | `local-path-storage` | Dedicated storage namespace |
| **StorageClass Name** | `local-path` | Annotated as cluster default (`is-default-class: true`) |
| **Host Storage Path** | `/var/local-path-provisioner/<namespace>/<pvc-name>` | Predictable namespace-scoped structure on `/var` partition |
| **Volume Binding Mode**| `WaitForFirstConsumer` | Provisions on the exact node where the pod is scheduled |
| **RAM Footprint** | ~15–20 MB | Minimal resource overhead |

---

## Volume Paths and Reclaim Behavior

Talos Linux has an immutable, read-only root filesystem (`/`).

Upstream default manifests attempt to use `/opt/local-path-provisioner`, which fails immediately on Talos with a `Read-only file system` error.

In our [`helmrelease.yaml`](helmrelease.yaml), the provisioner is configured with nodePathMap and pathPattern templates:

```text
/var/local-path-provisioner/<namespace>/<pvc-name>
```

For example:
- Gitea's namespace and claim resolve to `/var/local-path-provisioner/gitea/gitea-data`.
- Prometheus uses the same pattern in the `monitoring` namespace.

The default `local-path` class uses `Retain`. Deleting a bound claim normally leaves a Released PV and its directory on the node's writable `/var` partition. Monitor disk usage and review Released volumes manually. Retention does not protect against node loss or writes inside the volume.

The two existing Termix VolSync cache PVs use `Delete`. If a cache is reprovisioned it inherits `Retain` like every new claim. Check its namespace, claim name and binding before restoring the exception on that PV. Never switch a data PV to `Delete` for cleanup without verifying the directory and backup first.

**Recovery:** If the original PVC still exists, restore its declaration in Git. If the PVC was deleted, stop writers and prevent automatic claim recreation. The path pattern omits the PV ID, so a new same-name claim could reuse the old directory. Verify the original PV, node, path, claim UID and backup before rebinding. Reserve the original volume for the replacement claim and specify its exact `spec.volumeName` on the PVC. Check for other PVs referencing the same path before any cleanup. Confirm the binding and validate data before restarting writers.

**Class upgrades:** Kubernetes rejects in-place changes to the StorageClass reclaim policy. For a site still using `Delete`, migrate existing data PVs individually, then recreate the class under the same name with the Helm ownership metadata and existing parameters preserved before reconciling the updated release. Avoid provisioning during the short gap. Verify the PV and PVC UIDs afterwards.

---

## How Applications Consume Storage

Because `local-path` is marked as the default StorageClass, any application can request storage without needing to specify a storage class explicitly.

### Protecting application data

Include the [storage protection component](../../../apps/components/protect-storage/kustomization.yaml) in the app base as [Gitea does](../../../apps/base/gitea/kustomization.yaml). Verify that the rendered namespace and claim both carry this metadata before removing a workload from Git.

```yaml
metadata:
  annotations:
    kustomize.toolkit.fluxcd.io/prune: disabled
```

Wait for the owning Flux stage to reconcile the protection first. Verify the namespace, claim and bound PV on the intended site. For example:

```bash
context=admin@k8s-talos-1
kubectl --context "$context" get namespace gitea -o yaml
kubectl --context "$context" -n gitea get pvc gitea-data -o yaml
pv=$(kubectl --context "$context" -n gitea get pvc gitea-data -o jsonpath='{.spec.volumeName}')
test -n "$pv" && kubectl --context "$context" get pv "$pv" -o custom-columns=NAME:.metadata.name,RECLAIM:.spec.persistentVolumeReclaimPolicy
```

Flux leaves protected objects behind when their manifests disappear. A manual namespace deletion still removes the claims inside it. Review chart retention separately for Helm-managed storage. Before intentional deletion, verify a recoverable copy and review the actual PV's reclaim policy.

---

## Deployment Architecture: GitOps Helm via Upstream Git

Local Path Provisioner is deployed via Flux `HelmRelease` sourcing the chart directly from Rancher's upstream GitHub repository:

- **Repository**: `https://github.com/rancher/local-path-provisioner.git`
- **Revision / Tag**: `v0.0.39`
- **Chart Path**: `./deploy/chart/local-path-provisioner`
- **StorageClass Configuration**:
  - `storageClass.pathPattern: "{{ .PVC.Namespace }}/{{ .PVC.Name }}"`
  - `storageClass.annotations.allowUnsafePathPattern: "true"` (required for Talos `/var` subpaths to satisfy CVE-2025-62878 path traversal validation)
  - `nodePathMap`: configured for all nodes pointing to `/var/local-path-provisioner`
- **Security Context**: `allowPrivilegeEscalation: false`, `drop: ALL` capabilities.

### Directory Structure

```
├── namespace.yaml        # 'local-path-storage' namespace with privileged PSA
├── gitrepository.yaml    # Flux GitRepository tracking upstream rancher/local-path-provisioner
├── helmrelease.yaml      # Flux HelmRelease referencing deploy/chart/local-path-provisioner
├── kustomization.yaml    # Kustomize aggregation
└── README.md             # Documentation
```

---

## Verification & Troubleshooting

```bash
# Check provisioner status
kubectl -n local-path-storage get pods

# Verify the default StorageClass
kubectl get storageclass

# Check provisioned PVs and PVCs
kubectl get pv,pvc -A

# Check provisioner logs
kubectl -n local-path-storage logs -l app=local-path-provisioner -f
```

