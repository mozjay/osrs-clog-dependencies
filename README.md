# OSRS Collection Log Dependency Builder

A Python tool that builds dependency chains for OSRS items based on collection log requirements, generating `clog_restrictions.json` for the [Clogman Mode](https://github.com/mozjay/clogman-mode) RuneLite plugin.

## Overview

- Fetches collection log items, recipes, item IDs, shop stock and drop tables from the OSRS Wiki
- An item is restricted only if **every** way to get it needs clog items - a clog-free recipe, a shop that stocks it, or its own drop source all make it obtainable without the unlock
- A recipe that needs the item it makes - directly, or around a loop such as crystal recolours - doesn't count as a way to get it
- Clog items can also unlock each other via crafting ("effective unlocking")
- Outputs `clog_restrictions.json` with `collectionLogItems` (clog items + variants) and `derivedItems` (items that require them)

### Acquisition routes beyond recipes

Two more wiki `bucket` tables feed the output, both as plain booleans - which shop or which monster is the wiki's job, not ours:

- **`storeline`** -> `shop_buyable` on 194 clog items. Blanket: it also covers reward shops where buying **is** how you earn the log slot (Graceful, Void, Forestry).
- **`dropsline`** -> `drop_obtainable`, plus `clog_dependencies_drop_free` for what an item needs once drops count. The plugin has no recipe graph, so it can't derive that freeing Splitbark body also frees Bloodbark body - both answers have to ship. 20 items become unrestricted, 10 keep a smaller dependency set.

Clog items and their variants are never treated as drop-obtainable: getting one as a drop is the act that fills the log slot.

## Usage

Dependencies are managed with [`uv`](https://docs.astral.sh/uv/). Run `uv sync` once, then prefix commands with `uv run`:

```bash
# Generate output (uses cached data if fresh)
uv run python3 clog_dependency_builder.py

# Force refresh cached data
uv run python3 clog_dependency_builder.py --refresh-cache

# Visualize dependencies for a specific item
uv run python3 clog_dependency_builder.py --visualize "Item Name"

# Force an explicit version bump (see Versioning)
uv run python3 clog_dependency_builder.py --set-version 1.6.0
```

## Output

- Default: `output/clog_restrictions.json`
- Copy to clogman repo: `../clogman-mode/src/main/resources/clog_restrictions.json`

## Versioning

- **Patch** - bumped automatically whenever the item list changes
- **Minor** - manual, via `--set-version`, for a real logic/behavior change (bug fix, new rule)
- **Major** - manual, reserved for a substantial overhaul

Every version-changing run also prepends an entry to `CHANGELOG.md`. For ad-hoc diffs between two output files:

```bash
uv run python3 changelog.py old.json new.json
```

## Dependency Explorer

`build_explorer.py` generates a self-contained `output/explorer.html` for browsing any item's full dependency chain as an interactive graph (not just the minimal set that ships in `clog_restrictions.json`):

```bash
uv run python3 build_explorer.py
```

A hosted snapshot lives at `docs/index.html`, published via GitHub Pages: https://mozjay.github.io/osrs-clog-dependencies/. It's regenerated and committed manually on release (`uv run python3 build_explorer.py --output docs/index.html`), not automatically - it tracks whatever's live in the plugin, not the latest wiki state.

## Manual Recipes & Overrides

Some items can't be auto-detected from the wiki's recipe graph:

- **`manual_recipes.json`** - items that share display names with base items, or otherwise resolve to the wrong recipe. Each run prompts you to add/decline any newly-detected candidates (`--skip-manual-review` to skip this).
- **`manual_dependency_overrides.json`** - items that are byproducts of a clog-gated recipe but have no recipe of their own in the wiki graph, so the resolver would otherwise treat them as free base materials.
- **`manual_recipe_additions.json`** - patches the recipe graph for gates the wiki can't express: `recipes` defines recipes for an item that has none, `extra_materials` appends a material to every recipe of an item, `ignore_drop_sources` excludes an item from the drop exemption. Used for bloodbark/swampbark, which in game need a runescroll the wiki recipe omits.

## File Structure

- `clog_dependency_builder.py` - main script
- `build_explorer.py` - dependency graph explorer
- `pyproject.toml` / `uv.lock` - dependencies (managed with `uv`)
- `manual_recipes.json`, `manual_dependency_overrides.json`, `manual_recipe_additions.json`, `manual_candidate_decisions.json` - manual data (see above)
- `cache/` - cached wiki data (7 day TTL)
- `output/` - generated output files
