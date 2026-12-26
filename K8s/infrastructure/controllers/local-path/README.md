# Rancher Local Path Provisioner

In-cluster dynamic local volume provisioner for the Homelab Talos Kubernetes clusters.

The **Local Path Provisioner** provides dynamic persistent storage using node-local directories. It serves as the primary **Default StorageClass** (`local-path`) for databases, configuration files, and stateful applications such as Gitea, Prometheus, and Grafana.

---

## Component Details

| Property | Value | Notes |
| :--- | :--- | :--- |
| **Project** | [rancher/local-path-provisioner](https://github.com/rancher/local-path-provisioner) | Official Rancher CNCF project |
| **Version** | `v0.0.37` | Pinned by the Flux source and Helm release |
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

Volumes live on the node's writable `/var` partition. The storage class uses the `Delete` reclaim policy, and its teardown script removes the volume directory. Check PVC and backup status before pruning or replacing claims.

---

## How Applications Consume Storage

Because `local-path` is marked as the default StorageClass, any application can request storage without needing to specify a storage class explicitly.

### Example: Standard Application PVC

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: gitea-data
  namespace: default
spec:
  accessModes:
    - ReadWriteOnce
  # storageClassName: local-path  # (Optional: defaults automatically)
  resources:
    requests:
      storage: 10Gi
```

### Example: Mounting into a Pod / Deployment

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: gitea
spec:
  replicas: 1
  template:
    spec:
      containers:
        - name: gitea
          image: gitea/gitea:latest
          volumeMounts:
            - name: gitea-storage
              mountPath: /data
      volumes:
        - name: gitea-storage
          persistentVolumeClaim:
            claimName: gitea-data
```

---

## Deployment Architecture: GitOps Helm via Upstream Git

Local Path Provisioner is deployed via Flux `HelmRelease` sourcing the chart directly from Rancher's upstream GitHub repository:

- **Repository**: `https://github.com/rancher/local-path-provisioner.git`
- **Revision / Tag**: `v0.0.37`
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

