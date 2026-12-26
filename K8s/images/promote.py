"""Manually pin a tested utility digest, including for rollback."""

import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("tool", choices=("pia", "hermes"))
parser.add_argument("image")
args = parser.parse_args()

repository = f"ghcr.io/gabrieljean/homelab-{args.tool}"
pattern = re.escape(repository) + r"(?::stable)?@(sha256:[0-9a-f]{64})"
match = re.fullmatch(pattern, args.image)
if not match:
    parser.error(f"Expected {repository}:stable@sha256:<digest>")

base = Path(__file__).resolve().parents[1] / "apps/base"
folder = "plexapps/torrents" if args.tool == "pia" else "hermes"
deployment = base / folder / "deployment.yaml"
updated, count = re.subn(
    rf"(?m)^( +image: ){pattern}$",
    rf"\g<1>{repository}:stable@{match[1]}",
    deployment.read_text(),
)
if count != 1:
    parser.error("Expected one matching utility image in the deployment")
deployment.write_text(updated)
