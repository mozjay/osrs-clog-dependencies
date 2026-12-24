#!/usr/bin/env python3
"""
Compares two clog_restrictions.json files, for CHANGELOG.md and the version number.

Usage:
    uv run python3 changelog.py old.json new.json
"""

import argparse
import json
import time
from pathlib import Path
from typing import Dict, List, Optional

CHANGELOG_FILE = Path(__file__).parent / "CHANGELOG.md"
HEADER = "# Changelog\n\n"

SECTIONS = {"collectionLogItems": "Collection Log Items", "derivedItems": "Derived Items"}

# Lists whose order carries no meaning
UNORDERED = {"all_ids", "item_ids", "tabs"}
ROUTE_LISTS = {"craftable_from", "clog_dependencies", "clog_dependencies_drop_free"}


def diff(old: dict, new: dict) -> Dict[str, Dict[str, List[str]]]:
    """Lines describing what was added, removed and changed in each section."""
    result = {}
    for section in SECTIONS:
        before, after = old.get(section, {}), new.get(section, {})
        result[section] = {
            "Added": [_label(k, after[k]) for k in sorted(after.keys() - before.keys(), key=_order)],
            "Removed": [_label(k, before[k]) for k in sorted(before.keys() - after.keys(), key=_order)],
            "Changed": [
                f"{_label(k, after[k])} - {', '.join(fields)} updated"
                for k in sorted(before.keys() & after.keys(), key=_order)
                for fields in [_changed_fields(before[k], after[k])] if fields
            ],
        }
    return result


def has_changes(changes: dict) -> bool:
    return any(lines for section in changes.values() for lines in section.values())


def format_entry(changes: dict, version: str, date: Optional[str] = None) -> str:
    lines = [f"## [{version}] - {date or time.strftime('%Y-%m-%d')}", ""]
    for section, title in SECTIONS.items():
        if not any(changes[section].values()):
            continue
        lines.append(f"### {title}")
        for (kind, items), symbol in zip(changes[section].items(), "+-~"):
            lines += [f"{symbol} {kind}: {item}" for item in items]
        lines.append("")
    return "\n".join(lines)


def prepend_entry(entry: str, path: Path = CHANGELOG_FILE):
    existing = path.read_text(encoding="utf-8") if path.exists() else HEADER
    body = existing[len(HEADER):] if existing.startswith(HEADER) else existing
    path.write_text(f"{HEADER}{entry.rstrip()}\n\n{body}", encoding="utf-8")


def bump_patch(version: str) -> str:
    major, minor, patch = version.split(".")
    return f"{major}.{minor}.{int(patch) + 1}"


def _changed_fields(old: dict, new: dict) -> List[str]:
    # A missing field and an empty one can mean different things (no
    # drop-free list = same as normal, an empty one = unrestricted)
    fields = sorted((old.keys() | new.keys()) - {"name"})
    return [f for f in fields if _comparable(f, old.get(f)) != _comparable(f, new.get(f))]


def _comparable(field: str, value):
    if value is None:
        return None
    if field in ROUTE_LISTS:
        return sorted(sorted(route) for route in value)
    return sorted(value) if field in UNORDERED else value


def _label(key: str, entry: dict) -> str:
    return f"{entry['name']} (ID {key})" if key.isdigit() else key


def _order(key: str):
    return (0, int(key), "") if key.isdigit() else (1, 0, key)


def main():
    parser = argparse.ArgumentParser(description="Compare two clog_restrictions.json files")
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    args = parser.parse_args()
    old, new = (json.loads(p.read_text(encoding="utf-8")) for p in (args.old, args.new))
    changes = diff(old, new)
    print(format_entry(changes, new["version"]) if has_changes(changes) else "No differences found.")


if __name__ == "__main__":
    main()
