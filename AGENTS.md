# HomeLab agent guide

Work in `K8s/` and `Ansible/`. Include `Docker/` and `.github/workflows/` when a change affects their integration. Leave `Archives/` out of searches, validation, and edits. Preserve unrelated worktree changes.

Use the current manifests, playbooks, and workflows to determine what Git deploys. Start with the [Kubernetes architecture overview](K8s/docs/architecture.md) for platform context. Follow its links for cluster operations and Flux ownership, networking, identity and secrets, storage and recovery, or observability. Keep the guides in [K8s/docs/](K8s/docs/) focused on the current deployment and update each table of contents when headings change. Read the nearest component README for operational procedures. [README.md](README.md) describes the repo, and [K8s/PLAN.md](K8s/PLAN.md) tracks planned work and migration history.

## Kubernetes

- `k8s-talos-1` on `pve-1` and `k8s-talos-2` on `pve-2` are independent single-node Talos clusters. Each Flux instance pulls `main` over public HTTPS from its own `K8s/clusters/<cluster>/` entrypoint. Preserve the dependency order `infra-controllers` → `infra-configs` → `apps`. [Flux architecture](K8s/clusters/README.md)
- Put shared controllers and CRDs under `K8s/infrastructure/controllers/`, shared platform config under `K8s/infrastructure/configs/`, and site-specific infrastructure under `K8s/infrastructure/overlays/<cluster>/`. Put reusable workload resources in `K8s/apps/base/<app>/`. Register the app in the intended `K8s/apps/<cluster>/kustomization.yaml` and put site-specific patches in that cluster's app overlay. Render both clusters when editing shared resources.
- Follow the existing workload layout for namespaces, RBAC, probes, and resource requests. Use Gateway API `HTTPRoute` resources attached to `traefik/traefik-gateway` for standard web routes. Preserve Flux's `CLUSTER_NAME` and `CLUSTER_DOMAIN` substitutions and the cert-manager wildcard TLS setup. Check the effect before changing host ports, network policies, or public exposure.
- Use `ExternalSecret` resources referencing `azure-keyvault`. External Secrets Operator authenticates to Azure Key Vault through Entra Workload Identity. Keep sensitive substitutions in the ESO-managed `flux-system/cluster-secrets` where the Flux stage consumes it. [External Secrets guide](K8s/infrastructure/controllers/external-secrets/README.md)
- Treat `local-path` PVCs as node-local state. Check Flux pruning and volume reclaim behavior before renaming or removing a claim or namespace. Keep VirtioFS Vault and Samba on `k8s-talos-1`. Preserve Termix's VolSync source on cluster 1 and scale-to-zero standby on cluster 2 unless changing its recovery design.
- Manage Talos and Kubernetes lifecycle changes through `K8s/Omni/`. Check the affected cluster templates, patches, machine classes, and media presets together. The Omni workflow rolls out version changes to `k8s-talos-2` first and waits for it to be ready before updating `k8s-talos-1`. [Omni operations](K8s/Omni/README.md)
- Use Flux for routine workload changes. Use [the bootstrap runbook](K8s/Bootstrap.md) for initial setup. For live checks, specify the cluster context, such as `kubectl --context admin@k8s-talos-1 -n flux-system get kustomizations`. Check the affected Flux stage and resource readiness after an authorized rollout.

### Local Kubernetes validation

Run from the repo root. These are the Kustomize entrypoints in [Kubernetes validation CI](.github/workflows/k8s-validate.yml). They render locally and leave Flux substitutions and reconciliation to the cluster.

```bash
(
  set -e
  for path in K8s/clusters/k8s-talos-{1,2} \
              K8s/infrastructure/{controllers,configs} \
              K8s/infrastructure/overlays/k8s-talos-{1,2} \
              K8s/apps/k8s-talos-{1,2}; do
    kubectl kustomize "$path" >/dev/null
  done
)
```

For Omni changes, run `omnictl cluster template validate -f K8s/Omni/clusters/<cluster>.yaml` for each affected template. [install-tools.sh](install-tools.sh) provides the Kubernetes and Omni CLIs.

## Ansible

- Run from `Ansible/` so `ansible.cfg` resolves the local roles. `pve-ubuntu-base.yml` provisions Ubuntu VMs in `linux_vms`. `tailscale-routers.yml` manages forwarding and advertised routes on `tailscale_routers`. `pve-1-docker-apps.yml` and `pve-2-docker-apps.yml` map Compose apps to hosts. Preserve the common reachability check and skip behavior where used.
- Reuse `roles/docker_apps/tasks/` for Docker installation, deployment, and cleanup. Match each deployed app to its case-sensitive `Docker/<app>/` directory and check the site playbook's app map and the [Docker workflow's change detection](.github/workflows/docker-deploy-ansible.yml) together. A name in the CI map alone does not establish that a Compose stack is deployable.
- `target_apps_csv` limits deployment to listed apps. Cleanup still uses the full host declaration and runs by default on mapped hosts. Removing a declaration can bring down a stack and delete its remote app directory. Review cleanup scope before running. Use `cleanup_orphans_enabled=false` when a targeted run should skip cleanup.
- During a Compose-to-Kubernetes migration, review both deployment paths and preserve a rollback copy of the data. Home Assistant on `k8s-talos-2` is an example where the USB device and the application data both need to move during a cutover. [Home Assistant operations](K8s/apps/base/homeassistant/README.md)
- Keep `inventories/home/inventory.ini`, `vars/secrets.yml`, and `vars/ts.yml` in Ansible Vault. For authorized live runs, use a temporary decrypted inventory outside the repo, specify `--limit` for the intended host, and keep vault passwords and decrypted values out of output. Check play results for failures and unreachable hosts.

### Local Ansible validation

From `Ansible/`, validate the Docker playbooks using an inline inventory. The Ubuntu base and Tailscale router playbooks also need an authorized `--vault-password-file` for their encrypted vars files. Syntax validation does not connect to managed hosts.

```bash
ansible-playbook -i localhost, --syntax-check playbooks/pve-1-docker-apps.yml
ansible-playbook -i localhost, --syntax-check playbooks/pve-2-docker-apps.yml
```

For Compose changes, run `docker compose -f Docker/<app>/docker-compose.yml config --quiet` from the repo root with the app's required local configuration.

## Publishing

Keep credentials, personal identities, kubeconfigs, vault passwords, and decrypted files out of Git and logs. Review the diff and use the [privacy hooks](scripts/setup-git-hooks.sh) before publishing. They check for email addresses and complement review of other sensitive values.

Treat pushes to deployment branches as live changes. Flux tracks `main`, the [Omni workflow](.github/workflows/omni-gitops.yml) can sync on pushes to `main` or `k8s-migration`, and matching pushes to `main` can trigger [Docker](.github/workflows/docker-deploy-ansible.yml) or [Ubuntu base](.github/workflows/pve-ubuntu-base.yml) playbooks. Check the workflow path filters before publishing.
