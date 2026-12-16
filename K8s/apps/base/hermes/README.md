# Hermes Agent on Talos 1

Open [Hermes Webapp](https://hermes.talos-1.gwebs.ca) from a computer or phone
that can reach the cluster's Traefik gateway. This is the
[Desktop workspace in a browser](https://hermesagent.com/docs/user-guide/desktop#opening-the-webapp-from-another-machine),
not the old Hermes dashboard. Traefik terminates HTTPS and forwards Webapp
traffic to the gateway on port 9120. The OpenAI-compatible Hermes API stays
cluster-internal on port 8642 with a generated key.

Flux deploys a single replica. The first boot initializes
`/opt/data/config.yaml`; subsequent boots keep edits, chats, model logins, and
browser sign-in registration on the `hermes-webapp-data` PVC. Restarts and
rollouts do not reset that claim. The migration replaces the previous
`hermes-data` claim; Flux prunes it and local-path reclaims its volume.

## One-time browser sign-in setup

With kubectl pointed at Talos 1, run these commands and approve the first one
in your browser using the Nous account that should own Webapp access:

```sh
kubectl -n hermes exec -it deploy/hermes -- hermes auth add nous
kubectl -n hermes exec deploy/hermes -- hermes webapp register --public-url https://hermes.talos-1.gwebs.ca
kubectl -n hermes rollout restart deployment/hermes
kubectl -n hermes rollout status deployment/hermes
kubectl -n hermes exec deploy/hermes -- hermes webapp --status
```

Use that same Nous account to sign into the Webapp. The Webapp stays off until
a sign-in provider is registered. Nous is for **browser access**, not a
required model subscription. See the
[Webapp authentication guide](https://hermesagent.com/docs/user-guide/features/webapp-auth#nous-research).

## Model providers

- **ChatGPT Plus:** In the Webapp's provider settings, connect **ChatGPT or
  Codex Subscription**. You can also run
  `kubectl -n hermes exec -it deploy/hermes -- hermes auth add openai-codex`
  and complete OpenAI's device-code sign-in with your Plus account. This uses
  the subscription's Codex entitlement and limits, not an OpenAI API key.
- **Azure OpenAI via Microsoft Foundry:** External Secrets injects the existing
  Key Vault secrets `hermes-azure-foundry-api-key` and
  `hermes-azure-foundry-url` as `AZURE_FOUNDRY_API_KEY` and
  `AZURE_FOUNDRY_BASE_URL`. Use an HTTPS OpenAI v1 endpoint such as
  `https://<resource>.openai.azure.com/openai/v1`. Select **Azure AI
  Foundry** and enter the exact **deployment name** from the matching Foundry
  resource. The initial default is `gpt-6.2-sol`; the model catalog includes models that are not deployed there.
  See the [Microsoft Foundry provider guide](https://hermesagent.com/docs/guides/azure-foundry).

Once both are configured, select the provider and model in the Webapp
composer. Azure usage is billed by Azure separately from ChatGPT Plus.
