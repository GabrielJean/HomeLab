# Observability and notifications

[Architecture overview](architecture.md)

## Contents

- [Observability and notification paths](#observability-and-notification-paths)

## Observability and notification paths

Each site runs its own Prometheus with a 60-second default scrape interval, a 12 GiB Local Path claim, and retention bounded by 30 days and 8 GB. Grafana runs on Home 1 and queries the Home 1 service locally. It queries Home 2 at `http://100.81.166.7:30090` using the existing Home 2 Tailscale gateway IP, which Talos reports as the node’s internal address. Update the Grafana datasource if that gateway IP changes. The Home 2 NodePort serves the unauthenticated Prometheus API to clients that can reach it. Home 2 keeps collecting locally during a link outage, and its history becomes queryable again when connectivity returns. [Prometheus Helm values](../apps/base/monitoring/prometheus.yaml) · [Grafana datasources](../apps/base/monitoring/grafana/grafana.yaml) · [Home 2 NodePort](../apps/base/monitoring/k8s-talos-2/prometheus-lan.yaml)

| Signal | Source and path |
|---|---|
| Filesystem, CPU, memory, and network at the node | node-exporter on each node |
| Desired and current Kubernetes object state | kube-state-metrics |
| Container resource use and kubelet metrics | Prometheus connects to its node's LAN kubelet endpoint, verifies TLS with the site's Talos serving CA, and authenticates with its service account |
| Liveness checks | Kubelet probe counters are grouped by workload and shown as the share of successful probes over five minutes |
| PVC usage | The node-exporter sidecar publishes local allocated blocks and Vault usage through its textfile collector. Shared media claims can represent the same backing filesystem |
| Ingress and certificate status | The local Prometheus scrapes Traefik and cert-manager |
| Cluster reachability | Each cluster sends an independent Healthchecks.io heartbeat every minute |
| Cross-site reachability | Each cluster checks the remote node's API port over the routed LAN and reports its result to the shared Healthchecks.io check |
| GitOps failures | Flux notification-controller sends selected reconciliation errors to Pushover |

The liveness graph represents Kubernetes probe results. A workload without a liveness probe or running replica produces no results, and an error limited to ingress or DNS may be invisible to an in-cluster probe. Healthchecks.io can detect missed heartbeats independently when the affected site cannot run Prometheus or send alerts. The shared cross-site check measures the path between sites; read the individual cluster checks alongside it when isolating a failure. [Monitoring operations](../apps/base/monitoring/README.md) · [Flux notifications](../infrastructure/configs/notifications/README.md)
