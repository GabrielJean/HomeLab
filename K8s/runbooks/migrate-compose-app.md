# Migrate a Compose application to Kubernetes

Use a trusted workstation with verified SSH host keys, an encrypted backup location and an explicit Kubernetes context. For large transfers use a verified direct LAN API context to avoid the Omni proxy. The archive passes through the workstation and the Kubernetes API. No file server or inbound port is required.

### Prepare the cutover

1. Check the site playbook, Docker workflow and cleanup scope. Prevent automated redeploys and orphan cleanup for the source during the cutover. Record the original Compose settings, restart policy, device mappings and owners. Follow the component runbook for hardware such as the [Home Assistant USB adapter](../apps/base/homeassistant/README.md).
2. Stage the target namespace and empty claim through Flux with all writers disabled in Git. Wait for the workloads to stop and confirm no other pod mounts the claim. A claim using delayed binding can stay Pending until the transfer pod starts. Keep both the namespace and PVC protected from pruning.
3. Stop every source writer cleanly. For databases follow the application's consistent export or cold backup procedure. Never copy an active database directory. Keep the original VM data intact.
4. Use one Bash session. Replace the example values with the reviewed source and destination. The remote account needs permission to archive the source without an interactive password prompt. Verify space for the archive on the workstation and temporary pod storage, plus the extracted files on the claim.

```bash
set -euo pipefail
umask 077
source_host=docker-vm
context=admin@k8s-talos-1
namespace=gitea
claim=gitea-data
k=(kubectl --context "$context" -n "$namespace")
"${k[@]}" get pvc "$claim" -o wide
backup=$(mktemp -d "$HOME/migration.XXXXXXXX")
echo "Retain the private rollback directory $backup"
ssh -T -o StrictHostKeyChecking=yes "$source_host" \
  'sudo -n tar -C /Apps/Gitea -cpf - .' > "$backup/data.tar"
(cd "$backup" && tar -tf data.tar >/dev/null && sha256sum data.tar > SHA256SUMS)
```

### Verify before extraction

Use a fresh pod and a separate scratch volume. This example assumes a trusted source archive and a namespace that permits restoring numeric owners as root. Check application-specific ACL, extended attribute and ownership requirements before using it.

```bash
"${k[@]}" create -f - <<YAML
apiVersion: v1
kind: Pod
metadata:
  name: migration-transfer
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 7200
  automountServiceAccountToken: false
  containers:
    - name: transfer
      image: alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
      command: ["sleep", "7200"]
      securityContext:
        allowPrivilegeEscalation: false
      volumeMounts:
        - {name: data, mountPath: /data}
        - {name: scratch, mountPath: /scratch}
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: $claim
    - name: scratch
      emptyDir: {}
YAML
"${k[@]}" wait --for=condition=Ready pod/migration-transfer --timeout=180s
run=("${k[@]}" exec -i migration-transfer --)
"${run[@]}" sh -ec 'umask 077 && cat > /scratch/data.tar' < "$backup/data.tar"
"${run[@]}" sh -ec 'cd /scratch && sha256sum -c -' < "$backup/SHA256SUMS"
"${run[@]}" sh -ec '
  entries=$(ls -A /data)
  [ -z "$entries" ] || { echo "Destination is not empty" >&2; exit 1; }
  tar -xpf /scratch/data.tar -C /data
  du -sh /data
'
```

On any failure stop the cutover, keep writers disabled, and delete the transfer pod after inspection. Never automatically clear a partially populated claim. Check restored ownership, application configuration and database integrity before enabling writes.

### Start or roll back

```bash
"${k[@]}" delete pod migration-transfer --wait=true
(cd "$backup" && sha256sum -c SHA256SUMS)
```

Enable the intended replica count in Git and check the [owning Flux group](flux-apps.md), workload readiness, routes and representative data. Keep the source stopped. For rollback, disable Kubernetes writers in Git and confirm they stopped. Reconcile any new writes, return devices to the VM, then restore the original Compose settings and start the source. Never run both copies as writers.

After acceptance, retain a verified backup outside the managed Docker directory. Review Ansible cleanup and workflow mappings together before retiring the source. Update bookmarks and service URLs.
