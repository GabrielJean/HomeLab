# Storage and backup

[Architecture overview](architecture.md)

## Contents

- [Persistent data and recovery](#persistent-data-and-recovery)
- [Vault mount and media layout](#vault-mount-and-media-layout)
- [Backup and disaster recovery](#backup-and-disaster-recovery)

## Persistent data and recovery

| Layer | Implementation | Recovery or ownership boundary |
|---|---|---|
| App and monitoring volumes | `local-path` creates directories under `/var/local-path-provisioner/<namespace>/<claim>` | Node-local state, tied to the owning Talos node |
| Vault datasets | Proxmox ZFS on `pve-1` → VirtioFS → `/var/mnt/vault` on `talos-1` → static `vault-storage` PVs | Host ZFS and the Home 1 VM mount are required |
| SMB | Samba mounts `samba-vault-pvc` and serves selected Vault shares from Home 1 | Data remains on the Vault |
| Termix | Home 1 VolSync source and Home 2 VolSync destination share a Restic repository in Azure Blob | Home 2 has a recovery copy and starts serving only after a failover |
| Kubernetes control-plane state | Daily Omni etcd backups | Cluster API objects, including their state at backup time |
| VM recovery | Proxmox Backup Server | VM-level recovery for each Talos guest |
| Desired configuration | Git and Flux | Rebuilds declared resources; application data has separate backup coverage |

Local Path uses `WaitForFirstConsumer` and a default reclaim policy of `Retain`. A retained PV or directory can survive the deletion of its claim. The Flux storage protection component protects selected claims and namespaces against pruning. Review both Flux ownership and PV reclaim policy before changing the names or deleting resources. Storage requests provide a size reference for this provisioner. [Local Path storage and reclaim behavior](../infrastructure/controllers/local-path/README.md)

Plex and its companion apps mount the shared media dataset through their respective claims. Downloads and library paths must stay on the same filesystem for hardlinks. The media containers use the existing media user and group mapping, and Plex uses the NVIDIA runtime for hardware transcoding. Gluetun handles VPN traffic for both torrent clients in the shared pod. [Plex deployment](../apps/base/plex/deployment.yaml) · [Media stack](../apps/base/plexapps/)

Termix uses VolSync `copyMethod: Direct` with its Local Path PVC. The source runs at the top of each hour and retains 24 hourly and seven daily snapshots. The destination runs at minute 15 and restores into the standby claim while the app remains scaled to zero. This is asynchronous recovery. Validate the restored data before bringing up the standby, and coordinate which site serves writes during failover. [Home 1 replication source](../apps/k8s-talos-1/termix/replication-source.yaml) · [Home 2 replication destination](../apps/k8s-talos-2/termix/replication-destination.yaml) · [Storage and backup guide](storage.md)

## Vault mount and media layout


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

## Backup and disaster recovery

1. **Talos and etcd state**: Omni-managed etcd snapshots with suitable object-storage retention.
2. **Proxmox Backup Server**: Nightly image-level backups of both Talos VMs.
3. **Application state**: VolSync with Restic for important PVCs, uploading encrypted repositories to Azure Blob Storage and optionally replicating to warm-standby PVCs.
4. **GitOps desired state**: Flux manifests are the source of truth for rebuilding cluster configuration and applications.
5. **Monitoring state**: Back up the Prometheus PVC and Grafana configuration/dashboard state where practical. Rebuildable configuration should remain in Git.

For Local Path volumes, VolSync uses `copyMethod: Direct` where configured so the data mover accesses the PVC without requiring a CSI snapshot driver. Store Azure credentials and the Restic repository password in Key Vault and synchronize them via ESO.
