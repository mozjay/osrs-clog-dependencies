"""
One test for each mistake that would otherwise go unnoticed in the data.

They use small made-up items and never contact the wiki. Run with: uv run pytest
"""

import json

import pytest

from clog_dependency_builder import find_problems
from restrictions import Restrictions
from wiki import WikiClient, WikiError


def item(item_id, page, version="", tradeable=True, name=None):
    row = {"page_name": page, "page_name_sub": f"{page}#{version}" if version else page,
           "item_name": name or page + version, "item_id": [str(item_id)], "version_anchor": version}
    return {**row, "tradeable": ""} if tradeable else row


class FakeWiki:
    def __init__(self, items, clog, recipes, dropped, sold):
        self.clog = [{"id": i, "name": name} for i, name in clog.items()]
        self.tables = {
            "items": items,
            "recipe_rows": [
                {"production_json": json.dumps({"output": {"name": output}, "materials": [{"name": m} for m in materials]})}
                for output, *materials in recipes
            ],
            "shop_rows": [{"sold_item": name, "sold_by": "Shop"} for name in sold],
            "drop_rows": [{"item_name": name} for name in dropped],
        }

    def clog_items(self):
        return self.clog

    def table(self, name):
        return self.tables[name]

    def redirects(self, names):
        return {}


def build(items, clog, recipes=(), dropped=(), sold=()):
    """Each recipe is (output, material, material...)."""
    return Restrictions.from_wiki(FakeWiki(items, clog, recipes, dropped, sold), {"recipes": {}, "extra_materials": {}})


def needs(restrictions):
    """What each restricted item needs, not counting drops and shops."""
    return {
        name: [route["needs"] for route in entry["routes"] if "drop" not in route and "shop" not in route]
        for name, entry in restrictions.derived_output().items()
    }


def routes(restrictions, name):
    return restrictions.derived_output()[name]["routes"]


def test_every_dose_is_restricted_when_only_one_has_a_recipe():
    r = build([item(1, "Scales"), item(3, "Anti-venom", "(3)"), item(4, "Anti-venom", "(4)")],
              clog={1: "Scales"}, recipes=[("Anti-venom(4)", "Scales")])
    assert needs(r) == {"anti-venom(3)": [[1]], "anti-venom(4)": [[1]]}


def test_different_items_with_the_same_name_are_not_merged():
    r = build([item(1, "Rum (Trouble Brewing)", name="Rum"), item(2, "Rum")], clog={1: "Rum"})
    assert r.clog_output()["1"]["all_ids"] == [1]
    assert needs(r) == {}


def test_a_recipe_without_log_items_means_no_restriction():
    r = build([item(1, "Rare"), item(2, "Ore"), item(3, "Bar")],
              clog={1: "Rare"}, recipes=[("Bar", "Rare"), ("Bar", "Ore")])
    assert needs(r) == {}


def test_a_recipe_loop_does_not_make_items_free():
    # The recolours can be made from each other, but the first one needs a seed
    r = build([item(1, "Seed"), item(2, "Red bow"), item(3, "Blue bow")], clog={1: "Seed"},
              recipes=[("Red bow", "Seed"), ("Red bow", "Blue bow"), ("Blue bow", "Red bow")])
    assert needs(r) == {"red bow": [[1]], "blue bow": [[1]]}


def test_a_log_item_is_not_craftable_from_itself():
    r = build([item(1, "Mole"), item(2, "Mole recolour")], clog={1: "Mole"},
              recipes=[("Mole recolour", "Mole"), ("Mole", "Mole recolour")])
    assert "craftable_from" not in r.clog_output()["1"]


def test_untradeable_items_are_only_restricted_if_part_of_them_can_be_bought():
    r = build([item(1, "Quiver", tradeable=False), item(2, "Locked quiver", tradeable=False),
               item(3, "Vestige", tradeable=False), item(4, "Axe"), item(5, "Gilded axe", tradeable=False)],
              clog={1: "Quiver", 3: "Vestige"},
              recipes=[("Locked quiver", "Quiver"), ("Axe", "Vestige"), ("Gilded axe", "Axe")])
    assert needs(r) == {"axe": [[3]], "gilded axe": [[3]]}


def test_drops_and_shops_are_extra_routes():
    r = build([item(1, "Onyx"), item(2, "Bolt tips")], clog={1: "Onyx"}, recipes=[("Bolt tips", "Onyx")],
              dropped=["Bolt tips"], sold=["Bolt tips"])
    assert routes(r, "bolt tips") == [{"needs": [1]}, {"shop": True}, {"drop": True}]


def test_a_sold_material_still_leaves_the_other_requirements():
    r = build([item(1, "Onyx"), item(2, "Shards"), item(3, "Bolt tips"), item(4, "Bolts")],
              clog={1: "Onyx", 2: "Shards"}, recipes=[("Bolt tips", "Onyx"), ("Bolts", "Bolt tips", "Shards")],
              sold=["Bolt tips"])
    assert routes(r, "bolts") == [{"needs": [1, 2]}, {"needs": [2], "shop": True}]


def test_a_dropped_version_of_a_log_item_is_not_a_route():
    r = build([item(1, "Sceptre", "(full)"), item(2, "Sceptre", "(empty)")], clog={1: "Sceptre(full)"},
              dropped=["Sceptre(empty)"])
    assert routes(r, "sceptre(empty)") == [{"needs": [1]}]


def test_a_wiki_error_part_way_through_stops_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    client = WikiClient(cache_dir=tmp_path)
    answers = iter([{"bucket": [{"item_name": "Rum"}]}])
    monkeypatch.setattr(client.session, "get", lambda *args, **kwargs: FakeResponse(next(answers, {"error": "timed out"})))
    with pytest.raises(WikiError, match="timed out"):
        client.table("items")


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass  # the wiki reports errors with a normal success status

    def json(self):
        return self.data


def test_losing_a_log_item_is_reported():
    log_items = {"1": {"name": "Rum", "all_ids": [1]}, "2": {"name": "Cape", "all_ids": [2]}}
    old = {"collectionLogItems": log_items, "derivedItems": {}}
    new = {"collectionLogItems": {"1": log_items["1"]}, "derivedItems": {}}
    assert "Cape (2)" in find_problems(old, new)[0]
