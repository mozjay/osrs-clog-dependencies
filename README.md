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

`output/unlinked_lookalikes.txt` lists items named like a restricted one but with nothing linking them to it, such as minigame copies. The name is also checked without its last bracket, e.g. `(a)` or `(or)`. They aren't restricted. Untradeable copies that couldn't matter, such as graceful recolours, are left out. It's there so a wrongly missed item shows up as a new line in the diff, and needs no action otherwise.

### Shops and drops

Two more wiki tables feed the output. Which shop or which monster is the wiki's job, not ours:

- **`storeline`** -> `shop_buyable` on clog items, and `shop` routes on derived items. Blanket: it also covers reward shops where buying **is** how you earn the log slot (Graceful, Void, Forestry).
- **`dropsline`** -> `drop` routes on derived items.

Clog items and their variants are never treated as drop-obtainable: getting one as a drop is the act that fills the log slot.

### Routes

Each derived item lists every way to get it, and the plugin's settings decide which ones count:

```json
"routes": [
  {"needs": [6573, 34669]},
  {"needs": [34669], "shop": true},
  {"needs": [34669], "drop": true}
]
```

This is Onyx ascension bolts: Ascension shards (34669) with either an Onyx (6573), or bolt tips from a shop or a drop. A route needs everything it lists, and one with no `needs` is free when its setting allows it. The drop or shop can be for the item itself or for something it's made from.

## Usage

Dependencies are managed with [`uv`](https://docs.astral.sh/uv/), which installs what it needs on the first run:

```bash
# Generate output (uses cached data if less than 7 days old)
uv run build-data

# Force refresh cached data
uv run build-data --refresh-cache

# Explain what one item needs and why
uv run build-data --visualize "Item Name"

# Force an explicit version bump (see Versioning)
uv run build-data --set-version 1.6.0

# Run the tests (these never contact the wiki)
uv run pytest
```

A full refresh makes about 25 requests to the wiki, one at a time. Please keep the cache and avoid needless refreshes.

## Output

- Default: `output/clog_restrictions.json`
- Copy to clogman repo: `../clogman-mode/src/main/resources/clog_restrictions.json`
- `output/clog_restrictions.pretty.json` has the same data, laid out for reading

Nothing is written if the new data looks wrong: a missing clog item, more than 3% of restricted item IDs lost, or an ID in two entries. Check the reason it prints, then use `--force` if the change is expected.

## Versioning

- **Patch** - bumped automatically whenever the item list changes
- **Minor** - manual, via `--set-version`, for a real logic/behavior change (bug fix, new rule)
- **Major** - manual, reserved for a substantial overhaul

Every version-changing run adds a short entry to `CHANGELOG.md`. For a logic change, add a sentence there saying what changed and why.

For the detail, look at the git diff of `clog_restrictions.pretty.json`.

## Dependency Explorer

`build_explorer.py` generates a self-contained `output/explorer.html` for browsing any item's full dependency chain as an interactive graph (not just the minimal set that ships in `clog_restrictions.json`):

```bash
uv run build-explorer
```

A hosted snapshot lives at `docs/index.html`, published via GitHub Pages: https://mozjay.github.io/osrs-clog-dependencies/. It's regenerated and committed manually on release (`uv run build-explorer --output docs/index.html`), not automatically - it tracks whatever's live in the plugin, not the latest wiki state.

## Exceptions

`exceptions.toml` is a short, hand-edited list of things the wiki's recipes leave out. It has two sections:

- **`[recipes]`** - the wiki has no recipe for the item, so say what it's made from
- **`[extra_materials]`** - the wiki has a recipe, but it leaves something out

To add one, write the item, what it needs, and a comment saying why:

```toml
[recipes]
# Cosmetic version
"Amulet of rancour (s)" = ["Amulet of rancour"]
```

Only name what it's made from. The collection log items behind that are worked out for you. A misspelt name stops the run, and each run says when the wiki has caught up and an entry can go.

## File Structure

- `exceptions.toml` - what the wiki leaves out (see above)
- `src/` - the code
  - `clog_dependency_builder.py` - main script: checks and writes the output
  - `wiki.py` - downloads and caches wiki data
  - `items.py` - items, their versions, and matching them to clog items
  - `recipes.py` - recipes, exceptions, and working out what each item needs
  - `restrictions.py` - decides what is restricted and shapes the output
  - `build_explorer.py` - dependency graph explorer
  - `test_restrictions.py` - tests
- `output/` - generated output files
- `docs/` - the hosted explorer page
- `cache/` - downloaded wiki data, made on the first run and not committed (7 day TTL)

## Licence

The code is under the [BSD 2-Clause License](LICENSE), the same as Clogman Mode. Item data comes from the [Old School RuneScape Wiki](https://oldschool.runescape.wiki) and stays under its own licence, [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/).
