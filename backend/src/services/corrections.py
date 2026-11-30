"""Late identity corrections: post in order, freeze signoffs, queue retraining.

整个入账过程在该数据集的行锁内完成，因此更正与签收并发时严格按入账顺序处理：
后来的事务必须等先到的事务提交，之后看到的就是更新后的最新顺序号。
"""
from src.cache import wake_worker
from src.database import pool
from src.domain import governance, identity as identity_domain
from src.domain.contract import Parameters
from src.errors import Problem
from src.models import audit, corrections, datasets, runs, signoffs


def post(dataset_id, data, actor_id):
    edges = [[pair.old_id, pair.new_id] for pair in data.aliases]
    with pool.connection() as conn:
        # 与签收事务共用同一把数据集行锁，保证入账顺序即处理顺序。
        dataset = conn.execute("SELECT * FROM datasets WHERE id=%s FOR UPDATE", (dataset_id,)).fetchone()
        if dataset is None:
            raise Problem(404, "dataset_missing", "Observation batch was not found.")
        try:
            governance.validate_edges((row["id"] for row in dataset["rows"]), edges)
        except ValueError as error:
            raise Problem(422, "invalid_alias", str(error)) from None

        seq = governance.next_seq(corrections.latest_seq(conn, dataset_id))
        entry = corrections.insert(conn, dataset_id, seq, edges, data.note, actor_id)

        all_edges = corrections.edges_through(conn, dataset_id, seq)
        identity = identity_domain.IdentityMap.build(dataset["rows"], all_edges)

        family = runs.for_dataset(conn, dataset_id, lock=True)
        for run in family:
            run["signoff"] = signoffs.retrieve(conn, run["id"])
        transitions = governance.transitions_for_correction(family, seq)
        runs.mark_held(conn, transitions["held"])
        runs.mark_superseded(conn, transitions["superseded"])

        # 旧折按行取模；检测已签发预测是否因身份合并而串样。
        leaks = identity_domain.leaked_edges(dataset["rows"], identity, previous_holdout=None)

        retrain = None
        if governance.retrain_needed(family, seq):
            # 取最新一个在途或已完成运行的参数，避免落到已冻结的签收版本上。
            source = next(
                run for run in reversed(family)
                if run["state"] in ("queued", "running", "succeeded")
            )
            retrain = runs.enqueue_retrain(
                conn, dataset_id, Parameters.model_validate(source["parameters"]),
                actor_id, seq, source["id"],
            )
            audit.record(conn, actor_id, "run.retrain_queued", retrain["id"],
                         {"dataset_id": str(dataset_id), "identity_seq": seq,
                          "supersedes_run_id": str(source["id"])})

        audit.record(conn, actor_id, "correction.posted", entry["id"],
                     {"dataset_id": str(dataset_id), "seq": seq, "leakage": leaks,
                      "held": transitions["held"], "superseded": transitions["superseded"]})
        payload = {
            "correction": entry,
            "leakage_detected": bool(leaks),
            "leaked_edges": leaks,
            "held_runs": transitions["held"],
            "superseded_runs": transitions["superseded"],
            "retrain_run_id": str(retrain["id"]) if retrain else None,
            "physical_devices": len(identity.components()),
        }
    if retrain is not None:
        wake_worker()
    return payload


def ledger(dataset_id):
    with pool.connection() as conn:
        if datasets.retrieve(conn, dataset_id) is None:
            raise Problem(404, "dataset_missing", "Observation batch was not found.")
        return corrections.list_for_dataset(conn, dataset_id)
