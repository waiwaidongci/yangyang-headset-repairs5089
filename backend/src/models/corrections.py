from uuid import uuid4

from psycopg.types.json import Jsonb


def insert(conn, dataset_id, seq, alias, note, actor_id):
    return conn.execute(
        """INSERT INTO identity_corrections(id,dataset_id,seq,alias,note,created_by)
        VALUES (%s,%s,%s,%s,%s,%s)
        RETURNING id, dataset_id, seq, alias, note, created_at""",
        (uuid4(), dataset_id, seq, Jsonb(alias), note, actor_id),
    ).fetchone()


def list_for_dataset(conn, dataset_id):
    return conn.execute(
        """SELECT c.id, c.dataset_id, c.seq, c.alias, c.note, c.created_at, u.username AS created_by
        FROM identity_corrections c LEFT JOIN users u ON u.id=c.created_by
        WHERE c.dataset_id=%s ORDER BY c.seq""",
        (dataset_id,),
    ).fetchall()


def latest_seq(conn, dataset_id) -> int:
    row = conn.execute(
        "SELECT max(seq) AS seq FROM identity_corrections WHERE dataset_id=%s",
        (dataset_id,),
    ).fetchone()
    return row["seq"] or 0


def edges_through(conn, dataset_id, seq: int) -> list[list[str]]:
    """All alias edges posted up to and including ``seq``."""
    rows = conn.execute(
        "SELECT alias FROM identity_corrections WHERE dataset_id=%s AND seq<=%s ORDER BY seq",
        (dataset_id, seq),
    ).fetchall()
    edges: list[list[str]] = []
    for row in rows:
        edges.extend(list(edge) for edge in row["alias"])
    return edges
