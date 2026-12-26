# Kubernetes Clusters Bootstrap Guide

End-to-end operational guide for provisioning, bootstrapping, and operating the two independent homelab Talos Linux Kubernetes clusters from scratch: **`k8s-talos-1`** (Home 1) and **`k8s-talos-2`** (Home 2).

---

## Table of Contents

- [Architecture Overview](#architecture-overview)
- [Prerequisites & Tools](#prerequisites--tools)
  - [1. Install CLI Tooling](#1-install-cli-tooling)
  - [2. Authenticate Omni CLI](#2-authenticate-omni-cli)
  - [3. Azure Infrastructure Setup](#3-azure-infrastructure-setup)
- [Step-by-Step Bootstrap Walkthrough](#step-by-step-bootstrap-walkthrough)
  - [Step 1: Register Media Presets & Download ISO](#step-1-register-media-presets--download-iso)
  - [Step 2: Create & Boot the Proxmox VM](#step-2-create--boot-the-proxmox-vm)
  - [Step 3: Label Machine & Sync Omni Cluster Template](#step-3-label-machine--sync-omni-cluster-template)
  - [Step 4: Fetch Admin Kubeconfig](#step-4-fetch-admin-kubeconfig)
  - [Step 5: Establish Azure Workload Identity Federation (Path 2)](#step-5-establish-azure-workload-identity-federation-path-2)
  - [Step 6: Populate Secrets in Azure Key Vault](#step-6-populate-secrets-in-azure-key-vault)
  - [Step 7: Bootstrap Flux GitOps & Platform Stack](#step-7-bootstrap-flux-gitops--platform-stack)
- [Verification & Day-to-Day Operations](#verification--day-to-day-operations)
  - [1. Verify Flux Reconciliation](#1-verify-flux-reconciliation)
  - [2. Verify External Secrets & Key Vault Sync](#2-verify-external-secrets--key-vault-sync)
  - [3. Verify Dynamic RBAC Binding](#3-verify-dynamic-rbac-binding)
  - [4. Log Into Headlamp Web Dashboard](#4-log-into-headlamp-web-dashboard)
- [Secret Expiration & Maintenance Runbook](#secret-expiration--maintenance-runbook)
- [Summary Cheat Sheet](#summary-cheat-sheet)
- [Documentation & Component Reference](#documentation--component-reference)

---

## Architecture Overview

```text
               +-------------------------------------------------+
               |             Sidero Omni SaaS Control            |
               |            https://omni.siderolabs.com          |
               +-----------------------+-------------------------+
                                       |
                     (SideroLink Mesh  | Zero Inbound WAN Ports)
                                       |
               +-----------------------+-------------------------+
               |                                                 |
               v                                                 v
      +-------------------+                             +-------------------+
      | Node: talos-1     |                             | Node: talos-2     |
      | Cluster:          |                             | Cluster:          |
      |   k8s-talos-1     |                             |   k8s-talos-2     |
      | Host: pve-1       |                             | Host: pve-2       |
      | Location: Home 1  |                             | Location: Home 2  |
      +-------------------+                             +-------------------+
               |                                                 |
               | (Runs Flux CD & External Secrets)               | (Runs Flux CD & External Secrets)
               v                                                 v
  +---------------------------+                     +---------------------------+
  |    Azure Storage (oidc)   |                     |     Azure Key Vault       |
  |  Public Discovery & JWKS  |                     |        gjtaloskv          |
  +-------------+-------------+                     +-------------+-------------+
                |                                                 |
                +-----------------------+-------------------------+
                                        | (Workload Identity Federation)
                                        v
               +-------------------------------------------------+
               |             Microsoft Entra ID (OIDC)           |
               |            Directory: 10b7061b-f2d0...          |
               +-----------------------+-------------------------+
                                        |
                          (Public HTTPS Pull Sync)
                                        |
                                        v
               +-------------------------------------------------+
               |              Public GitHub Monorepo             |
               |      https://github.com/GabrielJean/HomeLab     |
               +-------------------------------------------------+
```

| Layer | Component | Role |
| :--- | :--- | :--- |
| **OS & Hardware** | **Talos Linux** | Immutable, API-driven Linux OS with schedulable single-node control plane |
| **Management** | **Sidero Omni SaaS** | Machine registration, WireGuard SideroLink tunnels, OS lifecycle |
| **Networking** | **Flannel CNI** | Host networking with native NetworkPolicies enabled |
| **GitOps Engine** | **Flux CD** | Declarative state reconciliation directly from GitHub over HTTPS |
| **Secrets Engine** | **External Secrets Operator** | 100% secretless Workload Identity federation with Azure Key Vault |
| **OIDC Discovery** | **Azure Blob Storage (`gjtalossa`)** | Hosts public cluster `.well-known/openid-configuration` & JWKS keys |
| **Secret Store** | **Azure Key Vault (`gjtaloskv`)** | Cloud vault storing OIDC client secrets and sensitive identities |
| **Dashboard** | **Headlamp** | In-cluster web dashboard with Entra ID SSO and pre-loaded Flux plugin |
| **Ingress & TLS** | **Traefik + Gateway API** | HostPort (80/443) entrypoint routing via Kubernetes Gateway API `HTTPRoute` |
| **Host Storage** | **Local Path Provisioner** | Host-path PVC storage provisioner under `/var/local-path-provisioner` |

---

## Prerequisites & Tools

### 1. Install CLI Tooling
Run the automated tool installer to ensure `omnictl`, `kubectl`, `helm`, `flux`, and `k9s` are installed:

```bash
# From the repository root
./install-tools.sh
```

### 2. Authenticate Omni CLI
Merge your Omni service account / user credentials into your local environment:

```bash
omnictl config merge <path-to-omni-auth-download>.yaml
omnictl get machines
```

### 3. Azure Infrastructure Setup
Ensure the following resources are active in Microsoft Azure:
- **Azure Storage Account**: `gjtalossa` (with a publicly accessible container named `oidc`).
- **Azure Key Vault**: `gjtaloskv` (`https://gjtaloskv.vault.azure.net/`).
- **Microsoft Entra ID App Registration**:
  - **Application (client) ID**: `e1d55ddd-3453-4a91-9842-aa7d7dc620a3`
  - **Directory (tenant) ID**: `10b7061b-f2d0-4778-8cae-2666faf4af25`
  - **Web Redirect URIs**:
    - `https://headlamp.talos-1.gwebs.ca/oidc-callback`
    - `https://headlamp.talos-2.gwebs.ca/oidc-callback`

---

## Step-by-Step Bootstrap Walkthrough

### Step 1: Register Media Presets & Download ISO

From the repository root:

```bash
# 1. Apply declarative media presets to Omni
omnictl apply -f K8s/Omni/media/

# 2. Download the customized Talos ISO for each host
omnictl media download talos-1 --output ~/Downloads/
omnictl media download talos-2 --output ~/Downloads/
```

Both presets include the QEMU Guest Agent. The media files specify the Talos version and enabled extensions.

---

### Step 2: Create & Boot the Proxmox VM

1. Upload the downloaded ISO to Proxmox (`pve-1` for Home 1, `pve-2` for Home 2).
2. Create a VM with recommended specs:
   - **CPU**: 4 vCPU (Type: `host`)
   - **RAM**: 8–16 GB
   - **Disk**: 60–100 GB SSD (SCSI / VirtIO SCSI single)
   - **Network**: Bridge to local LAN (VirtIO)
   - **Options**: Enable **QEMU Guest Agent**
3. Attach the ISO as CD-ROM and power on the VM.

---

### Step 3: Label Machine & Sync Omni Cluster Template

Once booted, the node connects securely to Omni via SideroLink:

```bash
# 1. Apply the Machine Classes to Omni
omnictl apply -f K8s/Omni/classes/

# 2. View discovered machines
omnictl get machines
```

In the Omni dashboard (or via CLI), assign the matching label to the discovered machine:
* For Home 1 VM: Add label **`pve-1`**
* For Home 2 VM: Add label **`pve-2`**

Now trigger declarative cluster provisioning:

```bash
# For Cluster 1 (Home 1):
omnictl cluster template sync -f K8s/Omni/clusters/k8s-talos-1.yaml

# For Cluster 2 (Home 2):
omnictl cluster template sync -f K8s/Omni/clusters/k8s-talos-2.yaml
```

**What Omni does:**
- Partitions the disk and installs Talos Linux.
- Bootstraps single-node etcd and control plane.
- Injects `KubeServiceAccountConfig` with `--service-account-issuer=https://gjtalossa.blob.core.windows.net/oidc/<cluster>`.
- Enables Flannel NetworkPolicies and site-to-site routes.

---

### Step 4: Fetch Admin Kubeconfig

Retrieve the admin kubeconfig routed through Omni's secure proxy:

```bash
# Cluster 1 (k8s-talos-1):
omnictl kubeconfig -c k8s-talos-1 --service-account --user admin --force-context-name admin@k8s-talos-1 --force
kubectl --context admin@k8s-talos-1 get nodes

# Cluster 2 (k8s-talos-2):
omnictl kubeconfig -c k8s-talos-2 --service-account --user admin --force-context-name admin@k8s-talos-2 --force
kubectl --context admin@k8s-talos-2 get nodes
```

Verify that the node status reports `Ready`.

---

### Step 5: Establish Azure Workload Identity Federation (Path 2)

Each cluster acts as an independent OIDC identity provider.

#### 1. Extract Cluster Public Signing Keys
```bash
# For talos-1:
kubectl --context admin@k8s-talos-1 get --raw /openid/v1/jwks > jwks-talos-1.json

# For talos-2:
kubectl --context admin@k8s-talos-2 get --raw /openid/v1/jwks > jwks-talos-2.json
```

#### 2. Create the Discovery Document
Create `.well-known/openid-configuration` with the cluster's issuer URL:
```json
{
  "issuer": "https://gjtalossa.blob.core.windows.net/oidc/talos-1",
  "jwks_uri": "https://gjtalossa.blob.core.windows.net/oidc/talos-1/openid/v1/jwks",
  "response_types_supported": ["id_token"],
  "subject_types_supported": ["public"],
  "id_token_signing_alg_values_supported": ["RS256"]
}
```
*(Replace `talos-1` with `talos-2` for Cluster 2).*

#### 3. Upload to Azure Blob Storage
Upload to container `oidc` on `gjtalossa.blob.core.windows.net`:
- `oidc/talos-1/.well-known/openid-configuration`
- `oidc/talos-1/openid/v1/jwks`
- `oidc/talos-2/.well-known/openid-configuration`
- `oidc/talos-2/openid/v1/jwks`

Verify that both URLs are publicly reachable with HTTP 200:
```bash
curl -sI https://gjtalossa.blob.core.windows.net/oidc/talos-1/.well-known/openid-configuration | head -n 1
curl -sI https://gjtalossa.blob.core.windows.net/oidc/talos-1/openid/v1/jwks | head -n 1
```

#### 4. Configure Federated Identity Credentials in Azure
In the Azure Portal ➔ **Microsoft Entra ID** ➔ **App registrations** ➔ `e1d55ddd-3453-4a91-9842-aa7d7dc620a3` ➔ **Certificates & secrets** ➔ **Federated credentials**:

Add a federated credential for each cluster:
* **Issuer**: `https://gjtalossa.blob.core.windows.net/oidc/<cluster>`
* **Subject identifier**: `system:serviceaccount:external-secrets:external-secrets`
* **Name**: `k8s-<cluster>-eso` (e.g. `k8s-talos-1-eso`)
* **Audience**: `api://AzureADTokenExchange`

---

### Step 6: Populate Secrets in Azure Key Vault

In Azure Key Vault (`https://gjtaloskv.vault.azure.net/`) ➔ **Objects** ➔ **Secrets**:

| Secret Name | Value | Purpose |
| :--- | :--- | :--- |
| **`k8s-app-secret`** | *Client Secret Value from Entra ID* | Used by Headlamp (OIDC) and cert-manager (Azure DNS). *(Valid until Oct 23, 2028)*. |
| **`headlamp-admin-email`** | *Admin email address* | Injected dynamically by Flux into Kubernetes RBAC (`oidc-admin` ClusterRoleBinding) so personal emails never appear in Git. |
| **`azure-subscription-id`** | *Azure DNS subscription ID* | Injected by Flux into the cert-manager ClusterIssuers. |
| **`pushover-token`** | *Pushover Application API Token* | API token generated for Flux in Pushover dashboard under "Your Applications". |
| **`pushover-user-key`** | *Pushover User Key* | 30-character Pushover User Key to route notifications to your devices. |

---

### Step 7: Bootstrap Flux GitOps & Platform Stack

Flux pulls the public repository over HTTPS. From the repository root, install the Flux components before applying the cluster overlay. Flux then installs platform controllers and applies their configuration in stages.

#### For Cluster 1 (`k8s-talos-1`):
```bash
# 1. Install Flux namespace, CRDs, and controllers
kubectl --context admin@k8s-talos-1 apply -f K8s/clusters/k8s-talos-1/flux-system/gotk-components.yaml

# 2. Apply the cluster synchronization overlay
kubectl --context admin@k8s-talos-1 apply -k K8s/clusters/k8s-talos-1
```

#### For Cluster 2 (`k8s-talos-2`):
```bash
# 1. Install Flux namespace, CRDs, and controllers
kubectl --context admin@k8s-talos-2 apply -f K8s/clusters/k8s-talos-2/flux-system/gotk-components.yaml

# 2. Apply the cluster synchronization overlay
kubectl --context admin@k8s-talos-2 apply -k K8s/clusters/k8s-talos-2
```

**What happens automatically in staged order:**
1. **Flux Root (`flux-system`)**: Starts up and pulls `https://github.com/GabrielJean/HomeLab.git` anonymously over HTTPS.
2. **Stage 1 (`infra-controllers`)**: Reconciles CRD bundles and core operators using Flux's server-side apply (Gateway API, cert-manager, External Secrets Operator, Traefik, Local Path Storage, Metrics Server, Tailscale, VolSync).
3. **Stage 2 (`infra-configs`)**: Once controllers are ready, reconciles `ClusterSecretStore`, `cluster-secrets` via Workload Identity, Let's Encrypt `ClusterIssuer`, wildcard TLS `Certificate`, dynamic RBAC, and Headlamp dashboard.
4. **Stage 3 (`apps`)**: Creates the site’s `apps-*` Kustomizations. Check each group separately using the [handoff runbook](runbooks/flux-apps.md).

---

## Verification & Day-to-Day Operations

### 1. Verify Flux Reconciliation
```bash
kubectl --context admin@<cluster> -n flux-system get kustomizations
```
All entries (`flux-system`, `infra-controllers`, `infra-configs`, `apps` and each `apps-*` group) should report **`READY: True`**.

### 2. Verify External Secrets & Key Vault Sync
```bash
kubectl --context admin@<cluster> get externalsecrets -A
```
Expected output:
```text
NAMESPACE     NAME              STORETYPE            STORE            STATUS         READY   LAST SYNC
flux-system   cluster-secrets   ClusterSecretStore   azure-keyvault   SecretSynced   True    1m
headlamp      headlamp-oidc     ClusterSecretStore   azure-keyvault   SecretSynced   True    1m
```

### 3. Verify Dynamic RBAC Binding
Verify that your email was injected into `oidc-admin` without appearing in Git:
```bash
kubectl --context admin@<cluster> get clusterrolebinding oidc-admin -o jsonpath='{.subjects}'
```

### 4. Log Into Headlamp Web Dashboard
- Open `https://headlamp.<cluster-domain>.gwebs.ca` using `talos-1` or `talos-2` as the cluster domain.
- Click **Log in with Microsoft** and authenticate with your Entra ID credentials.
- Full cluster visibility and a dedicated **Flux** GitOps sidebar tab will be available.

#### Emergency Breakglass Token (Offline / Recovery)
Use an existing independent administrator kubeconfig. The Omni service-account contexts work without an interactive Entra login while the Omni proxy is reachable. For a WAN outage, prepare and test a direct LAN admin context separately and keep it in secure offline storage.

Choose the affected context explicitly. Verify API access and permission before requesting a token.

```bash
context=admin@k8s-talos-1  # or admin@k8s-talos-2
kubectl --context "$context" get nodes
kubectl --context "$context" -n headlamp auth can-i create serviceaccounts/token
```

If the check returns `yes` and Headlamp access is needed, run this in a private, unrecorded terminal. Pipe the result directly into a local clipboard utility (Linux Wayland example).

```bash
kubectl --context "$context" -n headlamp create token headlamp-breakglass --duration=10m | wl-copy --trim-newline
```

Use token login on the matching site's Headlamp, clear the clipboard with `wl-copy --clear` and sign out after recovery. Keep tokens out of logs and clipboard history. If the UI is unavailable, use the administrator context directly. After the migration, verify each context returns no object for:

```bash
kubectl --context "$context" -n headlamp get secret headlamp-breakglass-token --ignore-not-found -o name
```

---

## Secret Expiration & Maintenance Runbook

> [!WARNING]
> **Client Secret Expiration**:
> The Entra ID client secret (`k8s-app-secret`) is valid until **October 23, 2028**.

If authentication suddenly fails:
1. **Symptom**: Microsoft returns error `AADSTS7000222` ("The provided client secret keys are expired").
2. **Immediate Access**: Use the breakglass token above to access Headlamp.
3. **Renewal Procedure**:
   - In Microsoft Entra ID App Registration ➔ **Certificates & secrets** ➔ **+ New client secret**.
   - Copy the value.
   - In Azure Key Vault (`gjtaloskv`) ➔ **Secrets** ➔ `k8s-app-secret` ➔ **+ New version** and paste the value.
   - Follow the [shared secret rotation runbook](infrastructure/controllers/external-secrets/README.md#secret-lifecycle-expiration--failure-runbook) to verify synchronization and restart affected deployments.

---

## Summary Cheat Sheet

| Task | Cluster 1 (`k8s-talos-1`) | Cluster 2 (`k8s-talos-2`) |
| :--- | :--- | :--- |
| **Sync Omni Template** | `omnictl cluster template sync -f K8s/Omni/clusters/k8s-talos-1.yaml` | `omnictl cluster template sync -f K8s/Omni/clusters/k8s-talos-2.yaml` |
| **Fetch Kubeconfig** | `omnictl kubeconfig -c k8s-talos-1 --service-account --user admin --force-context-name admin@k8s-talos-1 --force` | `omnictl kubeconfig -c k8s-talos-2 --service-account --user admin --force-context-name admin@k8s-talos-2 --force` |
| **Bootstrap GitOps** | [Cluster 1 bootstrap commands](#for-cluster-1-k8s-talos-1) | [Cluster 2 bootstrap commands](#for-cluster-2-k8s-talos-2) |
| **Check Secrets Sync** | `kubectl --context admin@k8s-talos-1 get externalsecrets -A` | `kubectl --context admin@k8s-talos-2 get externalsecrets -A` |
| **Get Breakglass Token** | [Breakglass runbook](#emergency-breakglass-token-offline--recovery) using `admin@k8s-talos-1` | [Breakglass runbook](#emergency-breakglass-token-offline--recovery) using `admin@k8s-talos-2` |
| **Deploy Any Workload** | Commit & push to `main` | Commit & push to `main` |

---

## Documentation & Component Reference

* **Cluster Management & Bootstrapping**:
  * [`K8s/Bootstrap.md`](Bootstrap.md) — Main end-to-end bootstrap walkthrough.
  * [`K8s/PLAN.md`](PLAN.md) — Architectural design and phased migration plan from Docker Compose.
  * [`K8s/Omni/README.md`](Omni/README.md) — Machine classes, media presets, site routing patches, and Omni cluster templates.
  * [`K8s/clusters/README.md`](clusters/README.md) — Independent Flux cluster overlays, dynamic substitutions, and root synchronization.
* **Platform Infrastructure Guides (`infrastructure/`)**:
  * [`K8s/infrastructure/controllers/external-secrets/README.md`](infrastructure/controllers/external-secrets/README.md) — External Secrets Operator, Azure Key Vault, Workload Identity federation, and renewal runbook.
  * [`K8s/infrastructure/configs/headlamp/README.md`](infrastructure/configs/headlamp/README.md) — Headlamp web dashboard, Microsoft Entra ID OIDC SSO, and breakglass recovery.
  * [`K8s/infrastructure/controllers/traefik/README.md`](infrastructure/controllers/traefik/README.md) — Traefik ingress & Gateway API controller routing host ports 80/443.
  * [`K8s/infrastructure/controllers/gateway-api/README.md`](infrastructure/controllers/gateway-api/README.md) — Kubernetes Gateway API CRDs and listeners.
  * [`K8s/infrastructure/controllers/metrics-server/README.md`](infrastructure/controllers/metrics-server/README.md) — Metrics Server deployment for pod resource utilization.
  * [`K8s/infrastructure/controllers/local-path/README.md`](infrastructure/controllers/local-path/README.md) — Local Path Provisioner host-path storage class.
* **Application Workloads (`apps/`)**:
  * [`K8s/apps/`](apps/) — Workload manifests separated into shared templates (`base/`) and cluster overlays (`k8s-talos-1/`, `k8s-talos-2/`).
