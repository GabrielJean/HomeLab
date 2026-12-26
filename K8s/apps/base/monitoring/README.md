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

After Flux reconciles `apps`, verify secret sync and recent Job completions on each cluster.

```sh
for cluster in k8s-talos-1 k8s-talos-2; do
  kubectl --context "admin@$cluster" -n monitoring get externalsecret,cronjob healthchecks-heartbeat
  kubectl --context "admin@$cluster" -n monitoring get jobs --sort-by=.metadata.creationTimestamp
done
```

Confirm that Healthchecks.io records recurring pings from each cluster. During a planned test, suspend one CronJob until the outage notification arrives, then resume it and verify the recovery notification.
