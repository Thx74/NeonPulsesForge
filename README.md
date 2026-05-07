# NeonPulseCRM (Спортфитнес CRM)

NeonPulseCRM — монолитное Django‑приложение для операционного управления фитнес‑клубом/студией: учет клиентов и лидов, коммуникации, продажи абонементов, расписание (слоты), бронирования, посещаемость, платежи, задачи, управленческие отчеты и журнал аудита. UI реализован на Django Templates и обслуживается сервер‑сайд рендерами.

## Ключевые возможности

- Кастомная модель пользователей `crm.User` (`AUTH_USER_MODEL=crm.User`) и сессионная аутентификация.
- Ролевая модель предметной области: `Role` + назначение ролей через `UserRole`.
- Разделение UI по контурам: клиент (`/client/*`), ресепшн (`/staff/*`), тренер (`/trainer/*`), управляющий (`/manager/*`), прикладной “админ” (`/admin/*`).
- Управленческие KPI и отчеты (CSV‑экспорт) для роли `manager`.
- Фиксация операционных действий в `AuditEvent` и просмотр в `/admin/audit`.
- ML‑контур: хранение моделей/результатов (`MLModel`, `MLResult`) + команды обучения/скоринга churn‑модели.
- Системный endpoint сохранения скриншотов страниц: `POST /system/save-page-screenshot/` (в `media/auto_screenshots/`).

## Технологический стек

- Python 3.11+
- Django 5.1–5.2 (`Django>=5.1,<5.3` в `requirements.txt`)
- SQLite (`db.sqlite3`)
- Django Templates + HTML/CSS/JavaScript
- `html2canvas` (зависимость фронтенда; `package.json`)
- ML/аналитика: `pandas`, `scikit-learn` (модуль `ml/`, модели `MLModel`/`MLResult`, команды `train_churn_model`/`score_churn`)

## Архитектура проекта

Проект разделен на два прикладных Django‑приложения:

- `crm/` — предметная модель и инфраструктура: кастомный пользователь `User`, сущности CRM, справочники (lookup‑таблицы), аудит, ML‑модели/результаты, management commands, тесты.
- `ui/` — сервер‑сайд UI: маршруты (`ui/urls.py`), страницы (`PulseForgePageView`), формы (`ui/forms.py`), POST‑обработчики, экспорт CSV.

Входная точка URL‑маршрутизации:

- `pulseforge/urls.py`:
  - `/dj-admin/` — стандартный Django admin.
  - `/` — подключение `ui.urls` (все прикладные страницы).
  - при `DEBUG=True` — раздача `MEDIA_URL` из `MEDIA_ROOT`.

Настройки (`pulseforge/settings.py`):

- `AUTH_USER_MODEL = "crm.User"`
- `LOGIN_URL = "/auth/login"`, `LOGIN_REDIRECT_URL = "/demo"`, `LOGOUT_REDIRECT_URL = "/"`
- `TIME_ZONE = "UTC"`, `USE_TZ = True` (UI в отдельных местах использует `timezone.localtime()` для отображения дат).

## Структура каталогов

| Путь | Назначение |
|---|---|
| `manage.py` | Django management entry point |
| `pulseforge/` | настройки Django, root urls |
| `crm/` | модели предметной области, миграции, admin, команды, тесты |
| `ui/` | формы, views, urls для UI |
| `templates/` | шаблоны страниц и partials |
| `static/` | CSS/JS/vendor assets |
| `media/` | загруженные файлы (фото/скриншоты) |
| `ml/` | ML‑код (churn) и артефакты (см. `ml.churn.persistence`) |
| `docs/` | сопутствующие документы (не участвуют в runtime) |
| `artifacts/`, `sql/` | вспомогательные материалы (при необходимости) |

## База данных

База данных SQLite хранит:

1) ядро предметной области (клиенты, лиды, взаимодействия, планы/абонементы, расписание, брони/посещения/платежи, задачи),
2) справочники (lookup‑таблицы `code/label`),
3) журнал аудита,
4) ML‑контур (метаданные моделей и результаты скоринга),
5) инфраструктурные таблицы Django (sessions, migrations, admin log, auth permissions/groups).

Ниже описаны фактические сущности из `crm/models.py`. Если сущность/правило не подтверждается кодом, оно не включается (или помечается как “не найдено в коде”).

### `Branch` (филиал)

Назначение: организационная привязка пользователей/клиентов/операций (платежей, абонементов, расписания и т.д.).

Ключевые поля:

- `name` (unique), `city`, `is_active`
- `created_at`, `updated_at`

Связи:

- `User.branch` (`PROTECT`)
- `Client.branch` (`PROTECT`)
- `ScheduleSlot.branch`, `Room.branch`, `Payment.branch`, `Membership.branch`, `Task.branch`, `Lead.branch`, `Interaction.branch`

Ограничения:

- уникальность `Branch.name` (на уровне поля).

Создание:

- автоматически командой `python manage.py seed_demo` (создает 2 филиала).

### `User` (кастомный пользователь, `AUTH_USER_MODEL`)

Назначение: учет сотрудников, тренеров, управляющих, прикладных администраторов, а также “клиентских” учеток для входа в кабинет.

Ключевые поля:

- `email` (unique) — логин (см. `USERNAME_FIELD = "email"`)
- `full_name`, `phone`, `photo`
- `branch` (nullable), `created_at`, `updated_at`
- флаги Django: `is_active`, `is_staff`, `is_superuser`, `last_login`, `date_joined`

Особенности реализации:

- `username`, `first_name`, `last_name` отключены (`None`), используется `email`.
- менеджер `UserManager` реализует `create_user`/`create_superuser`.

Связи:

- роли через `UserRole` (`User.user_roles`)
- авторы/исполнители в `Task`, создатели в `Payment`/`Booking`, отметившие в `Attendance`

Ограничения:

- уникальность `email`.

Создание:

- `seed_demo` создает набор demo‑пользователей (см. раздел ниже).
- `POST /admin/users/save` создает пользователя через `ui.forms.UserCreateForm` (включая роль).
- стандартный Django `createsuperuser` создает суперпользователя для `/dj-admin/`.

### `Role` и `UserRole` (роли предметной области)

Назначение:

- `Role` — справочник ролей UI/доступов (`client`, `staff`, `trainer`, `manager`, `admin`).
- `UserRole` — назначение роли пользователю.

Ключевые поля:

- `Role.key` (unique), `Role.label`
- `UserRole.user`, `UserRole.role`, `assigned_at`

Ограничения:

- `UniqueConstraint(["user", "role"])` (`uniq_user_role`).

Создание:

- `seed_demo` создает 5 ролей и назначает их demo‑пользователям.
- `UserCreateForm.save()` назначает роль новому пользователю через `user.user_roles.create(...)`.

### Lookup‑справочники (`LookupModel`)

В проекте есть набор справочников с полями:

- `code` (unique), `label`

Используются как внешние ключи вместо перечислений/строк:

- статусы: `ClientStatus`, `LeadStatus`, `InteractionStatus`, `ScheduleSlotStatus`, `BookingStatus`, `AttendanceStatus`, `PaymentStatus`, `TaskStatus`
- источники/каналы/виды: `LeadSource`, `InteractionChannel`, `InteractionKind`
- причины заморозки: `FreezeReason`
- методы оплаты: `PaymentMethod`
- аудит: `AuditAction`, `AuditEntity`, `AuditResult`
- каналы согласий: `ConsentChannel`

Создание:

- `seed_demo` создает базовый набор записей справочников (см. `crm/management/commands/seed_demo.py`).

### `Client` (клиент)

Назначение: карточка клиента клуба.

Ключевые поля:

- `branch` (`PROTECT`), `full_name`, `phone`, `email`
- `status_ref` (`ClientStatus`, `PROTECT`)
- `joined_on`, `notes`, `photo`
- вычисляемые свойства:
  - `status` возвращает `status_ref.code`
  - `is_active` вычисляется как `status != "expired"` (статус “активен” не хранится отдельным полем)

Индексы:

- индекс по `("branch", "status_ref")`
- индекс по `("full_name")`

Создание/изменение:

- staff‑контур: `POST /staff/clients/save` (`ClientForm`, поддерживает создание и обновление по `client_id`).
- клиентский контур: `POST /client/profile/save` (`ClientProfileForm`, обновляет выбранного “current_client”).
- `seed_demo` создает список клиентов + согласия.

### `ClientConsent` (согласия клиента)

Назначение: фиксация согласий на коммуникационные каналы.

Ключевые поля:

- `client` (`CASCADE`)
- `channel` (`ConsentChannel`, `PROTECT`)
- `granted`, `granted_at`, `revoked_at`

Ограничения:

- `UniqueConstraint(["client", "channel"])` (`uniq_client_consent_channel`).

Создание:

- `seed_demo` создает согласия для части клиентов.

### `Lead` (лид)

Назначение: потенциальный клиент/контакт до конвертации в клиента.

Ключевые поля:

- `branch` (`PROTECT`), `full_name`, `phone`, `email`
- `source_ref` (`LeadSource`, nullable), `status_ref` (`LeadStatus`, `PROTECT`)
- `client` (`SET_NULL`) — связь лида с уже созданным клиентом (опционально)
- `manager` (`SET_NULL`) — ответственный менеджер (опционально)

Создание:

- `seed_demo` создает набор лидов.

### `Interaction` (коммуникация/взаимодействие)

Назначение: CRM‑событие (контакт/коммуникация) с лидом или клиентом.

Ключевые поля:

- `branch` (`PROTECT`), `user` (`PROTECT`) — кто зафиксировал взаимодействие
- `lead` (`SET_NULL`) или `client` (`SET_NULL`) — целевой объект
- `kind_ref`, `channel_ref`, `status_ref` (все `PROTECT`)
- `occurred_at`, `notes`

Ограничения:

- `CheckConstraint`: должна быть выбрана цель — `lead` или `client` (`interaction_has_target`).

Создание:

- `POST /staff/crm/save` (`InteractionForm.save(actor=...)`) — роль `staff`.

### `Plan` (тариф/план абонемента)

Назначение: коммерческое предложение, используемое при продаже/продлении абонемента.

Ключевые поля:

- `name` (unique), `description`, `price`, `duration_days`, `is_active`

Создание:

- `seed_demo` создает планы.

### `Membership` (абонемент)

Назначение: проданный/активированный абонемент клиента.

Ключевые поля:

- `client` (`CASCADE`), `plan` (`PROTECT`), `branch` (`PROTECT`)
- `manager` (`SET_NULL`) — инициатор продажи/продления (если actor относится к staff/manager/admin или является superuser)
- `starts_on`, `ends_on` (даты действия)
- `price`, `visits_total`, `auto_renew`
- вычисляемые свойства:
  - `visits_used`: количество посещений со статусом `counted` или `completed` (по `Attendance.status_ref.code`)
  - `status_code/status`: вычисляется по датам, наличию активной заморозки и `visits_used` относительно `visits_total`

Ограничения:

- `CheckConstraint`: `ends_on >= starts_on` (`membership_valid_period`).

Создание:

- клиент: `POST /client/memberships/renew` (`MembershipRenewalForm.save(client=..., actor=...)`)
- staff: `POST /staff/sales/save` (`MembershipSaleForm.save(actor=...)`)
- `seed_demo` создает абонементы и заморозки.

Правило расчета `ends_on`:

- `ends_on = starts_on + timedelta(days=max(plan.duration_days - 1, 0))` (в `MembershipRenewalForm` и `MembershipSaleForm`).

### `Freeze` (заморозка абонемента)

Назначение: период приостановки действия абонемента для вычисления статуса `Membership`.

Ключевые поля:

- `membership` (`CASCADE`), `starts_on`, `ends_on`
- `reason_ref` (`FreezeReason`, nullable)

Ограничения:

- `CheckConstraint`: `ends_on >= starts_on` (`freeze_valid_period`).

### `Room` (зал)

Назначение: ресурс для расписания.

Ключевые поля:

- `branch` (`PROTECT`), `name`, `capacity`, `is_active`

Ограничения:

- `UniqueConstraint(["branch", "name"])` (`uniq_room_per_branch`).

Создание:

- `seed_demo` создает залы.

### `ScheduleSlot` (слот расписания)

Назначение: занятие/событие в расписании, доступное для бронирования.

Ключевые поля:

- `branch` (`PROTECT`), `room` (`PROTECT`), `trainer` (`PROTECT`)
- `title`, `starts_at`, `ends_at`, `capacity`
- `status_ref` (`ScheduleSlotStatus`, `PROTECT`); вычисляемый `status` возвращает `status_ref.code`

Индексы:

- `("branch", "starts_at")`
- `("trainer", "starts_at")`

Ограничения:

- `CheckConstraint`: `ends_at > starts_at` (`slot_valid_period`).

Создание:

- staff: `POST /staff/schedule/save` (`ScheduleSlotForm`).
- `seed_demo` создает слоты на горизонте 14 дней.

### `Booking` (бронирование)

Назначение: запись клиента на слот.

Ключевые поля:

- `slot` (`CASCADE`), `client` (`CASCADE`)
- `membership` (`SET_NULL`, optional)
- `status_ref` (`BookingStatus`, `PROTECT`); вычисляемый `status` возвращает `status_ref.code`
- `booked_at`, `created_by` (`SET_NULL`), `notes`

Ограничения:

- `UniqueConstraint(["slot", "client"])` (`uniq_booking_slot_client`).

Создание:

- staff: `POST /staff/bookings/save` (`BookingForm`).

Клиентское самостоятельное создание бронирования: **не найдено в коде** (в `ui/urls.py` отсутствует `POST` для `/client/schedule`/`/client/bookings`).

Ограничения вместимости и `waitlist`:

- поле `ScheduleSlot.capacity` существует.
- статус `Booking.STATUS_WAITLIST` определен.
- автоматическая проверка `booking_count < capacity` и продвижение очереди ожидания: **не найдено в коде** (нет валидации/сервисной логики в `ui/forms.py` и `ui/views.py`).

### `Attendance` (посещение)

Назначение: факт посещения занятия/слота.

Ключевые поля:

- `client` (`CASCADE`)
- `slot` (`SET_NULL`, optional), `booking` (`SET_NULL`, optional), `membership` (`SET_NULL`, optional)
- `visited_at`
- `status_ref` (`AttendanceStatus`, `PROTECT`); вычисляемый `status` возвращает `status_ref.code`
- `marked_by` (`SET_NULL`) — кто отметил (staff/trainer).

Индексы:

- `("client", "-visited_at")`

Связь `Attendance` ↔ `Booking` как `OneToOne` и защита брони от удаления через `PROTECT`: **не найдено в коде** (в модели `Attendance.booking` — `ForeignKey(..., SET_NULL)`).

### `Payment` (платеж)

Назначение: учет оплат (как по абонементам, так и произвольных платежей клиента).

Ключевые поля:

- `client` (`CASCADE`), `membership` (`SET_NULL`, optional), `branch` (`PROTECT`)
- `amount`, `paid_at`
- `method_ref` (`PaymentMethod`, `PROTECT`), `status_ref` (`PaymentStatus`, `PROTECT`)
- `created_by` (`SET_NULL`, optional), `comment`

Статусы `refunded`/`created` и правила редактирования платежей/возвратов: **частично не найдено в коде**.

- В модели определены `paid`/`pending`/`failed`.
- UI‑потоки создают платежи со статусом `paid` (через `PaymentStatus(code="paid")`) и не реализуют редактирование/возвраты.

### `Task` и `TaskComment` (задачи)

Назначение: операционные задачи по лидам/клиентам (в т.ч. “план дня” тренера).

Ключевые поля:

- `Task.branch` (`PROTECT`)
- целевой объект: `lead` (`SET_NULL`) или `client` (`SET_NULL`)
- `author` (`PROTECT`), `assignee` (`PROTECT`)
- `title`, `description`, `status_ref` (`TaskStatus`, `PROTECT`), `due_at`

Ограничения:

- `CheckConstraint`: задача должна иметь `lead` или `client` (`task_has_target`).

Создание:

- тренер: `POST /trainer/schedule/task` (`TrainerTaskForm.save(actor=...)`), `assignee=author=trainer`, статус `open`.
- `seed_demo` создает задачи и комментарии.

### `MLModel` и `MLResult` (ML‑контур)

Назначение:

- `MLModel` — зарегистрированные версии ML‑моделей (churn/segment/recommend), активность, версия.
- `MLResult` — результаты скоринга по клиенту (churn_score, segment_label, рекомендованный `Plan`, raw_json).

Ограничения/индексы:

- `UniqueConstraint(["name", "version"])` для `MLModel` (`uniq_mlmodel_name_version`).
- индекс `MLResult` по `("client", "-created_at")`.

Заполнение:

- `seed_demo` создает demo‑ML‑записи.
- `python manage.py train_churn_model` регистрирует модель и сохраняет артефакт.
- `python manage.py score_churn` пишет результаты в `MLResult`.
- `python manage.py seed_ml_history` генерирует синтетическую историю для обучения churn‑модели.

### `AuditEvent` (журнал аудита)

Назначение: фиксация операционных действий, инициированных через UI‑POST обработчики.

Ключевые поля:

- `created_at`
- `actor_user` (`SET_NULL`, optional)
- `action_ref` (`AuditAction`, `PROTECT`), `entity_ref` (`AuditEntity`, `PROTECT`), `result_ref` (`AuditResult`, `PROTECT`)
- `payload` (текст)

Индексы:

- индекс по `("-created_at")`.

Запись в аудит:

- UI вызывает `_log_audit_event(...)` при создании `Booking`/`Attendance`/`User`/`Membership`/`Payment`/`Interaction`/`Task` (см. `ui/views.py`).

### Инфраструктурные таблицы Django

Проект использует стандартные компоненты Django:

- `django_session` (сессии) — используется для сессионного логина.
- `django_migrations` (миграции).
- `django_admin_log` (лог админки).
- `django_content_type`, `auth_permission`, `auth_group` и таблицы связей — инфраструктура permission system.

Таблица прикладных пользователей: `crm_user`. Таблица `auth_user` для прикладной аутентификации не используется, поскольку включен `AUTH_USER_MODEL`.

## Роли и права доступа

### Определение ролей пользователя

Роли хранятся в БД и назначаются через `UserRole`. В runtime роли извлекаются функцией:

- `_get_user_role_keys(user)`:
  - для `is_superuser=True` возвращает все ключи меню + `"admin"`;
  - иначе — `user.user_roles.values_list("role__key", flat=True)`.

### Модель доступов `ROLE_ACCESS`

`ROLE_ACCESS` (в `ui/views.py`) задает, какие реальные роли удовлетворяют “требуемой роли страницы”:

| Требуемая роль страницы | Достаточные роли пользователя |
|---|---|
| `client` | `client` |
| `staff` | `staff`, `manager`, `admin` |
| `trainer` | `trainer`, `manager`, `admin` |
| `manager` | `manager`, `admin` |
| `admin` | `admin` |

### Проверка доступа: страницы vs операции

Доступ проверяется на двух уровнях:

1) **GET‑страницы**: `PulseForgePageView.dispatch()` проверяет:
   - анонимных пользователей перенаправляет на `/auth/login` с `next=...` для непубличных страниц;
   - для страниц с `role` — проверяет пересечение ролей пользователя с `ROLE_ACCESS[role]`, иначе возвращает `403 Forbidden`.

2) **POST‑операции**: отдельные обработчики (`save_client_view`, `create_slot_view`, …) используют `_role_guard(request, required_role)`:
   - для анонимных — redirect на `/auth/login`;
   - при нехватке прав — `HttpResponseForbidden("Forbidden")`.

### Роутинг административных контуров

- `/admin/users` и `/admin/audit` — **прикладные страницы UI** (TemplateView + контекст из БД), доступ ограничен ролью `admin`.
- `/dj-admin/` — **стандартный Django admin** (`django.contrib.admin`), доступ по флагам `is_staff/is_superuser` и аутентификации Django.

## Подробное описание модулей и страниц

Ниже перечислены фактические маршруты из `ui/urls.py` и их поведение (GET + связанные POST‑обработчики).

Принятые query params (общие для ряда страниц):

- `branch_id=<int>` — выбор филиала для фильтрации данных (если реализовано для страницы).
- `q=<str>` — строка поиска (если реализовано для страницы).

### Публичные страницы

#### `/` (landing)

- Доступ: публичный.
- Данные: активные филиалы (`Branch.is_active=True`) и первые 6 активных планов (`Plan.is_active=True`).
- Действия: только просмотр.

#### `/demo`

- Доступ: публичный.
- Данные:
  - счетчики: кол-во клиентов/лидов, кол-во активных абонементов (вычисляется), сумма платежей за 7 дней;
  - последние 10 платежей/броней/посещений (через `select_related`).
- Действия: только просмотр.

#### `/auth/login` (GET/POST)

- Доступ: публичный.
- POST‑поля: `identifier` (email), `password`, `next` (опционально).
- Логика:
  - `authenticate(request, username=identifier, password=password)` (для `crm.User` username соответствует `email`).
  - при успехе: `login()` и redirect на `next` (если валиден) или `LOGIN_REDIRECT_URL` (`/demo`).
  - при ошибке: возвращает страницу с сообщением “Неверный логин или пароль.”

#### `/auth/logout` (POST)

- Доступ: аутентифицированный пользователь (по смыслу); обработчик вызывается без явного guard.
- Логика: `logout()` и redirect на `LOGOUT_REDIRECT_URL` (`/`).

### Клиентский кабинет (`client`)

Контур использует “текущего клиента” (`current_client`) через `_resolve_demo_client()`:

- если пользователь имеет роль `client`, пытается сопоставить `Client` по `Client.email == User.email` или `Client.full_name == User.full_name`;
- иначе допускает выбор через `?client_id=<id>` или использует “первого активного” клиента (не `expired`).

#### `/client/profile` + `POST /client/profile/save`

- Доступ: `client`.
- Данные (GET):
  - список `Membership` клиента (с `freezes`, `attendances` для вычисления `visits_used`), `current_membership`;
  - ближайшие 10 будущих `Booking` (по `slot__starts_at >= now`);
  - последние 10 `Attendance`, последние 10 `Payment`, последние 10 `Interaction`;
  - последние 10 `MLResult` + вычисление `latest_churn_result`.
- POST (`/client/profile/save`): обновление `Client` через `ClientProfileForm` (включая `photo`).

#### `/client/memberships` + `POST /client/memberships/renew`

- Доступ: `client`.
- Данные (GET):
  - абонементы клиента + текущий;
  - доступные планы (`Plan.is_active=True`), методы оплаты, последние 20 платежей;
  - форма продления `MembershipRenewalForm` с дефолтами (`starts_on=today`, `amount=current_plan.price`).
- POST (`/client/memberships/renew`):
  - создает `Membership` и `Payment` (статус `paid`) через `MembershipRenewalForm.save(client=..., actor=request.user)`;
  - пишет 2 `AuditEvent`: `memberships:create` и `payments:create`.

Транзакционность “Membership + Payment в одной транзакции”: **не найдена в коде** (в `ui/views.py`/`ui/forms.py` нет `transaction.atomic` вокруг пары `create()`).

#### `/client/schedule`

- Доступ: `client`.
- Query params:
  - `q` — поиск по `title`/`room.name`/`trainer.full_name`
  - `status` — фильтр по `ScheduleSlotStatus.code`
- Данные:
  - слоты на 7 дней вперед в филиале клиента (`branch=current_client.branch`, `[now; now+7d)`);
  - `booked_slot_ids` — множество slot_id, забронированных этим клиентом в показанном окне;
  - список статусов слотов.
- POST‑действия бронирования клиентом: **не найдено в коде**.

#### `/client/bookings`

- Доступ: `client`.
- Query params: `q` — поиск по названию слота/тренеру/статусу брони.
- Данные: бронирования клиента (до 200), статистика `total/waitlist/canceled` по показанному срезу.

#### `/client/attendances` + `GET /client/attendances/export`

- Доступ: `client`.
- Данные: посещения клиента (до 200).
- Экспорт: `client_attendances.csv` с колонками `visited_at, slot, trainer, membership, status`.

#### `/client/payments` + `POST /client/payments/save`

- Доступ: `client`.
- Данные (GET):
  - платежи клиента (до 200) и агрегаты за текущий месяц (`paid_month_amount`, `paid_month_count`);
  - список `PaymentMethod` и список абонементов клиента (`payment_memberships`).
- POST (`/client/payments/save`):
  - создает `Payment` со статусом `paid` через `PaymentCreateForm.save(client=..., actor=...)`;
  - пишет `AuditEvent` (`payments:create`).

### Ресепшн / staff (`staff`)

#### `/staff/clients` + `POST /staff/clients/save`

- Доступ: `staff` (включая `manager` и `admin` по `ROLE_ACCESS`).
- Query params:
  - `branch_id` — фильтрация клиентов по филиалу
  - `q` — поиск по `full_name/phone/email`
  - `edit_client_id` — выбор клиента для редактирования (подстановка в форму)
- Данные:
  - список клиентов (до 200) с `branch` и `status_ref`;
  - список филиалов и статусов клиента.
- POST:
  - если передан `client_id` — обновление, иначе создание;
  - redirect на `/staff/clients?edit_client_id=<id>`.

#### `/staff/sales` + `POST /staff/sales/save`

- Доступ: `staff`.
- Данные (GET):
  - последние 20 лидов (с фильтром по `branch_id`), последние 10 платежей;
  - задачи, связанные с показанными лидами/их клиентами (до 20);
  - планы (`Plan`), методы оплаты, список клиентов для продажи;
  - `sales_summary`: выручка/кол-во транзакций за 8 часов, количество созданных membership за сегодня.
- POST:
  - создает `Membership` и `Payment` через `MembershipSaleForm.save(actor=...)`;
  - пишет `AuditEvent` по membership и payment.

#### `/staff/schedule` + `POST /staff/schedule/save`

- Доступ: `staff`.
- Данные (GET):
  - слоты на 7 дней вперед (до 200) с `booking_count=Count("bookings")`;
  - список залов, тренеров, филиалов, статусов слотов;
  - дефолтные значения формы времени (start = “следующий полный час”, end = +1 час).
- POST:
  - создает слот через `ScheduleSlotForm` с валидацией: зал должен принадлежать филиалу, `ends_at > starts_at`.

#### `/staff/bookings` + `POST /staff/bookings/save`

- Доступ: `staff`.
- Query params: `branch_id`, `q`.
- Данные (GET):
  - бронирования в окне `[now-1d; now+1d)` (до 200), с `slot`/`client`/`created_by`/`membership`;
  - списки статусов/клиентов/слотов/абонементов для формы.
- POST:
  - создает `Booking`, дополнительно проставляет `booked_at=now`, `created_by=request.user`;
  - пишет `AuditEvent` (`bookings:create`).

#### `/staff/attendances` + `POST /staff/attendances/save`

- Доступ: `staff`.
- Query params: `branch_id`, `q`.
- Данные (GET):
  - посещения в окне `[now-7d; now+1d)` (до 200) + статистика `no_show` и `counted` по текущему срезу;
  - справочник статусов посещаемости и выборки клиентов/броней/абонементов/слотов для формы.
- POST:
  - создает `Attendance`, проставляет `marked_by=request.user`;
  - пишет `AuditEvent` (`attendances:create`).

Синхронизация `Membership.visits_total`/`remaining_visits` при посещении: **не найдена в коде**. Учет “использованных посещений” реализован вычислением `Membership.visits_used` по связанным `Attendance`.

#### `/staff/crm` + `POST /staff/crm/save`

- Доступ: `staff`.
- Query params:
  - `branch_id` — фильтрация interaction/leads и списка high‑risk по филиалу
  - `risk=high` — фильтрация interactions только по клиентам с churn_score >= 0.65
- Данные (GET):
  - `interactions` за последние 14 дней (до 40),
  - последние 10 лидов,
  - “high churn” клиенты по `MLResult.churn_score >= 0.65` (до 20),
  - справочники kind/channel/status для формы.
- POST:
  - создает `Interaction` через `InteractionForm(branch=request.user.branch)`; цель — client или lead обязательна;
  - пишет `AuditEvent` (сущность `leads`, action `create`).

### Тренер (`trainer`)

#### `/trainer/profile` + `POST /trainer/profile/save`

- Доступ: `trainer`.
- GET: форма `TrainerProfileForm(instance=current_trainer)`.
- POST: обновление профиля пользователя (full_name/phone/email/photo).

#### `/trainer/schedule` + `POST /trainer/schedule/task`

- Доступ: `trainer`.
- GET:
  - слоты тренера на 7 дней вперед, сгруппированные по дням (`schedule_days`), с `booking_count`;
  - статистика по слотам и количеству клиентов в бронях;
  - “фокус‑задачи” (`Task`) до 5 шт., счетчик открытых задач;
  - форма постановки задачи тренера (`TrainerTaskForm`) и список клиентов, которые когда‑либо бронировали слоты этого тренера.
- POST (`/trainer/schedule/task`):
  - создает `Task` со статусом `open`, `assignee=author=trainer`;
  - пишет `AuditEvent` (entity `leads`, result `review`).

#### `/trainer/groups`

- Доступ: `trainer`.
- Данные: слоты тренера на горизонте 2 дней с `Prefetch("bookings")`, включая `client` и `membership.plan`.

#### `/trainer/attendances` + `POST /trainer/attendances/save`

- Доступ: `trainer`.
- GET:
  - посещения за 7 дней по слотам тренера,
  - выборки броней/статусов для формы.
- POST (`/trainer/attendances/save`):
  - создает `Attendance` через `TrainerAttendanceForm`, проставляет `marked_by=trainer`;
  - пишет `AuditEvent`.

Ограничение “тренер может отмечать посещаемость только по своим слотам/брони”: реализовано тем, что `TrainerAttendanceForm` ограничивает queryset полей `slot/booking/client/membership` выборками по `slot__trainer=trainer`.

### Управляющий (`manager`)

#### `/manager/kpis` + `GET /manager/kpis/export`

- Доступ: `manager`.
- GET:
  - KPI: активные абонементы (вычислением), брони/посещения за сегодня, платежи за 7 дней;
  - “выручка по дням” за 7 дней (`revenue_chart`),
  - high churn клиенты (до 10) по `MLResult.churn_score >= 0.65`.
- Экспорт CSV `manager_kpis.csv`: `metric,value,period`.

#### `/manager/reports` + `GET /manager/reports/export`

- Доступ: `manager`.
- Query params:
  - `month=YYYY-MM` (по умолчанию текущий месяц)
  - `group_by=day|week|month` (по умолчанию `day`)
  - `branch_id=<int>`
  - `q=<str>` — поиск по клиенту/комментарию платежа, лиду, посещениям
- Данные:
  - витрина: последние 50 платежей/лидов/посещений от `start` месяца;
  - totals: сумма выручки, кол-во платежей и лидов;
  - агрегированные строки `report_rows` (payments/memberships/attendances/bookings) по выбранному `group_by`.
- Экспорт CSV `manager_reports_<month>_<group_by>.csv` с колонками `period,payments_amount,memberships_count,attendances_count,bookings_count`.

### Прикладной админ (`admin`)

#### `/admin/users` + `POST /admin/users/save`

- Доступ: `admin`.
- GET: список пользователей (до 200) с `branch` и prefetched `user_roles.role`, список ролей и филиалов.
- POST: создание пользователя через `UserCreateForm`:
  - выбирается `role`, создается `User` (superuser при `role.key == "admin"`),
  - выставляются `is_staff/is_superuser` (staff для `admin/staff/manager`),
  - назначается `UserRole`.
- Аудит: пишет `AuditEvent` (`users:create`).

#### `/admin/audit`

- Доступ: `admin`.
- Query params:
  - `user` — фильтр по `actor_user.email` (contains)
  - `entity` — фильтр по `AuditEntity.code`
  - `action` — фильтр по `AuditAction.code`
  - `result` — фильтр по `AuditResult.code`
  - `date` — фильтр по `created_at__date`
  - `q` — поиск по `payload` или `entity_ref.label`
- Данные:
  - последние 200 событий аудита + счетчик событий за 24 часа.

### Системный endpoint

#### `POST /system/save-page-screenshot/`

- Доступ: guard отсутствует (endpoint не привязан к роли).
- Формат запроса: `multipart/form-data`.
- Обязательные поля:
  - файл `image`
  - `url_path` (строка)
- Поведение:
  - нормализует `url_path` в префикс имени файла (`_normalize_url_path_to_prefix`),
  - сохраняет PNG в `media/auto_screenshots/<prefix>_<YYYYMMDD_HHMMSS>.png`,
  - возвращает JSON `{ ok: true, filename, url_path }`.

## Сквозные бизнес‑процессы

Ниже — фактические end‑to‑end потоки, реализованные в `ui/views.py` + `ui/forms.py`.

### 1) Создание/редактирование клиента (`/staff/clients`)

- GET: выборка клиентов (до 200) с фильтрами `branch_id`, `q`, плюс загрузка справочника `ClientStatus`.
- POST `/staff/clients/save`:
  - если передан `client_id` (и он число) — редактирование существующего `Client` (`instance=...` в `ClientForm`),
  - иначе — создание нового клиента,
  - redirect на страницу списка с `edit_client_id=<id>`.

Генерация `username` на основе имени/фамилии: **не найдена в коде**, потому что `crm.User` не имеет поля `username`, а логин — `email`.

### 2) Продажа абонемента на ресепшн (`/staff/sales`)

- POST `/staff/sales/save`:
  - создает `Membership` (цена = `amount` или `Plan.price`, `ends_on` вычисляется от `starts_on` и `duration_days`),
  - создает `Payment` со статусом `paid` и `paid_at=timezone.now()`,
  - пишет аудит по membership и payment.

Транзакционность пары `Membership`+`Payment`: **не найдена в коде** (нет `transaction.atomic` вокруг операций в форме/вью).

### 3) Продление/покупка из клиентского кабинета (`/client/memberships/renew`)

Поведение аналогично продаже (создание `Membership` + `Payment`), но:

- клиент определяется через `_resolve_demo_client()`,
- комментарий по умолчанию: `Продление <plan.name>`.

### 4) Управление расписанием через `ScheduleSlot`

- GET `/staff/schedule`: показывает слоты на 7 дней, считает `booking_count`.
- POST `/staff/schedule/save`: создает слот с проверками:
  - `Room.branch` должен совпадать с выбранным `branch` (валидация формы),
  - `ends_at > starts_at` (валидация формы и `CheckConstraint` в модели).

### 5) Создание бронирования staff‑сотрудником (`/staff/bookings/save`)

- `BookingForm` проверяет согласованность `membership.client` и выбранного `client`.
- view дополнительно фиксирует:
  - `booked_at = timezone.now()`,
  - `created_by = request.user`.
- пишется `AuditEvent` (`bookings:create`).

### 6) Механика `waitlist` и ограничения вместимости

- В модели определены: `ScheduleSlot.capacity`, статус `Booking.STATUS_WAITLIST`.
- Автоматический перевод в waitlist при переполнении слота, продвижение очереди и запрет “активных бронирований больше capacity”: **не найдено в коде**.

### 7) Отметка посещаемости staff‑сотрудником и тренером

- staff: `POST /staff/attendances/save` — создает `Attendance`, `marked_by=request.user`.
- trainer: `POST /trainer/attendances/save` — создает `Attendance`, `marked_by=trainer`, а форма ограничивает доступные `slot/booking/client` только по слотам тренера.

Автоматическая синхронизация “остатка посещений” (например, `remaining_visits`) и запрет посещений при исчерпании: **не найдены в коде**. Фактический учет — `Membership.visits_used` как вычисление по `Attendance`.

### 8) CRM‑коммуникации и follow‑up (`/staff/crm/save`)

- `InteractionForm.clean()` требует выбрать `client` или `lead`.
- `InteractionForm.save(actor=...)`:
  - проставляет `Interaction.user=actor`,
  - проставляет `Interaction.branch` по выбранному client/lead (или по `actor.branch`).

Поле “следующее действие”/план follow‑up: **не найдено в коде** (в `Interaction` присутствует только `notes` и статусы/каналы/виды).

### 9) KPI/отчеты управляющего

- KPI `/manager/kpis` собираются агрегатами по `Payment`, `Booking`, `Attendance` + вычислением статуса абонементов.
- Отчеты `/manager/reports` строятся по месяцу и `group_by` и доступны в CSV.

### 10) Журнал аудита

- `_log_audit_event(...)` создает `AuditEvent` с тремя справочниками (`AuditAction/AuditEntity/AuditResult`) и текстовым `payload`.
- Просмотр: `/admin/audit` с фильтрами по user/entity/action/result/date/q.

### 11) Сохранение скриншотов страниц

- `POST /system/save-page-screenshot/` сохраняет PNG в `media/auto_screenshots/` с именем на основе `url_path` и timestamp.

## Установка и запуск на локальном ПК (Windows)

### Требования

- Python 3.11+
- Node.js + npm (для установки `html2canvas`)

### Установка зависимостей и запуск

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
npm install
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Адреса:

- `http://127.0.0.1:8000/` — landing
- `http://127.0.0.1:8000/demo` — demo‑витрина
- `http://127.0.0.1:8000/auth/login` — логин
- `http://127.0.0.1:8000/admin/users` — прикладной админ (роль `admin`)
- `http://127.0.0.1:8000/dj-admin/` — Django admin

### Отдельное создание суперпользователя для Django admin

```bash
python manage.py createsuperuser
```

## Инициализация БД

Проект использует миграции Django и SQLite:

```bash
python manage.py migrate
```

## Наполнение тестовыми данными

Основной demo‑сидер:

```bash
python manage.py seed_demo
```

Что делает `seed_demo` (фактически, по `crm/management/commands/seed_demo.py`):

- очищает таблицы прикладных сущностей и справочников (если таблицы существуют),
- создает филиалы,
- создает роли (`admin`, `staff`, `trainer`, `manager`, `client`),
- создает справочники (статусы, каналы, методы оплаты, audit‑классификаторы, consent channels),
- создает пользователей и назначает роли,
- создает клиентов, лидов, взаимодействия,
- создает планы, абонементы и заморозки,
- создает залы и слоты расписания,
- создает бронирования, посещаемость и платежи,
- создает задачи и комментарии,
- создает ML‑модели/результаты,
- создает события аудита.

## Тестовые учетные записи

`seed_demo` создает пользователей с общим паролем:

```text
PulseForgeDemo123!
```

Гарантированные логины (email):

- `admin@pulseforge.club` (роль `admin`, также `is_superuser=True`)
- `manager@pulseforge.club` (роль `manager`)
- `staff@pulseforge.club` (роль `staff`)
- `client@pulseforge.club` (роль `client`)
- `trainer.marina@pulseforge.club` (роль `trainer`)

Также создаются дополнительные тренеры/сотрудники (например `trainer.ilya@...`, `sales.anna@...`, `manager.artem@...`, `staff.pavel@...`).

## Проверка работоспособности

- Smoke‑проверка UI (вручную): зайти на `/demo`, затем авторизоваться и открыть страницы своего контура.
- Проверка доступа:
  - анонимный запрос к защищенным маршрутам должен редиректить на `/auth/login?next=...`,
  - недостаточные права должны возвращать `403 Forbidden`.

## Тестирование

В репозитории есть тесты `crm/tests.py`, покрывающие:

- доступность публичных маршрутов,
- ролевые ограничения и redirect анонимных пользователей,
- базовые CRUD‑операции через UI‑POST,
- работу `seed_demo`,
- базовые проверки вычисляемых статусов `Membership`,
- ML‑утилиты для churn‑контура.

Запуск:

```bash
python manage.py test
```

## Ключевые ограничения и правила эксплуатации

- `Membership.status` и `Membership.visits_used` вычисляются динамически, зависят от дат и связанных `Attendance`/`Freeze`; статус не хранится отдельным полем.
- Уникальности/целостность:
  - `Role.key` и `User.email` уникальны,
  - `UserRole(user, role)` уникален,
  - `ClientConsent(client, channel)` уникален,
  - `Booking(slot, client)` уникален,
  - валидации периодов: `ScheduleSlot.ends_at > starts_at`, `Membership.ends_on >= starts_on`, `Freeze.ends_on >= starts_on`.
- В проекте **нет** отдельных сущностей `Employee`/`Trainer`/`ClubUser` поверх `crm.User` (профили тренера/пользователя — это тот же `User` + роль через `UserRole`).
- Механика вместимости слотов и автоматического управления `waitlist` в текущей версии **не реализована** (существуют поля/статусы, но отсутствует enforce‑логика).
