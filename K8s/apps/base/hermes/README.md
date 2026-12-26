# Hermes Agent on Talos 1

Open [Hermes Webapp](https://hermes.talos-1.gwebs.ca) from a computer or phone
that can reach the cluster's Traefik gateway. This is the
[Desktop workspace in a browser](https://hermesagent.com/docs/user-guide/desktop#opening-the-webapp-from-another-machine),
not the old Hermes dashboard. Traefik terminates HTTPS and forwards Webapp
traffic directly to Hermes on port 9120. The OpenAI-compatible Hermes API
stays cluster-internal on port 8642 with a generated key.
The [legacy admin dashboard](https://hermes.talos-1.gwebs.ca/admin/) runs
alongside the Webapp on port 9119, behind the same HTTPS gateway.

## What Flux manages

Git contains the HTTPS route, Webapp settings, Entra client and issuer,
Key Vault references, storage, image versions, and initial Azure model
selection. Hermes reads the Webapp settings from a read-only managed config
on every start, including with an existing PVC. The model selection remains
editable in Hermes after the initial seed.

Flux deploys a single replica. The first boot initializes
`/opt/data/config.yaml`; subsequent boots keep edits, chats, model logins, and
browser state on the `hermes-webapp-data` PVC. Restarts and
rollouts do not reset that claim. The migration replaces the previous
`hermes-data` claim; Flux prunes it and local-path reclaims its volume.

The Entra app's redirect URI and account assignments are managed in Entra,
outside Flux. Key Vault holds the client secret and Foundry key. ChatGPT
device authorization is interactive by design; its tokens stay on the PVC,
not in Git.

## Browser sign-in with Microsoft Entra ID

Hermes uses the same tenant and application registration as Headlamp
(`e1d55ddd-3453-4a91-9842-aa7d7dc620a3`). External Secrets loads
the confidential client's secret from Key Vault (`k8s-app-secret`).
No Nous account is needed.

In Entra, add the following **Web** redirect URIs on that app registration,
leaving the existing Headlamp callbacks in place:

- `https://hermes.talos-1.gwebs.ca/auth/callback` for the Webapp
- `https://hermes.talos-1.gwebs.ca/admin/auth/callback` for the admin dashboard

Check the shared Enterprise Application's assignments:
every identity the app admits can control the Hermes workspace. Verify the
user assignments needed by Headlamp before changing the shared app's access.

Visit [Hermes Webapp](https://hermes.talos-1.gwebs.ca) to sign in with
Microsoft. This sign-in is independent of the providers below.

## Model providers

- **ChatGPT Plus:** In the Webapp's provider settings, connect **ChatGPT or
  Codex Subscription**. You can also run
  `kubectl --context admin@k8s-talos-1 -n hermes exec -it deploy/hermes -- hermes auth add openai-codex`
  and complete OpenAI's device-code sign-in with your Plus account. This uses
  the subscription's Codex entitlement and limits, not an OpenAI API key.
- **Azure OpenAI via Microsoft Foundry:** External Secrets injects the existing
  Key Vault secrets `hermes-azure-foundry-api-key` and
  `hermes-azure-foundry-url` as `AZURE_FOUNDRY_API_KEY` and
  `AZURE_FOUNDRY_BASE_URL`. The managed **homelab-azure** custom provider uses
  the same Azure OpenAI v1 endpoint and key, with discovery disabled so its
  picker lists only `gpt-6.2-sol` and `gpt-6.1-terra`. The default remains
  `gpt-6.2-sol`. If the endpoint changes, update the managed provider URL too.
  Existing chats pinned to the built-in Azure Foundry provider may need their
  provider switched to **homelab-azure**; the original Azure credentials are
  still available for those sessions.
  See the [Microsoft Foundry provider guide](https://hermesagent.com/docs/guides/azure-foundry).

Once both are configured, select the provider and model in the Webapp
composer. Azure usage is billed by Azure separately from ChatGPT Plus.

## Run HomeLab tools from Hermes

The gateway container uses [install-tools.sh](install-tools.sh) at startup to
add Azure CLI, GitHub CLI, kubectl/Kustomize with the `oidc-login` plugin,
Helm, Flux, omnictl, jq, yq,
Ansible, Docker Compose, ShellCheck, and yamllint to the official Hermes
image's existing Git, SSH, Python, and Node tooling. The [image workflow](../../../images/README.md) runs the same installer at build time.
Until the first digest promotion the gateway still installs tools at startup. Debian and Microsoft packages use signed APT repositories;
the standalone CLIs are versioned and checked against upstream SHA-256 digests.
[Renovate](../../../../renovate.json) tracks those CLI versions. When upgrading
the Talos 1 Kubernetes minor, update the kubectl constraint as well.

The tools are installed in the container, not the PVC. Before promotion a replacement
container needs outbound package access and may take a few minutes to start.
To persist a checkout, ask Hermes to clone the public HomeLab repository into
`/opt/data/workspace/HomeLab` if it doesn't exist. It can then render
`kubectl kustomize K8s/apps/k8s-talos-1` and validate Omni templates locally.

Installing a CLI does not authorize it. No Kubernetes service-account token,
admin kubeconfig, Azure CLI login, Git CLI credential, or Docker socket is
added. Use GitHub MCP for authenticated GitHub actions. Compose is available
for offline configuration validation, not for running a Docker daemon.
The terminal shares the gateway container; it is not a sandbox for untrusted
code.

For an OIDC kubeconfig you supply separately, `kubectl oidc-login --help`
checks that the plugin is installed without contacting the cluster. A live
request still requires Entra sign-in and the identity's Kubernetes RBAC
permissions.

## Optional: connect GitHub MCP

Create an expiring [fine-grained GitHub personal access token](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)
for **GabrielJean/HomeLab only**. Grant **Contents: Read and write** to publish
changes and **Pull requests: Read and write** to open PRs. In Key Vault
`gjtaloskv`, save it under the existing name `hermes-worker-github-token`.
Do not paste the value into chat or a dotenv file.

External Secrets delivers it to the **Hermes gateway**, which authenticates
to [GitHub's hosted MCP server](https://github.com/github/github-mcp-server).
The token is not stored on the PVC. Hermes asks for approval
before GitHub MCP calls in normal approval mode, and the config exposes
branch, file, and PR tools, not merge tools. Keep the GitHub ruleset on
`main`: neither the tool list nor the token restricts writes by branch.

Ask Hermes to propose changes, then publish the intended files to a branch
and open a PR via MCP after review. MCP publishes files through GitHub's API;
it does not run `git push` or upload local commit history.

After adding or rotating the token, wait for External Secrets to sync and
restart the Hermes gateway Deployment. In a new chat, ask Hermes to list
the open PRs for `GabrielJean/HomeLab` using GitHub MCP.
