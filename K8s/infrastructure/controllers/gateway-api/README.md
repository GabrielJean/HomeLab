# Kubernetes Gateway API

This directory vendors the upstream [Gateway API v1.6.1 Standard bundle](https://github.com/kubernetes-sigs/gateway-api/releases/tag/v1.6.1). Flux applies the bundle in `infra-controllers`. The two clusters use `GatewayClass`, `Gateway`, and `HTTPRoute`.

## Architecture

The Gateway API is the modern successor to Kubernetes Ingress:
- **Role-Oriented**: Platform operators manage `GatewayClass` and `Gateway` listeners (ports, TLS), while application developers manage `HTTPRoute` objects attached to the Gateway.
- **Controller**: Traefik acts as the Gateway controller via its `kubernetesGateway` provider (`controllerName: traefik.io/gateway-controller`).
- **Providers** The Traefik Helm release uses the standard Gateway API provider.

After changing the bundle or provider, check the `infra-controllers` and `infra-configs` Flux stages on both sites, then verify the HTTPS hostnames and their certificates. The upstream safe-upgrades admission policy blocks a switch back to the Experimental channel by default, so review the Gateway API upgrade procedure before restoring that bundle.

## Example: Routing an Application with `HTTPRoute`

Developers can expose services without touching global listener or TLS configurations:

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: my-app
  namespace: my-namespace
spec:
  parentRefs:
    - name: traefik-gateway
      namespace: traefik
  hostnames:
    - "myapp.talos-1.gwebs.ca"
  rules:
    - matches:
        - path:
            type: PathPrefix
            value: /
      backendRefs:
        - name: my-app-service
          port: 8080
```


