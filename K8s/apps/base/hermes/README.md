# Hermes Agent on Talos 1

Open [Hermes Webapp](https://hermes.talos-1.gwebs.ca) from a computer or phone
that can reach the cluster's Traefik gateway. This is the
[Desktop workspace in a browser](https://hermesagent.com/docs/user-guide/desktop#opening-the-webapp-from-another-machine),
not the old Hermes dashboard. Traefik terminates HTTPS and forwards Webapp
traffic to the gateway on port 9120. The OpenAI-compatible Hermes API stays
cluster-internal on port 8642 with a generated key.

Flux deploys a single replica. The first boot initializes
`/opt/data/config.yaml`; subsequent boots keep edits, chats, model logins, and
browser state on the `hermes-webapp-data` PVC. Restarts and
rollouts do not reset that claim. The migration replaces the previous
`hermes-data` claim; Flux prunes it and local-path reclaims its volume.

## Browser sign-in with Microsoft Entra ID

Hermes uses the same tenant and application registration as Headlamp
(`e1d55ddd-3453-4a91-9842-aa7d7dc620a3`). External Secrets loads
the confidential client's secret from Key Vault (`k8s-app-secret`).
No Nous account is needed.

In Entra, add `https://hermes.talos-1.gwebs.ca/auth/callback` as a
**Web** redirect URI on that app registration. Leave the existing Headlamp
callbacks in place. Check the shared Enterprise Application's assignments:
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
  `AZURE_FOUNDRY_BASE_URL`. Use an HTTPS OpenAI v1 endpoint such as
  `https://<resource>.openai.azure.com/openai/v1`. Select **Azure AI
  Foundry** and enter the exact **deployment name** from the matching Foundry
  resource. The initial default is `gpt-6.2-sol`. The model catalog
  also includes models that are not deployed there.
  See the [Microsoft Foundry provider guide](https://hermesagent.com/docs/guides/azure-foundry).

Once both are configured, select the provider and model in the Webapp
composer. Azure usage is billed by Azure separately from ChatGPT Plus.
