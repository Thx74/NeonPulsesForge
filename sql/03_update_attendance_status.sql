-- 03. Редактирование данных: изменение статуса посещения (SQLite / Django tables)
-- Таблицы: crm_attendance, crm_membership
--
-- Параметры:
--   :attendance_id (required)
--   :new_status    (required) -- 'counted' | 'completed' | 'late' | 'no_show'
--   :marked_by_id  (nullable) -- кто отметил (персонал/тренер)
--
-- Дополнительно (опционально): списание посещения с абонемента при статусах counted/completed.
-- Ниже приведён один из типовых вариантов, который увеличивает visits_used на 1
-- при переходе в counted/completed, если membership_id задан и лимит не превышен.

BEGIN IMMEDIATE;

-- 1) Обновление статуса посещения
UPDATE crm_attendance
SET
  status = :new_status,
  marked_by_id = :marked_by_id,
  updated_at = CURRENT_TIMESTAMP
WHERE id = :attendance_id;

-- 2) Опционально: списание посещения с абонемента
-- Условие списания:
--   - новый статус counted/completed
--   - у attendance задан membership_id
--   - у membership visits_total = 0 (безлимит) ИЛИ visits_used < visits_total
UPDATE crm_membership
SET
  visits_used = visits_used + 1,
  updated_at = CURRENT_TIMESTAMP
WHERE id = (
  SELECT a.membership_id
  FROM crm_attendance AS a
  WHERE a.id = :attendance_id
    AND a.membership_id IS NOT NULL
    AND :new_status IN ('counted', 'completed')
)
AND (
  visits_total = 0
  OR visits_used < visits_total
);


select * from crm_membership

COMMIT;

