-- 02. Добавление новой записи на занятие (бронирование) (SQLite / Django tables)
-- Таблицы: crm_booking, crm_scheduleslot, crm_client, crm_membership
-- Важно: в схеме есть UNIQUE(slot_id, client_id) (uniq_booking_slot_client).
--
-- Параметры:
--   :slot_id        (required)
--   :client_id      (required)
--   :membership_id  (nullable) -- при необходимости привязать абонемент
--   :created_by_id  (nullable) -- пользователь, создавший запись (персонал/менеджер)
--   :notes          (nullable)
--
-- Бизнес-проверки в запросе:
--   - слот должен существовать и быть доступным
--   - слот не должен быть отменён
--   - не должно быть дубликата (slot_id, client_id)
--   - по желанию: проверка вместимости (count(booked) < capacity)

BEGIN IMMEDIATE;

-- Попытка вставки записи при выполнении базовых условий
INSERT INTO crm_booking (
  created_at,
  updated_at,
  status,
  booked_at,
  notes,
  client_id,
  membership_id,
  slot_id,
  created_by_id
)
SELECT
  CURRENT_TIMESTAMP, CURRENT_TIMESTAMP,
  'booked',CURRENT_TIMESTAMP,COALESCE(:notes, ''),
  :client_id,:membership_id,:slot_id,:created_by_id
WHERE
  EXISTS (
    SELECT 1
    FROM crm_scheduleslot AS s
    WHERE s.id = :slot_id
      AND s.status IN ('available', 'planned')
  )
  AND EXISTS (
    SELECT 1
    FROM crm_client AS c
    WHERE c.id = :client_id
      AND c.is_active = 1
  )
  AND NOT EXISTS (
    SELECT 1
    FROM crm_booking AS b
    WHERE b.slot_id = :slot_id
      AND b.client_id = :client_id
  )
  AND (
    -- Проверка вместимости: занятые места < capacity
    (SELECT COUNT(1)
     FROM crm_booking AS b2
     WHERE b2.slot_id = :slot_id
       AND b2.status IN ('booked', 'planned', 'waitlist')
    ) < (
      SELECT s2.capacity
      FROM crm_scheduleslot AS s2
      WHERE s2.id = :slot_id
    )
  );

-- Если INSERT не добавил строку (не выполнены условия), можно проверить причину отдельными SELECT.
-- Пример быстрой диагностики:
-- SELECT changes() AS rows_inserted;

COMMIT;

