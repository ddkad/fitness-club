-- Название: Выручка по месяцам

WITH monthly AS (
    SELECT
        date_trunc('month', paid_at) :: date AS month,
        count(*) AS payments,
        sum(amount) AS revenue
    FROM
        payments
    GROUP BY
        1
)
SELECT
    month,
    payments,
    revenue,
    sum(revenue) OVER (
        ORDER BY
            month
    ) AS cumulative,
    round(
        100.0 * (
            revenue - lag(revenue) OVER (
                ORDER BY
                    month
            )
        ) / NULLIF(
            lag(revenue) OVER (
                ORDER BY
                    month
            ),
            0
        ),
        1
    ) AS growth_pct
FROM
    monthly
ORDER BY
    month;