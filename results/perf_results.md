# Результаты исследования производительности

База: fitness_perf. Время - медиана 5 запусков EXPLAIN (ANALYZE), мс.

Объём данных: clients - 10000, memberships - 14332, payments - 14332, classes - 1155, bookings - 15752.

| Запрос | Время без индекса, мс | Время с индексом, мс | Ускорение | План без индекса | План с индексом |
|---|---|---|---|---|---|
| Q1. Расписание на неделю | 1.06 | 0.59 | x1.8 | Seq Scan on classes, Seq Scan on class_types, Seq Scan on trainers, Seq Scan on halls, Index Scan on bookings | Index Scan on classes, Index Scan on class_types, Index Scan on trainers, Index Scan on halls, Index Scan on bookings |
| Q2. Абонементы, заканчивающиеся в ближайшие 7 дней (без продления) | 3.69 | 2.88 | x1.3 | Seq Scan on clients, Seq Scan on memberships, Seq Scan on membership_types | Seq Scan on clients, Seq Scan on memberships, Bitmap Heap Scan on memberships, Bitmap Index Scan, Seq Scan on membership_types |
| Q3. Выручка за 30 дней по способам оплаты | 2.55 | 0.56 | x4.6 | Seq Scan on payments | Index Only Scan on payments |

Влияние индекса на вставку (100 000 строк, таблица pay_test):

| Вариант | Время вставки, мс |
|---|---|
| без индекса | 128 |
| с индексом по paid_at | 360 |
