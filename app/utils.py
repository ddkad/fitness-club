from db import get_conn

def fetch_all(sql, params=None):
    with get_conn() as conn:
        return conn.execute(sql, params).fetchall()


def fetch_one(sql, params=None):
    with get_conn() as conn:
        return conn.execute(sql, params).fetchone()
