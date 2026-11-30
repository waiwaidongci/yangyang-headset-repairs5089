"""Identity union-find, grouped folds and leakage detection."""
import pytest

from src.domain.identity import IdentityMap, group_split, holdout_ids, leaked_edges


def rows(n=20):
    return [{"id": f"h{i:02d}"} for i in range(n)]


def test_union_find_transitive_and_canonical():
    identity = IdentityMap.build(rows(), [["h00", "h05"], ["h05", "h10"]])
    assert identity.find("h10") == "h00"
    component = identity.components()["h00"]
    assert component == ["h00", "h05", "h10"]


def test_unknown_id_rejected():
    identity = IdentityMap.build(rows())
    with pytest.raises(KeyError):
        identity.union("h00", "h99")


def test_self_alias_rejected():
    identity = IdentityMap.build(rows())
    with pytest.raises(ValueError):
        identity.union("h00", "h00")


def test_group_split_keeps_device_together():
    data = rows()
    # h00 would be holdout under the old row-modulo rule; h01 would be training.
    identity = IdentityMap.build(data, [["h00", "h01"], ["h01", "h06"]])
    flags = group_split(data, identity)
    sides = {identifier for identifier, held in zip((r["id"] for r in data), flags) if held}
    for identifier in ("h00", "h01", "h06"):
        assert (identifier in sides) == ("h00" in sides)


def test_without_aliases_matches_row_modulo_fold():
    data = rows()
    identity = IdentityMap.build(data)
    flags = group_split(data, identity)
    assert holdout_ids(data, flags) == [row["id"] for index, row in enumerate(data) if index % 5 == 0]


def test_leakage_detects_device_split_across_old_fold():
    data = rows()
    identity = IdentityMap.build(data, [["h00", "h01"], ["h01", "h06"], ["h06", "h11"]])
    leaks = leaked_edges(data, identity, previous_holdout=None)
    # Old fold (row % 5 == 0) contained h00 but not h01/h06/h11: the device straddled it.
    assert ["h00", "h01"] in leaks
    assert ["h00", "h06"] in leaks
    assert ["h00", "h11"] in leaks


def test_no_leakage_when_device_was_already_one_side():
    data = rows()
    # h01, h06, h11 were all on the training side of the row-modulo split.
    identity = IdentityMap.build(data, [["h01", "h06"], ["h06", "h11"]])
    assert leaked_edges(data, identity, previous_holdout=None) == []


def test_explicit_previous_holdout_respected():
    data = rows(6)
    identity = IdentityMap.build(data, [["h00", "h02"]])
    # Pretend the previous holdout already grouped both ids together.
    assert leaked_edges(data, identity, previous_holdout=["h00", "h02"]) == []
    # And the inverse: previous holdout had only one of them.
    assert leaked_edges(data, identity, previous_holdout=["h00"]) == [["h00", "h02"]]
