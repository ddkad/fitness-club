import os
import statistics
import time

import psycopg

DB = os.environ.get("PERF_DB", "fitness_perf")
DSN = (f"host={os.environ['DB_HOST']} port={os.environ.get('DB_PORT', '5432')} dbname={DB} "
       f"user={os.environ['ADMIN_USER']} password={os.environ['ADMIN_PASSWORD']}")
RUNS = 5

CASES = [
    {
        "name": "Q1. Расписание на неделю",
        "sql": "SELECT * FROM v_class_schedule "
        "WHERE starts_at >= date_trunc('day', now()) "
        "AND starts_at < date_trunc('day', now()) + interval '7 days' ORDER BY starts_at",
        "index": "idx_classes_starts_at",
        "create": "CREATE INDEX idx_classes_starts_at ON classes (starts_at)",
    },
    {
        "name": "Q2. Абонементы, заканчивающиеся в ближайшие 7 дней (без продления)",
        "sql": open(
            os.path.join(
                os.environ.get("QUERIES_DIR", "/queries"),
                "q05_expiring_memberships.sql",
            ),
            encoding="utf-8",
        ).read(),
        "index": "idx_memberships_end_date",
        "create": "CREATE INDEX idx_memberships_end_date ON memberships (end_date)",
    },
    {
        "name": "Q3. Выручка за 30 дней по способам оплаты",
        "sql": "SELECT method, count(*) AS payments, sum(amount) AS revenue FROM payments "
        "WHERE paid_at >= now() - interval '30 days' GROUP BY method",
        "index": "idx_payments_paid_at",
        "create": "CREATE INDEX idx_payments_paid_at ON payments (paid_at) INCLUDE (method, amount)",
    },
]


def plan_nodes(node, acc):
    label = node["Node Type"] + (f" on {node['Relation Name']}" if "Relation Name" in node else "")
    if "Scan" in node["Node Type"]:
        acc.append(label)
    for child in node.get("Plans", []):
        plan_nodes(child, acc)
    return acc


def measure(conn, sql):
    times, plan = [], None
    for _ in range(RUNS):
        row = conn.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql).fetchone()[0]
        plan = row[0]
        times.append(plan["Execution Time"])
    return statistics.median(times), ", ".join(dict.fromkeys(plan_nodes(plan["Plan"], [])))


def text_plan(conn, sql):
    return "\n".join(r[0] for r in conn.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql).fetchall())


def insert_cost(conn):
    conn.execute("DROP TABLE IF EXISTS pay_test")
    conn.execute("CREATE TABLE pay_test (membership_id int, amount numeric(10,2), method varchar(20), paid_at timestamptz)")
    ins = ("INSERT INTO pay_test SELECT i, 1000, 'card', now() - (i % 365) * interval '1 day' "
           "FROM generate_series(1, 100000) AS i")
    t = time.time(); conn.execute(ins); without = (time.time() - t) * 1000
    conn.execute("TRUNCATE pay_test")
    conn.execute("CREATE INDEX ON pay_test (paid_at) INCLUDE (method, amount)")
    t = time.time(); conn.execute(ins); with_idx = (time.time() - t) * 1000
    conn.execute("DROP TABLE pay_test")
    return without, with_idx


def main():
    os.makedirs("/results/plans", exist_ok=True)
    lines = ["# Результаты исследования производительности", "",
             f"База: {DB}. Время - медиана {RUNS} запусков EXPLAIN (ANALYZE), мс.", "",
             "| Запрос | Время без индекса, мс | Время с индексом, мс | Ускорение | План без индекса | План с индексом |",
             "|---|---|---|---|---|---|"]
    with psycopg.connect(DSN, autocommit=True) as conn:
        counts = {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                  for t in ("clients", "memberships", "payments", "classes", "bookings")}
        print("Объём данных:", counts)
        lines.insert(3, "Объём данных: " + ", ".join(f"{k} - {v}" for k, v in counts.items()) + ".")
        lines.insert(3, "")
        for n, case in enumerate(CASES, 1):
            conn.execute(f"DROP INDEX IF EXISTS {case['index']}")
            conn.execute("VACUUM ANALYZE")
            before, nodes_before = measure(conn, case["sql"])
            open(f"/results/plans/q{n}_before.txt", "w", encoding="utf-8").write(text_plan(conn, case["sql"]))
            conn.execute(case["create"])
            conn.execute("VACUUM ANALYZE")
            after, nodes_after = measure(conn, case["sql"])
            open(f"/results/plans/q{n}_after.txt", "w", encoding="utf-8").write(text_plan(conn, case["sql"]))
            lines.append(f"| {case['name']} | {before:.2f} | {after:.2f} | x{before / after:.1f} "
                         f"| {nodes_before} | {nodes_after} |")
            print(case["name"], f"{before:.2f} -> {after:.2f} мс")
        without, with_idx = insert_cost(conn)
        lines += ["", "Влияние индекса на вставку (100 000 строк, таблица pay_test):", "",
                  "| Вариант | Время вставки, мс |", "|---|---|",
                  f"| без индекса | {without:.0f} |", f"| с индексом по paid_at | {with_idx:.0f} |"]
    open("/results/perf_results.md", "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("Готово: results/perf_results.md")


if __name__ == "__main__":
    main()
