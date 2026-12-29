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

- Run from `Ansible/` to use the default plaintext inventory and local roles. Keep credentials out of `inventories/home/inventory.ini`. Keep `vars/secrets.yml` and `vars/ts.yml` in Ansible Vault.
- `playbooks/adguardhome.yml` deploys the Compose file from `Docker/adguardhome/` to the `adguard_dns` group. Preserve the existing project directory and persistent mounts. The [AdGuard workflow](.github/workflows/docker-deploy-ansible.yml) runs on matching pushes to `main` or on manual dispatch.
- `playbooks/pve-ubuntu-base.yml` and `playbooks/tailscale-routers.yml` are backup procedures for `linux_vms` and `tailscale_routers`. Use `--limit` for authorized live runs against a specific host. Keep vault passwords and decrypted values out of output and check the play recap for failures and unreachable hosts.

### Local Ansible validation

From `Ansible/`, syntax-check the playbooks without connecting to managed hosts:

```bash
ansible-playbook --syntax-check playbooks/adguardhome.yml
ansible-playbook --syntax-check --ask-vault-pass playbooks/pve-ubuntu-base.yml
ansible-playbook --syntax-check --ask-vault-pass playbooks/tailscale-routers.yml
```

For Compose changes, run `docker compose -f Docker/adguardhome/docker-compose.yml config --quiet` from the repo root.

## Publishing

Keep credentials, personal identities, kubeconfigs, vault passwords, and decrypted files out of Git and logs. Review the diff and use the [privacy hooks](scripts/setup-git-hooks.sh) before publishing. They check for email addresses and complement review of other sensitive values.

Treat pushes to deployment branches as live changes. Flux tracks `main`, the [Omni workflow](.github/workflows/omni-gitops.yml) can sync on pushes to `main` or `k8s-migration`, and matching pushes to `main` can trigger the [AdGuard Home playbook](.github/workflows/docker-deploy-ansible.yml). Check the workflow path filters before publishing.
