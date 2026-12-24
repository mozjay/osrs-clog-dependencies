import pytest
from conftest import item, recipe

from recipes import FREE, load_exceptions, solve


def test_a_free_recipe_means_no_restriction(build):
    r = build(
        clog=[(1, "Rare")], items=[item(1, "Rare"), item(2, "Ore"), item(3, "Bar")],
        recipes=[recipe("Bar", "Rare"), recipe("Bar", "Ore")],
    )
    assert r.derived_output() == {}


def test_a_longer_route_is_kept_unless_it_contains_a_shorter_one():
    recipes = {"plate": [["a"], ["b", "c"], ["a", "c"]]}
    assert solve(recipes, {"a": 1, "b": 2, "c": 3})["plate"] == [frozenset({1}), frozenset({2, 3})]


def test_a_loop_does_not_make_items_free():
    # Recolours can each be made from the other, but the first one needs a seed
    recipes = {"red": [["seed"], ["blue", "dye"]], "blue": [["red", "dye"]]}
    routes = solve(recipes, {"seed": 1})
    assert routes["red"] == routes["blue"] == [frozenset({1})]


def test_a_loop_with_no_way_in_counts_as_base_materials():
    routes = solve({"empty": [["full"]], "full": [["empty"]]}, {})
    assert routes["empty"] == routes["full"] == [FREE]


def test_drops_are_reported_separately(build):
    r = build(
        clog=[(1, "Cloth")],
        items=[item(1, "Cloth"), item(2, "Body"), item(3, "Blood body")],
        recipes=[recipe("Body", "Cloth"), recipe("Blood body", "Body")],
        dropped=["Body"],
    )
    output = r.derived_output()
    assert output["body"] == {
        "name": "body", "item_ids": [2], "clog_dependencies": [[1]],
        "clog_dependencies_drop_free": [], "drop_obtainable": True,
    }
    assert output["blood body"]["clog_dependencies_drop_free"] == []
    assert "drop_obtainable" not in output["blood body"]


def test_dropping_another_form_of_a_log_item_does_not_free_it(build):
    r = build(
        clog=[(1, "Sceptre (uncharged)")],
        items=[item(1, "Sceptre", "Uncharged", "Sceptre (uncharged)"), item(2, "Sceptre", "Charged", default=True)],
        dropped=["Sceptre"],
    )
    assert "clog_dependencies_drop_free" not in r.derived_output()["sceptre"]


def test_untradeable_chain_is_left_out(build):
    r = build(
        clog=[(1, "Quiver")], items=[item(1, "Quiver", tradeable=False), item(2, "Quiver (l)", tradeable=False)],
        recipes=[recipe("Quiver (l)", "Quiver")],
    )
    assert r.derived_output() == {}


def test_untradeable_item_made_from_a_buyable_one_is_restricted(build):
    r = build(
        clog=[(1, "Vestige")],
        items=[item(1, "Vestige", tradeable=False), item(2, "Axe"), item(3, "Axe (o)", tradeable=False)],
        recipes=[recipe("Axe", "Vestige"), recipe("Axe (o)", "Axe")],
    )
    assert set(r.derived_output()) == {"axe", "axe (o)"}


def test_craftable_from_ignores_routes_through_the_item_itself(build):
    r = build(
        clog=[(1, "Shards"), (2, "Helm")], items=[item(1, "Shards"), item(2, "Helm"), item(3, "Scrap")],
        recipes=[recipe("Helm", "Shards", "Points"), recipe("Scrap", "Helm"), recipe("Helm", "Scrap")],
    )
    assert r.clog_output()["2"]["craftable_from"] == [[1]]


def test_exceptions_add_what_the_wiki_leaves_out(build):
    r = build(
        clog=[(1, "Notes"), (2, "Cloth")],
        items=[item(1, "Notes"), item(2, "Cloth"), item(3, "Scroll"), item(4, "Armour")],
        recipes=[recipe("Armour", "Cloth")], dropped=["Scroll"],
        exceptions={
            "recipes": [{"output": "Scroll", "materials": ["Notes"]}],
            "extra_materials": [{"material": "Scroll", "outputs": ["Armour"]}],
            "ignored_drops": [{"items": ["Scroll"]}],
        },
    )
    armour = r.derived_output()["armour"]
    assert armour["clog_dependencies"] == [[1, 2]]
    assert "clog_dependencies_drop_free" not in armour


@pytest.mark.parametrize("exceptions", [
    {"recipes": [{"output": "Scrol", "materials": ["Notes"]}]},
    {"ignored_drops": [{"items": ["Scrol"]}]},
    {"sold": [{"items": ["Scrol"]}]},
])
def test_a_misspelt_exception_is_an_error(build, exceptions):
    with pytest.raises(ValueError, match="Scrol"):
        build(clog=[(1, "Notes")], items=[item(1, "Notes")], exceptions=exceptions)


def test_every_exception_has_a_reason():
    assert all(entry["reason"] for entries in load_exceptions().values() for entry in entries)
