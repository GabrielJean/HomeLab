"""Render both sites, exercise Flux substitutions and check built-in schemas."""

import re
import shutil
import subprocess
from pathlib import Path

import yaml

# Skip only known custom kinds. A missing built-in schema should fail the check.
CUSTOM_KINDS = (
    "CustomResourceDefinition,Certificate,ClusterIssuer,Issuer,ClusterSecretStore,ExternalSecret,HTTPRoute,"
    "HelmRelease,Kustomization,Alert,Provider,GitRepository,HelmRepository,"
    "ReplicationDestination,ReplicationSource"
)
OPT_OUT = "kustomize.toolkit.fluxcd.io/substitute"


def render(path):
    print(f"Rendering {path}", flush=True)
    return subprocess.check_output(["kubectl", "kustomize", path], text=True)


def substitute(manifest, post_build):
    values = {}
    for source in post_build.get("substituteFrom", []):
        if (source["kind"], source["name"]) != ("Secret", "cluster-secrets"):
            raise ValueError(f"Missing test values for {source['name']}")
        secret = yaml.safe_load(Path(
            "K8s/infrastructure/configs/external-secrets/cluster-secrets.yaml"
        ).read_text())
        values.update({item["secretKey"]: "ci-placeholder" for item in secret["spec"]["data"]})
    values.update(post_build.get("substitute", {}))

    # Keep the original YAML quoting and exclude opted-out scripts and dashboards.
    documents = re.split(r"(?m)^---\n", manifest)
    for index, doc in enumerate(documents):
        if "${" not in doc:
            continue
        meta = yaml.safe_load(doc)["metadata"]
        if any(meta.get(key, {}).get(OPT_OUT) == "disabled" for key in ("labels", "annotations")):
            continue
        print(f"Checking substitutions in {meta['name']}", flush=True)
        documents[index] = subprocess.run(
            [shutil.which("flux"), "envsubst", "--strict"], input=doc, text=True,
            env=values, stdout=subprocess.PIPE, check=True,
        ).stdout
    return "---\n".join(documents)


def render_stages(root):
    """Follow the Flux graph, including the workload groups under apps."""
    pending = [root]
    seen = set()
    while pending:
        manifest = pending.pop()
        yield manifest
        for obj in yaml.safe_load_all(manifest):
            if obj["kind"] != "Kustomization" or obj["metadata"]["name"] == "flux-system":
                continue
            spec = obj["spec"]
            path = Path(spec["path"]).resolve()
            if not path.is_relative_to(Path("K8s").resolve()) or path in seen:
                raise ValueError(f"Unexpected or duplicate stage path: {path}")
            seen.add(path)
            stage = render(spec["path"])
            if "postBuild" in spec:
                stage = substitute(stage, spec["postBuild"])
            pending.append(stage)


def main():
    render("K8s/infrastructure/configs")  # Also check the shared base in isolation.
    for site in ("k8s-talos-1", "k8s-talos-2"):
        template = Path(f"K8s/Omni/clusters/{site}.yaml")
        version = next(yaml.safe_load_all(template.read_text()))["kubernetes"]["version"]
        root = render(f"K8s/clusters/{site}")
        render(f"K8s/apps/{site}")  # Keep the all-workloads local entrypoint usable.
        manifests = list(render_stages(root))
        print(f"Checking {site} against Kubernetes {version}", flush=True)
        subprocess.run(
            ["kubeconform", "-strict", "-summary", "-skip", CUSTOM_KINDS,
             "-kubernetes-version", version.removeprefix("v")],
            input="---\n".join(manifests), text=True, check=True,
        )


if __name__ == "__main__":
    main()
