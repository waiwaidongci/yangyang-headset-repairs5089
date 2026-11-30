"""Warehouse signoff: immutable once recorded and only for the current head.

已签收的运行照原预测交班，误差冻结在 run_signoffs 中随时可回读；
未签收的运行在更正入账后处于 held，必须等最新更正上的重训通过原误差门槛，
且没有更新的更正再次入账，才允许签收。
"""
from src.database import pool
from src.domain import governance
from src.enums import Verdict
from src.errors import Problem
from src.models import audit, corrections, runs, signoffs


def decide(run_id, actor_id, data):
    with pool.connection() as conn:
        run = runs.retrieve(conn, run_id, lock=True)
        if run is None:
            raise Problem(404, "run_missing", "Run was not found.")
        # 锁数据集行，与更正入账事务互斥；谁先拿到锁谁先入账。
        conn.execute("SELECT id FROM datasets WHERE id=%s FOR UPDATE", (run["dataset_id"],)).fetchone()
        run["signoff"] = signoffs.retrieve(conn, run_id)
        latest_seq = corrections.latest_seq(conn, run["dataset_id"])
        eligible, code = governance.signoff_check(run, latest_seq)
        if not eligible:
            raise Problem(409, code, f"Signoff blocked: {code}.")
        review = conn.execute("SELECT verdict FROM reviews WHERE run_id=%s", (run_id,)).fetchone()
        if review is None or review["verdict"] != Verdict.APPROVE:
            raise Problem(409, "release_not_approved", "Signoff requires reviewer approval first.")
        rate_error = governance.rate_error_of(run)
        record = signoffs.create(conn, run_id, actor_id, data.note, latest_seq, rate_error)
        audit.record(conn, actor_id, "run.signed_off", run_id,
                     {"identity_seq": latest_seq, "rate_error": rate_error})
        return record


def read(run_id):
    with pool.connection() as conn:
        record = signoffs.retrieve(conn, run_id)
    if record is None:
        raise Problem(404, "signoff_missing", "The run has no warehouse signoff.")
    return record
