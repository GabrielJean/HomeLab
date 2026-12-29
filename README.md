# HomeLab

> A personal infrastructure lab for learning how self-hosted services, automation, observability, networking, and reliable deployments fit together.

This repository documents and automates my homelab environment. The public manifests contain the configuration Flux needs to reconcile both clusters. Credentials are supplied through external secret stores or encrypted files.

---

## Table of Contents

- [Overview](#overview)
- [What I Built](#what-i-built)
- [Technology Stack](#technology-stack)
- [Repository Tour](#repository-tour)
- [Documentation Index](#documentation-index-table-of-contents)
  - [Kubernetes Infrastructure & Operations (`K8s/`)](#kubernetes-infrastructure--operations-k8s)
  - [Docker & Host Workloads (`Docker/`)](#docker--host-workloads-docker)
  - [Archives & Retired Experiments (`Archives/`)](#archives--retired-experiments-archives)
- [Deployment Design](#deployment-design)
- [Continuous Delivery](#continuous-delivery)
- [Engineering Decisions](#engineering-decisions)
- [Skills Demonstrated](#skills-demonstrated)
- [Scope and Safety](#scope-and-safety)
- [Selected Services](#selected-services)
- [Project Status](#project-status)

---

## Overview

HomeLab is a practical platform for building experience with the systems that support real applications after they leave a developer's laptop. The environment combines Talos Kubernetes, virtual machines, Docker Compose workloads, Ansible, monitoring, and CI/CD workflows.

The project emphasizes repeatability. Flux deploys Kubernetes workloads from Git to two independent Talos clusters. Ansible deploys AdGuard Home and keeps Ubuntu and Tailscale playbooks for backup use. GitHub Actions validates Kubernetes changes and runs Omni and Ansible deployments for matching changes.

```text
Source control
    |
    +--> Flux CD ------------> Talos Kubernetes clusters
    |
    +--> Ansible automation ---> DNS virtual machines ---> AdGuard Home
    |
    +--> GitHub Actions ------> deployment and maintenance workflows

Services ---> reverse proxy and DNS ---> local clients
Metrics  ---> monitoring stack -------> dashboards
```

## What I Built

| Area | Implementation |
| --- | --- |
| Compute platform | Proxmox VMs, including two independent single-node Talos Kubernetes clusters managed through Sidero Omni. |
| Configuration management | Flux reconciles Kubernetes manifests. Ansible deploys AdGuard Home to the DNS VMs. |
| Container platform | Kustomize bases with per-cluster workload overlays, plus a Compose project for AdGuard Home. |
| Deployment automation | GitHub Actions validates Kustomize and Omni templates, synchronizes Omni changes, and deploys AdGuard Home when its configuration changes. |
| Observability | Prometheus collects metrics in both clusters. Grafana on `k8s-talos-1` queries both, and Flux sends reconciliation error notifications through Pushover. |
| Network services | Reverse proxy, DNS filtering, dynamic DNS, and private-network access support the self-hosted applications. |
| Data services | Storage, media, and host-maintenance configuration are captured alongside the application infrastructure. |

## Technology Stack

| Category | Technologies |
| --- | --- |
| Virtualization | Proxmox-based virtual machine infrastructure |
| Kubernetes | Talos Linux, Sidero Omni, Flux CD, Kustomize, and Helm |
| Automation | Ansible and YAML playbooks |
| Containers | Docker Engine and Docker Compose |
| Continuous delivery | GitHub Actions |
| Monitoring | Prometheus, Grafana, node-exporter, kube-state-metrics, and kubelet/cAdvisor metrics |
| Networking | Traefik, AdGuard Home, private-network connectivity, and dynamic DNS tooling |
| Storage and maintenance | NAS services, SMART monitoring, scheduled tasks, and filesystem snapshot configuration |
| Self-hosted applications | Media, home automation, developer tools, dashboards, document processing, game servers, and administrative services |

## Repository Tour

| Path | Description |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Working instructions and local validation commands for Kubernetes and Ansible. |
| `K8s/` | Declarative GitOps infrastructure for Talos Linux Kubernetes clusters with Flux CD, Gateway API, Headlamp, and External Secrets Operator (Azure Workload Identity). See [`K8s/Bootstrap.md`](K8s/Bootstrap.md) for the end-to-end setup guide. |
| `Ansible/` | AdGuard Home deployment and backup playbooks for Ubuntu and Tailscale routers. |
| `Proxmox/` | Cloud-Init configuration for Ubuntu VM templates. |
| `Docker/` | AdGuard Home Compose definition. |
| `.github/workflows/` | Kubernetes validation, Omni synchronization, AdGuard Home deployment, and manual Ubuntu baseline provisioning. |
| `Archives/` | Historical infrastructure experiments and retired configuration retained for reference. |

## Documentation Index (Table of Contents)

Start here for architecture and operational guides. Workloads with their own runbooks keep them beside their manifests.

### Kubernetes Infrastructure & Operations (`K8s/`)

* **Core & Architecture**:
  * [`K8s/Bootstrap.md`](K8s/Bootstrap.md) — **End-to-End Bootstrap Guide**: Complete walkthrough for provisioning Talos Linux via Omni, Azure Workload Identity OIDC federation, External Secrets Operator, and Flux CD.
  * [Kubernetes architecture](K8s/docs/architecture.md) and [backlog](K8s/PLAN.md)
  * [`K8s/Omni/README.md`](K8s/Omni/README.md) — **Sidero Omni Operations**: Machine classes, declarative media presets, site routing patches, and Omni cluster templates.
  * [`K8s/clusters/README.md`](K8s/clusters/README.md) — **Multi-Cluster GitOps**: Flux CD architecture, independent cluster overlays, and secretless variable substitution.
* **Platform Infrastructure Components (`K8s/infrastructure/`)**:
  * [External Secrets Operator](K8s/infrastructure/controllers/external-secrets/README.md) covers Azure Key Vault, Workload Identity federation, and rotation.
  * [Headlamp](K8s/infrastructure/configs/headlamp/README.md) covers Entra ID sign-in, routing, and breakglass recovery.
  * [Traefik](K8s/infrastructure/controllers/traefik/README.md) and [Gateway API](K8s/infrastructure/controllers/gateway-api/README.md) cover ingress, listeners, and cross-namespace routing.
  * [Metrics Server](K8s/infrastructure/controllers/metrics-server/README.md) covers in-cluster resource metrics for `kubectl top` and horizontal scaling.
  * [Local Path Provisioner](K8s/infrastructure/controllers/local-path/README.md) covers the default storage class and node-local volumes.
* [Home Assistant](K8s/apps/base/homeassistant/README.md) covers the Talos 2 deployment, Zigbee device, persistent data, and Docker rollback.

### Docker & Host Workloads (`Docker/`)

* [Home Assistant operations](K8s/apps/base/homeassistant/README.md#rollback-to-docker-2) includes the Docker rollback procedure.

### Archives & Retired Experiments (`Archives/`)

* [`Archives/Terraform/modules/proxmox_vm/README.md`](Archives/Terraform/modules/proxmox_vm/README.md) — **Terraform Proxmox VM Module**: Historical Terraform module for provisioning Proxmox virtual machines.

## Deployment Design

Each cluster reconciles its own Flux entrypoint. Shared controllers install first, followed by platform configuration and the workloads selected by the cluster's app overlay. Talos and Kubernetes lifecycle changes use Omni templates and media presets. See the [Flux operations guide](K8s/clusters/README.md) and [Omni workflow](.github/workflows/omni-gitops.yml).

The [AdGuard Home playbook](Ansible/playbooks/adguardhome.yml) uses the plaintext inventory to deploy [the Compose project](Docker/adguardhome/docker-compose.yml) to both DNS VMs. From `Ansible/`, run `ansible-playbook playbooks/adguardhome.yml`. Add `--limit DNS-1` to deploy to just that host.

### Ubuntu template provisioning

Attach the [Ubuntu baseline snippet](Proxmox/cloud-init/ubuntu-base.yml) as Cloud-Init **vendor data** so Proxmox can still generate the hostname from the VM name and apply the GUI's IP, gateway, DNS, and SSH key settings. The snippet also sets up `gabriel` and `ci` with the public keys from the Ansible baseline and locks their passwords. The GUI's SSH key applies to the user selected there.

On each Proxmox host, open **Datacenter → Storage**, edit `local`, and add **Snippets** to its existing content types. With the default `local` path, copy the snippet to `/var/lib/vz/snippets/ubuntu-base.yml`. Then run the following on the Proxmox host with `VMID` set to a fresh clone's ID:

```bash
qm set "$VMID" --cicustom 'vendor=local:snippets/ubuntu-base.yml'
```

For each clone, set its name and unique static IP in Proxmox, then boot it. Use the local DNS resolver for first boot (`192.168.10.5` at Home 1 or `192.168.15.5` at Home 2). In the guest, run `cloud-init status --wait` and verify the hostname, address, and SSH access for both users. After testing a fresh clone, attach the same snippet to the template. If the VM can boot on either Proxmox host, keep the snippet available on both.

## Continuous Delivery

The [AdGuard workflow](.github/workflows/docker-deploy-ansible.yml) connects through Tailscale and runs the playbook on matching pushes to `main`. It can also be dispatched manually.

The [Ubuntu baseline workflow](.github/workflows/pve-ubuntu-base.yml) is manual-only and supports a host limit and check mode. To run either backup playbook locally, use the passlib dependency for the Ubuntu baseline and run from `Ansible/` with the vault password for the corresponding vars file:

```bash
ansible-playbook playbooks/pve-ubuntu-base.yml --ask-vault-pass --limit DNS-1
ansible-playbook playbooks/tailscale-routers.yml --ask-vault-pass --limit Tailscale-1
```

## Engineering Decisions

### Observability by Default

Both cluster overlays include [Prometheus](K8s/apps/base/monitoring/prometheus.yaml) and its exporters. [Grafana](K8s/apps/base/monitoring/grafana/) runs on `k8s-talos-1`. The [migration plan](K8s/PLAN.md) tracks the remaining alerting and logging work.

### Secrets Outside Source Control

Sensitive values are intentionally excluded from the repository. Ansible Vault protects the backup playbooks’ vars files. GitHub Actions secrets supply the SSH and Tailscale credentials for deployments.

## Skills Demonstrated

- Designing and operating a multi-service self-hosted environment.
- Automating infrastructure and deployments with Ansible.
- Building selective, path-aware deployment workflows with GitHub Actions.
- Applying secrets-management boundaries across local development, automation, and managed hosts.
- Operating reverse-proxy, DNS, monitoring, storage, and media workloads together.
- Documenting infrastructure as code while separating active configuration from archived experiments.

## Scope and Safety

This is a personal learning and experimentation environment. It may contain integrations and configuration patterns tailored to my own infrastructure, so it should not be deployed unchanged elsewhere.

To protect the environment, this repository and README do not publish:

- Credentials, tokens, private keys, certificates, or vault passwords.
- Personal data, media metadata, or deployment logs.
- Unredacted environment files.

## Selected Services

The environment hosts a varied set of services to explore different operational concerns:

| Focus | Examples of capabilities |
| --- | --- |
| Platform services | Reverse proxying, DNS, container administration, and service dashboards. |
| Reliability and visibility | Metrics collection, monitoring dashboards, health checks, and host maintenance. |
| Personal infrastructure | Home automation, media serving and management, network storage, and backup-oriented configuration. |
| Developer productivity | Source control, browser-based development, terminal access, document conversion, and AI-assisted tooling. |
| Learning and recreation | Dedicated game-server workloads and experimental self-hosted applications. |

## Project Status

Active personal project. The repository evolves as services are added, replaced, automated, or retired, with older experiments preserved under `Archives/` when they remain useful as technical reference.
