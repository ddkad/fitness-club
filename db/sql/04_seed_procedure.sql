CREATE
OR REPLACE PROCEDURE seed_data(
    p_clients integer,
    p_days_before integer,
    p_days_after integer
) LANGUAGE plpgsql AS $$ DECLARE male_first text [] := ARRAY ['Александр','Дмитрий','Максим','Сергей','Андрей','Алексей','Артём','Илья','Кирилл','Михаил'];

male_last text [] := ARRAY ['Иванов','Смирнов','Кузнецов','Попов','Васильев','Петров','Соколов','Михайлов','Новиков','Фёдоров'];

female_first text [] := ARRAY ['Анна','Мария','Елена','Ольга','Татьяна','Наталья','Ирина','Светлана','Юлия','Екатерина'];

female_last text [] := ARRAY ['Иванова','Смирнова','Кузнецова','Попова','Васильева','Петрова','Соколова','Михайлова','Новикова','Фёдорова'];

BEGIN IF EXISTS (
    SELECT
        1
    FROM
        clients
) THEN RAISE EXCEPTION 'Тестовые данные уже загружены';

END IF;

ALTER TABLE
    clients DISABLE TRIGGER trg_audit_clients;

ALTER TABLE
    memberships DISABLE TRIGGER trg_audit_memberships;

ALTER TABLE
    bookings DISABLE TRIGGER trg_audit_bookings;

INSERT INTO
    clients (full_name, email, phone, registered_at)
SELECT
    CASE
        WHEN i % 2 = 1 THEN male_last [(i / 2) % 10 + 1] || ' ' || male_first [(i / 20) % 10 + 1]
        ELSE female_last [(i / 2) % 10 + 1] || ' ' || female_first [(i / 20) % 10 + 1]
    END,
    'client' || i || '@example.com',
    '+7900' || lpad(i :: text, 7, '0'),
    current_date - (p_days_before + 30 + (i % 60))
FROM
    generate_series(1, p_clients) AS i;

INSERT INTO
    client_profiles (client_id, birth_date, emergency_contact)
SELECT
    client_id,
    DATE '1960-01-01' + ((client_id * 37) % 15000),
    CASE
        WHEN client_id % 3 = 0 THEN '+7911' || lpad(client_id :: text, 7, '0')
    END
FROM
    clients;

INSERT INTO
    memberships (client_id, type_id, start_date, end_date)
SELECT
    c.client_id,
    t.type_id,
    c.registered_at + 1,
    c.registered_at + t.duration_days
FROM
    clients c
    JOIN membership_types t ON t.type_id = ((c.client_id * 7) % 6) + 1;

INSERT INTO
    memberships (client_id, type_id, start_date, end_date)
SELECT
    m.client_id,
    t.type_id,
    m.end_date + 1 + (m.client_id % 5),
    m.end_date + (m.client_id % 5) + t.duration_days
FROM
    memberships m
    JOIN membership_types t ON t.type_id = ((m.client_id * 5 + 2) % 6) + 1
WHERE
    m.client_id % 2 = 0
    AND m.end_date + 1 + (m.client_id % 5) <= current_date;

INSERT INTO
    payments (membership_id, amount, method, paid_at)
SELECT
    m.membership_id,
    t.price,
    (ARRAY ['card', 'cash', 'transfer']) [m.membership_id % 3 + 1],
    LEAST(
        (
            (m.start_date - (m.membership_id % 2)) :: timestamp + interval '10 hours'
        ) :: timestamptz,
        now()
    )
FROM
    memberships m
    JOIN membership_types t ON t.type_id = m.type_id;

INSERT INTO
    classes (
        class_type_id,
        trainer_id,
        hall_id,
        starts_at,
        ends_at,
        capacity
    )
SELECT
    ct.class_type_id,
    tr.trainer_id,
    h.hall_id,
    tm.ts,
    tm.ts + make_interval(mins => ct.duration_min),
    LEAST(
        h.capacity,
        10 + 5 * ((((d.d + sl.s + h.hall_id) % 3) + 3) % 3)
    )
FROM
    generate_series(- p_days_before, p_days_after) AS d(d)
    CROSS JOIN generate_series(0, 6) AS sl(s)
    CROSS JOIN halls h
    CROSS JOIN LATERAL (
        SELECT
            ((((d.d + sl.s + h.hall_id) % 8) + 8) % 8) + 1 AS trainer_id
    ) tx
    JOIN trainers tr ON tr.trainer_id = tx.trainer_id
    JOIN class_types ct ON ct.class_type_id = CASE
        WHEN abs(d.d + sl.s) % 2 = 0 THEN ((tr.trainer_id - 1) % 6) + 1
        ELSE (tr.trainer_id % 6) + 1
    END
    CROSS JOIN LATERAL (
        SELECT
            (
                (current_date + d.d) + make_interval(hours => 8 + 2 * sl.s)
            ) :: timestamptz AS ts
    ) tm;

CREATE TEMP TABLE tmp_cls ON COMMIT DROP AS
SELECT
    row_number() OVER (
        ORDER BY
            starts_at,
            class_id
    ) :: integer AS rn,
    class_id,
    starts_at,
    capacity
FROM
    classes;

CREATE UNIQUE INDEX ON tmp_cls (rn);

CREATE INDEX ON tmp_cls (starts_at);

ANALYZE tmp_cls;

WITH m AS (
    SELECT
        mm.membership_id,
        mm.client_id,
        t.visits_limit,
        (
            SELECT
                min(c.rn)
            FROM
                tmp_cls c
            WHERE
                c.starts_at >= mm.start_date :: timestamptz
        ) AS lo,
        (
            SELECT
                max(c.rn)
            FROM
                tmp_cls c
            WHERE
                c.starts_at < (mm.end_date + 1) :: timestamptz
        ) AS hi
    FROM
        memberships mm
        JOIN membership_types t ON t.type_id = mm.type_id
),
picks AS (
    SELECT
        m.membership_id,
        m.client_id,
        k,
        m.lo + (
            abs(
                hashtext(m.membership_id :: text || '-' || k :: text)
            ) % (m.hi - m.lo + 1)
        ) AS rn
    FROM
        m
        CROSS JOIN LATERAL generate_series(
            1,
            GREATEST(
                COALESCE(m.visits_limit, 6) - (m.membership_id % 3),
                1
            )
        ) AS k
    WHERE
        m.lo IS NOT NULL
        AND m.hi >= m.lo
),
joined AS (
    SELECT
        p.membership_id,
        p.client_id,
        p.k,
        c.class_id,
        c.starts_at,
        c.capacity
    FROM
        picks p
        JOIN tmp_cls c ON c.rn = p.rn
),
uniq AS (
    SELECT
        DISTINCT ON (client_id, starts_at) *
    FROM
        joined
    ORDER BY
        client_id,
        starts_at,
        k
),
capped AS (
    SELECT
        u.*,
        row_number() OVER (
            PARTITION BY class_id
            ORDER BY
                hashtext(client_id :: text || '/' || class_id :: text)
        ) AS pos,
        abs(
            hashtext(client_id :: text || '#' || class_id :: text)
        ) % 10 AS h
    FROM
        uniq u
)
INSERT INTO
    bookings (
        client_id,
        class_id,
        membership_id,
        status,
        booked_at
    )
SELECT
    client_id,
    class_id,
    membership_id,
    CASE
        WHEN starts_at < now() THEN CASE
            WHEN h < 7 THEN 'attended'
            WHEN h < 9 THEN 'missed'
            ELSE 'cancelled'
        END
        ELSE CASE
            WHEN h < 9 THEN 'booked'
            ELSE 'cancelled'
        END
    END,
    LEAST(
        starts_at - interval '1 day' - (h % 5) * interval '1 day',
        now()
    )
FROM
    capped
WHERE
    pos <= capacity;

ALTER TABLE
    clients ENABLE TRIGGER trg_audit_clients;

ALTER TABLE
    memberships ENABLE TRIGGER trg_audit_memberships;

ALTER TABLE
    bookings ENABLE TRIGGER trg_audit_bookings;

END $$;