# Hermes Agent on Talos 1

Open [Hermes Webapp](https://hermes.talos-1.gwebs.ca) from a computer or phone
that can reach the cluster's Traefik gateway. This is the
[Desktop workspace in a browser](https://hermesagent.com/docs/user-guide/desktop#opening-the-webapp-from-another-machine),
not the old Hermes dashboard. Traefik terminates HTTPS and forwards Webapp
traffic to an in-pod proxy, which adds PWA metadata and forwards traffic to
Hermes on loopback port 9120. The OpenAI-compatible Hermes API stays
cluster-internal on port 8642 with a generated key.

## Install on a phone or desktop

- **iPhone/iPad:** Open the Webapp in Safari and choose **Share → Add to Home Screen**.
- **Android or desktop:** In Chrome or Edge, open the Webapp and choose
  **Install app** or **Add to Home screen** from the browser menu.

The installed app opens in its own window and still uses Microsoft sign-in.
It needs a network connection to the cluster; it does not cache chats or
credentials for offline use. The icons in `pwa/` are resized from the
[upstream Hermes Desktop icon](https://github.com/NousResearch/hermes-agent/blob/v1.0.5/apps/desktop/assets/icon.png).

## What Flux manages

Git contains the HTTPS route, Webapp and PWA settings, Entra client and issuer,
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
