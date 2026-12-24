"""
Items as the wiki identifies them: a page plus a version of that page.

Display names can't identify an item. "Anti-venom+(3)" and "Anti-venom+(4)" are
the same potion under two names, while the Rum sold in Civitas illa Fortis and
the Trouble Brewing Rum are different items under one name. Pages and versions
get both right: the first two are versions of one page, the last two have a
page each.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional


@dataclass
class Item:
    key: str  # "page" or "page#version", lowercase
    page: str  # lowercase
    version: str
    name: str  # what the game calls it
    ids: List[int]
    is_default: bool = False
    is_quest: bool = False
    tradeable: bool = False


@dataclass
class ClogItem:
    id: int
    name: str
    tabs: List[str] = field(default_factory=list)
    item: Optional[Item] = None  # None for log slots that aren't items


class Catalogue:
    """Every obtainable item on the wiki, and the lookup from a wiki name to one of them."""

    def __init__(self, rows: Iterable[dict]):
        self.items: Dict[str, Item] = {}
        self.by_page: Dict[str, List[Item]] = defaultdict(list)
        self.by_name: Dict[str, List[Item]] = defaultdict(list)
        self.by_id: Dict[int, List[Item]] = defaultdict(list)
        self.redirects: Dict[str, str] = {}
        for row in rows:
            self._add(row)

    def _add(self, row: dict):
        # Beta and historical IDs look like "beta123", so only plain numbers count
        ids = [int(i) for i in row.get("item_id", []) if i.strip().isdigit()]
        gone = "removal_date" in row or row["page_name"].endswith("(discontinued)")
        if gone or not ids:
            return
        key = row["page_name_sub"].lower()
        if key in self.items:
            self.items[key].ids.extend(i for i in ids if i not in self.items[key].ids)
        else:
            item = Item(
                key=key,
                page=row["page_name"].lower(),
                version=row.get("version_anchor", ""),
                name=row.get("item_name") or row["page_name"],
                ids=ids,
                # The API lists a true boolean as an empty string and leaves out a false one
                is_default="default_version" in row,
                is_quest=row.get("quest") not in (None, "", "No", "None"),
                tradeable="tradeable" in row,
            )
            self.items[key] = item
            self.by_page[item.page].append(item)
            self.by_name[item.name.lower()].append(item)
        for i in ids:
            self.by_id[i].append(self.items[key])

    def find(self, name: str) -> Optional[Item]:
        """
        The item a recipe, shop or drop means by `name`: a page, a page and
        version, a display name, or a redirect to one of those.
        """
        name = name.strip().lower().replace("_", " ")
        found = self._find(name)
        if found is None and name in self.redirects:
            found = self._find(self.redirects[name].lower())
        return found

    def _find(self, name: str) -> Optional[Item]:
        if name in self.items:
            return self.items[name]

        page, _, version = name.partition("#")
        if version:
            return self._version_of(page, version)

        named = self.by_name.get(name, [])
        on_page = self.by_page.get(name, [])
        if len(named) == 1:
            return named[0]
        if on_page:
            return _default([i for i in on_page if i.name.lower() == name] or on_page)
        if named:
            return _default([i for i in named if not i.is_quest] or named)

        bracketed = re.fullmatch(r"(.*) \((.*)\)", name)
        return self._version_of(*bracketed.groups()) if bracketed else None

    def _version_of(self, page: str, version: str) -> Optional[Item]:
        return next((i for i in self.by_page.get(page, []) if i.version.lower() == version), None)

    def may_redirect(self, name: str) -> bool:
        """
        Whether an unknown name is worth asking the wiki about. Most unknown
        names are furniture and boat parts; the useful ones are variants of a
        page we know, e.g. "Granite maul (ornate handle, clamp)".
        """
        base = re.split(r"[#(]", name.lower())[0].strip()
        return base in self.by_page and self.find(name) is None

    def link_clog_items(self, rows: Iterable[dict]) -> Dict[int, ClogItem]:
        """
        Match each log slot to its item. A few slots use an ID that only the
        log itself uses (e.g. Coal bag), so those fall back to the name.
        """
        clog = {}
        for row in rows:
            matches = self.by_id.get(row["id"])
            item = matches[0] if matches else self.find(row["name"])
            clog[row["id"]] = ClogItem(row["id"], row["name"], row.get("tabs", []), item)
        return clog


def _default(items: List[Item]) -> Item:
    return next((i for i in items if i.is_default), items[0])
