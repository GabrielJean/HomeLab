# Flux application ownership handoff

Both clusters follow the same branch. Check both sites after any change. The existing `apps` object now applies only the definitions under `K8s/apps/<site>/flux/`. Its old path remains a complete local render so the previous object can reconcile safely while the new revision propagates.

| Group | Home 1 | Home 2 | Timeout |
|---|---|---|---|
| apps-monitoring | Monitoring and Grafana | Monitoring | 5m |
| apps-critical | Termix, Homepage, Upsnap, Gitea | Termix standby, Homepage, Upsnap, Home Assistant, Portainer route | 10m |
| apps-media | Plex and PlexApps | — | 10m |
| apps-games | Zomboid and Satisfactory | — | 30m |
| apps-automation | Bots, DNS updater, Finglass, Hermes, Stirling PDF, Windmill | — | 15m |

Each child depends on `infra-configs` and waits for its workloads. Parent readiness means the definitions applied. To suspend reconciliation of a workload group, suspend the child through Git. Suspending only the parent leaves children running.

## First deployment

1. Keep the parent's `prune: false` in the first release. Avoid simultaneous workload removals. Each child starts with an empty inventory and prunes only its own subsequent removals. The deletion check reports the expected owner changes. Investigate any missing object.
2. Verify every child reaches Ready at the intended revision. Inspect the parent inventory for child definitions only. Check one owner per workload and confirm PVC bindings against the pre-change inventory.

```bash
for context in admin@k8s-talos-{2,1}; do
  kubectl --context "$context" -n flux-system get kustomizations
  kubectl --context "$context" -n flux-system get kustomization apps \
    -o jsonpath='{range .status.inventory.entries[*]}{.id}{"\n"}{end}'
  kubectl --context "$context" get deployments,pvc -A -L kustomize.toolkit.fluxcd.io/name
done
```

3. Confirm Termix is at zero on Home 2 and only Home 1 has Vault mounts and Samba. Check the Satisfactory replica override under `apps-games`.
4. Only after both inventories have transferred, restore `prune: true` in both parent `apps.yaml` files in a separate change. Child `deletionPolicy: Orphan` preserves workloads on removal of an entire group. Review leftovers deliberately.

## Rollback

Keep the child paths available. First suspend the children in Git and verify they are suspended. Restore the parent’s aggregate path, original substitutions, wait setting and Satisfactory ignore rule with pruning disabled. Verify that the parent owns every workload again. Remove the suspended child definitions only after checking their Orphan policy. If the parent no longer tracks those definitions, remove the orphaned Kustomizations explicitly after verifying ownership. Restore parent pruning after its inventory contains only the original workloads. Avoid a blind revert while both generations are reconciling.
