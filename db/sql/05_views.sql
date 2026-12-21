
CREATE VIEW v_class_schedule AS
SELECT
    c.class_id,
    c.starts_at,
    c.ends_at,
    c.status,
    c.class_type_id,
    ct.name AS class_type,
    c.trainer_id,
    tr.full_name AS trainer,
    c.hall_id,
    h.name AS hall,
    c.capacity,
    b.taken,
    c.capacity - b.taken AS free_seats
FROM
    classes c
    JOIN class_types ct ON ct.class_type_id = c.class_type_id
    JOIN trainers tr ON tr.trainer_id = c.trainer_id
    JOIN halls h ON h.hall_id = c.hall_id
    LEFT JOIN LATERAL (
        SELECT
            count(*) :: integer AS taken
        FROM
            bookings bk
        WHERE
            bk.class_id = c.class_id
            AND bk.status <> 'cancelled'
    ) b ON true;

CREATE VIEW v_membership_status AS
SELECT
    m.membership_id,
    m.client_id,
    c.full_name AS client,
    t.name AS membership_type,
    m.start_date,
    m.end_date,
    t.visits_limit,
    u.used,
    CASE
        WHEN t.visits_limit IS NULL THEN NULL
        ELSE GREATEST(t.visits_limit - u.used, 0)
    END AS remaining,
    (
        current_date BETWEEN m.start_date
        AND m.end_date
    ) AS is_active
FROM
    memberships m
    JOIN clients c ON c.client_id = m.client_id
    JOIN membership_types t ON t.type_id = m.type_id
    LEFT JOIN LATERAL (
        SELECT
            count(*) :: integer AS used
        FROM
            bookings b
        WHERE
            b.membership_id = m.membership_id
            AND b.status <> 'cancelled'
    ) u ON true;

CREATE MATERIALIZED VIEW mv_monthly_revenue AS
SELECT
    date_trunc('month', p.paid_at) :: date AS month,
    t.name AS membership_type,
    count(*) AS payments_count,
    sum(p.amount) AS revenue
FROM
    payments p
    JOIN memberships m ON m.membership_id = p.membership_id
    JOIN membership_types t ON t.type_id = m.type_id
GROUP BY
    1,
    2 WITH DATA;

CREATE UNIQUE INDEX ux_mv_monthly_revenue ON mv_monthly_revenue (month, membership_type);

CREATE
OR REPLACE FUNCTION fn_refresh_reports() RETURNS void LANGUAGE plpgsql SECURITY DEFINER
SET
    search_path = public AS $$ BEGIN REFRESH MATERIALIZED VIEW CONCURRENTLY mv_monthly_revenue;

END $$;