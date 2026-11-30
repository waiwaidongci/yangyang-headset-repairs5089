"""Dataset-level governance overview across the run lineage."""
from src.database import pool
from src.errors import Problem
from src.models import corrections, datasets, runs, signoffs


def overview(dataset_id):
    with pool.connection() as conn:
        if datasets.retrieve(conn, dataset_id) is None:
            raise Problem(404, "dataset_missing", "Observation batch was not found.")
        latest_seq = corrections.latest_seq(conn, dataset_id)
        ledger = corrections.list_for_dataset(conn, dataset_id)
        family = runs.for_dataset(conn, dataset_id)
        items = []
        for run in family:
            record = signoffs.retrieve(conn, run["id"])
            items.append({
                "run_id": run["id"],
                "state": run["state"],
                "governance_state": run["governance_state"],
                "identity_seq": run["identity_seq"],
                "supersedes_run_id": run["supersedes_run_id"],
                "rate_error": run["report"]["metrics"]["rate_error"] if run["report"] else None,
                "signed_off": record is not None,
                "signoff": record,
            })
    return {
        "dataset_id": dataset_id,
        "latest_identity_seq": latest_seq,
        "corrections": ledger,
        "runs": items,
        "signable_runs": [
            item["run_id"] for item in items
            if item["state"] == "succeeded" and item["governance_state"] == "current"
            and item["identity_seq"] == latest_seq and not item["signed_off"]
        ],
    }
