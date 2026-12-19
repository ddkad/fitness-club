-- Название: Использование лимита посещений

SELECT
  m.membership_id,
  c.full_name,
  t.name AS membership_type,
  m.end_date,
  t.visits_limit,
  count(b.booking_id) AS used,
  t.visits_limit - count(b.booking_id) AS remaining
FROM
  memberships m
  JOIN clients c ON c.client_id = m.client_id
  JOIN membership_types t ON t.type_id = m.type_id
  LEFT JOIN bookings b ON b.membership_id = m.membership_id
  AND b.status <> 'cancelled'
WHERE
  t.visits_limit IS NOT NULL
  AND current_date BETWEEN m.start_date
  AND m.end_date
GROUP BY
  m.membership_id,
  c.full_name,
  t.name,
  t.visits_limit
HAVING
  count(b.booking_id) >= 0.8 * t.visits_limit
ORDER BY
  remaining,
  c.full_name;