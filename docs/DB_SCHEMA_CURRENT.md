j# Актуальная структура БД NeonPulseCRM

## 1. Общая информация

- СУБД: `SQLite`
- Файл базы: `db.sqlite3`
- Актуальная версия прикладной схемы CRM: после миграции `crm.0005_profile_photos`
- Источник описания: фактическая схема из `db.sqlite3` + актуальные Django-модели из `crm/models.py`

## 2. Принятые обозначения

- `PK` — первичный ключ.
- `FK` — внешний ключ.
- `NULL` — значение может отсутствовать.
- `NOT NULL` — значение обязательно.
- `bool` — логическое значение.
- `datetime` — дата и время.
- `date` — календарная дата.
- `decimal` — числовое значение фиксированной точности, обычно для денег.
- `varchar(N)` — строка ограниченной длины.
- `TEXT` — текст произвольной длины.
- `integer unsigned` / `smallint unsigned` — неотрицательное целое.

## 3. Основные связи по предметной области

- `crm_branch (Филиал)` связан с пользователями, клиентами, лидами, абонементами, залами, слотами расписания, платежами, задачами и взаимодействиями.
- `crm_user (Пользователь)` участвует в задачах, комментариях, взаимодействиях, слотах расписания, платежах, бронированиях, посещениях, аудит-журнале, ролях и правах.
- `crm_client (Клиент)` связан с согласиями, лидами, взаимодействиями, абонементами, бронированиями, посещениями, платежами и ML-результатами.
- `crm_lead (Лид)` может быть связан с клиентом и участвует во взаимодействиях и задачах.
- `crm_membership (Абонемент клиента)` связан с клиентом, тарифным планом, менеджером, платежами, бронями, посещениями и заморозками.
- `crm_scheduleslot (Слот расписания)` связан с залом, тренером, бронированиями и посещениями.
- Статусы, каналы, причины и методы вынесены в отдельные lookup-таблицы.

## 4. Прикладные таблицы CRM

### 4.1. `crm_branch` (Филиал)

Назначение: хранение филиалов/локаций бизнеса.

| Поле |
| --- |
| `id (Идентификатор филиала)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `name (Название филиала)` — `varchar(120)`, NOT NULL, UNIQUE |
| `city (Город)` — `varchar(120)`, NOT NULL |
| `is_active (Активен)` — `bool`, NOT NULL |

Связи:
- 1:M с `crm_user (Пользователь)` через `branch_id`.
- 1:M с `crm_client (Клиент)` через `branch_id`.
- 1:M с `crm_lead (Лид)` через `branch_id`.
- 1:M с `crm_membership (Абонемент клиента)` через `branch_id`.
- 1:M с `crm_room (Зал)` через `branch_id`.
- 1:M с `crm_scheduleslot (Слот расписания)` через `branch_id`.
- 1:M с `crm_payment (Платёж)` через `branch_id`.
- 1:M с `crm_task (Задача)` через `branch_id`.
- 1:M с `crm_interaction (Взаимодействие)` через `branch_id`.

### 4.2. `crm_user` (Пользователь)

Назначение: сотрудники и учетные записи системы.

| Поле |
| --- |
| `id (Идентификатор пользователя)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `email (Электронная почта)` — `varchar(254)`, NOT NULL, UNIQUE |
| `full_name (Полное имя)` — `varchar(160)`, NOT NULL |
| `phone (Телефон)` — `varchar(32)`, NOT NULL |
| `is_active (Активен)` — `bool`, NOT NULL |
| `branch_id (Филиал)` — `bigint`, NULL, FK -> `crm_branch.id` |
| `password (Хэш пароля)` — `varchar(128)`, NOT NULL |
| `last_login (Последний вход)` — `datetime`, NULL |
| `is_staff (Сотрудник админки)` — `bool`, NOT NULL |
| `is_superuser (Суперпользователь)` — `bool`, NOT NULL |
| `date_joined (Дата регистрации)` — `datetime`, NOT NULL |
| `photo (Фото сотрудника)` — `varchar(100)`, NULL |

Связи:
- M:1 к `crm_branch (Филиал)` по `branch_id`.
- 1:M с `crm_lead (Лид)` как `manager_id`.
- 1:M с `crm_membership (Абонемент клиента)` как `manager_id`.
- 1:M с `crm_interaction (Взаимодействие)` как `user_id`.
- 1:M с `crm_scheduleslot (Слот расписания)` как `trainer_id`.
- 1:M с `crm_booking (Бронирование)` как `created_by_id`.
- 1:M с `crm_attendance (Посещение)` как `marked_by_id`.
- 1:M с `crm_payment (Платёж)` как `created_by_id`.
- 1:M с `crm_task (Задача)` как `author_id` и как `assignee_id`.
- 1:M с `crm_taskcomment (Комментарий к задаче)` как `author_id`.
- 1:M с `crm_auditevent (Событие аудита)` как `actor_user_id`.
- M:N с `crm_role (Роль)` через `crm_userrole`.
- M:N с `auth_group (Группа)` через `crm_user_groups`.
- M:N с `auth_permission (Разрешение)` через `crm_user_user_permissions`.

### 4.3. `crm_role` (Роль)

Назначение: бизнес-роли пользователей в CRM.

| Поле |
| --- |
| `id (Идентификатор роли)` — `INTEGER`, PK |
| `key (Ключ роли)` — `varchar(32)`, NOT NULL, UNIQUE |
| `label (Название роли)` — `varchar(80)`, NOT NULL |

Связи:
- M:N с `crm_user (Пользователь)` через `crm_userrole`.

### 4.4. `crm_userrole` (Связь пользователь-роль)

Назначение: таблица связи пользователей и ролей.

| Поле |
| --- |
| `id (Идентификатор связи)` — `INTEGER`, PK |
| `assigned_at (Дата назначения роли)` — `datetime`, NOT NULL |
| `role_id (Роль)` — `bigint`, NOT NULL, FK -> `crm_role.id` |
| `user_id (Пользователь)` — `bigint`, NOT NULL, FK -> `crm_user.id` |

Связи:
- M:1 к `crm_user (Пользователь)`.
- M:1 к `crm_role (Роль)`.
- Уникальная пара: `user_id + role_id`.

### 4.5. `crm_client` (Клиент)

Назначение: карточка клиента.

| Поле |
| --- |
| `id (Идентификатор клиента)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `full_name (Полное имя клиента)` — `varchar(160)`, NOT NULL |
| `phone (Телефон клиента)` — `varchar(32)`, NOT NULL |
| `email (Email клиента)` — `varchar(254)`, NOT NULL |
| `joined_on (Дата присоединения)` — `date`, NULL |
| `notes (Заметки)` — `TEXT`, NOT NULL |
| `branch_id (Филиал)` — `bigint`, NOT NULL, FK -> `crm_branch.id` |
| `status_ref_id (Статус клиента)` — `bigint`, NOT NULL, FK -> `crm_clientstatus.id` |
| `photo (Фото клиента)` — `varchar(100)`, NULL |

Связи:
- M:1 к `crm_branch (Филиал)`.
- M:1 к `crm_clientstatus (Справочник статусов клиента)`.
- 1:M с `crm_clientconsent (Согласие клиента)` через `client_id`.
- 1:M с `crm_lead (Лид)` через `client_id`.
- 1:M с `crm_interaction (Взаимодействие)` через `client_id`.
- 1:M с `crm_membership (Абонемент клиента)` через `client_id`.
- 1:M с `crm_booking (Бронирование)` через `client_id`.
- 1:M с `crm_attendance (Посещение)` через `client_id`.
- 1:M с `crm_payment (Платёж)` через `client_id`.
- 1:M с `crm_task (Задача)` через `client_id`.
- 1:M с `crm_mlresult (Результат ML)` через `client_id`.

### 4.6. `crm_clientconsent` (Согласие клиента на канал связи)

Назначение: хранение согласий клиента на коммуникацию по каналам.

| Поле |
| --- |
| `id (Идентификатор согласия)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `granted (Согласие выдано)` — `bool`, NOT NULL |
| `granted_at (Дата выдачи согласия)` — `datetime`, NULL |
| `revoked_at (Дата отзыва согласия)` — `datetime`, NULL |
| `channel_id (Канал согласия)` — `bigint`, NOT NULL, FK -> `crm_consentchannel.id` |
| `client_id (Клиент)` — `bigint`, NOT NULL, FK -> `crm_client.id` |

Связи:
- M:1 к `crm_client (Клиент)`.
- M:1 к `crm_consentchannel (Справочник каналов согласия)`.
- Уникальная пара: `client_id + channel_id`.

### 4.7. `crm_lead` (Лид / потенциальный клиент)

Назначение: потенциальные клиенты до конверсии.

| Поле |
| --- |
| `id (Идентификатор лида)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `full_name (Полное имя лида)` — `varchar(160)`, NOT NULL |
| `phone (Телефон лида)` — `varchar(32)`, NOT NULL |
| `email (Email лида)` — `varchar(254)`, NOT NULL |
| `branch_id (Филиал)` — `bigint`, NOT NULL, FK -> `crm_branch.id` |
| `client_id (Связанный клиент)` — `bigint`, NULL, FK -> `crm_client.id` |
| `manager_id (Ответственный менеджер)` — `bigint`, NULL, FK -> `crm_user.id` |
| `source_ref_id (Источник лида)` — `bigint`, NULL, FK -> `crm_leadsource.id` |
| `status_ref_id (Статус лида)` — `bigint`, NOT NULL, FK -> `crm_leadstatus.id` |

Связи:
- M:1 к `crm_branch (Филиал)`.
- M:1 к `crm_client (Клиент)`, опционально.
- M:1 к `crm_user (Пользователь)` как менеджер, опционально.
- M:1 к `crm_leadsource (Справочник источников лида)`, опционально.
- M:1 к `crm_leadstatus (Справочник статусов лида)`.
- 1:M с `crm_interaction (Взаимодействие)` через `lead_id`.
- 1:M с `crm_task (Задача)` через `lead_id`.

### 4.8. `crm_interaction` (Взаимодействие)

Назначение: звонки, сообщения, касания, коммуникации.

| Поле |
| --- |
| `id (Идентификатор взаимодействия)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `occurred_at (Когда произошло)` — `datetime`, NOT NULL |
| `notes (Комментарий)` — `TEXT`, NOT NULL |
| `branch_id (Филиал)` — `bigint`, NOT NULL, FK -> `crm_branch.id` |
| `client_id (Клиент)` — `bigint`, NULL, FK -> `crm_client.id` |
| `lead_id (Лид)` — `bigint`, NULL, FK -> `crm_lead.id` |
| `user_id (Сотрудник)` — `bigint`, NOT NULL, FK -> `crm_user.id` |
| `channel_ref_id (Канал взаимодействия)` — `bigint`, NOT NULL, FK -> `crm_interactionchannel.id` |
| `kind_ref_id (Тип взаимодействия)` — `bigint`, NOT NULL, FK -> `crm_interactionkind.id` |
| `status_ref_id (Статус взаимодействия)` — `bigint`, NOT NULL, FK -> `crm_interactionstatus.id` |

Связи:
- M:1 к `crm_branch (Филиал)`.
- M:1 к `crm_client (Клиент)`, опционально.
- M:1 к `crm_lead (Лид)`, опционально.
- M:1 к `crm_user (Пользователь)`.
- M:1 к `crm_interactionchannel (Справочник каналов взаимодействия)`.
- M:1 к `crm_interactionkind (Справочник типов взаимодействия)`.
- M:1 к `crm_interactionstatus (Справочник статусов взаимодействия)`.
- Ограничение модели: должен быть указан хотя бы `lead` или `client`.

### 4.9. `crm_plan` (Тарифный план)

Назначение: тарифы/планы абонементов.

| Поле |
| --- |
| `id (Идентификатор плана)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `name (Название плана)` — `varchar(120)`, NOT NULL, UNIQUE |
| `description (Описание)` — `TEXT`, NOT NULL |
| `price (Базовая цена)` — `decimal`, NOT NULL |
| `duration_days (Длительность в днях)` — `integer unsigned`, NOT NULL |
| `is_active (Активен)` — `bool`, NOT NULL |

Связи:
- 1:M с `crm_membership (Абонемент клиента)` через `plan_id`.
- 1:M с `crm_mlresult (Результат ML)` через `recommendation_plan_id`.

### 4.10. `crm_membership` (Абонемент клиента)

Назначение: активные и исторические абонементы клиентов.

| Поле |
| --- |
| `id (Идентификатор абонемента)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `starts_on (Дата начала)` — `date`, NOT NULL |
| `ends_on (Дата окончания)` — `date`, NOT NULL |
| `price (Фактическая цена)` — `decimal`, NOT NULL |
| `visits_total (Лимит посещений)` — `integer unsigned`, NOT NULL |
| `auto_renew (Автопродление)` — `bool`, NOT NULL |
| `branch_id (Филиал)` — `bigint`, NOT NULL, FK -> `crm_branch.id` |
| `client_id (Клиент)` — `bigint`, NOT NULL, FK -> `crm_client.id` |
| `plan_id (Тарифный план)` — `bigint`, NOT NULL, FK -> `crm_plan.id` |
| `manager_id (Ответственный менеджер)` — `bigint`, NULL, FK -> `crm_user.id` |

Связи:
- M:1 к `crm_branch (Филиал)`.
- M:1 к `crm_client (Клиент)`.
- M:1 к `crm_plan (Тарифный план)`.
- M:1 к `crm_user (Пользователь)` как менеджер, опционально.
- 1:M с `crm_freeze (Заморозка абонемента)` через `membership_id`.
- 1:M с `crm_booking (Бронирование)` через `membership_id`.
- 1:M с `crm_attendance (Посещение)` через `membership_id`.
- 1:M с `crm_payment (Платёж)` через `membership_id`.
- Ограничение модели: `ends_on >= starts_on`.

### 4.11. `crm_freeze` (Заморозка абонемента)

Назначение: периоды заморозки абонемента.

| Поле |
| --- |
| `id (Идентификатор заморозки)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `starts_on (Дата начала заморозки)` — `date`, NOT NULL |
| `ends_on (Дата окончания заморозки)` — `date`, NOT NULL |
| `membership_id (Абонемент)` — `bigint`, NOT NULL, FK -> `crm_membership.id` |
| `reason_ref_id (Причина заморозки)` — `bigint`, NULL, FK -> `crm_freezereason.id` |

Связи:
- M:1 к `crm_membership (Абонемент клиента)`.
- M:1 к `crm_freezereason (Справочник причин заморозки)`, опционально.
- Ограничение модели: `ends_on >= starts_on`.

### 4.12. `crm_room` (Зал / помещение)

Назначение: залы в филиалах.

| Поле |
| --- |
| `id (Идентификатор зала)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `name (Название зала)` — `varchar(80)`, NOT NULL |
| `capacity (Вместимость)` — `integer unsigned`, NOT NULL |
| `is_active (Активен)` — `bool`, NOT NULL |
| `branch_id (Филиал)` — `bigint`, NOT NULL, FK -> `crm_branch.id` |

Связи:
- M:1 к `crm_branch (Филиал)`.
- 1:M с `crm_scheduleslot (Слот расписания)` через `room_id`.
- Уникальная пара: `branch_id + name`.

### 4.13. `crm_scheduleslot` (Слот расписания)

Назначение: отдельные занятия/слоты в расписании.

| Поле |
| --- |
| `id (Идентификатор слота)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `title (Название занятия)` — `varchar(120)`, NOT NULL |
| `starts_at (Начало)` — `datetime`, NOT NULL |
| `ends_at (Окончание)` — `datetime`, NOT NULL |
| `capacity (Вместимость слота)` — `integer unsigned`, NOT NULL |
| `branch_id (Филиал)` — `bigint`, NOT NULL, FK -> `crm_branch.id` |
| `room_id (Зал)` — `bigint`, NOT NULL, FK -> `crm_room.id` |
| `trainer_id (Тренер)` — `bigint`, NOT NULL, FK -> `crm_user.id` |
| `status_ref_id (Статус слота)` — `bigint`, NOT NULL, FK -> `crm_scheduleslotstatus.id` |

Связи:
- M:1 к `crm_branch (Филиал)`.
- M:1 к `crm_room (Зал)`.
- M:1 к `crm_user (Пользователь)` как тренер.
- M:1 к `crm_scheduleslotstatus (Справочник статусов слота)`.
- 1:M с `crm_booking (Бронирование)` через `slot_id`.
- 1:M с `crm_attendance (Посещение)` через `slot_id`.
- Ограничение модели: `ends_at > starts_at`.

### 4.14. `crm_booking` (Бронирование)

Назначение: бронирование клиентом места в слоте.

| Поле |
| --- |
| `id (Идентификатор бронирования)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `booked_at (Когда забронировано)` — `datetime`, NOT NULL |
| `notes (Примечание)` — `TEXT`, NOT NULL |
| `client_id (Клиент)` — `bigint`, NOT NULL, FK -> `crm_client.id` |
| `membership_id (Абонемент)` — `bigint`, NULL, FK -> `crm_membership.id` |
| `slot_id (Слот расписания)` — `bigint`, NOT NULL, FK -> `crm_scheduleslot.id` |
| `created_by_id (Кто создал бронь)` — `bigint`, NULL, FK -> `crm_user.id` |
| `status_ref_id (Статус бронирования)` — `bigint`, NOT NULL, FK -> `crm_bookingstatus.id` |

Связи:
- M:1 к `crm_client (Клиент)`.
- M:1 к `crm_membership (Абонемент клиента)`, опционально.
- M:1 к `crm_scheduleslot (Слот расписания)`.
- M:1 к `crm_user (Пользователь)`, опционально.
- M:1 к `crm_bookingstatus (Справочник статусов бронирования)`.
- 1:M с `crm_attendance (Посещение)` через `booking_id`.
- Уникальная пара: `slot_id + client_id`.

### 4.15. `crm_attendance` (Посещение)

Назначение: факт посещения занятия клиентом.

| Поле |
| --- |
| `id (Идентификатор посещения)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `visited_at (Время посещения)` — `datetime`, NOT NULL |
| `booking_id (Бронирование)` — `bigint`, NULL, FK -> `crm_booking.id` |
| `client_id (Клиент)` — `bigint`, NOT NULL, FK -> `crm_client.id` |
| `membership_id (Абонемент)` — `bigint`, NULL, FK -> `crm_membership.id` |
| `slot_id (Слот расписания)` — `bigint`, NULL, FK -> `crm_scheduleslot.id` |
| `marked_by_id (Кто отметил посещение)` — `bigint`, NULL, FK -> `crm_user.id` |
| `status_ref_id (Статус посещения)` — `bigint`, NOT NULL, FK -> `crm_attendancestatus.id` |

Связи:
- M:1 к `crm_booking (Бронирование)`, опционально.
- M:1 к `crm_client (Клиент)`.
- M:1 к `crm_membership (Абонемент клиента)`, опционально.
- M:1 к `crm_scheduleslot (Слот расписания)`, опционально.
- M:1 к `crm_user (Пользователь)`, опционально.
- M:1 к `crm_attendancestatus (Справочник статусов посещения)`.

### 4.16. `crm_payment` (Платёж)

Назначение: оплаты клиентов.

| Поле |
| --- |
| `id (Идентификатор платежа)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `amount (Сумма платежа)` — `decimal`, NOT NULL |
| `paid_at (Дата и время оплаты)` — `datetime`, NOT NULL |
| `comment (Комментарий к платежу)` — `varchar(160)`, NOT NULL |
| `branch_id (Филиал)` — `bigint`, NOT NULL, FK -> `crm_branch.id` |
| `client_id (Клиент)` — `bigint`, NOT NULL, FK -> `crm_client.id` |
| `membership_id (Абонемент)` — `bigint`, NULL, FK -> `crm_membership.id` |
| `created_by_id (Кто создал платеж)` — `bigint`, NULL, FK -> `crm_user.id` |
| `method_ref_id (Способ оплаты)` — `bigint`, NOT NULL, FK -> `crm_paymentmethod.id` |
| `status_ref_id (Статус платежа)` — `bigint`, NOT NULL, FK -> `crm_paymentstatus.id` |

Связи:
- M:1 к `crm_branch (Филиал)`.
- M:1 к `crm_client (Клиент)`.
- M:1 к `crm_membership (Абонемент клиента)`, опционально.
- M:1 к `crm_user (Пользователь)`, опционально.
- M:1 к `crm_paymentmethod (Справочник способов оплаты)`.
- M:1 к `crm_paymentstatus (Справочник статусов платежа)`.

### 4.17. `crm_task` (Задача)

Назначение: внутренние задачи CRM по клиентам и лидам.

| Поле |
| --- |
| `id (Идентификатор задачи)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `title (Заголовок задачи)` — `varchar(160)`, NOT NULL |
| `description (Описание задачи)` — `TEXT`, NOT NULL |
| `due_at (Срок исполнения)` — `datetime`, NULL |
| `branch_id (Филиал)` — `bigint`, NOT NULL, FK -> `crm_branch.id` |
| `client_id (Клиент)` — `bigint`, NULL, FK -> `crm_client.id` |
| `lead_id (Лид)` — `bigint`, NULL, FK -> `crm_lead.id` |
| `assignee_id (Исполнитель)` — `bigint`, NOT NULL, FK -> `crm_user.id` |
| `author_id (Автор задачи)` — `bigint`, NOT NULL, FK -> `crm_user.id` |
| `status_ref_id (Статус задачи)` — `bigint`, NOT NULL, FK -> `crm_taskstatus.id` |

Связи:
- M:1 к `crm_branch (Филиал)`.
- M:1 к `crm_client (Клиент)`, опционально.
- M:1 к `crm_lead (Лид)`, опционально.
- M:1 к `crm_user (Пользователь)` как исполнитель.
- M:1 к `crm_user (Пользователь)` как автор.
- M:1 к `crm_taskstatus (Справочник статусов задач)`.
- 1:M с `crm_taskcomment (Комментарий к задаче)` через `task_id`.
- Ограничение модели: должен быть указан хотя бы `lead` или `client`.

### 4.18. `crm_taskcomment` (Комментарий к задаче)

Назначение: обсуждение и история по задаче.

| Поле |
| --- |
| `id (Идентификатор комментария)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `body (Текст комментария)` — `TEXT`, NOT NULL |
| `task_id (Задача)` — `bigint`, NOT NULL, FK -> `crm_task.id` |
| `author_id (Автор комментария)` — `bigint`, NOT NULL, FK -> `crm_user.id` |

Связи:
- M:1 к `crm_task (Задача)`.
- M:1 к `crm_user (Пользователь)`.

### 4.19. `crm_mlmodel` (ML-модель)

Назначение: зарегистрированные версии моделей машинного обучения.

| Поле |
| --- |
| `id (Идентификатор ML-модели)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `name (Название модели)` — `varchar(120)`, NOT NULL |
| `task_type (Тип ML-задачи)` — `varchar(16)`, NOT NULL |
| `version (Версия модели)` — `varchar(32)`, NOT NULL |
| `is_active (Активна)` — `bool`, NOT NULL |

Связи:
- 1:M с `crm_mlresult (Результат ML)` через `model_id`.
- Уникальная пара: `name + version`.

### 4.20. `crm_mlresult` (Результат ML)

Назначение: результаты скоринга, сегментации и рекомендаций по клиентам.

| Поле |
| --- |
| `id (Идентификатор результата ML)` — `INTEGER`, PK |
| `created_at (Создано)` — `datetime`, NOT NULL |
| `updated_at (Обновлено)` — `datetime`, NOT NULL |
| `churn_score (Скор вероятности оттока)` — `decimal`, NULL |
| `segment_label (Метка сегмента)` — `varchar(64)`, NOT NULL |
| `raw_json (Сырые данные результата)` — `TEXT`, NOT NULL |
| `client_id (Клиент)` — `bigint`, NOT NULL, FK -> `crm_client.id` |
| `model_id (ML-модель)` — `bigint`, NOT NULL, FK -> `crm_mlmodel.id` |
| `recommendation_plan_id (Рекомендованный план)` — `bigint`, NULL, FK -> `crm_plan.id` |

Связи:
- M:1 к `crm_client (Клиент)`.
- M:1 к `crm_mlmodel (ML-модель)`.
- M:1 к `crm_plan (Тарифный план)`, опционально.

### 4.21. `crm_auditevent` (Событие аудита)

Назначение: журнал действий и результатов.

| Поле |
| --- |
| `id (Идентификатор события аудита)` — `INTEGER`, PK |
| `created_at (Дата и время события)` — `datetime`, NOT NULL |
| `payload (Полезная нагрузка / детали)` — `TEXT`, NOT NULL |
| `actor_user_id (Пользователь-инициатор)` — `bigint`, NULL, FK -> `crm_user.id` |
| `action_ref_id (Действие)` — `bigint`, NOT NULL, FK -> `crm_auditaction.id` |
| `entity_ref_id (Сущность)` — `bigint`, NOT NULL, FK -> `crm_auditentity.id` |
| `result_ref_id (Результат)` — `bigint`, NOT NULL, FK -> `crm_auditresult.id` |

Связи:
- M:1 к `crm_user (Пользователь)`, опционально.
- M:1 к `crm_auditaction (Справочник действий аудита)`.
- M:1 к `crm_auditentity (Справочник сущностей аудита)`.
- M:1 к `crm_auditresult (Справочник результатов аудита)`.

## 5. Lookup-таблицы CRM

Ниже перечислены справочники. У всех этих таблиц одинаковая структура:

| Поле |
| --- |
| `id (Идентификатор записи справочника)` — `INTEGER`, PK |
| `code (Системный код)` — `varchar(64)`, NOT NULL, UNIQUE |
| `label (Человекочитаемое название)` — `varchar(120)`, NOT NULL |

### 5.1. `crm_clientstatus` (Справочник статусов клиента)

Используется в:
- `crm_client.status_ref_id`.

### 5.2. `crm_leadstatus` (Справочник статусов лида)

Используется в:
- `crm_lead.status_ref_id`.

### 5.3. `crm_leadsource` (Справочник источников лида)

Используется в:
- `crm_lead.source_ref_id`.

### 5.4. `crm_interactionkind` (Справочник типов взаимодействия)

Используется в:
- `crm_interaction.kind_ref_id`.

### 5.5. `crm_interactionchannel` (Справочник каналов взаимодействия)

Используется в:
- `crm_interaction.channel_ref_id`.

### 5.6. `crm_interactionstatus` (Справочник статусов взаимодействия)

Используется в:
- `crm_interaction.status_ref_id`.

### 5.7. `crm_freezereason` (Справочник причин заморозки)

Используется в:
- `crm_freeze.reason_ref_id`.

### 5.8. `crm_scheduleslotstatus` (Справочник статусов слота расписания)

Используется в:
- `crm_scheduleslot.status_ref_id`.

### 5.9. `crm_bookingstatus` (Справочник статусов бронирования)

Используется в:
- `crm_booking.status_ref_id`.

### 5.10. `crm_attendancestatus` (Справочник статусов посещения)

Используется в:
- `crm_attendance.status_ref_id`.

### 5.11. `crm_paymentmethod` (Справочник способов оплаты)

Используется в:
- `crm_payment.method_ref_id`.

### 5.12. `crm_paymentstatus` (Справочник статусов платежа)

Используется в:
- `crm_payment.status_ref_id`.

### 5.13. `crm_taskstatus` (Справочник статусов задач)

Используется в:
- `crm_task.status_ref_id`.

### 5.14. `crm_auditaction` (Справочник действий аудита)

Используется в:
- `crm_auditevent.action_ref_id`.

### 5.15. `crm_auditentity` (Справочник сущностей аудита)

Используется в:
- `crm_auditevent.entity_ref_id`.

### 5.16. `crm_auditresult` (Справочник результатов аудита)

Используется в:
- `crm_auditevent.result_ref_id`.

### 5.17. `crm_consentchannel` (Справочник каналов согласия)

Используется в:
- `crm_clientconsent.channel_id`.

## 6. Таблицы безопасности и прав доступа Django

### 6.1. `auth_group` (Группа прав)

Назначение: стандартные группы Django.

| Поле |
| --- |
| `id (Идентификатор группы)` — `INTEGER`, PK |
| `name (Название группы)` — `varchar(150)`, NOT NULL, UNIQUE |

Связи:
- M:N с `auth_permission (Разрешение)` через `auth_group_permissions`.
- M:N с `crm_user (Пользователь)` через `crm_user_groups`.

### 6.2. `auth_permission` (Разрешение)

Назначение: стандартные права Django на модели и действия.

| Поле |
| --- |
| `id (Идентификатор разрешения)` — `INTEGER`, PK |
| `content_type_id (Тип сущности)` — `INTEGER`, NOT NULL, FK -> `django_content_type.id` |
| `codename (Код разрешения)` — `varchar(100)`, NOT NULL |
| `name (Название разрешения)` — `varchar(255)`, NOT NULL |

Связи:
- M:1 к `django_content_type (Тип контента)`.
- M:N с `auth_group (Группа прав)` через `auth_group_permissions`.
- M:N с `crm_user (Пользователь)` через `crm_user_user_permissions`.

### 6.3. `auth_group_permissions` (Связь группа-разрешение)

Назначение: связь групп и разрешений.

| Поле |
| --- |
| `id (Идентификатор связи)` — `INTEGER`, PK |
| `group_id (Группа)` — `INTEGER`, NOT NULL, FK -> `auth_group.id` |
| `permission_id (Разрешение)` — `INTEGER`, NOT NULL, FK -> `auth_permission.id` |

Связи:
- M:1 к `auth_group (Группа прав)`.
- M:1 к `auth_permission (Разрешение)`.

### 6.4. `crm_user_groups` (Связь пользователь-группа)

Назначение: связь пользователей CRM со стандартными группами Django.

| Поле |
| --- |
| `id (Идентификатор связи)` — `INTEGER`, PK |
| `user_id (Пользователь)` — `bigint`, NOT NULL, FK -> `crm_user.id` |
| `group_id (Группа)` — `INTEGER`, NOT NULL, FK -> `auth_group.id` |

Связи:
- M:1 к `crm_user (Пользователь)`.
- M:1 к `auth_group (Группа прав)`.
- Уникальная пара: `user_id + group_id`.

### 6.5. `crm_user_user_permissions` (Связь пользователь-разрешение)

Назначение: прямые разрешения пользователя CRM.

| Поле |
| --- |
| `id (Идентификатор связи)` — `INTEGER`, PK |
| `user_id (Пользователь)` — `bigint`, NOT NULL, FK -> `crm_user.id` |
| `permission_id (Разрешение)` — `INTEGER`, NOT NULL, FK -> `auth_permission.id` |

Связи:
- M:1 к `crm_user (Пользователь)`.
- M:1 к `auth_permission (Разрешение)`.
- Уникальная пара: `user_id + permission_id`.

## 7. Системные таблицы Django

### 7.1. `django_content_type` (Тип контента / модель)

Назначение: словарь моделей Django.

| Поле |
| --- |
| `id (Идентификатор типа)` — `INTEGER`, PK |
| `app_label (Имя приложения)` — `varchar(100)`, NOT NULL |
| `model (Имя модели)` — `varchar(100)`, NOT NULL |

Связи:
- 1:M с `auth_permission (Разрешение)` через `content_type_id`.
- 1:M с `django_admin_log (Журнал админки)` через `content_type_id`.

### 7.2. `django_admin_log` (Журнал действий в админке)

Назначение: история действий в Django Admin.

| Поле |
| --- |
| `id (Идентификатор записи журнала)` — `INTEGER`, PK |
| `object_id (Идентификатор объекта строкой)` — `TEXT`, NULL |
| `object_repr (Текстовое представление объекта)` — `varchar(200)`, NOT NULL |
| `action_flag (Код действия)` — `smallint unsigned`, NOT NULL |
| `change_message (Описание изменения)` — `TEXT`, NOT NULL |
| `content_type_id (Тип объекта)` — `INTEGER`, NULL, FK -> `django_content_type.id` |
| `user_id (Пользователь)` — `bigint`, NOT NULL, FK -> `crm_user.id` |
| `action_time (Дата и время действия)` — `datetime`, NOT NULL |

Связи:
- M:1 к `django_content_type (Тип контента)`, опционально.
- M:1 к `crm_user (Пользователь)`.

### 7.3. `django_migrations` (История миграций)

Назначение: журнал применённых миграций.

| Поле |
| --- |
| `id (Идентификатор записи)` — `INTEGER`, PK |
| `app (Приложение)` — `varchar(255)`, NOT NULL |
| `name (Название миграции)` — `varchar(255)`, NOT NULL |
| `applied (Дата применения)` — `datetime`, NOT NULL |

Связи:
- Внешних ключей нет.

### 7.4. `django_session` (Сессия)

Назначение: серверные сессии пользователей.

| Поле |
| --- |
| `session_key (Ключ сессии)` — `varchar(40)`, PK |
| `session_data (Данные сессии)` — `TEXT`, NOT NULL |
| `expire_date (Дата истечения)` — `datetime`, NOT NULL |

Связи:
- Внешних ключей нет.

## 8. Итог по структуре

- База разделена на прикладную CRM-часть, справочники, таблицы ролей/прав и системные Django-таблицы.
- Основные бизнес-сущности: филиалы, пользователи, клиенты, лиды, абонементы, слоты расписания, бронирования, посещения, платежи, задачи, ML-результаты и аудит.
- Все ключевые статусы и классификаторы вынесены в отдельные справочники.
- В схеме присутствуют как обязательные, так и опциональные связи; опциональные поля в документе помечены как `NULL`.
