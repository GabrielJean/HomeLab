# Networking and ingress

[Architecture overview](architecture.md)

## Contents

- [Networking and traffic](#networking-and-traffic)
  - [Network policies](#network-policies)
  - [Web ingress, certificates, and DNS](#web-ingress-certificates-and-dns)
  - [Tailnet and LAN routing](#tailnet-and-lan-routing)

## Networking and traffic

Flannel provides the pod network, kube-proxy implements Kubernetes Service routing, and Talos enforces NetworkPolicies. Apps normally use ClusterIP Services. Workloads that need a node port, LAN broadcast, device, or host routing use explicit host ports or host networking. Namespace security settings and workload policies define the permissions needed for those exceptions. [Networking and ingress](networking.md)

### Network policies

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

### Web ingress, certificates, and DNS

The web request path is **site DNS → Talos node → Traefik Gateway → HTTPRoute → Service → pod**. Traefik binds node ports 80 and 443 with `hostPort`, redirects HTTP to HTTPS, and serves the `traefik/traefik-gateway` listeners. The Gateway controller uses the Standard Gateway API bundle. Standard web routes target Services; the chart manages the Gateway and GatewayClass. [Traefik release](../infrastructure/controllers/traefik/helmrelease.yaml) · [Gateway API bundle](../infrastructure/controllers/gateway-api/)

cert-manager uses Let's Encrypt DNS-01 and Azure DNS to issue a certificate for each site apex and its wildcard. The certificate is written to the `wildcard-cluster-tls` Secret in the Traefik namespace and attached to the HTTPS listener. Shared routes take their site hostname from Flux rather than duplicating a route per cluster. [Certificate management](../infrastructure/controllers/cert-manager/README.md)

The Home 1 DNS updater checks the residential WAN address on a schedule and updates the Azure DNS gaming record and its aliases. The game servers use their own host ports and network policies. Samba serves SMB on the Home 1 node. Plex uses host networking and also has an HTTPS route through Traefik. Home Assistant and UpSnap use host networking for their LAN integrations. [DNS updater](../apps/base/dns-updater/README.md) · [Game manifests](../apps/base/) · [Samba manifests](../infrastructure/overlays/k8s-talos-1/samba/)

### Tailnet and LAN routing

The Tailscale operator manages Kubernetes-specific Tailnet endpoints. The separate host-network Tailscale gateway on each node forwards traffic between the LANs. LAN clients route the other site's subnet to the local Talos node. The gateway advertises its local subnet, accepts the remote subnet routes, uses subnet SNAT, and persists its own machine state in a Kubernetes Secret. Omni supplies the host forwarding and static route configuration. The operator and the LAN gateway serve distinct traffic paths. [Tailscale routing and verification](../infrastructure/configs/tailscale/README.md)
