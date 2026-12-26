# HomeLab

> A personal infrastructure lab for learning how self-hosted services, automation, observability, networking, and reliable deployments fit together.

This repository documents and automates my homelab environment. The public manifests contain the configuration Flux needs to reconcile both clusters. Credentials, private inventory values, and personal identities are supplied through external secret stores or encrypted files.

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

The project emphasizes repeatability. Flux deploys Kubernetes workloads from Git to two independent Talos clusters. Ansible configures Ubuntu VMs and deploys the remaining Docker Compose workloads. GitHub Actions validates Kubernetes changes and runs Omni and Ansible deployments for matching changes.

```text
Source control
    |
    +--> Flux CD ------------> Talos Kubernetes clusters
    |
    +--> Ansible automation ---> virtual machines ---> Docker Compose services
    |
    +--> GitHub Actions ------> deployment and maintenance workflows

Services ---> reverse proxy and DNS ---> local clients
Metrics  ---> monitoring stack -------> dashboards
```

## What I Built

| Area | Implementation |
| --- | --- |
| Compute platform | Proxmox VMs, including two independent single-node Talos Kubernetes clusters managed through Sidero Omni. |
| Configuration management | Flux reconciles Kubernetes manifests. Ansible provisions Ubuntu hosts and deploys Docker Compose stacks. |
| Container platform | Kustomize bases with per-cluster workload overlays, plus standalone Compose projects for services on Ubuntu VMs. |
| Deployment automation | GitHub Actions validates Kustomize and Omni templates, synchronizes Omni changes, and scopes Docker deployments by changed application when possible. |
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
| `Ansible/` | Ubuntu VM baseline, Docker Compose deployment, and a Tailscale router playbook. |
| `Ansible/roles/` | Reusable Ansible tasks for reachability checks, Docker installation, Compose deployment, and deployment cleanup. |
| `Docker/` | Self-contained Docker Compose projects. Each application owns its Compose definition and non-sensitive supporting configuration. |
| `.github/workflows/` | Kubernetes validation, Omni synchronization, selective Docker deployment, and Ubuntu baseline provisioning. |
| `Archives/` | Historical infrastructure experiments and retired configuration retained for reference. |

## Documentation Index (Table of Contents)

Start here for architecture and operational guides. Workloads with their own runbooks keep them beside their manifests.

### Kubernetes Infrastructure & Operations (`K8s/`)

* **Core & Architecture**:
  * [`K8s/Bootstrap.md`](K8s/Bootstrap.md) — **End-to-End Bootstrap Guide**: Complete walkthrough for provisioning Talos Linux via Omni, Azure Workload Identity OIDC federation, External Secrets Operator, and Flux CD.
  * [`K8s/PLAN.md`](K8s/PLAN.md) — **Kubernetes Migration Plan**: Architectural specifications and phased migration roadmap from Docker Compose to Talos Linux.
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

* [Home Assistant Compose rollback](Docker/homeassistant/README-zigbee-usb.md) covers the Zigbee device alias on the Ubuntu Docker VM.

### Archives & Retired Experiments (`Archives/`)

* [`Archives/Terraform/modules/proxmox_vm/README.md`](Archives/Terraform/modules/proxmox_vm/README.md) — **Terraform Proxmox VM Module**: Historical Terraform module for provisioning Proxmox virtual machines.

## Deployment Design

Each cluster reconciles its own Flux entrypoint. Shared controllers install first, followed by platform configuration and the workloads selected by the cluster's app overlay. Talos and Kubernetes lifecycle changes use Omni templates and media presets. See the [Flux operations guide](K8s/clusters/README.md) and [Omni workflow](.github/workflows/omni-gitops.yml).

For Docker Compose workloads, Ansible follows the site playbooks:

1. Each application is defined in its own directory under `Docker/`.
2. An Ansible playbook maps application stacks to their intended host groups.
3. The Docker deployment role copies the requested application definition to the target host.
4. Docker Compose starts, recreates, pulls, or builds the stack according to its declared deployment options.
5. Asynchronous Compose jobs allow independent applications to deploy in parallel while Ansible waits for completion.

This approach keeps the source repository as the desired-state definition without introducing the operational complexity of a full container orchestrator for every workload.

## Continuous Delivery

The deployment workflow is designed to reduce unnecessary changes:

1. A push that changes Docker-related files starts the workflow.
2. The workflow identifies which application directories changed.
3. Known application-to-host mappings select the smallest relevant deployment scope.
4. Broad or shared changes fall back to a full deployment for safety.
5. Jobs connect through the private network, unlock the encrypted inventory at run time, and execute the matching Ansible playbook.

The [Ubuntu baseline workflow](.github/workflows/pve-ubuntu-base.yml) runs on matching pushes to `main` and can be dispatched manually with a host limit and check mode. The baseline configures `unattended-upgrades` on the managed Ubuntu VMs.

## Engineering Decisions

### Compose Per Application

Each service is isolated in its own Compose project rather than being collected in a single large file. This makes configuration easier to understand, changes easier to review, and deployments easier to target.

### Ansible as the Control Plane

Ansible connects the repository to the running infrastructure. It installs prerequisites, copies desired application state, starts enabled stacks, stops intentionally disabled stacks, and cleans up application directories that are no longer declared for a host.

### Selective Deployments

The CI workflow detects changed application directories and limits deployments accordingly. This reduces the blast radius and feedback time of routine service updates, while retaining a safe full-deployment fallback for shared changes.

### Observability by Default

Both cluster overlays include [Prometheus](K8s/apps/base/monitoring/prometheus.yaml) and its exporters. [Grafana](K8s/apps/base/monitoring/grafana/) runs on `k8s-talos-1`. The [migration plan](K8s/PLAN.md) tracks the remaining alerting and logging work.

### Secrets Outside Source Control

Sensitive values are intentionally excluded from the repository. Encrypted inventory data, ignored environment files, and CI secret storage keep credentials and private infrastructure details separate from the code that defines the platform.

## Skills Demonstrated

- Designing and operating a multi-service self-hosted environment.
- Automating infrastructure and deployments with Ansible.
- Structuring Docker Compose applications for independent lifecycle management.
- Building selective, path-aware deployment workflows with GitHub Actions.
- Applying secrets-management boundaries across local development, automation, and managed hosts.
- Operating reverse-proxy, DNS, monitoring, storage, and media workloads together.
- Documenting infrastructure as code while separating active configuration from archived experiments.

## Scope and Safety

This is a personal learning and experimentation environment. It may contain integrations and configuration patterns tailored to my own infrastructure, so it should not be deployed unchanged elsewhere.

To protect the environment, this repository and README do not publish:

- Credentials, tokens, private keys, certificates, or vault passwords.
- Private inventory values, personal data, media metadata, or deployment logs.
- Unredacted environment files or infrastructure inventory values.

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
