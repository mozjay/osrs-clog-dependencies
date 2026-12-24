from conftest import item, recipe


def needs(restrictions, name):
    return restrictions.derived_output()[name]["clog_dependencies"]


def test_every_dose_is_restricted_when_only_one_has_a_recipe(build):
    r = build(
        clog=[(1, "Scales")],
        items=[item(1, "Scales"), item(2, "Antidote"),
               item(14, "Anti-venom+", "(4)", "Anti-venom+(4)", default=True),
               item(13, "Anti-venom+", "(3)", "Anti-venom+(3)")],
        recipes=[recipe("Anti-venom+(4)", "Antidote", "Scales")],
    )
    assert needs(r, "anti-venom+(3)") == needs(r, "anti-venom+(4)") == [[1]]


def test_different_item_with_the_same_name_is_left_alone(build):
    r = build(
        clog=[(1, "Rum")],
        items=[item(1, "Rum (red)", name="Rum"), item(2, "Rum")],
    )
    assert r.clog_output()["1"]["all_ids"] == [1]
    assert r.derived_output() == {}
    assert r.unlinked_lookalikes() == ["rum"]


def test_only_the_item_a_shop_sells_is_marked_as_sold(build):
    r = build(
        clog=[(1, "Rum"), (3, "Cape")],
        items=[item(1, "Rum (red)", name="Rum"), item(2, "Rum"),
               item(3, "Cape", "Blue"), item(4, "Cape", "Red", default=True)],
        sold=["Rum", "Cape"],
    )
    output = r.clog_output()
    assert "shop_buyable" not in output["1"]
    assert output["3"]["shop_buyable"] is True  # another form of the same item is sold


def test_other_forms_of_a_log_item_share_its_entry(build):
    r = build(
        clog=[(1, "Hood")],
        items=[item(1, "Hood", "Inventory", "Hood", default=True), item(2, "Hood", "Worn", "Hood")],
    )
    assert r.clog_output()["1"]["all_ids"] == [1, 2]
    assert r.derived_output() == {}


def test_log_slot_with_its_own_id_is_matched_by_name(build):
    r = build(clog=[(900, "Coal bag")], items=[item(1, "Coal bag")])
    assert r.clog_output()["900"]["all_ids"] == [1, 900]


def test_removed_items_are_ignored(build):
    r = build(
        clog=[(1, "Sword")],
        items=[item(1, "Sword", "New", "Sword"), item(2, "Sword", "Old", "Sword", removal_date="2019")],
    )
    assert r.clog_output()["1"]["all_ids"] == [1]


def test_redirects_reach_the_right_version(build):
    r = build(
        clog=[(1, "Maul"), (2, "Handle"), (3, "Clamp")],
        items=[item(1, "Maul"), item(2, "Handle"), item(3, "Clamp"),
               item(4, "Maul (ornate)", "Normal", "Maul", default=True),
               item(5, "Maul (ornate)", "Clamp", "Maul")],
        recipes=[recipe("Maul (ornate)", "Maul", "Handle"),
                 recipe("Maul (ornate, clamp)", "Maul (ornate)", "Clamp")],
        redirects={"Maul (ornate, clamp)": "Maul (ornate)#Clamp"},
    )
    assert needs(r, "maul (ornate)") == [[1, 2]]
    assert needs(r, "maul (ornate) (clamp)") == [[1, 2, 3]]
