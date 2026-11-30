"""Governance state machine: corrections hold unsigned runs, freeze signoffs."""
import pytest

from src.domain import governance
from src.enums import GovernanceState


def run(run_id, seq, state="succeeded", governance_state=GovernanceState.CURRENT,
        signed=False, rate_error=0.05):
    return {
        "id": run_id, "state": state, "identity_seq": seq,
        "governance_state": governance_state,
        "signoff": {"run_id": run_id} if signed else None,
        "report": {"metrics": {"rate_error": rate_error}},
    }


def test_next_seq_monotonic():
    assert governance.next_seq(None) == 1
    assert governance.next_seq(3) == 4


def test_validate_edges():
    governance.validate_edges(["a", "b", "c"], [["a", "b"]])
    with pytest.raises(ValueError):
        governance.validate_edges(["a"], [["a", "b"]])
    with pytest.raises(ValueError):
        governance.validate_edges(["a"], [["a", "a"]])
    with pytest.raises(ValueError):
        governance.validate_edges(["a", "b"], [["a"]])


def test_correction_holds_unsigned_stale_runs():
    family = [run("r1", seq=0), run("r2", seq=0)]
    result = governance.transitions_for_correction(family, latest_seq=1)
    assert result == {"held": ["r1", "r2"], "superseded": []}
    assert governance.retrain_needed(family, 1) is True


def test_queued_and_running_jobs_are_not_held():
    family = [
        run("r1", seq=0, state="queued"),
        run("r2", seq=0, state="running"),
        run("r3", seq=0, state="succeeded"),
    ]
    result = governance.transitions_for_correction(family, latest_seq=1)
    # 只有已完成的未签收运行被暂停；在途作业保持 current 以便 worker 领取。
    assert result == {"held": ["r3"], "superseded": []}


def test_retrain_skipped_when_head_run_in_flight():
    in_flight = [run("r1", seq=1, state="queued")]
    assert governance.retrain_needed(in_flight, latest_seq=1) is False
    done = [run("r1", seq=1, state="succeeded")]
    assert governance.retrain_needed(done, latest_seq=1) is False
    stale = [run("r1", seq=0, state="succeeded")]
    assert governance.retrain_needed(stale, latest_seq=1) is True


def test_signed_run_is_superseded_not_held():
    family = [run("r1", seq=0, signed=True)]
    result = governance.transitions_for_correction(family, latest_seq=1)
    assert result == {"held": [], "superseded": ["r1"]}


def test_current_head_runs_are_untouched():
    family = [run("r1", seq=2, signed=True), run("r2", seq=2)]
    result = governance.transitions_for_correction(family, latest_seq=2)
    assert result == {"held": [], "superseded": []}
    assert governance.retrain_needed(family, 2) is False


def test_second_correction_blocks_first_retrain_even_if_gate_passed():
    # r2 was retrained after correction seq=1 and passed the gate, but seq=2 arrived
    # before signoff: it must be held again and remain ineligible.
    family = [
        run("r1", seq=0, signed=True),
        run("r2", seq=1, governance_state=GovernanceState.HELD),
    ]
    # Target states are idempotent: the already-held retrain stays held, the signed
    # ancestor freezes. Both stay blocked until a run retrained at seq=2 succeeds.
    result = governance.transitions_for_correction(family, latest_seq=2)
    assert result == {"held": ["r2"], "superseded": ["r1"]}
    eligible, code = governance.signoff_check(family[1], latest_seq=2)
    assert eligible is False and code == "run_held_pending_retrain"


def test_signoff_requires_latest_seq_and_gate():
    good = run("r3", seq=2, rate_error=0.06)
    assert governance.signoff_check(good, latest_seq=2) == (True, None)

    stale = run("r3", seq=1, rate_error=0.06)
    eligible, code = governance.signoff_check(stale, latest_seq=2)
    assert code == "stale_identity_seq"

    over_gate = run("r3", seq=2, rate_error=0.071)
    eligible, code = governance.signoff_check(over_gate, latest_seq=2)
    assert code == "gate_not_met"

    boundary = run("r3", seq=2, rate_error=0.07)
    assert governance.signoff_check(boundary, latest_seq=2) == (True, None)


def test_signoff_blocks_for_incompatible_states():
    assert governance.signoff_check(run("r", 0, state="queued"), 0)[1] == "run_not_complete"
    assert governance.signoff_check(
        run("r", 0, governance_state=GovernanceState.HELD), 1)[1] == "run_held_pending_retrain"
    # An unsigned run whose version was frozen cannot be signed.
    assert governance.signoff_check(
        run("r", 0, governance_state=GovernanceState.SUPERSEDED, signed=False), 1
    )[1] == "version_superseded"
    # Immutability wins for an already signed-off run.
    assert governance.signoff_check(
        run("r", 0, governance_state=GovernanceState.SUPERSEDED, signed=True), 1
    )[1] == "signoff_finalized"
    assert governance.signoff_check(run("r", 0, signed=True), 0)[1] == "signoff_finalized"


def test_original_error_remains_readable_after_supersede():
    original = run("r1", seq=0, signed=True, rate_error=0.041)
    transitions = governance.transitions_for_correction([original], latest_seq=1)
    assert transitions["superseded"] == ["r1"]
    # The frozen record still carries the original observed error.
    assert governance.rate_error_of(original) == 0.041
