#!/bin/bash
set -euo pipefail

# renovate: datasource=github-releases depName=Azure/azure-cli
AZURE_CLI_VERSION=2.94.1
# renovate: datasource=github-releases depName=kubernetes/kubernetes
KUBECTL_VERSION=v1.37.4
# renovate: datasource=github-releases depName=int128/kubelogin
KUBELOGIN_VERSION=v1.36.5
# renovate: datasource=github-releases depName=helm/helm
HELM_VERSION=v4.3.3
# renovate: datasource=github-releases depName=fluxcd/flux2
FLUX_VERSION=v2.10.2
# renovate: datasource=github-releases depName=mikefarah/yq
YQ_VERSION=v4.55.1
# renovate: datasource=github-releases depName=siderolabs/omni
OMNI_VERSION=v1.15.0

download() {
  curl --fail --silent --show-error --location --proto '=https' \
    --proto-redir '=https' --retry 4 --connect-timeout 15 --max-time 180 "$@"
}

verify() {
  local digest=$1 file=$2
  [[ $digest =~ ^[a-f0-9]{64}$ ]]
  printf '%s  %s\n' "$digest" "$file" | sha256sum --check
}

github_asset() {
  local project=$1 version=$2 asset=$3 metadata digest
  metadata=$(download "https://api.github.com/repos/$project/releases/tags/$version")
  digest=$(jq -er --arg asset "$asset" \
    '.assets[] | select(.name == $asset) | .digest | sub("^sha256:"; "")' <<< "$metadata")
  download "https://github.com/$project/releases/download/$version/$asset" -o "$asset"
  verify "$digest" "$asset"
}

arch=$(dpkg --print-architecture)
export DEBIAN_FRONTEND=noninteractive

# Microsoft publishes Azure CLI for Debian Bookworm, not Trixie.
install -d -m 0755 /etc/apt/keyrings
download https://packages.microsoft.com/keys/microsoft.asc -o /etc/apt/keyrings/microsoft-azure-cli.asc
cat > /etc/apt/sources.list.d/microsoft-azure-cli.sources <<SOURCE
Types: deb
URIs: https://packages.microsoft.com/repos/azure-cli/
Suites: bookworm
Components: main
Architectures: $arch
Signed-By: /etc/apt/keyrings/microsoft-azure-cli.asc BC528686B50D79E339D3721CEB3E94ADBE1229CF
SOURCE
apt-get -o Acquire::Retries=3 update
apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
  ansible-core "azure-cli=${AZURE_CLI_VERSION}-1~bookworm" docker-compose \
  gh jq python3-passlib shellcheck unzip yamllint
rm -rf /var/lib/apt/lists/*

scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"

kubectl_url="https://dl.k8s.io/release/$KUBECTL_VERSION/bin/linux/$arch/kubectl"
download "$kubectl_url" -o kubectl
verify "$(download "$kubectl_url.sha256")" kubectl

kubelogin_archive="kubelogin_linux_$arch.zip"
github_asset int128/kubelogin "$KUBELOGIN_VERSION" "$kubelogin_archive"
unzip -p "$kubelogin_archive" kubelogin > kubectl-oidc_login

helm_archive="helm-$HELM_VERSION-linux-$arch.tar.gz"
download "https://get.helm.sh/$helm_archive" -o "$helm_archive"
verify "$(download "https://get.helm.sh/$helm_archive.sha256sum" | awk '{print $1}')" "$helm_archive"
tar -xzf "$helm_archive" "linux-$arch/helm"

flux_archive="flux_${FLUX_VERSION#v}_linux_$arch.tar.gz"
github_asset fluxcd/flux2 "$FLUX_VERSION" "$flux_archive"
tar -xzf "$flux_archive" flux

github_asset mikefarah/yq "$YQ_VERSION" "yq_linux_$arch"
github_asset siderolabs/omni "$OMNI_VERSION" "omnictl-linux-$arch"

install -m 0755 kubectl kubectl-oidc_login "linux-$arch/helm" flux /usr/local/bin/
install -m 0755 "yq_linux_$arch" /usr/local/bin/yq
install -m 0755 "omnictl-linux-$arch" /usr/local/bin/omnictl
