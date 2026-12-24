"""
Small made-up wiki tables in the wiki's own format, so tests never call the wiki.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from restrictions import Restrictions  # noqa: E402

NO_EXCEPTIONS = {"recipes": [], "extra_materials": [], "ignored_drops": [], "sold": []}


def item(ids, page, version=None, name=None, tradeable=True, default=False, **extra):
    row = {
        "page_name": page,
        "page_name_sub": f"{page}#{version}" if version else page,
        "item_name": name or page,
        "item_id": [str(i) for i in ([ids] if isinstance(ids, int) else ids)],
        **extra,
    }
    if version:
        row["version_anchor"] = version
    if tradeable:
        row["tradeable"] = ""
    if default:
        row["default_version"] = ""
    return row


def recipe(output, *materials):
    return {"production_json": json.dumps({
        "output": {"name": output}, "materials": [{"name": m} for m in materials],
    })}


class FakeWiki:
    """Stands in for WikiClient."""

    def __init__(self, clog, items, recipes=(), sold=(), dropped=(), redirects=None):
        self._clog = [{"id": i, "name": name, "tabs": ["Test"]} for i, name in clog]
        self._tables = {
            "items": items,
            "recipe_rows": list(recipes),
            "shop_rows": [{"sold_item": name, "sold_by": "Shop"} for name in sold],
            "drop_rows": [{"item_name": name} for name in dropped],
        }
        self._redirects = redirects or {}

    def clog_items(self):
        return self._clog

    def table(self, name):
        return self._tables[name]

    def redirects(self, names):
        return {n: self._redirects[n] for n in names if n in self._redirects}


@pytest.fixture
def build():
    def _build(exceptions=None, **tables):
        return Restrictions.from_wiki(FakeWiki(**tables), {**NO_EXCEPTIONS, **(exceptions or {})})
    return _build
