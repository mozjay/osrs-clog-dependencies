"""The recipe graph, and working out which collection log items each item needs."""

import json
from collections import defaultdict, deque
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, Set

from items import Catalogue

EXCEPTIONS_FILE = Path(__file__).parent / "exceptions.json"

# One way to meet a requirement: a set of log item IDs, all of them needed
Route = FrozenSet[int]
FREE: Route = frozenset()

# item key -> recipes, each a list of material keys. A material that isn't an
# item (coins from a minigame, a facility) keeps its wiki name with a "?" prefix.
Recipes = Dict[str, List[List[str]]]

MAX_ROUTES = 200


def recipe_names(rows: Iterable[dict]) -> Iterable[tuple]:
    """(output name, material names) for every wiki recipe that makes something."""
    for row in rows:
        production = json.loads(row["production_json"])
        output = production.get("output")
        materials = [m["name"] for m in production.get("materials", []) if m.get("name")]
        if isinstance(output, dict) and output.get("name") and materials:
            yield output["name"], materials


def build_recipes(rows: Iterable[dict], catalogue: Catalogue, exceptions: dict) -> Recipes:
    def key(name: str) -> str:
        item = catalogue.find(name)
        return item.key if item else f"?{name.lower()}"

    recipes: Recipes = defaultdict(list)
    for output, materials in recipe_names(rows):
        recipes[key(output)].append([key(m) for m in materials])
    apply_exceptions(recipes, catalogue, exceptions)
    return recipes


def load_exceptions(path: Path = EXCEPTIONS_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def apply_exceptions(recipes: Recipes, catalogue: Catalogue, exceptions: dict):
    """Add what the wiki's recipes leave out. See exceptions.json for the reasons."""
    def key(name: str) -> str:
        item = catalogue.find(name)
        if item is None:
            raise ValueError(f"exceptions.json names '{name}', which isn't an item on the wiki")
        return item.key

    for entry in [*exceptions["ignored_drops"], *exceptions["sold"]]:
        for name in entry["items"]:
            key(name)  # only checks the spelling, restrictions.py applies these

    for entry in exceptions["recipes"]:
        output, materials = key(entry["output"]), [key(m) for m in entry["materials"]]
        if recipes.get(output):
            print(f"  exceptions.json: the wiki now has a recipe for '{entry['output']}', so its entry can go")
        else:
            recipes[output] = [materials]

    for entry in exceptions["extra_materials"]:
        material = key(entry["material"])
        for output in entry["outputs"]:
            for recipe in recipes[key(output)]:
                if material in recipe:
                    print(f"  exceptions.json: the wiki's recipe for '{output}' now includes "
                          f"'{entry['material']}', so its entry can go")
                else:
                    recipe.append(material)


def link_versions(recipes: Recipes, catalogue: Catalogue, clog_keys: Set[str]):
    """
    Give a version with no recipe the versions of its page that have one.

    Doses, charges and broken, locked or worn forms are versions of one page
    and turn into each other, but the wiki only has recipes for some of them.
    """
    for items in catalogue.by_page.values():
        known = [i.key for i in items if i.key in clog_keys or recipes.get(i.key)]
        if not known:
            continue
        for item in items:
            if item.key not in known:
                recipes[item.key] = [[other] for other in known]


def solve(recipes: Recipes, clog_ids: Dict[str, int]) -> Dict[str, List[Route]]:
    """
    Every minimal set of log items that is enough to make each item. [FREE]
    means it can be made without any.

    Starts by knowing only log items and base materials, then keeps applying
    recipes until nothing improves. A recipe that needs the item it makes,
    directly or around a loop, never gets started, so it can't make an item
    look free. A loop nothing leads into must be entered some other way than
    by recipe, so its items count as base materials.
    """
    routes: Dict[str, List[Route]] = {key: [frozenset([i])] for key, i in clog_ids.items()}
    to_solve = {key for key, options in recipes.items() if options and key not in clog_ids}
    used_in = defaultdict(set)
    for key, options in recipes.items():
        for material in {m for recipe in options for m in recipe}:
            if material not in to_solve:
                routes.setdefault(material, [FREE])
            if key in to_solve:
                used_in[material].add(key)

    def settle(start: Iterable[str]):
        queue = deque(sorted(start))
        queued = set(queue)
        while queue:
            key = queue.popleft()
            queued.discard(key)
            found = list(routes.get(key, []))
            for recipe in recipes[key]:
                found += recipe_routes(recipe, routes)
            best = minimal(found)
            if best and best != routes.get(key):
                routes[key] = best
                for user in sorted(used_in[key] - queued):
                    queue.append(user)
                    queued.add(user)

    settle(to_solve)
    unreachable = to_solve - routes.keys()
    routes.update((key, [FREE]) for key in unreachable)
    settle({user for key in unreachable for user in used_in[key]})
    return routes


def recipe_routes(recipe: List[str], routes: Dict[str, List[Route]]) -> List[Route]:
    """Every minimal route through one recipe, or [] if a material can't be had yet."""
    if any(material not in routes for material in recipe):
        return []
    combined = [FREE]
    for material in set(recipe):
        combined = minimal(a | b for a in combined for b in routes[material])
    return combined


def minimal(routes: Iterable[Route]) -> List[Route]:
    """Drop duplicates and any route that contains a smaller one, in a stable order."""
    kept: List[Route] = []
    for route in sorted(set(routes), key=lambda r: (len(r), sorted(r))):
        if not any(smaller <= route for smaller in kept):
            kept.append(route)
    if len(kept) > MAX_ROUTES:
        raise RuntimeError(f"An item has more than {MAX_ROUTES} routes, which suggests bad recipe data")
    return kept
