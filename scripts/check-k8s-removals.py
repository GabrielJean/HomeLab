"""Compare Flux inventories across two checkouts. Requires kubectl and PyYAML."""

import argparse
import os
import subprocess
from pathlib import Path

import yaml


def inventory(root):
    root = root.resolve()
    result = set()
    for cluster in ("k8s-talos-1", "k8s-talos-2"):
        stages = [("flux-system", root / "K8s/clusters" / cluster)]
        visited = set()
        while stages:
            stage, directory = stages.pop()
            directory = directory.resolve()
            if not directory.is_relative_to(root / "K8s"):
                raise ValueError(f"Unexpected Flux path {directory}")
            if directory in visited:
                continue
            visited.add(directory)
            data = subprocess.check_output(["kubectl", "kustomize", directory])
            for obj in yaml.safe_load_all(data):
                if not obj:
                    continue
                kind = obj["kind"]
                meta = obj["metadata"]
                name = meta["name"]
                namespace = meta.get("namespace", "-")
                if kind == "Kustomization" and obj["apiVersion"].startswith("kustomize.toolkit.fluxcd.io/"):
                    spec = obj["spec"]
                    if spec["sourceRef"]["name"] == "flux-system":
                        stages.append((name, root / spec["path"]))
                if kind in {"Namespace", "PersistentVolume", "PersistentVolumeClaim"} or (
                    kind == "HelmRelease" and name in {"grafana", "prometheus", "windmill"}
                ):
                    # Moving between Flux inventories can trigger pruning by the old owner.
                    result.add((cluster, stage, kind, namespace, name))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("candidate", type=Path, nargs="?", default=Path.cwd())
    args = parser.parse_args()
    current = inventory(args.candidate)
    owners = {(site, kind, ns, name): stage for site, stage, kind, ns, name in current}
    removed = sorted(inventory(args.base) - current)
    print(f"Storage and namespace removals or ownership changes: {len(removed)}")
    if not removed:
        return
    lines = ["## Review potential Flux deletions", "",
             "Check pruning, reclaim policies and recovery copies before merging.", "",
             "| Cluster | Previous stage | Kind | Namespace | Name | New stage |",
             "|---|---|---|---|---|---|"]
    moves = 0
    for row in removed:
        site, _, kind, ns, name = row
        owner = owners.get((site, kind, ns, name))
        lines.append("| " + " | ".join((*row, owner or "REMOVED")) + " |")
        if owner:
            moves += 1
            continue
        message = " ".join(row).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::warning title=Potential Flux deletion::{message}")
    if moves:
        print(f"::warning title=Flux ownership transfer::{moves} objects changed owner. "
              "Verify pruning is disabled on the previous owner during handoff.")
    print(f"Removed: {len(removed) - moves}, moved: {moves}")
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as output:
            print("\n".join(lines), file=output)


if __name__ == "__main__":
    main()
