-- Название: Неактивные клиенты с действующим абонементом

SELECT
  c.client_id,
  c.full_name,
  c.phone,
  t.name AS membership_type,
  m.end_date
FROM
  memberships m
  JOIN clients c ON c.client_id = m.client_id
  JOIN membership_types t ON t.type_id = m.type_id
WHERE
  current_date BETWEEN m.start_date
  AND m.end_date
  AND NOT EXISTS (
    SELECT
      1
    FROM
      bookings b
      JOIN classes cl ON cl.class_id = b.class_id
    WHERE
      b.client_id = c.client_id
      AND b.status = 'attended'
      AND cl.starts_at >= now() - interval '30 days'
  )
ORDER BY
  m.end_date,
  c.full_name;