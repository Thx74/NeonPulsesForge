-- 05. Поиск информации и фильтрация данных (пример для CRM-коммуникаций и лидов) (SQLite / Django tables)
-- Таблицы: crm_interaction, crm_lead, crm_client, crm_user, crm_branch
--
-- Параметры:
--   :branch_id   (nullable)
--   :from_dt     (nullable) -- ISO datetime, например '2026-03-01 00:00:00'
--   :to_dt       (nullable)
--   :q           (nullable) -- поиск по имени клиента/лида, kind/channel, notes
--   :limit       (int)

SELECT
  i.id,
  i.occurred_at,
  i.status,
  i.kind,
  i.channel,
  i.notes,
  b.name AS branch_name,
  u.full_name AS actor_name,
  COALESCE(c.full_name, l.full_name) AS target_name,
  c.id AS client_id,
  l.id AS lead_id
FROM crm_interaction AS i
JOIN crm_branch AS b ON b.id = i.branch_id
JOIN crm_user   AS u ON u.id = i.user_id
LEFT JOIN crm_client AS c ON c.id = i.client_id
LEFT JOIN crm_lead   AS l ON l.id = i.lead_id
WHERE
  (:branch_id IS NULL OR i.branch_id = :branch_id)
  AND (:from_dt IS NULL OR i.occurred_at >= :from_dt)
  AND (:to_dt IS NULL OR i.occurred_at < :to_dt)
  AND (
    :q IS NULL
    OR TRIM(:q) = ''
    OR LOWER(COALESCE(c.full_name, l.full_name, '')) LIKE '%' || LOWER(TRIM(:q)) || '%'
    OR LOWER(i.kind) LIKE '%' || LOWER(TRIM(:q)) || '%'
    OR LOWER(i.channel) LIKE '%' || LOWER(TRIM(:q)) || '%'
    OR LOWER(i.notes) LIKE '%' || LOWER(TRIM(:q)) || '%'
    OR LOWER(u.full_name) LIKE '%' || LOWER(TRIM(:q)) || '%'
  )
ORDER BY i.occurred_at DESC
LIMIT COALESCE(:limit, 100);


SELECT
    i.id,
    i.occurred_at,
    i.status,
    i.kind,
    i.channel,
    i.notes,
    b.name AS branch_name,
    u.full_name AS actor_name,
    COALESCE(c.full_name, l.full_name) AS target_name,
    c.id AS client_id,
    l.id AS lead_id
  FROM crm_interaction AS i
  JOIN crm_branch AS b ON b.id = i.branch_id
  JOIN crm_user   AS u ON u.id = i.user_id
  LEFT JOIN crm_client AS c ON c.id = i.client_id
  LEFT JOIN crm_lead   AS l ON l.id = i.lead_id
  WHERE
    (NULL IS NULL OR i.branch_id = NULL)
    AND (datetime('now','-14 days') IS NULL OR i.occurred_at >= datetime('now','-14 days'))
    AND (datetime('now') IS NULL OR i.occurred_at < datetime('now'))
    AND (
      '' IS NULL
      OR TRIM('') = ''
      OR LOWER(COALESCE(c.full_name, l.full_name, '')) LIKE '%' || LOWER(TRIM('')) || '%'
      OR LOWER(i.kind) LIKE '%' || LOWER(TRIM('')) || '%'
      OR LOWER(i.channel) LIKE '%' || LOWER(TRIM('')) || '%'
      OR LOWER(i.notes) LIKE '%' || LOWER(TRIM('')) || '%'
      OR LOWER(u.full_name) LIKE '%' || LOWER(TRIM('')) || '%'
    )
  ORDER BY i.occurred_at DESC
  LIMIT COALESCE(100, 100);

