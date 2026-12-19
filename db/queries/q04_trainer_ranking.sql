-- Название: Рейтинг тренеров по заполняемости

WITH class_fill AS (
    SELECT
        c.class_id,
        c.trainer_id,
        c.class_type_id,
        c.capacity,
        count(b.booking_id) FILTER (
            WHERE
                b.status <> 'cancelled'
        ) AS taken
    FROM
        classes c
        LEFT JOIN bookings b ON b.class_id = c.class_id
    WHERE
        c.starts_at < now()
        AND c.status = 'scheduled'
    GROUP BY
        c.class_id
),
trainer_stats AS (
    SELECT
        trainer_id,
        class_type_id,
        count(*) AS classes,
        round(100.0 * sum(taken) / sum(capacity), 1) AS fill_pct
    FROM
        class_fill
    GROUP BY
        trainer_id,
        class_type_id
)
SELECT
    ct.name AS class_type,
    tr.full_name AS trainer,
    ts.classes,
    ts.fill_pct,
    RANK() OVER (
        PARTITION BY ts.class_type_id
        ORDER BY
            ts.fill_pct DESC
    ) AS rank_in_type
FROM
    trainer_stats ts
    JOIN trainers tr ON tr.trainer_id = ts.trainer_id
    JOIN class_types ct ON ct.class_type_id = ts.class_type_id
ORDER BY
    ct.name,
    rank_in_type,
    tr.full_name;