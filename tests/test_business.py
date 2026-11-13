import pytest
from psycopg import errors as e

from helpers import buy, limited_type, make_class, make_client


def msg(exc_info):
    return exc_info.value.diag.message_primary


def test_register_client_creates_profile(db):
    c = make_client(db, 1)
    assert db.execute("SELECT count(*) AS n FROM client_profiles WHERE client_id = %s", (c,)).fetchone()["n"] == 1


def test_buy_membership_creates_payment(db):
    c = make_client(db, 1)
    m = buy(db, c, type_id=4)
    pay = db.execute("SELECT amount, method FROM payments WHERE membership_id = %s", (m,)).fetchone()
    assert float(pay["amount"]) == 4000.0 and pay["method"] == "card"


def test_overlapping_purchase_rejected(db):
    c = make_client(db, 1)
    buy(db, c)
    with pytest.raises(e.RaiseException) as ex:
        buy(db, c)
    assert "пересекающийся" in msg(ex)


def test_register_rollback_on_error(db):
    make_client(db, 1)
    with pytest.raises(e.UniqueViolation):     
        make_client(db, 1)
    assert db.execute("SELECT count(*) AS n FROM clients").fetchone()["n"] == 1
    assert db.execute("SELECT count(*) AS n FROM client_profiles").fetchone()["n"] == 1


def test_buy_rollback_on_invalid_payment(db):
    c = make_client(db, 1)
    with pytest.raises(e.CheckViolation):      
        buy(db, c, method="bitcoin")
    assert db.execute("SELECT count(*) AS n FROM memberships").fetchone()["n"] == 0
    assert db.execute("SELECT count(*) AS n FROM payments").fetchone()["n"] == 0
    assert db.execute("SELECT count(*) AS n FROM audit_log WHERE table_name = 'memberships'").fetchone()["n"] == 0


def test_book_class_ok(db):
    c = make_client(db, 1)
    buy(db, c)
    cls = make_class(db, 30)
    b = db.execute("SELECT fn_book_class(%s, %s) AS id", (c, cls)).fetchone()["id"]
    assert db.execute("SELECT status FROM bookings WHERE booking_id = %s", (b,)).fetchone()["status"] == "booked"


def test_book_without_membership_rejected(db):
    c = make_client(db, 1)
    cls = make_class(db, 30)
    with pytest.raises(e.RaiseException) as ex:
        db.execute("SELECT fn_book_class(%s, %s)", (c, cls))
    assert "нет действующего абонемента" in msg(ex)


def test_book_twice_rejected(db):
    c = make_client(db, 1)
    buy(db, c)
    cls = make_class(db, 30)
    db.execute("SELECT fn_book_class(%s, %s)", (c, cls))
    with pytest.raises(e.RaiseException):
        db.execute("SELECT fn_book_class(%s, %s)", (c, cls))


def test_membership_visit_limit(db):
    c = make_client(db, 1)
    buy(db, c, type_id=limited_type(db, 1))
    a = make_class(db, 30, type_id=1, trainer_id=1, hall_id=1)
    b = make_class(db, 33, type_id=1, trainer_id=1, hall_id=1)
    db.execute("SELECT fn_book_class(%s, %s)", (c, a))
    with pytest.raises(e.RaiseException) as ex:
        db.execute("SELECT fn_book_class(%s, %s)", (c, b))
    assert "Лимит" in msg(ex)


def test_cancel_booking_frees_limit_and_allows_rebooking(db):
    c = make_client(db, 1)
    buy(db, c, type_id=limited_type(db, 1))
    cls = make_class(db, 30)
    b = db.execute("SELECT fn_book_class(%s, %s) AS id", (c, cls)).fetchone()["id"]
    db.execute("SELECT fn_cancel_booking(%s)", (b,))
    assert db.execute("SELECT status FROM bookings WHERE booking_id = %s", (b,)).fetchone()["status"] == "cancelled"
    b2 = db.execute("SELECT fn_book_class(%s, %s) AS id", (c, cls)).fetchone()["id"]
    assert b2 == b    


def test_cancel_class_cancels_bookings_atomically(db):
    c1, c2 = make_client(db, 1), make_client(db, 2)
    buy(db, c1)
    buy(db, c2)
    cls = make_class(db, 30)
    db.execute("SELECT fn_book_class(%s, %s)", (c1, cls))
    db.execute("SELECT fn_book_class(%s, %s)", (c2, cls))
    n = db.execute("SELECT fn_cancel_class(%s) AS n", (cls,)).fetchone()["n"]
    assert n == 2
    assert db.execute("SELECT status FROM classes WHERE class_id = %s", (cls,)).fetchone()["status"] == "cancelled"
    assert db.execute("SELECT count(*) AS n FROM bookings WHERE status = 'booked'").fetchone()["n"] == 0
    with pytest.raises(e.RaiseException):
        db.execute("SELECT fn_book_class(%s, %s)", (c1, cls))
    with pytest.raises(e.RaiseException):
        db.execute("SELECT fn_cancel_class(%s)", (cls,))


def test_cannot_book_past_class(db):
    c = make_client(db, 1)
    buy(db, c)
    cls = make_class(db, -3)
    with pytest.raises(e.RaiseException):
        db.execute("SELECT fn_book_class(%s, %s)", (c, cls))


def test_mark_attendance_only_after_start(db):
    c = make_client(db, 1)
    buy(db, c)
    future = make_class(db, 30)
    b = db.execute("SELECT fn_book_class(%s, %s) AS id", (c, future)).fetchone()["id"]
    with pytest.raises(e.RaiseException):
        db.execute("SELECT fn_mark_booking(%s, 'attended')", (b,))


def test_audit_records_insert_and_update(db):
    c = make_client(db, 1)
    db.execute("UPDATE clients SET phone = '+79998887766' WHERE client_id = %s", (c,))
    rows = db.execute("SELECT operation, old_data, new_data FROM audit_log "
                      "WHERE table_name = 'clients' ORDER BY audit_id").fetchall()
    assert [r["operation"] for r in rows] == ["I", "U"]
    assert rows[1]["old_data"]["phone"] != rows[1]["new_data"]["phone"]
    assert rows[1]["new_data"]["phone"] == "+79998887766"


def test_audit_covers_memberships_and_bookings(db):
    c = make_client(db, 1)
    buy(db, c)
    cls = make_class(db, 30)
    db.execute("SELECT fn_book_class(%s, %s)", (c, cls))
    tables = {r["table_name"] for r in db.execute("SELECT DISTINCT table_name FROM audit_log").fetchall()}
    assert {"clients", "memberships", "bookings"} <= tables


def test_batch_import_validates_rows(db):
    make_client(db, 1)
    db.execute("INSERT INTO clients_import (full_name, email, phone, birth_date) VALUES "
               "('Новый Клиент', 'new@example.com', '+7 (900) 111-22-33', '1995-05-05'),"
               "('Плохой Email', 'bad-email', '+79001112244', '1990-01-01'),"
               "('Дубль Клиента', 't1@example.com', '+79001112255', '1990-01-01'),"
               "('Плохая Дата', 'date@example.com', '+79001112266', '31.31.1990')")
    row = db.execute("SELECT * FROM fn_import_clients()").fetchone()
    assert row["imported"] == 1 and row["failed"] == 3
    assert db.execute("SELECT count(*) AS n FROM clients").fetchone()["n"] == 2
    statuses = [r["status"] for r in db.execute("SELECT status FROM clients_import ORDER BY row_id").fetchall()]
    assert statuses == ["imported", "error", "error", "error"]
