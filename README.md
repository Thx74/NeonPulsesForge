# Спортфитнес CRM

Рабочий Django-проект CRM для фитнес-клуба. Текущая версия уже включает:

- единую auth-модель `crm.User` через `AUTH_USER_MODEL`
- ролевой доступ для `client`, `staff`, `trainer`, `manager`, `admin`
- нормализованную 3НФ-схему со справочниками статусов, каналов, методов и согласий
- MVP CRUD для клиентов, слотов, бронирований, посещений и пользователей
- UI, привязанный к реальным данным SQLite
- автотесты на маршруты, auth/roles, CRUD, `seed_demo`, инварианты и миграцию данных

## Требования

- Python 3.11+
- `pip`

## Быстрый старт

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Приложение будет доступно по адресу `http://127.0.0.1:8000/`.

## Тесты

Полный прогон:

```bash
python manage.py test
```

Быстрая проверка конфигурации:

```bash
python manage.py check
```

## Демо-пользователи

После `python manage.py seed_demo` создаются учетные записи с общим паролем:

```text
PulseForgeDemo123!
```

Основные логины:

- `admin@pulseforge.club`
- `manager@pulseforge.club`
- `staff@pulseforge.club`
- `trainer.marina@pulseforge.club`
- `client@pulseforge.club`

Django admin:

- `http://127.0.0.1:8000/dj-admin/`

## Что уже работает

### Авторизация и роли

- вход и выход через `/auth/login` и `/auth/logout`
- доступ к страницам ограничен по ролям
- Django admin работает на кастомной user-модели

### 3НФ и справочники

В доменной модели вынесены lookup-таблицы:

- статусы клиентов, лидов, взаимодействий, слотов, бронирований, посещений, платежей, задач
- источники лидов
- каналы и типы взаимодействий
- методы платежей
- audit action/entity/result
- каналы согласий клиента

Из OLTP убраны:

- `Client.is_active` как дублирующий признак
- `Membership.status` как хранимый статус
- `Membership.visits_used` как хранимое производное поле
- `Client.consent_sms/email/telegram` как денормализованные флаги

### CRUD MVP

Реализованы действия:

- создание и редактирование клиента
- создание слота
- создание бронирования
- отметка посещения
- создание пользователя

Маршруты:

- `POST /staff/clients/save`
- `POST /staff/schedule/save`
- `POST /staff/bookings/save`
- `POST /staff/attendances/save`
- `POST /admin/users/save`

## Структура проекта

```text
NeonPulseCRM/
  manage.py
  requirements.txt
  pulseforge/                  # settings, urls, wsgi, asgi
  crm/                         # модели, admin, миграции, seed_demo, тесты
  ui/                          # views, urls, forms
  templates/                   # base, partials, pages
  static/                      # css/js/vendor
  media/                       # скриншоты и прочие runtime-артефакты
  blueprint.md                 # дорожная карта и архитектурные решения
```

## Полезные команды

Повторно загрузить демо-данные:

```bash
python manage.py seed_demo
```

Проверить, что миграции синхронизированы с моделями:

```bash
python manage.py makemigrations --check --dry-run
```

## Текущее состояние UI

- основные рабочие формы переведены на реальные `POST`
- часть дополнительных действий, для которых backend еще не реализован, явно отключена в интерфейсе
- фильтры и поиск на ключевых страницах работают через `request.GET`

## Ограничения текущей версии

- нет полного CRM/продажного контура для всех страниц
- нет серверного экспорта CSV/XLSX
- часть manager/trainer/client self-service сценариев пока отображается как disabled UI

## Если база пуста или сломана

```bash
python manage.py migrate
python manage.py seed_demo
```

Если нужно пересобрать демо-наполнение, команда `seed_demo` очищает прикладные таблицы CRM и заполняет их заново.

# Описание БД

Текущее состояние схемы:

- всего таблиц в БД: `50`
- служебные таблицы Django: `4`
- служебные таблицы auth/permissions: `8`
- таблицы предметной области CRM: `38`

## Служебные Django: 4

- `django_admin_log`
- `django_content_type`
- `django_migrations`
- `django_session`

Это инфраструктурные таблицы фреймворка: лог админки, content types, журнал миграций и сессии.

## Auth / Permissions: 8

- `auth_group`
- `auth_group_permissions`
- `auth_permission`
- `auth_user`
- `auth_user_groups`
- `auth_user_user_permissions`
- `crm_user_groups`
- `crm_user_user_permissions`

Это служебный слой Django auth. Часть этих таблиц сейчас фактически не используется как бизнес-уровень CRM, но остается в схеме из-за встроенной permission-system и кастомного пользователя на базе Django auth.

## CRM-таблицы: 38

Из них:

- ядро CRM: `21`
- lookup / справочники: `17`

### Ядро CRM: 21

- `crm_branch`
- `crm_user`
- `crm_role`
- `crm_userrole`
- `crm_client`
- `crm_clientconsent`
- `crm_lead`
- `crm_interaction`
- `crm_plan`
- `crm_membership`
- `crm_freeze`
- `crm_room`
- `crm_scheduleslot`
- `crm_booking`
- `crm_attendance`
- `crm_payment`
- `crm_task`
- `crm_taskcomment`
- `crm_mlmodel`
- `crm_mlresult`
- `crm_auditevent`

Это основные рабочие сущности системы: пользователи, роли, клиенты, лиды, коммуникации, абонементы, расписание, оплаты, задачи, ML и аудит.

### Lookup / Справочники: 17

- `crm_clientstatus`
- `crm_leadstatus`
- `crm_leadsource`
- `crm_interactionkind`
- `crm_interactionchannel`
- `crm_interactionstatus`
- `crm_freezereason`
- `crm_scheduleslotstatus`
- `crm_bookingstatus`
- `crm_attendancestatus`
- `crm_paymentmethod`
- `crm_paymentstatus`
- `crm_taskstatus`
- `crm_auditaction`
- `crm_auditentity`
- `crm_auditresult`
- `crm_consentchannel`

Этот слой появился из-за приведения перечислений к 3НФ. Это не лишние таблицы, а нормализованные справочники для статусов, методов, каналов, причин, источников и audit-классификаторов.

## Вывод по схеме

Для текущей архитектуры `50` таблиц не является аномально большим числом. Рост количества таблиц объясняется тремя причинами:

- стандартная служебная инфраструктура Django
- auth / permissions слой
- нормализация предметной области CRM до 3НФ через lookup-таблицы

То есть число таблиц увеличено в основном за счет системных и справочных сущностей, а не из-за хаотичной предметной модели.
