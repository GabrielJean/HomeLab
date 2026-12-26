# Kubernetes utility images

The [image workflow](../../.github/workflows/k8s-images.yml) builds Linux AMD64 images for the PIA WireGuard init container and the Hermes gateway on pushes to main that change the build inputs. Pull requests build and smoke test without publishing. Manual runs on main also publish. The PIA script remains in its ConfigMap. Hermes uses the [existing versioned installer](../apps/base/hermes/install-tools.sh) at build time. Neither image needs application credentials during the build.

Build locally from the repository root with Docker BuildKit.

```bash
for tool in pia hermes; do
  docker build --platform linux/amd64 -f "K8s/images/$tool.Dockerfile" \
    -t "homelab-$tool:test" K8s/apps/base/hermes
done
```

## Automatic updates

- Renovate checks the Dockerfile base images on Saturdays before 06:00 Toronto time. Minor, patch and digest updates can merge after checks. Major upgrades require review. The repository’s three-day release age and Hermes CLI version rules still apply.
- Every Saturday at 12:17 UTC, Actions rebuilds from scratch to refresh APK and APT packages even if the base digest has not changed. Each successful build publishes the exact upstream tag from its Dockerfile (such as `3.25.1` for Alpine or `v1.0.8` for Hermes), the unique `<commit>-<run-id>-<attempt>` tag and `stable`. Rebuilds move the upstream tag and `stable`. The OCI version and revision labels record the upstream version and Git commit.
- Deployments use `stable@sha256:…`. Renovate cannot determine GHCR release timestamps for these two internal packages. Their digest rule allows a missing timestamp. Upstream dependency age checks are unchanged. The tag lets Renovate find updates. Kubernetes pulls the pinned digest. Renovate groups digest changes into a separate PR in the Saturday window. A Saturday rebuild normally reaches Git the following Saturday.
- Flux applies the merged PR on Home 1. Check `apps-media` for PIA and `apps-automation` for Hermes. A new digest restarts the torrents pod. Hermes stays at its declared replica count. Neither workload runs on Home 2.

## Manual promotion or rollback

Use the reviewed image reference from a successful workflow summary. Verify anonymous pull access before deployment. For example, with the full reference in `$IMAGE`:

```bash
python3 K8s/images/promote.py pia "$IMAGE"
python3 scripts/validate-k8s.py
```

Use `hermes` for the gateway. Review the diff and publish through Git. To roll back, restore the previous digest and hold any PR proposing the faulty digest.

## Weekly registry cleanup

The [cleanup workflow](../../.github/workflows/k8s-image-cleanup.yml) runs Sundays at 13:17 UTC on main. It handles only `homelab-pia` and `homelab-hermes`. Use **Run workflow** on main with **apply** unchecked to preview. The log reports registry version counts and the exact candidate digests. Multiple tags on one digest count as one build.

Cleanup keeps the five newest builds per image, anything younger than 14 days, `stable`, current Git pins, and digests used by live Deployments, ReplicaSets and Pods. Tag a release `keep-<reason>` to preserve it beyond Kubernetes rollback history. Other unrecognized tags are also protected. Only untagged child manifests belonging exclusively to expired releases are eligible. Unidentified leftovers are left alone.

Each job uses a ten-minute Omni kubeconfig for the `homelab:ghcr-inventory` group to list workloads in the two Home 1 namespaces. It reads no application secrets. Missing live or Git pins, an incomplete registry inventory or a failed lookup stops cleanup for the affected package. Update the inventory scope before using either package in another namespace or cluster. Publishing and cleanup share a per-image concurrency lock.

Test locally with `python3 -B K8s/images/test_cleanup.py`. No registry credentials are required for the tests.
