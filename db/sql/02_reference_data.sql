INSERT INTO
    halls (name, capacity)
VALUES
    ('Большой зал', 25),
    ('Малый зал', 20),
    ('Студия йоги', 15);

INSERT INTO
    class_types (name, duration_min)
VALUES
    ('Йога', 60),
    ('Пилатес', 60),
    ('Зумба', 60),
    ('Кроссфит', 60),
    ('Стретчинг', 45),
    ('TRX', 45);

INSERT INTO
    trainers (full_name, phone, hired_at)
VALUES
    (
        'Иванова Мария Сергеевна',
        '+79001000001',
        DATE '2021-03-01'
    ),
    (
        'Петров Алексей Игоревич',
        '+79001000002',
        DATE '2020-09-15'
    ),
    (
        'Сидорова Анна Павловна',
        '+79001000003',
        DATE '2022-01-10'
    ),
    (
        'Кузнецов Дмитрий Олегович',
        '+79001000004',
        DATE '2019-06-01'
    ),
    (
        'Орлова Елена Викторовна',
        '+79001000005',
        DATE '2023-02-20'
    ),
    (
        'Беляев Максим Андреевич',
        '+79001000006',
        DATE '2021-11-05'
    ),
    (
        'Николаева Ольга Дмитриевна',
        '+79001000007',
        DATE '2022-08-22'
    ),
    (
        'Фёдоров Илья Сергеевич',
        '+79001000008',
        DATE '2024-01-15'
    );

INSERT INTO
    trainer_class_types (trainer_id, class_type_id)
SELECT
    trainer_id,
    ((trainer_id - 1) % 6) + 1
FROM
    trainers
UNION
ALL
SELECT
    trainer_id,
    (trainer_id % 6) + 1
FROM
    trainers;

INSERT INTO
    membership_types (name, duration_days, price, visits_limit)
VALUES
    ('Разовое посещение', 1, 500.00, 1),
    ('Пакет 8 занятий', 30, 3200.00, 8),
    ('Пакет 12 занятий', 60, 4500.00, 12),
    ('Месяц безлимит', 30, 4000.00, NULL),
    ('Квартал безлимит', 90, 10500.00, NULL),
    ('Год безлимит', 365, 36000.00, NULL);