import glob
import os
import threading
from concurrent.futures import ThreadPoolExecutor

import psycopg

from conftest import admin_dsn


# Создание клиента в БД через функцию fn_register_client
def make_client(db, n):
    return db.execute(
        "SELECT fn_register_client(%s, %s, %s, DATE '1990-01-01', NULL) AS id",
        (f"Тест Клиент {n}", f"t{n}@example.com", f"+7999000{n:04d}")).fetchone()["id"]


def make_class(db, minutes, capacity=2, type_id=1, trainer_id=1, hall_id=1):
    return db.execute(
        """
        INSERT INTO classes(class_type_id, trainer_id, hall_id, starts_at, ends_at, capacity) 
               VALUES (
                    %(t)s,
                    %(tr)s,
                    %(h)s, 
                    date_trunc('minute', now()) + make_interval(mins => %(min)s),
                    date_trunc('minute', now()) + make_interval(mins => %(min)s) + interval '60 minute',
                    %(c)s )
                RETURNING class_id
        """,
        {"t": type_id, "tr": trainer_id, "h": hall_id, "min": minutes, "c": capacity}).fetchone()["class_id"]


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

def msg(exc_info):
    return exc_info.value.diag.message_primary

def new_client(n):
    return {"full_name": f"Тест Клиент {n}", "email": f"api{n}@example.com",
            "phone": f"+7999111{n:04d}", "birth_date": "1992-02-02"}

def run_query(db, prefix):
    path = glob.glob(os.path.join(os.environ.get("QUERIES_DIR", "/queries"), prefix + "_*.sql"))[0]
    with open(path, encoding="utf-8") as fh:
        return db.execute(fh.read()).fetchall()

def membership(db, client, start, end, type_id=4):
    return db.execute("INSERT INTO memberships (client_id, type_id, start_date, end_date) "
                      "VALUES (%s, %s, %s, %s) RETURNING membership_id",
                      (client, type_id, start, end)).fetchone()["membership_id"]
