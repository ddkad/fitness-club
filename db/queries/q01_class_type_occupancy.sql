-- Название: Заполняемость по видам занятий

SELECT
  ct.name AS class_type,
  count(*) AS classes_count,
  sum(c.capacity) AS seats,
  sum(b.taken) AS taken,
  round(100.0 * sum(b.taken) / sum(c.capacity), 1) AS fill_pct
FROM
  classes c
  JOIN class_types ct ON ct.class_type_id = c.class_type_id
  LEFT JOIN LATERAL (
    SELECT
      count(*) AS taken
    FROM
      bookings bk
    WHERE
      bk.class_id = c.class_id
      AND bk.status <> 'cancelled'
  ) b ON true
WHERE
  c.starts_at >= now() - interval '30 days'
  AND c.starts_at < now()
  AND c.status = 'scheduled'
GROUP BY
  ct.name
HAVING
  count(*) > 0
ORDER BY
  fill_pct DESC;