# Windmill

Self-hosted developer platform and script runner for executing Python scripts, scheduled jobs, webhooks, and workflows on `k8s-talos-1`.

---

## Architecture

- **Deployment Method**: Flux `HelmRelease` (`windmill/windmill` v4.0.368) from `https://windmill-labs.github.io/windmill-helm-charts/`.
- **Components**:
  - `windmill-app` (`1` replica): Web UI, API server, and scheduler.
  - `windmill-workers-default` (`1` replica): Executes Python (with automatic `uv`/pip dependency resolution), TypeScript, and Bash scripts inside `nsjail` sandboxes (`privileged: true`, namespace enforced with `pod-security.kubernetes.io/enforce: privileged`).
  - `windmill-extra` (`1` replica): Language Server Protocol (LSP) autocomplete and live script debugger (`/ws/` and `/ws_debug/`).
  - `windmill-postgresql`: Built-in PostgreSQL 18 `StatefulSet` backed by a 10Gi `local-path` PVC.
- **Ingress & TLS**: Chart-managed Gateway API `HTTPRoute` attached to `traefik-gateway` in the `traefik` namespace, serving HTTPS on `windmill.${CLUSTER_DOMAIN:=talos-1}.gwebs.ca` with cluster wildcard TLS certificates.

---

## First Login

1. Open `https://windmill.talos-1.gwebs.ca` once Flux reconciles the `HelmRelease`.
2. Sign in with Windmill's default initial superadmin credentials (shown in Windmill's quickstart docs; default password `changeme`), then change the password immediately under **Account** / **Instance Settings**.

---

## Directory Structure

```text
├── namespace.yaml       # 'windmill' namespace with privileged PSA labels for nsjail workers
├── helmrepository.yaml  # Official Windmill Helm chart repository
├── helmrelease.yaml     # Windmill HelmRelease (app, worker, extra, PostgreSQL + HTTPRoute)
├── kustomization.yaml   # Kustomize resource list
└── README.md            # Documentation
```
