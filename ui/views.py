from django.views.generic import TemplateView

ROLE_MENUS = {
    'client': [
        {'url': '/client/profile', 'label': 'Профиль', 'icon': '◉'},
        {'url': '/client/memberships', 'label': 'Абонемент', 'icon': '◌'},
        {'url': '/client/schedule', 'label': 'Расписание', 'icon': '◍'},
        {'url': '/client/bookings', 'label': 'Записи', 'icon': '◎'},
        {'url': '/client/attendances', 'label': 'Посещения', 'icon': '◐'},
        {'url': '/client/payments', 'label': 'Платежи', 'icon': '◒'},
    ],
    'staff': [
        {'url': '/staff/clients', 'label': 'Клиенты', 'icon': '◉'},
        {'url': '/staff/sales', 'label': 'Продажи', 'icon': '◌'},
        {'url': '/staff/schedule', 'label': 'Расписание', 'icon': '◍'},
        {'url': '/staff/bookings', 'label': 'Записи', 'icon': '◎'},
        {'url': '/staff/attendances', 'label': 'Посещения', 'icon': '◐'},
        {'url': '/staff/crm', 'label': 'Коммуникации', 'icon': '◒'},
    ],
    'trainer': [
        {'url': '/trainer/schedule', 'label': 'Моё расписание', 'icon': '◉'},
        {'url': '/trainer/groups', 'label': 'Группы', 'icon': '◌'},
        {'url': '/trainer/attendances', 'label': 'Отметки', 'icon': '◍'},
    ],
    'manager': [
        {'url': '/manager/kpis', 'label': 'Показатели', 'icon': '◉'},
        {'url': '/manager/reports', 'label': 'Отчёты', 'icon': '◌'},
    ],
    'admin': [
        {'url': '/admin/users', 'label': 'Пользователи', 'icon': '◉'},
        {'url': '/admin/audit', 'label': 'Аудит', 'icon': '◌'},
    ],
}

GLOBAL_MENU = [
    {'url': '/', 'label': 'Welcome', 'icon': '⌂'},
    {'url': '/demo', 'label': 'Демо', 'icon': '◇'},
]

PAGES = {
    'landing': {
        'template_name': 'pages/landing.html',
        'title': 'PulseForge Club',
        'eyebrow': 'Neon fitness operating system',
        'db_tables': 'branches, clients, memberships, bookings, payments, attendances',
        'page_type': 'marketing',
    },
    'demo': {
        'template_name': 'pages/demo.html',
        'title': 'Демонстрационная панель',
        'eyebrow': 'Быстрый вход в сценарии ролей',
        'db_tables': 'users, roles, clients, trainers, employees',
    },
    'client_profile': {
        'template_name': 'pages/client_profile.html',
        'title': 'Профиль клиента',
        'eyebrow': 'Личный кабинет',
        'db_tables': 'users, clients',
        'role': 'client',
    },
    'client_memberships': {
        'template_name': 'pages/client_memberships.html',
        'title': 'Абонементы и баланс',
        'eyebrow': 'Личный кабинет',
        'db_tables': 'memberships, membership_plans, payments',
        'role': 'client',
    },
    'client_schedule': {
        'template_name': 'pages/client_schedule.html',
        'title': 'Расписание клуба',
        'eyebrow': 'Личный кабинет',
        'db_tables': 'schedule_slots, workout_types, rooms, branches, trainers',
        'role': 'client',
    },
    'client_bookings': {
        'template_name': 'pages/client_bookings.html',
        'title': 'Мои записи',
        'eyebrow': 'Личный кабинет',
        'db_tables': 'bookings',
        'role': 'client',
    },
    'client_attendances': {
        'template_name': 'pages/client_attendances.html',
        'title': 'История посещений',
        'eyebrow': 'Личный кабинет',
        'db_tables': 'attendances, memberships',
        'role': 'client',
    },
    'client_payments': {
        'template_name': 'pages/client_payments.html',
        'title': 'Платежи',
        'eyebrow': 'Личный кабинет',
        'db_tables': 'payments',
        'role': 'client',
    },
    'staff_clients': {
        'template_name': 'pages/staff_clients.html',
        'title': 'Клиенты клуба',
        'eyebrow': 'Ресепшн / персонал',
        'db_tables': 'clients, users, crm_events',
        'role': 'staff',
    },
    'staff_sales': {
        'template_name': 'pages/staff_sales.html',
        'title': 'Продажи и продления',
        'eyebrow': 'Ресепшн / персонал',
        'db_tables': 'membership_plans, memberships, payments, crm_events',
        'role': 'staff',
    },
    'staff_schedule': {
        'template_name': 'pages/staff_schedule.html',
        'title': 'Расписание и слоты',
        'eyebrow': 'Ресепшн / персонал',
        'db_tables': 'schedule_slots, workout_types, rooms, branches, trainers',
        'role': 'staff',
    },
    'staff_bookings': {
        'template_name': 'pages/staff_bookings.html',
        'title': 'Записи клиентов',
        'eyebrow': 'Ресепшн / персонал',
        'db_tables': 'bookings, schedule_slots, memberships',
        'role': 'staff',
    },
    'staff_attendances': {
        'template_name': 'pages/staff_attendances.html',
        'title': 'Посещения и списания',
        'eyebrow': 'Ресепшн / персонал',
        'db_tables': 'attendances, bookings, memberships',
        'role': 'staff',
    },
    'staff_crm': {
        'template_name': 'pages/staff_crm.html',
        'title': 'Коммуникации CRM',
        'eyebrow': 'Ресепшн / персонал',
        'db_tables': 'crm_events',
        'role': 'staff',
    },
    'trainer_schedule': {
        'template_name': 'pages/trainer_schedule.html',
        'title': 'Моё расписание',
        'eyebrow': 'Тренер',
        'db_tables': 'schedule_slots',
        'role': 'trainer',
    },
    'trainer_groups': {
        'template_name': 'pages/trainer_groups.html',
        'title': 'Группы и участники',
        'eyebrow': 'Тренер',
        'db_tables': 'bookings, clients',
        'role': 'trainer',
    },
    'trainer_attendances': {
        'template_name': 'pages/trainer_attendances.html',
        'title': 'Отметки посещений',
        'eyebrow': 'Тренер',
        'db_tables': 'attendances',
        'role': 'trainer',
    },
    'manager_kpis': {
        'template_name': 'pages/manager_kpis.html',
        'title': 'KPI и сводка клуба',
        'eyebrow': 'Управляющий',
        'db_tables': 'payments, memberships, attendances, bookings',
        'role': 'manager',
    },
    'manager_reports': {
        'template_name': 'pages/manager_reports.html',
        'title': 'Отчёты',
        'eyebrow': 'Управляющий',
        'db_tables': 'payments, memberships, attendances, bookings',
        'role': 'manager',
    },
    'admin_users': {
        'template_name': 'pages/admin_users.html',
        'title': 'Пользователи и роли',
        'eyebrow': 'Системный администратор',
        'db_tables': 'users, roles, employees, trainers, clients',
        'role': 'admin',
    },
    'admin_audit': {
        'template_name': 'pages/admin_audit.html',
        'title': 'Аудит и системные события',
        'eyebrow': 'Системный администратор',
        'db_tables': 'audit_log',
        'role': 'admin',
    },
}


class PulseForgePageView(TemplateView):
    page_key = None

    def get_template_names(self):
        return [PAGES[self.page_key]['template_name']]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        page = PAGES[self.page_key]
        context.update(page)
        context['page_key'] = self.page_key
        context['global_menu'] = GLOBAL_MENU
        context['role_menus'] = ROLE_MENUS
        context['current_role'] = page.get('role', 'client')
        return context
