# OSRS Collection Log Dependency Builder

A Python tool that builds dependency chains for OSRS items based on collection log requirements, generating `clog_restrictions.json` for the [Clogman Mode](https://github.com/mozjay/clogman-mode) RuneLite plugin.

## Overview

- Fetches collection log items, recipes, item IDs, shop stock and drop tables from the OSRS Wiki
- An item is restricted only if **every** way to get it needs clog items - a clog-free recipe, a shop that stocks it, or its own drop source all make it obtainable without the unlock
- A recipe that needs the item it makes - directly, or around a loop such as crystal recolours - doesn't count as a way to get it
- Clog items can also unlock each other via crafting ("effective unlocking")
- Outputs `clog_restrictions.json` with `collectionLogItems` (clog items + variants) and `derivedItems` (items that require them)

### Matching items

Items are matched by wiki page and version, never by display name alone. Every version of a page (doses, charges, broken or locked forms) is covered as soon as one of them has a recipe, and different items that happen to share a name are kept apart.

`output/unlinked_lookalikes.txt` lists items that share a log item's name but have nothing linking them to it, such as minigame copies. They aren't restricted. It's there so a wrongly missed item shows up as a new line in the diff, and needs no action otherwise.

### Shops and drops

Two more wiki tables feed the output, both as plain booleans - which shop or which monster is the wiki's job, not ours:

- **`storeline`** -> `shop_buyable` on clog items. Blanket: it also covers reward shops where buying **is** how you earn the log slot (Graceful, Void, Forestry). The plugin has a setting for it.
- **`dropsline`** -> `drop_obtainable`, plus `clog_dependencies_drop_free` for what an item needs once drops count. The plugin has no recipe graph, so it can't derive that freeing Splitbark body also frees Bloodbark body - both answers have to ship.

Clog items and their variants are never treated as drop-obtainable: getting one as a drop is the act that fills the log slot.

## Usage

Dependencies are managed with [`uv`](https://docs.astral.sh/uv/). Run `uv sync` once, then prefix commands with `uv run`:

```bash
# Generate output (uses cached data if less than 7 days old)
uv run python3 clog_dependency_builder.py

# Force refresh cached data
uv run python3 clog_dependency_builder.py --refresh-cache

# Explain what one item needs and why
uv run python3 clog_dependency_builder.py --visualize "Item Name"

# Force an explicit version bump (see Versioning)
uv run python3 clog_dependency_builder.py --set-version 1.6.0

# Run the tests (these never contact the wiki)
uv run pytest
```

A full refresh makes about 25 requests to the wiki, one at a time. Please keep the cache and avoid needless refreshes.

## Output

- Default: `output/clog_restrictions.json`
- Copy to clogman repo: `../clogman-mode/src/main/resources/clog_restrictions.json`

Nothing is written if the new data looks wrong: a missing clog item, more than 3% of restricted item IDs lost, or an ID in two entries. Check the reason it prints, then use `--force` if the change is expected.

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

## Exceptions

`exceptions.json` holds the few things the wiki doesn't record, each with a reason:

- **`recipes`** - recipes the wiki is missing
- **`extra_materials`** - materials a wiki recipe leaves out, such as the runescrolls for bloodbark and swampbark
- **`ignored_drops`** - drops that don't count as another way to get an item
- **`sold`** - items a shop sells under a different name

A misspelt name is an error, and each run says when the wiki has caught up and an entry can go.

## File Structure

- `clog_dependency_builder.py` - main script: checks and writes the output
- `wiki.py` - downloads and caches wiki data
- `items.py` - items, their versions, and matching them to clog items
- `recipes.py` - recipes, exceptions, and working out what each item needs
- `restrictions.py` - decides what is restricted and shapes the output
- `changelog.py` - compares two versions of the data
- `build_explorer.py` - dependency graph explorer
- `tests/` - tests, run on every pull request
- `cache/` - cached wiki data (7 day TTL)
- `output/` - generated output files

Item data comes from the [Old School RuneScape Wiki](https://oldschool.runescape.wiki), licensed under [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/).
