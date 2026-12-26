# Networking and ingress

## Omni Default CNI (Flannel) & Network Policies

The clusters use the Talos/Omni default Flannel CNI with native NetworkPolicy enforcement enabled:

- Flannel provides lightweight pod networking without a heavier eBPF CNI stack.
- Standard `kube-proxy` remains enabled.
- Each cluster is single-node, so pod-to-pod traffic is host-local.
- Native NetworkPolicies enforce both ingress and egress restrictions.
- Restrict workloads from reaching private LAN infrastructure unless explicitly required.
- Allow only necessary DNS, HTTPS, and application-specific egress.
- Use explicit namespace security labels where privileged or host-level access is required.

Example egress policy pattern (adjust DNS selectors and CIDR exclusions to the actual cluster networks before applying):

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: isolate-from-lan
  namespace: default
spec:
  podSelector:
    matchLabels:
      security: restricted-egress
  policyTypes:
    - Egress
  egress:
    - to:
        - namespaceSelector: {}
          podSelector:
            matchLabels:
              k8s-app: kube-dns
      ports:
        - protocol: UDP
          port: 53
        - protocol: TCP
          port: 53
    - to:
        - ipBlock:
            cidr: 0.0.0.0/0
            except:
              - 192.168.0.0/16
              - 10.0.0.0/8
              - 172.16.0.0/12
      ports:
        - protocol: TCP
          port: 443
        - protocol: TCP
          port: 80
```

## Ingress Controller, TLS, and DNS Automation

Traffic enters each cluster on its fixed node IP and is routed by Traefik:

- Traefik is deployed using the official Helm chart through Flux.
- Traefik binds ports `80` and `443` using `hostPort`.
- Gateway API (`GatewayClass`, `Gateway`, `HTTPRoute`) is the primary routing standard.
- cert-manager obtains wildcard certificates through Let's Encrypt DNS-01 challenges using Azure DNS.
- `external-dns` may be used later for DNS synchronization if required.

Hostname separation is strict:

- Home 1: `<app>.talos-1.gwebs.ca`
- Home 2: `<app>.talos-2.gwebs.ca`

Shared routes use the local cluster's hostname through Flux `CLUSTER_DOMAIN` substitution. `CLUSTER_NAME` identifies the cluster in kubeconfig contexts, metrics, and notifications.

Wildcard certificates:
- `k8s-talos-1`: `*.talos-1.gwebs.ca`
- `k8s-talos-2`: `*.talos-2.gwebs.ca`

The certificates are stored in the Traefik namespace and attached to each cluster's `traefik-gateway` HTTPS listener.
