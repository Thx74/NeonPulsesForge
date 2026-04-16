-- 01. Просмотр и фильтрация списка клиентов (SQLite / Django tables)
-- Таблицы: crm_client, crm_branch
-- Параметры:
--   :branch_id  (nullable)  -- фильтр по филиалу
--   :status     (nullable)  -- фильтр по статусу клиента
--   :only_active (0/1)      -- показывать только активных (по умолчанию 1)
--   :q          (nullable)  -- строка поиска (ФИО/телефон/email)
--   :limit      (int)       -- ограничение выдачи
--   :offset     (int)       -- смещение

SELECT
  c.id,
  c.full_name,
  c.phone,
  c.email,
  c.status,
  c.joined_on,
  c.is_active,
  c.consent_sms,
  c.consent_email,
  c.consent_telegram,
  b.id  AS branch_id,
  b.name AS branch_name,
  c.created_at,
  c.updated_at
FROM crm_client AS c
JOIN crm_branch AS b ON b.id = c.branch_id
WHERE
  (:only_active IS NULL OR :only_active = 0 OR c.is_active = 1)
  AND (:branch_id IS NULL OR c.branch_id = :branch_id)
  AND (:status IS NULL OR c.status = :status)
  AND (
    :q IS NULL
    OR TRIM(:q) = ''
    OR LOWER(c.full_name) LIKE '%' || LOWER(TRIM(:q)) || '%'
    OR REPLACE(c.phone, ' ', '') LIKE '%' || REPLACE(TRIM(:q), ' ', '') || '%'
    OR LOWER(c.email) LIKE '%' || LOWER(TRIM(:q)) || '%'
  )
ORDER BY c.full_name ASC, c.id ASC
LIMIT COALESCE(:limit, 200) OFFSET COALESCE(:offset, 0);

