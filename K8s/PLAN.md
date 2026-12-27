# Kubernetes backlog

See [current architecture](docs/architecture.md) for what runs today, [the bootstrap guide](Bootstrap.md) for recovery, and [the Compose migration runbook](runbooks/migrate-compose-app.md) for cutovers.

## Recovery and storage

- [ ] Expand VolSync coverage. Define recovery targets per app, use database-consistent backups where needed, and test isolated restores before adding backup freshness alerts.
- [ ] Review the Released Samba PV on Home 2 with the [local-path recovery procedure](infrastructure/controllers/local-path/README.md#volume-paths-and-reclaim-behavior). Identify the old data and confirm its recovery value before cleanup.
- [ ] Decide whether to run OneDrive sync with rclone against the Vault on Home 1. Review the sync direction and mount, and supply credentials through External Secrets.

## Monitoring and alerts

- [ ] Review the new liveness history before choosing alert thresholds. Start with required scrape failures, sustained liveness failures, crash loops, low filesystem space, expiring certificates, and stale backups. Treat intentionally paused workloads as out of scope for availability alerts.
- [ ] If Prometheus alert delivery is needed, deploy Alertmanager with ESO-managed Pushover credentials. Test a warning and a recovery notification before enabling paging.
- [ ] Check retention and disk headroom after the kubelet scrapes have run for a representative period. Keep the existing Healthchecks.io site and cross-site checks. Their [runbook](apps/base/monitoring/README.md) covers notification testing.
- [ ] Revisit remaining startup and readiness probe gaps when there is an app-specific health check. Endpoint probes and additional dashboards are deferred.

## Deferred logging

Consider Loki on Home 1 with Alloy on both clusters when centralized logs would help with incident investigation. Keep ingestion private, use bounded Kubernetes labels, and size retention against measured volume. Before enabling both sites, verify recovery after a Tailscale interruption and confirm that retention removes expired data.

## Migration history

The completed migration and its detailed checklist remain in Git history. The two sites now reconcile independent Flux application groups. The handoff preserved all 166 workload inventory entries before parent pruning was restored in `1750e73`. In December 2026, the existing default `local-path` class switched to `Retain`, with existing data bindings preserved and the Termix VolSync caches retaining their original `Delete` policy. See the [Flux handoff runbook](runbooks/flux-apps.md) and [storage guide](docs/storage.md) for operational details.
