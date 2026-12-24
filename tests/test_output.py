import json

import changelog
import clog_dependency_builder as builder


def data(clog=("1",), derived=None, ids=None):
    return {
        "version": "1.2.3",
        "collectionLogItems": {i: {"name": f"Item {i}", "tabs": [], "all_ids": ids or [int(i)]} for i in clog},
        "derivedItems": derived or {},
    }


def entry(name, ids, needs):
    return {name: {"name": name, "item_ids": ids, "clog_dependencies": needs}}


def test_losing_a_log_item_is_a_problem():
    assert "Item 2 (2)" in builder.find_problems(data(clog=("1", "2")), data())[0]


def test_losing_many_ids_is_a_problem():
    before, after = data(ids=list(range(1, 101))), data(ids=list(range(1, 91)))
    assert "10 of 100" in builder.find_problems(before, after)[0]


def test_an_id_in_two_entries_is_a_problem():
    derived = {**entry("a", [5], [[1]]), **entry("b", [5], [[1]])}
    assert "both" in builder.find_problems(None, data(derived=derived))[0]


def test_unchanged_data_has_no_problems():
    assert builder.find_problems(data(), data()) == []


def test_shipped_data_is_consistent():
    shipped = json.loads(builder.OUTPUT_FILE.read_text(encoding="utf-8"))
    assert builder.find_problems(shipped, shipped) == []


def test_changelog_names_what_changed():
    old = data(derived=entry("plate", [5], [[1, 2]]))
    new = data(clog=("1", "2"), derived=entry("plate", [5, 6], [[2, 1]]))
    text = changelog.format_entry(changelog.diff(old, new), "1.2.4", "2026-01-01")
    assert "+ Added: Item 2 (ID 2)" in text
    assert "~ Changed: plate - item_ids updated" in text


def test_reordered_requirements_are_not_a_change():
    old, new = data(derived=entry("p", [5], [[1], [2, 3]])), data(derived=entry("p", [5], [[3, 2], [1]]))
    assert not changelog.has_changes(changelog.diff(old, new))


def test_missing_and_empty_drop_requirements_differ():
    old, new = data(derived=entry("p", [5], [[1]])), data(derived=entry("p", [5], [[1]]))
    new["derivedItems"]["p"]["clog_dependencies_drop_free"] = []
    assert changelog.has_changes(changelog.diff(old, new))


def test_version_goes_up_only_when_data_changes(tmp_path):
    def built(**options):
        return {k: v for k, v in {**data(**options), "stats": {}}.items() if k != "version"}

    path, old = tmp_path / "out.json", data()
    builder.write_output(built(), path, old, None)
    assert json.loads(path.read_text())["version"] == "1.2.3"
    builder.write_output(built(ids=[1, 2]), path, old, None)
    assert json.loads(path.read_text())["version"] == "1.2.4"
