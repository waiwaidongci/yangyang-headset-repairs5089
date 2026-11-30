def create(conn, run_id, keeper_id, note, identity_seq, rate_error):
    conn.execute(
        """INSERT INTO run_signoffs(run_id,keeper_id,note,identity_seq,rate_error)
        VALUES (%s,%s,%s,%s,%s)""",
        (run_id, keeper_id, note, identity_seq, rate_error),
    )
    return retrieve(conn, run_id)


def retrieve(conn, run_id):
    return conn.execute(
        """SELECT s.run_id, s.keeper_id, u.username AS keeper, s.note,
        s.identity_seq, s.rate_error, s.created_at
        FROM run_signoffs s JOIN users u ON u.id=s.keeper_id WHERE s.run_id=%s""",
        (run_id,),
    ).fetchone()
