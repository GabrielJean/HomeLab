"""Pin a published utility image and remove its first-start installer."""

import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("tool", choices=("pia", "hermes"))
parser.add_argument("image")
args = parser.parse_args()
if not re.fullmatch(rf"ghcr\.io/gabrieljean/homelab-{args.tool}@sha256:[0-9a-f]{{64}}", args.image):
    parser.error("Expected the matching HomeLab GHCR image with an immutable digest")

pia = args.tool == "pia"
base = Path(__file__).resolve().parents[1] / "apps/base"
folder = base / ("plexapps/torrents" if pia else "hermes")
deployment = folder / "deployment.yaml"
text = deployment.read_text()
name = "generate-pia-wg" if pia else "hermes"
prefix = f"        - name: {name}\n          image: "
start = text.index(prefix) + len(prefix)
text = text[:start] + args.image + text[text.index("\n", start):]
if pia:
    text = text.replace("              apk add --no-cache bash curl jq wireguard-tools coreutils >/dev/null\n", "")
    text = text.replace("            - -c\n", "            - -ec\n", 1)
    if "apk add" in text:
        parser.error("Review the changed PIA installer before promotion")
elif "hermes-tooling" in text:
    # Retain the installer source as a Docker build input, removing only the runtime mount.
    text = re.sub(r"^ +env -i .*hermes-tooling/install-tools.sh\n", "", text, flags=re.M)
    text = text.replace("            # Allow time for package installation on a fresh container.\n", "")
    text = text.replace("            - name: tooling\n              mountPath: /etc/hermes-tooling\n              readOnly: true\n", "")
    text = text.replace("        - name: tooling\n          configMap:\n            name: hermes-tooling\n", "")
    if "hermes-tooling" in text:
        parser.error("Review the changed Hermes installer before promotion")
    config = folder / "kustomization.yaml"
    source = config.read_text()
    source, count = re.subn(r"  - name: hermes-tooling\n(?:    [^\n]*\n)+", "", source)
    if count != 1:
        parser.error("Expected one Hermes tooling generator")
    config.write_text(source)
deployment.write_text(text)
