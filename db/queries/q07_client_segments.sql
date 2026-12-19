-- Название: Сегменты клиентов по тратам и активности

WITH client_payments AS (
    SELECT
        m.client_id,
        count(*) AS memberships_cnt,
        sum(p.amount) AS total_paid
    FROM
        memberships m
        JOIN payments p ON p.membership_id = m.membership_id
    GROUP BY
        m.client_id
),
client_visits AS (
    SELECT
        b.client_id,
        count(*) AS visits_90
    FROM
        bookings b
        JOIN classes c ON c.class_id = b.class_id
    WHERE
        b.status = 'attended'
        AND c.starts_at >= now() - interval '90 days'
    GROUP BY
        b.client_id
),
scored AS (
    SELECT
        cp.client_id,
        cp.memberships_cnt,
        cp.total_paid,
        COALESCE(cv.visits_90, 0) AS visits_90,
        NTILE(4) OVER (
            ORDER BY
                cp.total_paid DESC
        ) AS spend_quartile
    FROM
        client_payments cp
        LEFT JOIN client_visits cv ON cv.client_id = cp.client_id
)
SELECT
    c.client_id,
    c.full_name,
    s.memberships_cnt,
    s.total_paid,
    s.visits_90,
    s.spend_quartile,
    CASE
        WHEN s.visits_90 >= 8 THEN 'активный'
        WHEN s.visits_90 >= 1 THEN 'умеренный'
        ELSE 'неактивный'
    END AS activity_segment
FROM
    scored s
    JOIN clients c ON c.client_id = s.client_id
ORDER BY
    s.spend_quartile,
    s.visits_90 DESC,
    c.full_name;