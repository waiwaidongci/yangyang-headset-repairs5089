"""Full governance lifecycle exercised against the real algorithm, without a database.

剧本：
1. 基线运行 seq=0 通过门槛并签收；
2. 晚到的换号更正使旧预测串样：已签收版本冻结为 superseded（原误差仍可回读），
   未签收运行 held，自动排队 seq=1 重训；
3. seq=1 重训通过门槛，但签收前又有更正入账 → 再次 held，seq=1 不得放行；
4. seq=2 重训通过原误差门槛后方可签收，且签收不可变。
"""
from src.domain import algorithm, governance, identity as identity_domain
from src.domain.contract import Parameters
from src.domain.fixture import sample_rows
from src.enums import GovernanceState

PARAMS = Parameters()


def succeeded(run_id, seq, rows, edges, supersedes=None, signed=False):
    report = algorithm.evaluate(rows, PARAMS, identity_domain.IdentityMap.build(rows, edges))
    return {
        "id": run_id, "state": "succeeded", "identity_seq": seq,
        "governance_state": GovernanceState.CURRENT,
        "supersedes_run_id": supersedes, "signoff": None,
        "report": report,
    }


def apply_correction(family, rows, edges, seq):
    identity = identity_domain.IdentityMap.build(rows, edges)
    leaks = identity_domain.leaked_edges(rows, identity, previous_holdout=None)
    transitions = governance.transitions_for_correction(family, seq)
    for run_id in transitions["held"]:
        next(run for run in family if run["id"] == run_id)["governance_state"] = GovernanceState.HELD
    for run_id in transitions["superseded"]:
        run = next(run for run in family if run["id"] == run_id)
        run["governance_state"] = GovernanceState.SUPERSEDED
        run["signoff"] = {"run_id": run_id, "frozen_rate_error": governance.rate_error_of(run)}
    return identity, leaks, transitions


def test_lifecycle():
    rows = sample_rows()

    # 1) 基线预测通过门槛并签收。
    v1 = succeeded("run-v1", seq=0, rows=rows, edges=[])
    family = [v1]
    base_error = governance.rate_error_of(v1)
    assert base_error <= governance.GATE_THRESHOLD
    assert governance.signoff_check(v1, latest_seq=0) == (True, None)
    v1["signoff"] = {"run_id": "run-v1"}

    # 2) 晚到更正：headset-001（旧留出）与 headset-002（旧训练）实为同一台。
    edges_1 = [["headset-001", "headset-002"]]
    identity_1, leaks, transitions = apply_correction(family, rows, edges_1, seq=1)
    assert leaks  # 旧预测确实串样
    assert transitions == {"held": [], "superseded": ["run-v1"]}
    # 已签收库房照原预测交班，原误差仍可回读；签收不可变优先于版本状态。
    assert v1["governance_state"] == GovernanceState.SUPERSEDED
    assert v1["signoff"]["frozen_rate_error"] == base_error
    assert governance.signoff_check(v1, latest_seq=1)[1] == "signoff_finalized"

    # 3) 按最新更正重训：同设备整体进入同一折，不再串样。
    v2 = succeeded("run-v2", seq=1, rows=rows, edges=edges_1, supersedes="run-v1")
    family.append(v2)
    holdout = set(v2["report"]["identity"]["holdout_ids"])
    assert ("headset-001" in holdout) == ("headset-002" in holdout)
    assert identity_domain.leaked_edges(rows, identity_1, previous_holdout=holdout) == []
    if governance.rate_error_of(v2) <= governance.GATE_THRESHOLD:
        assert governance.signoff_check(v2, latest_seq=1) == (True, None)

    # 4) 签收前又一笔更正入账：v2 即使通过门槛也必须打回 held。
    edges_2 = [*edges_1, ["headset-005", "headset-006"]]
    _, _, transitions_2 = apply_correction(family, rows, edges_2, seq=2)
    assert transitions_2["held"] == ["run-v2"]
    assert governance.signoff_check(v2, latest_seq=2)[1] == "run_held_pending_retrain"

    # 5) 最新更正上的重训通过原误差门槛后才能签收。
    v3 = succeeded("run-v3", seq=2, rows=rows, edges=edges_2, supersedes="run-v2")
    family.append(v3)
    eligible, code = governance.signoff_check(v3, latest_seq=2)
    if governance.rate_error_of(v3) > governance.GATE_THRESHOLD:
        assert code == "gate_not_met"
        return
    assert eligible is True
    v3["signoff"] = {"run_id": "run-v3"}
    # 签收不可变。
    assert governance.signoff_check(v3, latest_seq=2)[1] == "signoff_finalized"

    # 6) 再来一笔更正：v3 冻结，v1 仍在冻结列表，v1 的冻结误差依旧可回读。
    _, _, transitions_3 = apply_correction(family, rows, edges_2, seq=3)
    assert set(transitions_3["superseded"]) == {"run-v1", "run-v3"}
    assert v1["signoff"]["frozen_rate_error"] == base_error
