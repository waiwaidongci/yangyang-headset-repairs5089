"""End-to-end Poisson evaluation with physical-device grouped holdout."""
from src.domain.algorithm import evaluate
from src.domain.contract import Parameters
from src.domain.fixture import sample_rows
from src.domain.identity import IdentityMap


def test_baseline_holdout_matches_row_modulo():
    rows = sample_rows()
    result = evaluate(rows, Parameters())
    expected_holdout = [row["id"] for index, row in enumerate(rows) if index % 5 == 0]
    assert result["identity"]["holdout_ids"] == expected_holdout
    assert result["identity"]["grouped_holdout"] is True
    assert 0 <= result["metrics"]["rate_error"]
    assert {record["id"] for record in result["records"]} == set(expected_holdout)


def test_alias_keeps_renamed_device_in_one_fold():
    rows = sample_rows()
    # headset-001 is row 0 (old holdout); headset-002 is row 1 (old training).
    # A late correction says they are the same physical device.
    identity = IdentityMap.build(rows, [["headset-001", "headset-002"]])
    result = evaluate(rows, Parameters(), identity)
    holdout = set(result["identity"]["holdout_ids"])
    assert ("headset-001" in holdout) == ("headset-002" in holdout)
    assert result["identity"]["physical_devices"] == len(rows) - 1
    merged = [device for device in result["identity"]["devices"] if device["shift_ids"]
              == ["headset-001", "headset-002"]]
    assert len(merged) == 1


def test_renamed_device_never_appears_in_both_train_and_holdout():
    rows = sample_rows()
    identity = IdentityMap.build(rows, [
        ["headset-005", "headset-006"],   # rows 4 (holdout) and 5 (training)
        ["headset-006", "headset-011"],   # row 10 (holdout)
    ])
    result = evaluate(rows, Parameters(), identity)
    holdout = set(result["identity"]["holdout_ids"])
    sides = {identifier in holdout for identifier in ("headset-005", "headset-006", "headset-011")}
    assert len(sides) == 1


def test_output_contract_fields_present():
    result = evaluate(sample_rows(), Parameters())
    assert set(result) == {"metrics", "diagnostics", "identity", "records"}
    assert set(result["metrics"]) == {"rate_error", "holdout_exposed_hours"}
    assert set(result["records"][0]) == {
        "id", "expected_repairs", "observed_repairs", "loan_hours", "review",
    }
