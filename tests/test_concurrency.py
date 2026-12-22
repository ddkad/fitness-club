from helpers import buy, limited_type, make_class, make_client, parallel


def test_last_seat_goes_to_one_client_only(db):
    c1, c2 = make_client(db, 1), make_client(db, 2)
    buy(db, c1)
    buy(db, c2)
    cls = make_class(db, 30, capacity=1)
    
    res = parallel("SELECT fn_book_class(%s, %s) AS id", [(c1, cls), (c2, cls)])

    assert sorted(r[0] for r in res) == ["err", "ok"]

    err = next(r[1] for r in res if r[0] == "err")
    assert "нет свободных мест" in err.diag.message_primary

    assert db.execute("SELECT count(*) AS n FROM bookings WHERE class_id = %s AND status <> 'cancelled'",
                      (cls,)).fetchone()["n"] == 1


def test_visit_limit_not_exceeded_by_parallel_bookings(db):
    c = make_client(db, 1)
    buy(db, c, type_id=limited_type(db, limit=1))

    a = make_class(db, 30, type_id=1, trainer_id=1, hall_id=1)
    b = make_class(db, 120, type_id=1, trainer_id=1, hall_id=1)

    res = parallel("SELECT fn_book_class(%s, %s) AS id", [(c, a), (c, b)])

    assert sorted(r[0] for r in res) == ["err", "ok"]
    assert db.execute("SELECT count(*) AS n FROM bookings WHERE status <> 'cancelled'").fetchone()["n"] == 1


def test_parallel_purchase_of_overlapping_memberships(db):
    c = make_client(db, 1)

    res = parallel("SELECT fn_buy_membership(%s, 4, NULL::date, 'card') AS id", [(c,), (c,)])
    
    assert sorted(r[0] for r in res) == ["err", "ok"]
    assert db.execute("SELECT count(*) AS n FROM memberships").fetchone()["n"] == 1
    assert db.execute("SELECT count(*) AS n FROM payments").fetchone()["n"] == 1
