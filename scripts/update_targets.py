"""Refresh the reader's host defaults and accepted names from Scoop's target catalog."""

import argparse
import json
import tomllib
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path, help="compiler/target-data/targets.toml")
    args = parser.parse_args()
    with args.catalog.open("rb") as source:
        catalog = tomllib.load(source)
    wasm = catalog["wasm_gc"]["canonical"]
    names = {wasm: wasm}
    versioned = {}
    for target in catalog["targets"]:
        canonical = target["canonical"]
        for name in [canonical, *target.get("aliases", [])]:
            names[name] = canonical
        for prefix in target.get("versioned_aliases", []):
            versioned[prefix] = canonical
    defaults = {
        "/".join((host["os"], host["arch"], host["environment"])): host[
            "default_target"
        ]
        for host in catalog["hosts"]
    }
    data = {
        "defaults": defaults,
        "names": dict(sorted(names.items())),
        "versioned": dict(sorted(versioned.items())),
    }
    output = Path(__file__).resolve().parents[1] / "data" / "targets.json"
    output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
