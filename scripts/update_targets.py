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
    names = {catalog["wasm_gc"]["canonical"]}
    versioned = set()
    for target in catalog["targets"]:
        names.add(target["canonical"])
        names.update(target.get("aliases", []))
        versioned.update(target.get("versioned_aliases", []))
    defaults = {
        "/".join((host["os"], host["arch"], host["environment"])): host[
            "default_target"
        ]
        for host in catalog["hosts"]
    }
    data = {
        "defaults": defaults,
        "names": sorted(names),
        "versioned": sorted(versioned),
    }
    output = Path(__file__).resolve().parents[1] / "data" / "targets.json"
    output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
