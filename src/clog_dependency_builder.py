#!/usr/bin/env python3
"""
Builds clog_restrictions.json for the Clogman Mode RuneLite plugin, and the
explorer page that shows the same data.

An item is restricted only if every way to make it needs a collection log item.

Usage:
    uv run build-data                      # generate the data and page
    uv run build-data --refresh-cache      # with fresh wiki data
    uv run build-data --visualize "Item"   # explain one item
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import List, Optional

from build_explorer import write_page
from recipes import FREE, load_exceptions
from restrictions import Restrictions
from wiki import WikiClient, WikiError

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_FILE = ROOT / "output" / "clog_restrictions.json"
PAGE_FILE = ROOT / "docs" / "index.html"
CHANGELOG_FILE = ROOT / "CHANGELOG.md"
CHANGELOG_HEADER = "# Changelog\n\n"
MAX_LISTED = 20  # changelog lists longer than this become a count

# Losing more than this share of restricted item IDs in one run is treated as bad data
MAX_LOST_IDS = 0.03


def build_output(restrictions: Restrictions) -> dict:
    clog, derived = restrictions.clog_output(), restrictions.derived_output()
    return {
        "stats": {
            "total_clog_items": len(clog),
            "total_derived_items": len(derived),
            "restricted_item_ids": len(restricted_ids({"collectionLogItems": clog, "derivedItems": derived})),
            "clog_items_shop_buyable": sum("shop_buyable" in e for e in clog.values()),
            "clog_items_craftable_from_other_clogs": sum("craftable_from" in e for e in clog.values()),
            "derived_items_unrestricted_if_drops_free": sum(
                {"drop": True} in e["routes"] for e in derived.values()
            ),
            "derived_items_unrestricted_if_shops_free": sum(
                {"shop": True} in e["routes"] for e in derived.values()
            ),
        },
        "collectionLogItems": clog,
        "derivedItems": derived,
    }


def restricted_ids(output: dict) -> set:
    return {i for e in output["collectionLogItems"].values() for i in e["all_ids"]} | {
        i for e in output["derivedItems"].values() for i in e["item_ids"]
    }


def find_problems(old: dict, new: dict) -> List[str]:
    """Signs that the new data is wrong and shouldn't replace the old."""
    problems = []
    owners = {}
    known = new["collectionLogItems"].keys()
    for name, entry in new["derivedItems"].items():
        for item_id in entry["item_ids"]:
            if item_id in owners:
                problems.append(f"Item {item_id} is in both '{owners[item_id]}' and '{name}'")
            owners[item_id] = name
        if any(str(i) not in known for route in entry["routes"] for i in route.get("needs", [])):
            problems.append(f"'{name}' needs a log item that isn't in the data")

    # The plugin drops saved unlocks for log items it doesn't know, so losing
    # one here would lose players' unlocks
    lost_slots = [f"{e['name']} ({i})" for i, e in old["collectionLogItems"].items() if i not in known]
    if lost_slots:
        problems.append(f"Collection log items missing: {', '.join(lost_slots)}")
    before = restricted_ids(old)
    lost = before - restricted_ids(new)
    if len(lost) > len(before) * MAX_LOST_IDS:
        problems.append(f"{len(lost)} of {len(before)} restricted item IDs would be lost")
    return problems


def describe_changes(old: dict, new: dict) -> List[str]:
    """Changelog lines naming what was added, removed and changed."""
    before, after = ({**d["collectionLogItems"], **d["derivedItems"]} for d in (old, new))
    changes = {
        "Added": [after[k]["name"] for k in after.keys() - before.keys()],
        "Removed": [before[k]["name"] for k in before.keys() - after.keys()],
        "Changed": [after[k]["name"] for k in before.keys() & after.keys() if before[k] != after[k]],
    }
    return [
        f"- {kind}: {', '.join(sorted(set(names))) if len(names) <= MAX_LISTED else f'{len(names)} items'}"
        for kind, names in changes.items() if names
    ]


def write_output(output: dict, path: Path, old: dict, set_version: Optional[str]):
    changes = describe_changes(old, output)
    version = old["version"]
    if changes:
        major, minor, patch = version.split(".")
        version = f"{major}.{minor}.{int(patch) + 1}"
    version = set_version or version

    if changes and path.resolve() == OUTPUT_FILE:
        history = CHANGELOG_FILE.read_text(encoding="utf-8").removeprefix(CHANGELOG_HEADER)
        entry = "\n".join([f"## {version} - {time.strftime('%Y-%m-%d')}", *changes])
        CHANGELOG_FILE.write_text(f"{CHANGELOG_HEADER}{entry}\n\n{history}", encoding="utf-8")

    output = {"version": version, "generated": time.strftime("%Y-%m-%d %H:%M:%S"), **output}
    path.write_text(json.dumps(output, separators=(",", ":")), encoding="utf-8")
    path.with_suffix(".pretty.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"  Wrote version {version}: {output['stats']}", *changes, sep="\n  ")


def explain(restrictions: Restrictions, name: str):
    """Print what an item needs and the recipes that lead there."""
    item = restrictions.catalogue.find(name)
    if item is None:
        print(f"No item called '{name}' on the wiki")
        return

    def needs(key: str) -> str:
        routes = restrictions.routes.get(key, [FREE])
        if routes == [FREE]:
            return "free"
        return " or ".join(" + ".join(restrictions.clog[i].name for i in sorted(r)) for r in routes)

    def show(key: str, depth: int, above: tuple):
        for recipe in restrictions.recipes.get(key, []):
            print(f"{'  ' * depth}made from:")
            for material in recipe:
                loop = " (loops back)" if material in above else ""
                print(f"{'  ' * depth}  - {material}: {needs(material)}{loop}")
                if material in restrictions.gated and not loop:
                    show(material, depth + 2, (*above, material))

    print(f"{item.key} (IDs {item.ids})\nNeeds: {needs(item.key)}")
    if item.key in restrictions.gated and restrictions.is_pointless(item.key):
        print("Left out: it can't be owned without earning those log items")
    show(item.key, 0, (item.key,))


def main():
    parser = argparse.ArgumentParser(description="Build clog_restrictions.json from the OSRS Wiki")
    parser.add_argument("--visualize", metavar="ITEM", help="explain one item instead of writing the data")
    parser.add_argument("--output", type=Path, default=OUTPUT_FILE)
    parser.add_argument("--refresh-cache", action="store_true", help="download fresh wiki data")
    parser.add_argument("--set-version", metavar="X.Y.Z", help="use this version instead of the automatic one")
    parser.add_argument("--force", action="store_true", help="write the data even if it looks wrong")
    args = parser.parse_args()

    print("Loading wiki data...")
    client = WikiClient(refresh=args.refresh_cache)
    try:
        restrictions = Restrictions.from_wiki(client, load_exceptions())
    except (WikiError, ValueError) as e:
        sys.exit(f"Stopped, nothing written: {e}")
    print(f"  {client.requests_made} requests made")

    if args.visualize:
        explain(restrictions, args.visualize)
        return

    old = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
    output = build_output(restrictions)
    problems = find_problems(old, output)
    for problem in problems:
        print(f"  PROBLEM: {problem}")
    if problems and not args.force:
        sys.exit("Stopped, nothing written. Use --force if this is expected.")

    write_output(output, args.output, old, args.set_version)
    lookalikes = "".join(f"{key}\n" for key in restrictions.unlinked_lookalikes())
    args.output.with_name("unlinked_lookalikes.txt").write_text(lookalikes, encoding="utf-8")
    if args.output.resolve() == OUTPUT_FILE:
        write_page(restrictions, PAGE_FILE)


if __name__ == "__main__":
    main()
