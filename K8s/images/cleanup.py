"""Keep deployed, rollback and pinned GHCR versions, including OCI child manifests."""

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess

# namespace, deployment, Git directory
TOOLS = {"pia": ("plexapps", "torrents", "plexapps/torrents"),
         "hermes": ("hermes", "hermes", "hermes")}
BUILD = re.compile(r"[0-9a-f]{40}(?:-\d+-\d+)?")
SOURCE_TAG = re.compile(r"v?\d+\.\d+\.\d+")
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")


def read(*args):
    return json.loads(subprocess.check_output(args))


def inventory(tool, image):
    namespace, workload, directory = TOOLS[tool]
    source = Path(__file__).resolve().parents[1] / "apps/base" / directory / "deployment.yaml"
    pins = set(re.findall(re.escape(image) + r":stable@(sha256:[0-9a-f]{64})", source.read_text()))
    if len(pins) != 1:
        raise ValueError(f"Missing or ambiguous Git pin for {tool}")
    objects = read("kubectl", "--context", "inventory@k8s-talos-1", "-n", namespace,
                   "get", "deployments,replicasets,pods", "-o", "json")
    found = False
    for obj in objects["items"]:
        spec = obj["spec"] if obj["kind"] == "Pod" else obj["spec"]["template"]["spec"]
        for container in spec.get("initContainers", []) + spec["containers"]:
            ref = container["image"]
            if re.split("[:@]", ref)[0] != image:
                continue
            digest = ref.partition("@")[2]
            if not DIGEST.fullmatch(digest):
                raise ValueError(f"Unpinned live reference for {tool}")
            pins.add(digest)
            if obj["kind"] == "Deployment" and obj["metadata"]["name"] == workload:
                found = True
    if not found:
        raise ValueError(f"Missing live {workload} deployment or image")
    return pins


def plan(versions, pins, manifest, now):
    by_digest = {v["name"]: v for v in versions}
    tags = {d: set(v["metadata"]["container"]["tags"]) for d, v in by_digest.items()}
    roots = {d for d in tags if tags[d]}
    stable = {d for d in roots if "stable" in tags[d]}
    if len(stable) != 1 or not pins <= roots or len(by_digest) != len(versions):
        raise ValueError("Incomplete registry inventory or missing stable/deployment pin")
    cutoff = now - timedelta(days=14)

    def old(d):
        return datetime.fromisoformat(by_digest[d]["created_at"].replace("Z", "+00:00")) < cutoff

    builds = sorted((d for d in roots if any(BUILD.fullmatch(t) for t in tags[d])),
                    key=lambda d: by_digest[d]["created_at"], reverse=True)
    expired = {d for d in builds[5:] if d not in pins and old(d)
               and all(BUILD.fullmatch(t) or SOURCE_TAG.fullmatch(t) for t in tags[d])}
    # A BuildKit release can include both a platform image and provenance.
    # Only collect untagged children positively traced to expired builds.
    children = {}
    for d in roots:
        doc = manifest(d)
        if doc.get("schemaVersion") != 2 or not ("manifests" in doc or "layers" in doc):
            raise ValueError(f"Unrecognized OCI manifest {d}")
        children[d] = {item["digest"] for item in doc.get("manifests", [])}
    referenced = set().union(*children.values())
    expired -= referenced
    keep = set().union(*(children[d] for d in roots - expired))
    stale = {d for d in referenced - keep if d in tags and not tags[d] and old(d)}
    return [by_digest[d] for d in sorted(expired) + sorted(stale)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=TOOLS)
    args = parser.parse_args()
    package = "homelab-" + args.tool
    image = "ghcr.io/gabrieljean/" + package
    api = f"users/GabrielJean/packages/container/{package}/versions"
    pins = inventory(args.tool, image)
    pages = read("gh", "api", "--paginate", "--slurp", api + "?per_page=100")
    versions = [v for page in pages for v in page]

    def manifest(digest):
        return read("docker", "buildx", "imagetools", "inspect", "--raw", image + "@" + digest)

    candidates = plan(versions, pins, manifest, datetime.now(timezone.utc))
    apply = os.environ.get("APPLY") == "true"
    print(f"{package}: {len(versions)} versions, {len(candidates)} candidates, apply={apply}")
    for v in candidates:
        print(v["name"], v["created_at"], flush=True)
        if apply:
            path = f"{api}/{v['id']}"
            current = read("gh", "api", path)
            if current["name"] != v["name"] or current["metadata"] != v["metadata"]:
                raise ValueError("Version changed during cleanup")
            subprocess.run(["gh", "api", "-X", "DELETE", path], check=True)


if __name__ == "__main__":
    main()
