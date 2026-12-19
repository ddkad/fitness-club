-- Название: Пиковые слоты расписания

WITH class_taken AS (
    SELECT
        c.class_id,
        c.starts_at,
        c.capacity,
        count(b.booking_id) FILTER (
            WHERE
                b.status <> 'cancelled'
        ) AS taken
    FROM
        classes c
        LEFT JOIN bookings b ON b.class_id = c.class_id
    WHERE
        c.starts_at >= now() - interval '30 days'
        AND c.starts_at < now()
        AND c.status = 'scheduled'
    GROUP BY
        c.class_id
),
slot_stats AS (
    SELECT
        extract(
            isodow
            FROM
                starts_at
        ) :: integer AS weekday,
        extract(
            hour
            FROM
                starts_at
        ) :: integer AS hour_of_day,
        count(*) AS classes_count,
        sum(capacity) AS seats,
        sum(taken) AS taken
    FROM
        class_taken
    GROUP BY
        1,
        2
),
slot_fill AS (
    SELECT
        *,
        round(100.0 * taken / seats, 1) AS fill_pct
    FROM
        slot_stats
)
SELECT
    weekday,
    hour_of_day,
    classes_count,
    seats,
    taken,
    fill_pct,
    RANK() OVER (
        ORDER BY
            fill_pct DESC
    ) AS popularity_rank,
    fill_pct - LAG(fill_pct) OVER (
        PARTITION BY weekday
        ORDER BY
            hour_of_day
    ) AS diff_prev_slot
FROM
    slot_fill
ORDER BY
    weekday,
    hour_of_day;