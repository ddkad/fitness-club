-- Название: Абонементы, истекающие в ближайшие 7 дней

SELECT
  c.client_id,
  c.full_name,
  c.phone,
  t.name AS membership_type,
  m.end_date,
  m.end_date - current_date AS days_left
FROM
  memberships m
  JOIN clients c ON c.client_id = m.client_id
  JOIN membership_types t ON t.type_id = m.type_id
WHERE
  m.end_date BETWEEN current_date
  AND current_date + 7
  AND NOT EXISTS (
    SELECT
      1
    FROM
      memberships nx
    WHERE
      nx.client_id = m.client_id
      AND nx.start_date > m.end_date
  )
ORDER BY
  m.end_date,
  c.full_name;