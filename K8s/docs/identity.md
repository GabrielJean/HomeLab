# Identity, access, and secrets

[Architecture overview](architecture.md)

## Contents

- [Identity, access, and secrets](#identity-access-and-secrets)

## Identity, access, and secrets

- **Omni access.** Enroll machines and obtain administrative kubeconfigs through Omni. SideroLink carries management traffic. Keep local recovery credentials available for the documented emergency procedure.
- **Kubernetes identity.** Both Talos clusters use Kubernetes structured authentication with Microsoft Entra ID. An explicit RBAC binding grants operator access using Flux's private substitution for the administrator identity.
- **Headlamp.** Each site exposes its own Headlamp UI with Entra sign-in and a site-specific OAuth callback. ESO renders a kubeconfig with both cluster contexts. Headlamp broadcasts compatible OIDC tokens between those contexts when switching sites. Kubernetes still applies the RBAC of the destination cluster.
- **Grafana.** Home 1 Grafana uses Entra sign-in. New users receive the Viewer role by default; organization roles are administered in Grafana.
- **Application secrets.** ESO authenticates with Entra Workload Identity through `ClusterSecretStore/azure-keyvault`. Each cluster has its own service-account issuer and federated credential. `ExternalSecret` objects map Vault values to application Secrets, TLS and DNS credentials, and notification configuration. Keep identity and credential values in the private credential stores.

[Headlamp authentication and recovery](../infrastructure/configs/headlamp/README.md) · [External Secrets setup](../infrastructure/controllers/external-secrets/README.md) · [Emergency access](../Bootstrap.md#emergency-breakglass-token-offline--recovery)
