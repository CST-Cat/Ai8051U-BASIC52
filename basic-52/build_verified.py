#!/usr/bin/env python3
"""Build and collect only the four previously real-board-verified CLOCK images.
This script never accesses the programmer, USB or the board. Obtain the pinned
upstream files and ASEM-51 as described in getting-started.md first.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
VERSIONS = json.loads((ROOT / "release-manifest.json").read_text(encoding="utf8"))["versions"]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", choices=["all", *VERSIONS], default="all")
    args = parser.parse_args()
    chosen = VERSIONS if args.version == "all" else {args.version: VERSIONS[args.version]}
    verified = []
    for version, spec in chosen.items():
        port = ROOT / "ports" / spec["port"]
        print(f"Building BASIC-52 {version} (intermediates are build-only)", flush=True)
        for step in spec["build_steps"]:
            subprocess.run([sys.executable, "-B", *step], cwd=port, check=True)
        data = (port / spec["artifact"]).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != spec["sha256"]:
            raise ValueError(f"Version {version} digest mismatch: {digest}; not collected")
        verified.append((spec["release"], data, digest))
    release = ROOT / "release"
    release.mkdir(exist_ok=True)
    for filename, data, digest in verified:
        (release / filename).write_bytes(data)
        print(f"VERIFIED {filename} {digest}", flush=True)
    print(f"{len(verified)}/{len(chosen)} historical real-board image hashes match. No flashing performed.")

if __name__ == "__main__":
    main()
