# Arange / Act / Assert (AAA).
import pytest
from psycopg import errors as e

from helpers import buy, make_class, make_client


def test_duplicate_email_rejected(db):
    make_client(db, 1)
    with pytest.raises(e.UniqueViolation):
        db.execute("INSERT INTO clients (full_name, email, phone) VALUES ('Другой Клиент', 't1@example.com', '+79990009999')")


def test_invalid_email_rejected(db):
    with pytest.raises(e.CheckViolation):
        db.execute("INSERT INTO clients (full_name, email, phone) VALUES ('Тест Клиент', 'invalid-email-address', '+79990001111')")


def test_invalid_phone_rejected(db):
    with pytest.raises(e.CheckViolation):
        db.execute("INSERT INTO clients (full_name, email, phone) VALUES ('Тест Клиент', 'a@b.ru', 'invalid-phone-number')")


def test_overlapping_memberships_rejected(db):
    c = make_client(db, 1)
    db.execute("INSERT INTO memberships (client_id, type_id, start_date, end_date) "
               "VALUES (%s, 4, current_date, current_date + 29)", (c,))
    
    with pytest.raises(e.ExclusionViolation):
        db.execute("INSERT INTO memberships (client_id, type_id, start_date, end_date) "
                   "VALUES (%s, 4, current_date + 10, current_date + 40)", (c,))


def test_hall_cannot_host_two_classes_at_once(db):
    make_class(db, 30, type_id=1, trainer_id=1, hall_id=1)
    with pytest.raises(e.ExclusionViolation):
        make_class(db, 30, type_id=2, trainer_id=2, hall_id=1)


def test_trainer_cannot_lead_two_classes_at_once(db):
    make_class(db, 30, type_id=1, trainer_id=1, hall_id=1)
    with pytest.raises(e.ExclusionViolation):
        make_class(db, 30, type_id=2, trainer_id=1, hall_id=2)


def test_trainer_must_lead_this_class_type(db):
    with pytest.raises(e.RaiseException):
        make_class(db, 30, type_id=4, trainer_id=1)


def test_class_capacity_cannot_exceed_hall(db):
    with pytest.raises(e.RaiseException):  
        make_class(db, 30, capacity=26)


def test_booking_over_capacity_rejected_even_by_direct_insert(db):
    c1, c2 = make_client(db, 1), make_client(db, 2)
    m1, m2 = buy(db, c1), buy(db, c2)
    
    cls = make_class(db, 30, capacity=1)
    db.execute("INSERT INTO bookings (client_id, class_id, membership_id) VALUES (%s, %s, %s)", (c1, cls, m1))

    with pytest.raises(e.RaiseException):
        db.execute("INSERT INTO bookings (client_id, class_id, membership_id) VALUES (%s, %s, %s)", (c2, cls, m2))


def test_client_cannot_attend_two_classes_at_same_time(db):
    c = make_client(db, 1)
    m = buy(db, c)

    a = make_class(db, 30, type_id=1, trainer_id=1, hall_id=1)
    b = make_class(db, 30, type_id=2, trainer_id=2, hall_id=2)
    db.execute("INSERT INTO bookings (client_id, class_id, membership_id) VALUES (%s, %s, %s)", (c, a, m))

    with pytest.raises(e.RaiseException):
        db.execute("INSERT INTO bookings (client_id, class_id, membership_id) VALUES (%s, %s, %s)", (c, b, m))


def test_client_with_memberships_cannot_be_deleted(db):
    c = make_client(db, 1)
    buy(db, c)
    with pytest.raises(e.ForeignKeyViolation):
        db.execute("DELETE FROM clients WHERE client_id = %s", (c,))


def test_cannot_reduce_capacity_below_booked(db):
    c1, c2 = make_client(db, 1), make_client(db, 2)
    m1, m2 = buy(db, c1), buy(db, c2)
    cls = make_class(db, 30, capacity=5)

    db.execute("INSERT INTO bookings (client_id, class_id, membership_id) VALUES (%s, %s, %s)", (c1, cls, m1))
    db.execute("INSERT INTO bookings (client_id, class_id, membership_id) VALUES (%s, %s, %s)", (c2, cls, m2))

    with pytest.raises(e.RaiseException):
        db.execute("UPDATE classes SET capacity = 1 WHERE class_id = %s", (cls,))
