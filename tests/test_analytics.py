import glob
import os
from datetime import date

import pytest

from helpers import make_class, make_client


def run_query(db, prefix):
    path = glob.glob(os.path.join(os.environ.get("QUERIES_DIR", "/queries"), prefix + "_*.sql"))[0]
    with open(path, encoding="utf-8") as fh:
        return db.execute(fh.read()).fetchall()


def membership(db, client, start, end, type_id=4):
    return db.execute("INSERT INTO memberships (client_id, type_id, start_date, end_date) "
                      "VALUES (%s, %s, %s, %s) RETURNING membership_id",
                      (client, type_id, start, end)).fetchone()["membership_id"]


def test_q01_class_type_occupancy(db):
    c1, c2 = make_client(db, 1), make_client(db, 2)
    m1 = db.execute("INSERT INTO memberships (client_id, type_id, start_date, end_date) "
                    "VALUES (%s, 4, current_date - 10, current_date + 20) RETURNING membership_id", (c1,)).fetchone()["membership_id"]
    m2 = db.execute("INSERT INTO memberships (client_id, type_id, start_date, end_date) "
                    "VALUES (%s, 4, current_date - 10, current_date + 20) RETURNING membership_id", (c2,)).fetchone()["membership_id"]
    a = make_class(db, -48, capacity=4)
    b = make_class(db, -72, capacity=4) 
    ins = "INSERT INTO bookings (client_id, class_id, membership_id, status) VALUES (%s, %s, %s, %s)"
    db.execute(ins, (c1, a, m1, "attended"))
    db.execute(ins, (c2, a, m2, "attended"))
    db.execute(ins, (c1, b, m1, "attended"))
    db.execute(ins, (c2, b, m2, "cancelled")) 
    rows = run_query(db, "q01")
    assert len(rows) == 1
    r = rows[0]
    assert r["class_type"] == "Йога" and r["classes_count"] == 2
    assert r["seats"] == 8 and r["taken"] == 3 and float(r["fill_pct"]) == 37.5


def test_q03_revenue_by_month(db):
    pay = "INSERT INTO payments (membership_id, amount, method, paid_at) VALUES (%s, %s, 'card', %s)"
    data = [(1, "2025-01-01", "2025-01-30", 1000, "2025-01-15 10:00+00"),
            (2, "2025-01-01", "2025-01-30", 2000, "2025-01-20 10:00+00"),
            (3, "2025-02-01", "2025-02-28", 4000, "2025-02-05 10:00+00")]
    for n, start, end, amount, paid in data:
        c = make_client(db, n)
        m = membership(db, c, start, end)
        db.execute(pay, (m, amount, paid))
    rows = run_query(db, "q03")
    assert [(r["month"], r["payments"], float(r["revenue"]), float(r["cumulative"])) for r in rows] == [
        (date(2025, 1, 1), 2, 3000.0, 3000.0),
        (date(2025, 2, 1), 1, 4000.0, 7000.0)]
    assert rows[0]["growth_pct"] is None
    assert float(rows[1]["growth_pct"]) == 33.3


def test_q05_expiring_memberships(db):
    c1, c2, c3 = make_client(db, 1), make_client(db, 2), make_client(db, 3)
    db.execute("INSERT INTO memberships (client_id, type_id, start_date, end_date) "
               "VALUES (%s, 4, current_date - 26, current_date + 3)", (c1,))

    db.execute("INSERT INTO memberships (client_id, type_id, start_date, end_date) "
               "VALUES (%s, 4, current_date - 26, current_date + 3)", (c2,))
    db.execute("INSERT INTO memberships (client_id, type_id, start_date, end_date) "
               "VALUES (%s, 4, current_date + 4, current_date + 33)", (c2,))

    db.execute("INSERT INTO memberships (client_id, type_id, start_date, end_date) "
               "VALUES (%s, 4, current_date, current_date + 29)", (c3,))
    rows = run_query(db, "q05")
    assert [r["client_id"] for r in rows] == [c1]
    assert rows[0]["days_left"] == 3


@pytest.mark.parametrize("prefix", ["q01", "q02", "q03", "q04", "q05", "q06", "q07", "q08"])
def test_all_queries_run_on_empty_data(db, prefix):
    assert run_query(db, prefix) == []
