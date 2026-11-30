import json
import logging

from src.database import pool
from src.domain import algorithm, decision, governance, identity as identity_domain
from src.domain.contract import Parameters
from src.models import audit, corrections, datasets, runs


logger = logging.getLogger(__name__)


def build_identity(conn, dataset, seq: int):
    edges = corrections.edges_through(conn, dataset["id"], seq)
    return identity_domain.IdentityMap.build(dataset["rows"], edges)


def process_one():
    with pool.connection() as conn:
        job = runs.claim(conn)
        if job is None:
            return False
        dataset = datasets.retrieve(conn, job["dataset_id"])
        identity = build_identity(conn, dataset, job["identity_seq"])
    report = None
    failure = None
    try:
        parameters = Parameters.model_validate(job["parameters"])
        result = algorithm.evaluate(dataset["rows"], parameters, identity)
        records = result["records"]
        if not records or any(set(record) != set(records[0]) for record in records):
            raise ValueError("Calculation returned inconsistent output rows.")
        report = {
            "dataset_sha256": dataset["checksum"],
            "observations": dataset["row_count"],
            "identity_seq": job["identity_seq"],
            "supersedes_run_id": str(job["supersedes_run_id"]) if job["supersedes_run_id"] else None,
            "metrics": result["metrics"],
            "diagnostics": result["diagnostics"],
            "identity": result["identity"],
            "handoff": decision.handoff(result),
            "artifact": {"columns": list(records[0]), "records": records},
        }
        json.dumps(report, allow_nan=False)
    except ValueError as error:
        failure = str(error)[:300]
        report = None
    except Exception:
        logger.exception("Run %s failed", job["id"])
        failure = "Calculation failed. Review the runtime log and submit a new run."
        report = None
    with pool.connection() as conn:
        saved = runs.finish(conn, job["id"], job["claim_token"], report, failure)
        if saved:
            audit.record(
                conn, job["created_by"], "run.failed" if failure else "run.succeeded", job["id"],
                {"attempt": job["attempts"], "identity_seq": job["identity_seq"],
                 "gate_threshold": governance.GATE_THRESHOLD},
            )
    return True
