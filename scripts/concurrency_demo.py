import os
import threading
import time

import psycopg
from psycopg.rows import dict_row

DSN = (f"host={os.environ['DB_HOST']} port={os.environ.get('DB_PORT', '5432')} dbname={os.environ['DB_NAME']} "
       f"user={os.environ['ADMIN_USER']} password={os.environ['ADMIN_PASSWORD']}")


def connect(autocommit=False):
    return psycopg.connect(DSN, autocommit=autocommit, row_factory=dict_row)


def reset():
    with connect(True) as c:
        c.execute("ALTER TABLE bookings ENABLE TRIGGER trg_bookings_check")
        c.execute("TRUNCATE audit_log, bookings, payments, memberships, classes, "
                  "client_profiles, clients RESTART IDENTITY CASCADE")
        for n in (1, 2):
            cid = c.execute("SELECT fn_register_client(%s, %s, %s, DATE '1990-01-01', NULL) AS id",
                            (f"Демо Клиент {n}", f"demo{n}@example.com", f"+7999000{n:04d}")).fetchone()["id"]
            c.execute("SELECT fn_buy_membership(%s, 4, NULL::date, 'card')", (cid,))
        return c.execute(
            "INSERT INTO classes (class_type_id, trainer_id, hall_id, starts_at, ends_at, capacity) "
            "VALUES (1, 1, 1, date_trunc('hour', now()) + interval '30 hours', "
            "date_trunc('hour', now()) + interval '31 hours', 1) RETURNING class_id").fetchone()["class_id"]


def count_bookings(class_id):
    with connect(True) as c:
        return c.execute("SELECT count(*) AS n FROM bookings WHERE class_id = %s AND status <> 'cancelled'",
                         (class_id,)).fetchone()["n"]



def unsafe_booking(client_id, class_id, results):
    with connect() as c:
        taken = c.execute("SELECT count(*) AS n FROM bookings WHERE class_id = %s AND status <> 'cancelled'",
                          (class_id,)).fetchone()["n"]
        if taken < 1:
            time.sleep(1)    
            mem = c.execute("SELECT membership_id FROM memberships WHERE client_id = %s", (client_id,)).fetchone()
            c.execute("INSERT INTO bookings (client_id, class_id, membership_id) VALUES (%s, %s, %s)",
                      (client_id, class_id, mem["membership_id"]))
            c.commit()
            results[client_id] = "записан"
        else:
            results[client_id] = "мест нет"


def demo_anomaly():
    print("\n1. Аномалия: перебронирование последнего места (без защиты)")
    class_id = reset()
    with connect(True) as c:
        c.execute("ALTER TABLE bookings DISABLE TRIGGER trg_bookings_check") 
    results = {}
    threads = [threading.Thread(target=unsafe_booking, args=(i, class_id, results)) for i in (1, 2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    print("Результаты клиентов:", results)
    n = count_bookings(class_id)
    print(f"Мест на занятии: 1, записей в базе: {n}", "<- нарушение инварианта" if n > 1 else "")
    with connect(True) as c:
        c.execute("ALTER TABLE bookings ENABLE TRIGGER trg_bookings_check")



def safe_booking(client_id, class_id, hold, delay, results):
    time.sleep(delay)
    started = time.time()
    with connect() as c:
        try:
            c.execute("SELECT fn_book_class(%s, %s)", (client_id, class_id))
            if hold:
                time.sleep(hold)       
            c.commit()
            results[client_id] = ("записан", time.time() - started)
        except psycopg.Error as e:
            c.rollback()
            results[client_id] = (f"ошибка: {e.diag.message_primary}", time.time() - started)


def demo_protected():
    print("\n2. Защита: блокировка строки занятия в триггере")
    class_id = reset()
    results = {}
    threads = [threading.Thread(target=safe_booking, args=(1, class_id, 2, 0, results)),
               threading.Thread(target=safe_booking, args=(2, class_id, 0, 0.5, results))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    for cid, (res, sec) in sorted(results.items()):
        print(f"Клиент {cid}: {res} (ожидание {sec:.1f} с)")
    print(f"Мест на занятии: 1, записей в базе: {count_bookings(class_id)}")
    print("Второй клиент ждал снятия блокировки, затем получил понятную ошибку; данные согласованы.")



def buy(client_id, hold, delay, results, tag):
    time.sleep(delay)
    started = time.time()
    with connect() as c:
        try:
            c.execute("SELECT fn_buy_membership(%s, 4, NULL::date, 'card')", (client_id,))
            if hold:
                time.sleep(hold)
            c.commit()
            results[tag] = ("куплен", time.time() - started)
        except psycopg.Error as e:
            c.rollback()
            results[tag] = (f"ошибка: {e.diag.message_primary}", time.time() - started)


def demo_membership_conflict():
    print("\n3. Конфликт: одновременная покупка пересекающихся абонементов")
    reset()
    with connect(True) as c:
        c.execute("TRUNCATE payments, memberships RESTART IDENTITY CASCADE")
    results = {}
    threads = [threading.Thread(target=buy, args=(1, 2, 0, results, "покупка A")),
               threading.Thread(target=buy, args=(1, 0, 0.5, results, "покупка B"))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    for tag, (res, sec) in sorted(results.items()):
        print(f"{tag}: {res} (ожидание {sec:.1f} с)")
    with connect(True) as c:
        n = c.execute("SELECT count(*) AS n FROM memberships WHERE client_id = 1").fetchone()["n"]
    print(f"Абонементов у клиента: {n} (исключающее ограничение не допустило пересечения)")


if __name__ == "__main__":
    demo_anomaly()
    demo_protected()
    demo_membership_conflict()
