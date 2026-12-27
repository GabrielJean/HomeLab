# Monitoring

Each Talos cluster runs Prometheus. Grafana on `k8s-talos-1` queries both clusters.

## Cluster heartbeats

The `monitoring/healthchecks-heartbeat` CronJob sends an HTTPS ping every minute from each cluster. A missed heartbeat can be reported by Healthchecks.io when the cluster, its scheduler, or its internet connection is down.

Store the full ping URL for each check as a secret in Azure Key Vault `gjtaloskv`. Flux uses `CLUSTER_NAME` to select the corresponding secret through `azure-keyvault`.

| Healthchecks.io check | Azure Key Vault secret |
| --- | --- |
| Talos-1 | `healthchecks-k8s-talos-1-ping-url` |
| Talos-2 | `healthchecks-k8s-talos-2-ping-url` |

Set both checks to a simple schedule with a one-minute period and a three-minute grace time. Assign the Pushover integration to both checks.

After Flux reconciles `apps-monitoring`, verify secret sync and recent Job completions on each cluster.

```sh
for cluster in k8s-talos-1 k8s-talos-2; do
  kubectl --context "admin@$cluster" -n monitoring get externalsecret,cronjob healthchecks-heartbeat
  kubectl --context "admin@$cluster" -n monitoring get jobs --sort-by=.metadata.creationTimestamp
done
```

Confirm that Healthchecks.io records recurring pings from each cluster. During a planned test, suspend one CronJob until the outage notification arrives, then resume it and verify the recovery notification.

## Tailscale site-to-site heartbeat

Each cluster runs `monitoring/healthchecks-s2s-tailscale` every minute. Talos-1 opens a TCP connection to `192.168.15.15:6443` and Talos-2 connects to `192.168.10.15:6443`. Both destinations use the Tailscale subnet routes. Each job posts its source and destination to the shared check and uses `/fail` if the TCP connection fails. If both jobs stop reporting, Healthchecks.io detects the missed pings.

A success from either cluster can clear the shared check while the other probe is still failing. Review the ping history for the source cluster and compare with the individual cluster heartbeats when diagnosing a failure.

Store the full ping URL for `K8s-S2S-Tailscale` in `gjtaloskv` as `healthchecks-k8s-s2s-tailscale-ping-url`. Set the check to a simple schedule with a one-minute period and a three-minute grace time, and assign the Pushover integration.

## Application liveness

Prometheus scrapes the kubelet on the local node's LAN address using its service account and the site's public Talos kubelet CA. If Talos rotates the serving CA, confirm the new CA through an authenticated node read and verify the node's TLS certificate before replacing the monitoring overlay's `kubelet-ca.yaml`.

The **App liveness · rolling 5 minutes** graph on each Talos Applications dashboard shows the share of successful kubelet liveness probes, grouped by workload. Apps with no liveness probe or no running pods produce no new samples. The graph measures liveness from the kubelet's perspective and does not exercise the ingress route.

The recording rule `workload:prober_probe_total:rate5m` keeps per-second probe rates by `cluster`, `namespace`, `workload`, and `result` for future alerts. The scrape itself is tracked by `up{job="kubelet-liveness"}`.
