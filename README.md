# Спортфитнес CRM

Демо-проект на **Django** с готовым UI-каркасом CRM для фитнес-клуба: единый layout (sidebar/topbar), набор страниц под разные роли (клиент/персонал/тренер/менеджер/админ) и статические мок-данные в шаблонах. Бэкенд-логика, авторизация и модели БД в текущей версии намеренно минимальны — проект больше про структуру интерфейса и навигации.

## Быстрый старт

1) Создать и активировать виртуальное окружение.
2) Установить зависимости:

```bash
pip install -r requirements.txt
```

3) Применить миграции (создать таблицы):

```bash
python manage.py migrate
```

4) Засидировать демо-данные (SQLite):

```bash
python manage.py seed_demo
```

5) Запустить сервер разработки:

```bash
python manage.py runserver
```

Приложение будет доступно по адресу `http://127.0.0.1:8000/`.

## Текущая структура проекта

```
NeonPulseCRM/
  manage.py
  requirements.txt
  db.sqlite3
  pulseforge/                # Django-проект (settings/urls/asgi/wsgi)
  ui/                        # Django-приложение: роутинг + выдача шаблонов
  templates/                 # HTML-шаблоны (base, partials, pages)
  static/                    # статика (css/js)
  brandbook.md               # заметки по стилю/брендбуку (если используется)
```

### Ключевые модули

- `pulseforge/settings.py` — минимальные настройки Django, SQLite по умолчанию, `STATICFILES_DIRS`, подключение приложения `ui`.
- `pulseforge/urls.py` — корневой роутер, прокидывает все URL в `ui`.
- `ui/urls.py` — карта маршрутов сайта.
- `ui/views.py` — единый `TemplateView` (`PulseForgePageView`) + конфигурация страниц:
  - `PAGES` — “реестр” страниц (шаблон, заголовки, роль, подсказка по будущим таблицам БД).
  - `GLOBAL_MENU` и `ROLE_MENUS` — меню для sidebar.
- `templates/base.html` — базовый layout: sidebar + topbar + область контента + toast.
- `templates/partials/*` — переиспользуемые части интерфейса (sidebar/topbar/toast).
- `templates/pages/*` — сами страницы (маркетинг/демо/кабинеты ролей).
- `static/css/styles.css` — стили дизайн-системы.
- `static/js/app.js` — поведение UI (переключение роли, активные пункты меню, toast и т.п.).

## Структура сайта (маршруты и страницы)

Все страницы обслуживаются одним классом `PulseForgePageView`, который выбирает нужный шаблон по `page_key` и прокидывает в контекст:

- `title`, `eyebrow` — заголовки страницы.
- `db_tables` — подсказка “какие таблицы БД будут связаны со страницей” (как ориентир для будущей схемы).
- `global_menu`, `role_menus`, `current_role` — меню в sidebar.

### Маркетинг / демо

- `/` → `landing` (`templates/pages/landing.html`)
- `/demo` → `demo` (`templates/pages/demo.html`)

### Роль: Клиент

- `/client/profile` → профиль
- `/client/memberships` → абонементы/баланс
- `/client/schedule` → расписание клуба
- `/client/bookings` → мои записи
- `/client/attendances` → история посещений
- `/client/payments` → платежи

### Роль: Персонал (ресепшн/сотрудник)

- `/staff/clients` → клиенты
- `/staff/sales` → продажи/продления
- `/staff/schedule` → расписание и слоты
- `/staff/bookings` → записи клиентов
- `/staff/attendances` → посещения/списания
- `/staff/crm` → коммуникации CRM

### Роль: Тренер

- `/trainer/schedule` → моё расписание
- `/trainer/groups` → группы и участники
- `/trainer/attendances` → отметки посещений

### Роль: Менеджер

- `/manager/kpis` → KPI и сводка
- `/manager/reports` → отчёты

### Роль: Админ

- `/admin/users` → пользователи и роли
- `/admin/audit` → аудит/системные события

## Как устроен UI (структура страниц)

- **Layout**: `templates/base.html` задаёт “оболочку” приложения.
- **Sidebar**: `templates/partials/sidebar.html` содержит глобальное меню и блоки меню по ролям.
- **Topbar**: `templates/partials/topbar.html` — заголовок, поиск, действия.
- **Контент**: каждая страница в `templates/pages/*.html` расширяет `base.html` и заполняет `{% block content %}`.
- **Статика**: `static/css/styles.css` и `static/js/app.js` подключены в `base.html`.

## Ограничения текущей версии

- Нет авторизации/прав доступа: страницы доступны напрямую по URL.
- Данные на страницах — UI-моки в шаблонах; БД/модели пока не описаны (подсказки по таблицам есть в `db_tables`).
