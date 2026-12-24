"""Turns the solved recipe graph into the plugin's restriction data."""

import re
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Set

from items import Catalogue, ClogItem, Item
from recipes import (
    DROP, FREE, SHOP, Recipes, Route, build_recipes, link_versions, minimal, recipe_names, recipe_routes, solve,
)
from wiki import WikiClient


class Restrictions:
    """
    Which items need which log items, built from one set of wiki data.

    routes     - the log items each item needs
    all_routes - the same, plus the routes that use a drop or a shop
    """

    def __init__(self, clog: Dict[int, ClogItem], catalogue: Catalogue, recipes: Recipes,
                 sold: Iterable[str], dropped: Iterable[str], ignored_drops: Iterable[str] = ()):
        self.clog = clog
        self.catalogue = catalogue
        self.recipes = recipes
        self.clog_ids = {c.item.key: c.id for c in clog.values() if c.item}
        link_versions(recipes, catalogue, set(self.clog_ids))
        self.sold = self._keys(sold)

        self.routes = solve(recipes, self.clog_ids)
        self.gated = {k for k, r in self.routes.items() if r != [FREE] and k not in self.clog_ids}

        self.dropped = self._keys(dropped) - self._keys(ignored_drops)
        self.all_routes = self._solve_with_drops_and_shops()

    @classmethod
    def from_wiki(cls, client: WikiClient, exceptions: dict) -> "Restrictions":
        catalogue = Catalogue(client.table("items"))
        rows = client.table("recipe_rows")
        names = {n for output, materials in recipe_names(rows) for n in (output, *materials)}
        redirects = client.redirects(n for n in names if catalogue.may_redirect(n))
        catalogue.redirects = {name.lower(): target for name, target in redirects.items()}
        return cls(
            clog=catalogue.link_clog_items(client.clog_items()),
            catalogue=catalogue,
            recipes=build_recipes(rows, catalogue, exceptions),
            sold=[r["sold_item"] for r in client.table("shop_rows") if r.get("sold_item") and r.get("sold_by")],
            dropped=[r["item_name"] for r in client.table("drop_rows") if r.get("item_name")],
            ignored_drops=exceptions["recipes"],
        )

    def _solve_with_drops_and_shops(self) -> Dict[str, List[Route]]:
        """
        Solve again with a drop or a shop as one more recipe for the restricted
        items that have one. Other versions of a log item are left out: getting
        one as a drop is what fills the log slot, and clog_output marks the log
        items that shops sell.
        """
        clog_pages = {c.item.page for c in self.clog.values() if c.item}
        recipes = dict(self.recipes)
        for source, keys in (("*drop", self.dropped), ("*shop", self.sold)):
            for key in keys & self.gated:
                if self.catalogue.items[key].page not in clog_pages:
                    recipes[key] = [*recipes[key], [source]]
        return solve(recipes, {**self.clog_ids, "*drop": DROP, "*shop": SHOP})

    def _keys(self, names: Iterable[str]) -> Set[str]:
        return {item.key for item in map(self.catalogue.find, set(names)) if item}

    def is_pointless(self, key: str) -> bool:
        """
        Whether restricting this item could never block anyone.

        If neither it, nor any log item it needs, nor any restricted item used
        on the way can be traded, the only way to own one is to have earned
        those log items yourself.

        The items on the way matter: Soulreaper axe (o) and the log items it
        needs are untradeable, but a finished Soulreaper axe can be bought.
        """
        items = self.catalogue.items
        if items[key].tradeable:
            return False
        if any(self._clog_tradeable(i) for route in self.routes[key] for i in route):
            return False
        seen, stack = {key}, [key]
        while stack:
            for recipe in self.recipes.get(stack.pop(), []):
                for material in recipe:
                    if (material in self.gated or material in self.clog_ids) and material not in seen:
                        if material in items and items[material].tradeable:
                            return False
                        seen.add(material)
                        stack.append(material)
        return True

    def _clog_tradeable(self, clog_id: int) -> bool:
        item = self.clog[clog_id].item
        return item is not None and item.tradeable

    def clog_variant_of(self, item: Item) -> Optional[int]:
        """
        The log slot this item is just another form of: a version of the same
        page, with the same display name, that needs only that slot. These
        ship as extra IDs of the log item rather than as items of their own.
        """
        routes = self.routes.get(item.key, [])
        if item.key in self.clog_ids or len(routes) != 1 or len(routes[0]) != 1:
            return None
        clog = self.clog[next(iter(routes[0]))]
        if clog.item is None or clog.item.page != item.page:
            return None
        return clog.id if item.name.lower() in (clog.name.lower(), clog.item.name.lower()) else None

    def craftable_from(self, clog: ClogItem) -> List[Route]:
        """Other log items this one can be made from. Routes that need the item itself don't count."""
        if clog.item is None:
            return []
        found = [
            route for recipe in self.recipes.get(clog.item.key, [])
            for route in recipe_routes(recipe, self.routes)
        ]
        return minimal(r for r in found if r != FREE and clog.id not in r)

    def clog_output(self) -> Dict[str, dict]:
        forms = {c.id: [c.item] if c.item else [] for c in self.clog.values()}
        for item in self.catalogue.items.values():
            slot = self.clog_variant_of(item)
            if slot is not None:
                forms[slot].append(item)

        output = {}
        for clog in sorted(self.clog.values(), key=lambda c: c.id):
            ids = {clog.id} | {i for item in forms[clog.id] for i in item.ids}
            entry = {
                "name": clog.name,
                "tabs": clog.tabs,
                "all_ids": sorted(i for i in ids if i == clog.id or i not in self.clog),
            }
            if any(item.key in self.sold for item in forms[clog.id]):
                entry["shop_buyable"] = True
            craftable_from = self.craftable_from(clog)
            if craftable_from:
                entry["craftable_from"] = _as_lists(craftable_from)
            output[str(clog.id)] = entry
        return output

    def derived_output(self) -> Dict[str, dict]:
        """Restricted items, with versions that behave identically sharing an entry."""
        groups = defaultdict(list)
        for key in sorted(self.gated):
            item = self.catalogue.items.get(key)
            if item and self.clog_variant_of(item) is None and not self.is_pointless(key):
                groups[(item.name.lower(), tuple(self.all_routes[key]))].append(item)

        output: Dict[str, dict] = {}
        taken = {c.name.lower() for c in self.clog.values()}

        def plainest_first(group):
            """The group that best fits the plain name comes first and gets it."""
            (name, _), items = group
            return name, all(i.page != name for i in items), not any(i.is_default for i in items), items[0].key

        for (name, routes), items in sorted(groups.items(), key=plainest_first):
            label = self._label(name, items, taken)
            taken.add(label)
            output[label] = {
                "name": label,
                "item_ids": sorted({i for item in items for i in item.ids}),
                # The ones that always count come first
                "routes": [_route_output(r) for r in sorted(routes, key=lambda r: DROP in r or SHOP in r)],
            }
        return dict(sorted(output.items()))

    def _label(self, name: str, items: List[Item], taken: Set[str]) -> str:
        """
        A unique name to show for an entry. The display name is best, unless
        it means something else: the "Rune scimitar" from a Guthix ornament
        kit isn't the item people know by that name, so it goes by its page.
        """
        first = min(items, key=lambda i: (not i.is_default, i.key))
        others = [i for i in self.catalogue.by_page.get(name, []) if i.name.lower() == name and i not in items]
        candidates = [] if others else [name]
        candidates += [first.page, f"{first.page} ({first.version.lower().strip('()')})", first.key]
        return next(c for c in candidates if c not in taken)

    def unlinked_lookalikes(self) -> List[str]:
        """
        Items named like a restricted item that nothing links to it. A page
        counts without its last bracket too, so "Accursed sceptre (a)" is
        named like "Accursed sceptre".

        They are left unrestricted. Most are rightly separate (quest props,
        minigame copies), but a new one may be a real variant whose recipe is
        missing from the wiki. Untradeable ones are left out if restricting
        them could never block anyone.
        """
        originals = defaultdict(set)
        for key in self.gated & self.catalogue.items.keys():
            originals[self.catalogue.items[key].name.lower()].add(key)
        for clog in self.clog.values():
            if clog.item:
                originals[clog.name.lower()].add(clog.item.key)
                originals[clog.item.name.lower()].add(clog.item.key)

        def is_lookalike(item: Item) -> bool:
            if item.key in self.gated or item.key in self.clog_ids or item.is_quest or self.recipes.get(item.key):
                return False
            names = {item.name.lower(), re.sub(r" \([^()]*\)$", "", item.page)}
            same_name = {key for name in names for key in originals.get(name, ())}
            return bool(same_name) and (item.tradeable or not all(map(self.is_pointless, same_name)))

        return sorted(item.key for item in self.catalogue.items.values() if is_lookalike(item))


def _as_lists(routes: Iterable[Route]) -> List[List[int]]:
    return [sorted(route) for route in routes]


def _route_output(route: Route) -> dict:
    output = {}
    needs = sorted(route - {DROP, SHOP})
    if needs:
        output["needs"] = needs
    if DROP in route:
        output["drop"] = True
    if SHOP in route:
        output["shop"] = True
    return output
