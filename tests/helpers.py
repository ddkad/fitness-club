import threading
from concurrent.futures import ThreadPoolExecutor

import psycopg

from conftest import admin_dsn


def make_client(db, n):
    return db.execute(
        "SELECT fn_register_client(%s, %s, %s, DATE '1990-01-01', NULL) AS id",
        (f"Тест Клиент {n}", f"t{n}@example.com", f"+7999000{n:04d}")).fetchone()["id"]


def make_class(db, hours, capacity=2, type_id=1, trainer_id=1, hall_id=1):
    return db.execute(
        "INSERT INTO classes (class_type_id, trainer_id, hall_id, starts_at, ends_at, capacity) "
        "VALUES (%(t)s, %(tr)s, %(h)s, date_trunc('hour', now()) + make_interval(hours => %(hrs)s), "
        "date_trunc('hour', now()) + make_interval(hours => %(hrs)s) + interval '1 hour', %(c)s) "
        "RETURNING class_id",
        {"t": type_id, "tr": trainer_id, "h": hall_id, "hrs": hours, "c": capacity}).fetchone()["class_id"]


def buy(db, client_id, type_id=4, method="card"):
    return db.execute("SELECT fn_buy_membership(%s, %s, NULL::date, %s) AS id",
                      (client_id, type_id, method)).fetchone()["id"]


def limited_type(db, limit=1):
    return db.execute(
        "INSERT INTO membership_types (name, duration_days, price, visits_limit) "
        "VALUES ('Тестовый пакет', 30, 100, %s) "
        "ON CONFLICT (name) DO UPDATE SET visits_limit = EXCLUDED.visits_limit "
        "RETURNING type_id", (limit,)).fetchone()["type_id"]


def parallel(sql, params_list):
    barrier = threading.Barrier(len(params_list))

    def worker(params):
        with psycopg.connect(admin_dsn()) as conn:
            barrier.wait()
            try:
                return ("ok", conn.execute(sql, params).fetchone())
            except psycopg.Error as e:
                return ("err", e)

    with ThreadPoolExecutor(len(params_list)) as pool:
        return list(pool.map(worker, params_list))
