-- 04. Удаление (в прикладном смысле): отмена записи / перевод в неактивное состояние (SQLite / Django tables)
-- На практике для сохранения истории часто используется НЕ физическое удаление, а смена статуса.
--
-- Вариант A: отмена записи на занятие (crm_booking.status = 'canceled')
-- Параметры:
--   :booking_id (required)
UPDATE crm_booking
SET
  status = 'canceled',
  updated_at = CURRENT_TIMESTAMP
WHERE id = :booking_id;

-- Вариант B: логическое "удаление" клиента (перевод в неактивный) (crm_client.is_active = 0)
-- Параметры:
--   :client_id (required)
-- UPDATE crm_client
-- SET
--   is_active = 0,
--   updated_at = CURRENT_TIMESTAMP
-- WHERE id = :client_id;

-- Вариант C: физическое удаление записи (НЕ рекомендуется без необходимости, т.к. теряется история)
-- Параметры:
--   :booking_id (required)
-- DELETE FROM crm_booking WHERE id = :booking_id;

