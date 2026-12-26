# Storage and backup

See the [local-path recovery procedure](../infrastructure/controllers/local-path/README.md#volume-paths-and-reclaim-behavior) before replacing a claim.

## Storage Architecture & Volume Providers

| Storage Type | Purpose | Implementation |
|---|---|---|
| Node-local PVCs | Databases, app configs, SQLite, monitoring data | Rancher Local Path Provisioner (`local-path`) |
| Native host ZFS | Media, Lightroom, downloads, bulk files | Proxmox ZFS shared to `talos-1` through VirtioFS |
| Volume replication | Offsite and cross-cluster PVC copies | VolSync with Restic |
| LAN SMB | Desktop and client file access | In-cluster Samba on `k8s-talos-1` |
| VM backups | Recovery of Talos VMs | Proxmox Backup Server |
| Offsite archives | Encrypted recovery data | Azure Blob Storage (`gjtalossa`) |

## Native Proxmox ZFS & VirtioFS Integration on `talos-1`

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

## Backup Strategy & Disaster Recovery

1. **Talos and etcd state**: Omni-managed etcd snapshots with suitable object-storage retention.
2. **Proxmox Backup Server**: Nightly image-level backups of both Talos VMs.
3. **Application state**: VolSync with Restic for important PVCs, uploading encrypted repositories to Azure Blob Storage and optionally replicating to warm-standby PVCs.
4. **GitOps desired state**: Flux manifests are the source of truth for rebuilding cluster configuration and applications.
5. **Monitoring state**: Back up the Prometheus PVC and Grafana configuration/dashboard state where practical. Rebuildable configuration should remain in Git.

For Local Path volumes, VolSync uses `copyMethod: Direct` where configured so the data mover accesses the PVC without requiring a CSI snapshot driver. Store Azure credentials and the Restic repository password in Key Vault and synchronize them via ESO.
