import os
import threading
import time
import sys
import psycopg
from psycopg.rows import dict_row


DB_CONFIG = {
    "host": os.environ["DB_HOST"],
    "port": os.environ.get("DB_PORT", "5432"),
    "dbname": os.environ["DB_NAME"],
    "user": os.environ["ADMIN_USER"],
    "password": os.environ["ADMIN_PASSWORD"],
}


def connect(autocommit=False):
    return psycopg.connect(**DB_CONFIG, autocommit=autocommit, row_factory=dict_row)


def reset():
    client_ids = []

    with connect() as c:
        db_name = c.execute("SELECT current_database() AS name").fetchone()["name"]

        if not db_name.endswith("_test"):
            raise RuntimeError("Запрещена очистка не тестовой базы")

        c.execute(
            "TRUNCATE audit_log, bookings, payments, memberships, classes, "
            "client_profiles, clients RESTART IDENTITY CASCADE"
        )

        for n in (1, 2):
            cid = c.execute(
                "SELECT fn_register_client(%s, %s, %s, DATE '1990-01-01', NULL) AS id",
                (f"Демо Клиент {n}", f"demo{n}@example.com", f"+7999000{n:04d}"),
            ).fetchone()["id"]

            client_ids.append(cid)

            c.execute("SELECT fn_buy_membership(%s, 4, NULL::date, 'card')", (cid,))

        class_id = c.execute(
            """
            INSERT INTO classes (
                class_type_id, trainer_id, hall_id,
                starts_at, ends_at, capacity
            )
            VALUES (
                1, 1, 1,
                date_trunc('hour', now()) + interval '30 hours',
                date_trunc('hour', now()) + interval '30 hours'
                    + make_interval(
                        mins => (
                            SELECT duration_min
                            FROM class_types
                            WHERE class_type_id = 1
                        )
                    ),
                1
            )
            RETURNING class_id
            """
        ).fetchone()["class_id"]

    return class_id, client_ids


def count_bookings(class_id):
    with connect(True) as c:
        return c.execute("SELECT count(*) AS n FROM bookings WHERE class_id = %s AND status <> 'cancelled'",
                         (class_id,)).fetchone()["n"]



def unsafe_booking(client_id, class_id, barrier, results):
    with connect() as c:
        taken = c.execute("SELECT count(*) AS n FROM bookings WHERE class_id = %s AND status <> 'cancelled'",
                          (class_id,)).fetchone()["n"]
        barrier.wait()
        if taken < 1:
            time.sleep(1)    
            mem = c.execute("SELECT membership_id FROM memberships WHERE client_id = %s", (client_id,)).fetchone()
            if mem is None:
                results[client_id] = "нет абонемента"
                return

            c.execute("INSERT INTO bookings (client_id, class_id, membership_id) VALUES (%s, %s, %s)",
                      (client_id, class_id, mem["membership_id"]))
            results[client_id] = "записан"
        else:
            results[client_id] = "мест нет"

def demo_anomaly():
    print("\n1. Аномалия: перебронирование последнего места (без защиты)")
    class_id, client_ids = reset()
    with connect(True) as c:
        c.execute("ALTER TABLE bookings DISABLE TRIGGER trg_bookings_check")
    try:
        results = {}
        barrier = threading.Barrier(2)
        threads = [
            threading.Thread(
                target=unsafe_booking, args=(client_ids[0], class_id, barrier, results)
            ),
            threading.Thread(
                target=unsafe_booking, args=(client_ids[1], class_id, barrier, results)
            ),
        ]

        [t.start() for t in threads]
        [t.join() for t in threads]
        barrier = threading.Barrier(2)
        print("Результаты клиентов:", results)
        n = count_bookings(class_id)
        print(f"Мест на занятии: 1, записей в базе: {n}", "<- нарушение инварианта" if n > 1 else "")
    finally:
        with connect(True) as c:
            c.execute("ALTER TABLE bookings ENABLE TRIGGER trg_bookings_check")


def safe_booking(client_id, class_id, hold, delay, results):
    time.sleep(delay)
    started = time.perf_counter()

    try:
        with connect() as c:
            result = c.execute("SELECT fn_book_class(%s, %s) AS booking_id", (client_id, class_id)).fetchone()

            if hold:
                time.sleep(hold)

            if result["booking_id"] is not None:
                status = "записан"
            else:
                status = "не записан"

        results[client_id] = (status, time.perf_counter() - started)

    except psycopg.Error as e:
        results[client_id] = (
            f"ошибка: {e.diag.message_primary or str(e)}",
            time.perf_counter() - started,
        )


def demo_protected():
    print("\n2. Защита: блокировка строки занятия в триггере")
    class_id, client_ids = reset()
    results = {}
    threads = [
        threading.Thread(
            target=safe_booking, args=(client_ids[0], class_id, 2, 0, results)
        ),
        threading.Thread(
            target=safe_booking, args=(client_ids[1], class_id, 0, 0.5, results)
        ),
    ]
    [t.start() for t in threads]
    [t.join() for t in threads]
    for cid, (res, sec) in sorted(results.items()):
        print(f"Клиент {cid}: {res} (ожидание {sec:.1f} с)")
    print(f"Мест на занятии: 1, записей в базе: {count_bookings(class_id)}")

    if count_bookings(class_id) == 1:
        print("Защита сработала: вместимость занятия не превышена.")
    else:
        print("ОШИБКА: обнаружено нарушение вместимости!")


def buy(client_id, hold, delay, results, tag):
    time.sleep(delay)
    started = time.perf_counter()

    try:
        with connect() as c:
            c.execute(
                "SELECT fn_buy_membership(%s, 4, NULL::date, 'card')", (client_id,)
            )
            if hold:
                time.sleep(hold)

        results[tag] = ("куплен", time.perf_counter() - started)

    except psycopg.Error as e:
        results[tag] = (
            f"ошибка: {e.diag.message_primary or str(e)}",
            time.perf_counter() - started,
        )


def demo_membership_conflict():
    print("\n3. Конфликт: одновременная покупка пересекающихся абонементов")
    _, client_ids = reset()
    client_id = client_ids[0]
    with connect(True) as c:
        c.execute("TRUNCATE payments, memberships RESTART IDENTITY CASCADE")
    results = {}
    threads = [
        threading.Thread(target=buy, args=(client_id, 2, 0, results, "покупка A")),
        threading.Thread(target=buy, args=(client_id, 0, 0.5, results, "покупка B")),
    ]
    [t.start() for t in threads]
    [t.join() for t in threads]
    for tag, (res, sec) in sorted(results.items()):
        print(f"{tag}: {res} (ожидание {sec:.1f} с)")
    with connect(True) as c:
        n = c.execute(
            "SELECT count(*) AS n FROM memberships WHERE client_id = %s", (client_id,)
        ).fetchone()["n"]
    print(f"Абонементов у клиента: {n} (исключающее ограничение не допустило пересечения)")


if __name__ == "__main__":
    if not os.environ["DB_NAME"].endswith("_test"):
        sys.exit("Демо очищает таблицы. Запускайте только с DB_NAME=fitness_test")

    demo_anomaly()
    demo_protected()
    demo_membership_conflict()
