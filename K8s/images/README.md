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
- Every Saturday at 12:17 UTC, Actions rebuilds from scratch to refresh APK and APT packages even if the base digest has not changed. Each successful build publishes a unique run tag and moves its own `stable` tag.
- Deployments use `stable@sha256:…`. Renovate cannot determine GHCR release timestamps for these two internal packages. Their digest rule allows a missing timestamp. Upstream dependency age checks are unchanged. The tag lets Renovate find updates. Kubernetes pulls the pinned digest. Renovate groups digest changes into a separate PR in the Saturday window. A Saturday rebuild normally reaches Git the following Saturday.
- Flux applies the merged PR on Home 1. Check `apps-media` for PIA and `apps-automation` for Hermes. A new digest restarts the torrents pod. Hermes stays at its declared replica count. Neither workload runs on Home 2.

## Manual promotion or rollback

Use the reviewed image reference from a successful workflow summary. Verify anonymous pull access before deployment. For example, with the full reference in `$IMAGE`:

```bash
python3 K8s/images/promote.py pia "$IMAGE"
python3 scripts/validate-k8s.py
```

Use `hermes` for the gateway. Review the diff and publish through Git. To roll back, restore the previous digest and hold any PR proposing the faulty digest.
