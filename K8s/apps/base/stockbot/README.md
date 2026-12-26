# StockBot

StockBot is a self-hosted Canadian retail stock monitor and alerting tool built with Django.

---

## Architecture

- **Workload Type**: Single-replica Kubernetes `Deployment` with `Recreate` strategy.
- **Storage**: Persistent local volume via `local-path` storage class mounted at `/data` for SQLite database (`db.sqlite3`) and runtime configuration (`stockbot.env`).
- **Ingress & TLS**: Gateway API `HTTPRoute` attached to `traefik-gateway` in the `traefik` namespace, serving HTTPS on `stockbot.${CLUSTER_DOMAIN:=talos-1}.gwebs.ca` with cluster wildcard TLS certificates. The [Tailscale Funnel Ingress](ingress-funnel.yaml) also exposes StockBot publicly.
- **Health Probes**: Integrated startup, liveness, and readiness probes checking `/healthz/` on port 8000.

---

## Directory Structure

```
├── namespace.yaml      # 'stockbot' namespace
├── pvc.yaml            # 2Gi local-path PersistentVolumeClaim
├── deployment.yaml     # Application Deployment with probes and resources
├── service.yaml        # ClusterIP Service on port 8000
├── httproute.yaml      # Traefik Gateway API HTTPRoute
├── ingress-funnel.yaml # Public access through Tailscale Funnel
├── kustomization.yaml  # Kustomize resource list
└── README.md           # Documentation
```

