-- 06. Агрегирующие запросы: формирование KPI и отчётных показателей (SQLite / Django tables)
-- Таблицы: crm_payment, crm_membership, crm_attendance, crm_booking, crm_lead
--
-- Параметры:
--   :branch_id     (nullable)
--   :start_dt      (required)  -- например '2026-03-01 00:00:00'
--   :end_dt        (required)  -- например '2026-04-01 00:00:00'
--   :days          (int)       -- длина окна (например 14)
--
-- 1) Итоги за период: выручка, количество платежей, количество лидов
SELECT
  COALESCE(SUM(p.amount), 0) AS revenue,
  COUNT(p.id)                AS payments_count,
  (SELECT COUNT(1)
   FROM crm_lead AS l
   WHERE l.created_at >= :start_dt
     AND l.created_at < :end_dt
     AND (:branch_id IS NULL OR l.branch_id = :branch_id)
  ) AS leads_count
FROM crm_payment AS p
WHERE p.paid_at >= :start_dt
  AND p.paid_at < :end_dt
  AND (:branch_id IS NULL OR p.branch_id = :branch_id);

-- 2) Дневная динамика за последние :days дней (payments/memberships/attendances/bookings)
-- Генерация календаря дат (SQLite recursive CTE)
WITH RECURSIVE days(d) AS (
  SELECT date('now', '-' || (COALESCE(:days, 14) - 1) || ' day')
  UNION ALL
  SELECT date(d, '+1 day') FROM days WHERE d < date('now')
),
payments_by_day AS (
  SELECT date(paid_at) AS d, COALESCE(SUM(amount), 0) AS amount
  FROM crm_payment
  WHERE paid_at >= datetime('now', '-' || COALESCE(:days, 14) || ' day')
    AND (:branch_id IS NULL OR branch_id = :branch_id)
  GROUP BY date(paid_at)
),
memberships_by_day AS (
  SELECT date(created_at) AS d, COUNT(id) AS cnt
  FROM crm_membership
  WHERE created_at >= datetime('now', '-' || COALESCE(:days, 14) || ' day')
    AND (:branch_id IS NULL OR branch_id = :branch_id)
  GROUP BY date(created_at)
),
attendances_by_day AS (
  SELECT date(visited_at) AS d, COUNT(id) AS cnt
  FROM crm_attendance
  WHERE visited_at >= datetime('now', '-' || COALESCE(:days, 14) || ' day')
  GROUP BY date(visited_at)
),
bookings_by_day AS (
  SELECT date(s.starts_at) AS d, COUNT(b.id) AS cnt
  FROM crm_booking AS b
  JOIN crm_scheduleslot AS s ON s.id = b.slot_id
  WHERE s.starts_at >= datetime('now', '-' || COALESCE(:days, 14) || ' day')
    AND (:branch_id IS NULL OR s.branch_id = :branch_id)
  GROUP BY date(s.starts_at)
)
SELECT
  days.d AS day,
  COALESCE(payments_by_day.amount, 0)     AS payments_amount,
  COALESCE(memberships_by_day.cnt, 0)    AS memberships_count,
  COALESCE(attendances_by_day.cnt, 0)    AS attendances_count,
  COALESCE(bookings_by_day.cnt, 0)       AS bookings_count
FROM days
LEFT JOIN payments_by_day    ON payments_by_day.d = days.d
LEFT JOIN memberships_by_day ON memberships_by_day.d = days.d
LEFT JOIN attendances_by_day ON attendances_by_day.d = days.d
LEFT JOIN bookings_by_day    ON bookings_by_day.d = days.d
ORDER BY days.d ASC;



SELECT
COALESCE(SUM(p.amount), 0) AS revenue,
    COUNT(p.id)                AS payments_count,
    (SELECT COUNT(1)
     FROM crm_lead AS l
     WHERE l.created_at >= '2026-03-01 00:00:00'
       AND l.created_at <  '2026-04-01 00:00:00'
       AND (1 IS NULL OR l.branch_id = 1)
    ) AS leads_count
  FROM crm_payment AS p
  WHERE p.paid_at >= '2026-03-01 00:00:00'
    AND p.paid_at <  '2026-04-01 00:00:00'
    AND (1 IS NULL OR p.branch_id = 1);
  WITH RECURSIVE days(d) AS (
    SELECT date('now', '-' || (COALESCE(14, 14) - 1) || ' day')
    UNION ALL
    SELECT date(d, '+1 day') FROM days WHERE d < date('now')
  ),
  payments_by_day AS (
    SELECT date(paid_at) AS d, COALESCE(SUM(amount), 0) AS amount
    FROM crm_payment
    WHERE paid_at >= datetime('now', '-' || COALESCE(14, 14) || ' day')
      AND (1 IS NULL OR branch_id = 1)
    GROUP BY date(paid_at)
  ),
  memberships_by_day AS (
    SELECT date(created_at) AS d, COUNT(id) AS cnt
    FROM crm_membership
    WHERE created_at >= datetime('now', '-' || COALESCE(14, 14) || ' day')
      AND (1 IS NULL OR branch_id = 1)
    GROUP BY date(created_at)
  ),
  attendances_by_day AS (
    SELECT date(visited_at) AS d, COUNT(id) AS cnt
    FROM crm_attendance
    WHERE visited_at >= datetime('now', '-' || COALESCE(14, 14) || ' day')
    GROUP BY date(visited_at)
  ),
  bookings_by_day AS (
    SELECT date(s.starts_at) AS d, COUNT(b.id) AS cnt
    FROM crm_booking AS b
    JOIN crm_scheduleslot AS s ON s.id = b.slot_id
    WHERE s.starts_at >= datetime('now', '-' || COALESCE(14, 14) || ' day')
      AND (1 IS NULL OR s.branch_id = 1)
    GROUP BY date(s.starts_at)
  )
  SELECT
    days.d AS day,
    COALESCE(payments_by_day.amount, 0)     AS payments_amount,
    COALESCE(memberships_by_day.cnt, 0)     AS memberships_count,
    COALESCE(attendances_by_day.cnt, 0)     AS attendances_count,
    COALESCE(bookings_by_day.cnt, 0)        AS bookings_count
  FROM days
  LEFT JOIN payments_by_day    ON payments_by_day.d = days.d
  LEFT JOIN memberships_by_day ON memberships_by_day.d = days.d
  LEFT JOIN attendances_by_day ON attendances_by_day.d = days.d
  LEFT JOIN bookings_by_day    ON bookings_by_day.d = days.d
  ORDER BY days.d ASC;
