"""Pure governance rules for late corrections, retraining and warehouse signoff.

规则对应关系：
* 更正按顺序号入账；每次入账把未签收且落后于最新序号的运行全部暂停（held），
  已签收的运行冻结为 superseded，库房仍按其原预测交班、回读原误差。
* 暂停的运行只有在最新更正上重训、通过原误差门槛后才能签收新版本。
* 新版本重算通过后若又有更正入账，identity_seq 再次落后，仍不得放行。
* 并发由调用方在同一数据集行锁内串行化，本模块只表达确定性的状态判断。
"""
from src.enums import GovernanceState

GATE_METRIC = "rate_error"
GATE_THRESHOLD = 0.07


def next_seq(current_max: int | None) -> int:
    return (current_max or 0) + 1


def is_signed(run: dict) -> bool:
    return bool(run.get("signoff"))


def rate_error_of(run: dict) -> float:
    return run["report"]["metrics"][GATE_METRIC]


def validate_edges(row_ids, edges) -> None:
    """Alias endpoints must reference observations of the same dataset."""
    known = set(row_ids)
    for edge in edges:
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            raise ValueError("Every alias must be a pair of observation IDs.")
        left, right = str(edge[0]), str(edge[1])
        if left == right:
            raise ValueError("An alias must connect two different observation IDs.")
        if left not in known or right not in known:
            raise ValueError(f"Alias references unknown observation: {left if left not in known else right}.")


def transitions_for_correction(runs: list[dict], latest_seq: int) -> dict[str, list]:
    """Target states when a correction makes ``latest_seq`` the new head.

    返回 {'held': [run_id...], 'superseded': [run_id...]}，均按创建顺序给出。
    结果是幂等的目标状态：已经处于该状态的运行仍会列出，重复入账同一序号
    不会产生副作用；已签收且仍为最新序号的运行保持 current。

    排队中（queued）或运行中（running）的作业不暂停：worker 只领取 current
    作业，若把在途作业置为 held 会使其永远无法被领取。在途作业跑完后，若其
    身份序号已落后，由下一笔更正或签收门槛拦截。
    """
    held, superseded = [], []
    for run in runs:
        if run["identity_seq"] >= latest_seq:
            continue
        if is_signed(run):
            superseded.append(run["id"])
        elif run["state"] in ("queued", "running"):
            continue
        else:
            held.append(run["id"])
    return {"held": held, "superseded": superseded}


def retrain_needed(runs: list[dict], latest_seq: int) -> bool:
    """Queue a retrain only when no run at the new head is in flight or done."""
    return not any(
        run["identity_seq"] >= latest_seq and run["state"] in ("queued", "running", "succeeded")
        for run in runs
    )


def signoff_check(run: dict, latest_seq: int, threshold: float = GATE_THRESHOLD) -> tuple[bool, str | None]:
    """Decision for a warehouse signoff attempt; ``(eligible, error_code)``."""
    if is_signed(run):
        return False, "signoff_finalized"
    if run["state"] != "succeeded":
        return False, "run_not_complete"
    if run["governance_state"] == GovernanceState.HELD:
        return False, "run_held_pending_retrain"
    if run["governance_state"] == GovernanceState.SUPERSEDED:
        return False, "version_superseded"
    if run["identity_seq"] != latest_seq:
        # 又有更正入账：即使上一笔更正的重算已通过也不能放行。
        return False, "stale_identity_seq"
    if rate_error_of(run) > threshold:
        return False, "gate_not_met"
    return True, None
