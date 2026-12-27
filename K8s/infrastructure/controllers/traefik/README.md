# Traefik Ingress Controller

Traefik acts as the external HTTP(S) entrypoint and reverse proxy for each Talos cluster.

## Architecture

- **Helm Managed**: Deployed via official Traefik Helm chart through Flux `HelmRelease`.
- **HostPort Binding**: Binds directly to ports `80` and `443` on both Talos nodes through CNI port mapping.
- **HTTP -> HTTPS Redirect**: All traffic hitting port `80` automatically redirects to `443` (`websecure`).
- **Gateway API**: Deploys the `traefik` GatewayClass and `traefik-gateway` Gateway using the standard Gateway API provider.
- **Routing**: Workloads bind via `HTTPRoute` objects attached to `traefik-gateway`.

## Directory Structure

```
├── namespace.yaml        # 'traefik' namespace with privileged PSA for hostPort
├── helmrepository.yaml   # Traefik official Helm repository
├── helmrelease.yaml      # Traefik HelmRelease with single-node values
├── kustomization.yaml    # Kustomize aggregation
└── README.md             # Documentation
```

The self-signed fallback issuer and certificate are in [the Traefik config layer](../../configs/traefik/default-cert.yaml). The [cert-manager config](../../configs/cert-manager/certificate.yaml) issues each cluster's wildcard certificate.

