# Kubernetes utility images

The [image workflow](../../.github/workflows/k8s-images.yml) builds Linux AMD64 images for the PIA WireGuard init container and the Hermes gateway on pushes to main that change the build inputs. Manual runs on main also publish. The PIA script remains in its ConfigMap. Hermes uses the [existing versioned installer](../apps/base/hermes/install-tools.sh) at build time. Neither image needs application credentials during the build.

Build locally from the repository root with Docker BuildKit.

```bash
for tool in pia hermes; do
  docker build --platform linux/amd64 -f "K8s/images/$tool.Dockerfile" \
    -t "homelab-$tool:test" K8s/apps/base/hermes
done
```

## Promote a release

1. Check the workflow summary for the published digest. Verify that the package is pullable by the node. New GHCR packages can be private. The deployments currently have no registry credentials.
2. Run the matching `python3 K8s/images/promote.py` command from the summary on a clean branch. The first promotion removes runtime package installation. Later promotions change only the digest. Review the diff, especially any changes to Hermes mounts.
3. Run `python3 scripts/validate-k8s.py` and submit the manifest changes through Git. Verify `apps-media` for PIA or `apps-automation` for Hermes. Preserve Hermes's desired replica count. Revert the promotion commit to roll back.

Publishing and promotion are separate so Flux never depends on a package that has not finished building.
