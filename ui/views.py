import re
from pathlib import Path

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.generic import TemplateView
from django.db.models import Count, Prefetch, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.decorators.http import require_http_methods
from django.contrib.auth import authenticate, login
from django.contrib.auth.models import User as DjangoUser

from crm.models import (
    Attendance,
    AuditEvent,
    Booking,
    Branch,
    Client,
    Interaction,
    Lead,
    Membership,
    MLResult,
    Payment,
    Plan,
    Role,
    Room,
    ScheduleSlot,
    Task,
    User,
)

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
        'title': 'Спортфитнес CRM',
        'eyebrow': 'Информационная система фитнес-клуба',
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

        now = timezone.now()

        # Demo selection (no auth):
        # - current_client: first active client or ?client_id=
        # - current_* user: first active user by role
        client_id = self.request.GET.get("client_id")
        current_client_qs = Client.objects.select_related("branch").filter(is_active=True).order_by("id")
        if client_id and client_id.isdigit():
            current_client_qs = current_client_qs.filter(id=int(client_id)) | current_client_qs
        current_client = current_client_qs.first()
        context["current_client"] = current_client

        def first_user_by_role(role_key: str) -> User | None:
            return (
                User.objects.filter(is_active=True, user_roles__role__key=role_key)
                .select_related("branch")
                .distinct()
                .order_by("id")
                .first()
            )

        current_trainer = first_user_by_role("trainer")
        current_staff = first_user_by_role("staff")
        current_manager = first_user_by_role("manager")
        current_admin = first_user_by_role("admin")
        context.update(
            {
                "current_trainer": current_trainer,
                "current_staff": current_staff,
                "current_manager": current_manager,
                "current_admin": current_admin,
            }
        )

        branch_id = self.request.GET.get("branch_id")
        selected_branch = None
        if branch_id and branch_id.isdigit():
            selected_branch = Branch.objects.filter(id=int(branch_id)).first()
        context["selected_branch"] = selected_branch

        if self.page_key == "landing":
            # models: Branch, Plan
            # choice: Branch.objects.filter(is_active=True), Plan.objects.filter(is_active=True)[:6]
            # optimization: simple lists (no prefetch)
            context["branches"] = Branch.objects.filter(is_active=True).order_by("name")
            context["plans"] = Plan.objects.filter(is_active=True).order_by("name")[:6]

        elif self.page_key == "demo":
            # models: Client, Lead, Payment, Booking, Attendance
            # optimization:
            #   payments.select_related('client','membership','branch')
            #   bookings.select_related('client','slot__room','slot__trainer','slot__branch')
            #   attendances.select_related('client','slot__room','slot__trainer','membership')
            context["demo_counts"] = {
                "clients": Client.objects.count(),
                "leads": Lead.objects.count(),
                "active_memberships": Membership.objects.filter(status=Membership.STATUS_ACTIVE).count(),
                "payments_7d_amount": (
                    Payment.objects.filter(paid_at__gte=now - timezone.timedelta(days=7)).aggregate(total=Sum("amount"))["total"]
                    or 0
                ),
            }
            context["payments"] = Payment.objects.select_related("client", "membership", "branch").order_by("-paid_at")[:10]
            context["bookings"] = (
                Booking.objects.select_related("client", "slot__room", "slot__trainer", "slot__branch", "created_by")
                .order_by("-booked_at")[:10]
            )
            context["attendances"] = (
                Attendance.objects.select_related("client", "slot__room", "slot__trainer", "membership")
                .order_by("-visited_at")[:10]
            )

        elif self.page_key == "client_profile" and current_client:
            # models: Client, Branch, Membership, Plan, Freeze, Booking, ScheduleSlot, Attendance, Payment, MLResult, MLModel
            # optimization:
            #   memberships.select_related('plan','branch','manager').prefetch_related('freezes')
            #   bookings.select_related('slot__room','slot__trainer','slot__branch','created_by')
            #   attendances.select_related('slot__room','slot__trainer','membership','marked_by','booking')
            #   payments.select_related('membership','branch','created_by')
            #   ml_results.select_related('model','recommendation_plan','client')
            context["memberships"] = (
                Membership.objects.filter(client=current_client)
                .select_related("plan", "branch", "manager")
                .prefetch_related("freezes")
                .order_by("-starts_on")
            )
            context["upcoming_bookings"] = (
                Booking.objects.filter(client=current_client, slot__starts_at__gte=now)
                .select_related("slot__room", "slot__trainer", "slot__branch", "created_by", "membership")
                .order_by("slot__starts_at")[:10]
            )
            context["next_booking"] = context["upcoming_bookings"].first()
            context["attendances"] = (
                Attendance.objects.filter(client=current_client)
                .select_related("slot__room", "slot__trainer", "membership", "marked_by", "booking")
                .order_by("-visited_at")[:10]
            )
            context["payments"] = (
                Payment.objects.filter(client=current_client)
                .select_related("membership", "branch", "created_by")
                .order_by("-paid_at")[:10]
            )
            context["interactions"] = (
                Interaction.objects.filter(client=current_client)
                .select_related("user", "lead", "client")
                .order_by("-occurred_at")[:10]
            )
            context["ml_results"] = (
                MLResult.objects.filter(client=current_client)
                .select_related("model", "recommendation_plan", "client")
                .order_by("-created_at")[:10]
            )

        elif self.page_key == "client_memberships" and current_client:
            # models: Membership, Plan, Freeze, Payment
            # optimization:
            #   memberships.select_related('plan','branch','manager').prefetch_related('freezes')
            #   payments.select_related('membership','branch').filter(client=current_client)
            context["memberships"] = (
                Membership.objects.filter(client=current_client)
                .select_related("plan", "branch", "manager")
                .prefetch_related("freezes")
                .order_by("-starts_on")
            )
            context["current_membership"] = context["memberships"].filter(status=Membership.STATUS_ACTIVE).first() or context[
                "memberships"
            ].first()
            context["plans"] = Plan.objects.filter(is_active=True).order_by("name")
            context["payments"] = (
                Payment.objects.select_related("membership", "branch")
                .filter(client=current_client)
                .order_by("-paid_at")[:20]
            )

        elif self.page_key == "client_schedule" and current_client:
            # models: ScheduleSlot, Room, User(trainer), Booking
            # optimization:
            #   schedule_slots.select_related('branch','room','trainer')
            #   bookings.select_related('slot','client').filter(client=current_client)
            start = now
            end = now + timezone.timedelta(days=7)
            context["schedule_slots"] = (
                ScheduleSlot.objects.filter(branch=current_client.branch, starts_at__gte=start, starts_at__lt=end)
                .select_related("branch", "room", "trainer")
                .order_by("starts_at")[:120]
            )
            client_bookings = (
                Booking.objects.select_related("slot", "client")
                .filter(client=current_client, slot__in=context["schedule_slots"])
            )
            context["booked_slot_ids"] = set(client_bookings.values_list("slot_id", flat=True))

        elif self.page_key == "client_bookings" and current_client:
            # models: Booking
            # optimization:
            #   Booking.objects.select_related('client','slot__room','slot__trainer','slot__branch','created_by')
            context["bookings"] = (
                Booking.objects.filter(client=current_client)
                .select_related("client", "slot__room", "slot__trainer", "slot__branch", "created_by", "membership")
                .order_by("-slot__starts_at")[:200]
            )
            bookings_list = list(context["bookings"])
            context["booking_stats"] = {
                "total": len(bookings_list),
                "waitlist": sum(1 for b in bookings_list if b.status == Booking.STATUS_WAITLIST),
                "canceled": sum(1 for b in bookings_list if b.status == Booking.STATUS_CANCELED),
            }

        elif self.page_key == "client_attendances" and current_client:
            # models: Attendance
            # optimization:
            #   Attendance.objects.select_related('client','slot__room','slot__trainer','booking','membership','marked_by')
            context["attendances"] = (
                Attendance.objects.filter(client=current_client)
                .select_related("client", "slot__room", "slot__trainer", "booking", "membership", "marked_by")
                .order_by("-visited_at")[:200]
            )

        elif self.page_key == "client_payments" and current_client:
            # models: Payment
            # optimization:
            #   Payment.objects.select_related('client','membership','branch','created_by')
            context["payments"] = (
                Payment.objects.filter(client=current_client)
                .select_related("client", "membership", "branch", "created_by")
                .order_by("-paid_at")[:200]
            )
            month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            context["payment_stats"] = {
                "paid_month_amount": (
                    Payment.objects.filter(client=current_client, paid_at__gte=month_start).aggregate(total=Sum("amount"))["total"]
                    or 0
                ),
                "paid_month_count": Payment.objects.filter(client=current_client, paid_at__gte=month_start).count(),
                "default_method": context["payments"][0].method if context["payments"] else "",
            }

        elif self.page_key == "staff_clients":
            # models: Client, Branch
            # optimization: Client.objects.select_related('branch')
            qs = Client.objects.select_related("branch").order_by("full_name")
            if selected_branch:
                qs = qs.filter(branch=selected_branch)
            context["clients"] = qs[:200]
            context["branches"] = Branch.objects.order_by("name")

        elif self.page_key == "staff_sales":
            # models: Lead, Client, User(manager), Membership, Payment, Task
            # optimization:
            #   Lead.objects.select_related('branch','manager','client')
            #   Payment.objects.select_related('client','membership','branch','created_by')
            #   Task.objects.select_related('lead','client','assignee','author')
            leads_qs = Lead.objects.select_related("branch", "manager", "client").order_by("-created_at")
            if selected_branch:
                leads_qs = leads_qs.filter(branch=selected_branch)
            context["leads"] = leads_qs[:20]
            context["payments"] = (
                Payment.objects.select_related("client", "membership", "branch", "created_by")
                .order_by("-paid_at")[:10]
            )
            context["tasks"] = (
                Task.objects.select_related("lead", "client", "assignee", "author")
                .filter(Q(lead__in=context["leads"]) | Q(client__in=[l.client for l in context["leads"] if l.client_id]))
                .order_by("-created_at")[:20]
            )
            context["plans"] = Plan.objects.filter(is_active=True).order_by("name")
            context["sales_summary"] = {
                "shift_revenue": (
                    Payment.objects.filter(paid_at__gte=now - timezone.timedelta(hours=8)).aggregate(total=Sum("amount"))["total"] or 0
                ),
                "shift_transactions": Payment.objects.filter(paid_at__gte=now - timezone.timedelta(hours=8)).count(),
                "renewals_today": Membership.objects.filter(created_at__date=now.date()).count(),
            }

        elif self.page_key == "staff_schedule":
            # models: ScheduleSlot, Room, User(trainer), Booking
            # optimization: annotate booking_count per slot (or Prefetch)
            start = now
            end = now + timezone.timedelta(days=7)
            qs = (
                ScheduleSlot.objects.select_related("branch", "room", "trainer")
                .filter(starts_at__gte=start, starts_at__lt=end)
                .annotate(booking_count=Count("bookings"))
                .order_by("starts_at")[:200]
            )
            if selected_branch:
                qs = qs.filter(branch=selected_branch)
            context["schedule_slots"] = qs
            context["rooms"] = Room.objects.select_related("branch").order_by("branch__name", "name")
            context["trainers"] = User.objects.filter(user_roles__role__key="trainer").order_by("full_name").distinct()
            context["branches"] = Branch.objects.order_by("name")

        elif self.page_key == "staff_bookings":
            # models: Booking, Client, ScheduleSlot
            # optimization: Booking.objects.select_related('client','slot__branch','slot__room','slot__trainer','created_by')
            start = now - timezone.timedelta(days=1)
            end = now + timezone.timedelta(days=1)
            qs = (
                Booking.objects.select_related("client", "slot__branch", "slot__room", "slot__trainer", "created_by", "membership")
                .filter(slot__starts_at__gte=start, slot__starts_at__lt=end)
                .order_by("-booked_at")
            )
            if selected_branch:
                qs = qs.filter(slot__branch=selected_branch)
            context["bookings"] = qs[:200]
            context["plans"] = Plan.objects.filter(is_active=True).order_by("name")[:20]

        elif self.page_key == "staff_attendances":
            # models: Attendance
            # optimization: Attendance.objects.select_related('client','slot__branch','slot__room','slot__trainer','booking','membership','marked_by')
            start = now - timezone.timedelta(days=7)
            end = now + timezone.timedelta(days=1)
            qs = (
                Attendance.objects.select_related(
                    "client", "slot__branch", "slot__room", "slot__trainer", "booking", "membership", "marked_by"
                )
                .filter(visited_at__gte=start, visited_at__lt=end)
                .order_by("-visited_at")
            )
            if selected_branch:
                qs = qs.filter(slot__branch=selected_branch)
            context["attendances"] = qs[:200]
            sliced = list(context["attendances"])
            context["staff_attendance_stats"] = {
                "no_show": sum(1 for a in sliced if a.status == Attendance.STATUS_NO_SHOW),
                "counted": sum(1 for a in sliced if a.status in {Attendance.STATUS_COUNTED, Attendance.STATUS_COMPLETED}),
            }

        elif self.page_key == "staff_crm":
            # models: Interaction, Lead, Client, User
            # optimization:
            #   Interaction.objects.select_related('user','lead','client')
            #   Lead.objects.select_related('branch','manager','client')
            start = now - timezone.timedelta(days=14)
            interactions_qs = (
                Interaction.objects.select_related("user", "lead", "client")
                .filter(occurred_at__gte=start)
                .order_by("-occurred_at")
            )
            leads_qs = Lead.objects.select_related("branch", "manager", "client").order_by("-created_at")
            if selected_branch:
                interactions_qs = interactions_qs.filter(branch=selected_branch)
                leads_qs = leads_qs.filter(branch=selected_branch)
            context["interactions"] = interactions_qs[:40]
            context["leads"] = leads_qs[:10]

        elif self.page_key == "trainer_schedule" and current_trainer:
            # models: ScheduleSlot
            # optimization: ScheduleSlot.objects.select_related('branch','room','trainer').filter(trainer=current_trainer)
            start = now
            end = now + timezone.timedelta(days=7)
            context["schedule_slots"] = (
                ScheduleSlot.objects.select_related("branch", "room", "trainer")
                .filter(trainer=current_trainer, starts_at__gte=start, starts_at__lt=end)
                .order_by("starts_at")
            )
            context["trainer_focus_tasks"] = (
                Task.objects.select_related("assignee", "author", "client", "lead")
                .filter(assignee=current_trainer)
                .order_by("-created_at")[:3]
            )

        elif self.page_key == "trainer_groups" and current_trainer:
            # models: ScheduleSlot, Booking, Client
            # optimization:
            #   ScheduleSlot.objects.select_related('room').prefetch_related(Prefetch('bookings', queryset=Booking.objects.select_related('client')))
            start = now
            end = now + timezone.timedelta(days=2)
            context["schedule_slots"] = (
                ScheduleSlot.objects.select_related("room")
                .filter(trainer=current_trainer, starts_at__gte=start, starts_at__lt=end)
                .prefetch_related(Prefetch("bookings", queryset=Booking.objects.select_related("client", "membership__plan")))
                .order_by("starts_at")
            )

        elif self.page_key == "trainer_attendances" and current_trainer:
            # models: Attendance
            # optimization: Attendance.objects.select_related('client','slot__room','slot__trainer','membership','marked_by')
            start = now - timezone.timedelta(days=7)
            context["attendances"] = (
                Attendance.objects.select_related("client", "slot__room", "slot__trainer", "membership", "marked_by")
                .filter(slot__trainer=current_trainer, visited_at__gte=start)
                .order_by("-visited_at")[:200]
            )

        elif self.page_key == "manager_kpis":
            # models: Lead, Payment, Attendance, Booking, Membership, MLResult
            # optimization:
            #   aggregates via aggregate/annotate
            #   MLResult.objects.select_related('client','model','recommendation_plan').order_by('-churn_score')[:10]
            start_7d = now - timezone.timedelta(days=7)
            context["kpis"] = {
                "active_memberships": Membership.objects.filter(status=Membership.STATUS_ACTIVE).count(),
                "bookings_today": Booking.objects.filter(slot__starts_at__date=now.date()).count(),
                "attendances_today": Attendance.objects.filter(visited_at__date=now.date()).count(),
                "payments_7d_amount": Payment.objects.filter(paid_at__gte=start_7d).aggregate(total=Sum("amount"))["total"] or 0,
            }
            context["attention_points"] = [
                {"metric": "Продления", "value": "68%", "trend": "up", "comment": "Сильные upsell сценарии на ресепшн."},
                {"metric": "No-show", "value": "4.8%", "trend": "watch", "comment": "Нужны SMS-reminders на вечерние слоты."},
                {"metric": "PT attach rate", "value": "12%", "trend": "stable", "comment": "Есть потенциал у премиального сегмента."},
            ]
            context["high_churn_clients"] = (
                MLResult.objects.select_related("client", "model", "recommendation_plan")
                .exclude(churn_score__isnull=True)
                .order_by("-churn_score")[:10]
            )

        elif self.page_key == "manager_reports":
            # models: Payment, Lead, Attendance, Membership
            # optimization: select_related on client/branch + aggregates
            start = now - timezone.timedelta(days=30)
            payments_qs = Payment.objects.select_related("client", "branch").filter(paid_at__gte=start).order_by("-paid_at")
            leads_qs = Lead.objects.select_related("branch", "manager", "client").filter(created_at__gte=start).order_by("-created_at")
            attendances_qs = Attendance.objects.select_related("client", "slot__branch").filter(visited_at__gte=start).order_by("-visited_at")
            if selected_branch:
                payments_qs = payments_qs.filter(branch=selected_branch)
                leads_qs = leads_qs.filter(branch=selected_branch)
                attendances_qs = attendances_qs.filter(slot__branch=selected_branch)
            context["report"] = {
                "payments": payments_qs[:50],
                "leads": leads_qs[:50],
                "attendances": attendances_qs[:50],
                "totals": {
                    "revenue": payments_qs.aggregate(total=Sum("amount"))["total"] or 0,
                    "payments_count": payments_qs.count(),
                    "leads_count": leads_qs.count(),
                },
            }
            context["branches"] = Branch.objects.order_by("name")

            period_start = now - timezone.timedelta(days=14)
            payments_by_day = {
                row["day"]: row["amount"]
                for row in (
                    payments_qs.filter(paid_at__gte=period_start)
                    .annotate(day=TruncDate("paid_at"))
                    .values("day")
                    .annotate(amount=Sum("amount"))
                )
            }
            memberships_by_day = {
                row["day"]: row["cnt"]
                for row in (
                    Membership.objects.filter(created_at__gte=period_start)
                    .annotate(day=TruncDate("created_at"))
                    .values("day")
                    .annotate(cnt=Count("id"))
                )
            }
            attendances_by_day = {
                row["day"]: row["cnt"]
                for row in (
                    attendances_qs.filter(visited_at__gte=period_start)
                    .annotate(day=TruncDate("visited_at"))
                    .values("day")
                    .annotate(cnt=Count("id"))
                )
            }
            bookings_by_day = {
                row["day"]: row["cnt"]
                for row in (
                    Booking.objects.filter(slot__starts_at__gte=period_start)
                    .annotate(day=TruncDate("slot__starts_at"))
                    .values("day")
                    .annotate(cnt=Count("id"))
                )
            }
            report_days = [period_start.date() + timezone.timedelta(days=i) for i in range(0, 14)]
            context["report_rows"] = [
                {
                    "day": d,
                    "payments_amount": payments_by_day.get(d, 0) or 0,
                    "memberships_count": memberships_by_day.get(d, 0) or 0,
                    "attendances_count": attendances_by_day.get(d, 0) or 0,
                    "bookings_count": bookings_by_day.get(d, 0) or 0,
                }
                for d in report_days
            ]

        elif self.page_key == "admin_users":
            # models: User, Branch, Role, UserRole
            # optimization: User.objects.select_related('branch').prefetch_related('user_roles__role')
            context["users"] = User.objects.select_related("branch").prefetch_related("user_roles__role").order_by("full_name")[:200]
            context["roles"] = Role.objects.order_by("key")
            context["branches"] = Branch.objects.order_by("name")

        elif self.page_key == "admin_audit":
            # models: AuditEvent
            # optimization: AuditEvent.objects.select_related('actor_user')
            context["audit_events"] = AuditEvent.objects.select_related("actor_user").order_by("-created_at")[:200]
            context["audit_24h_count"] = AuditEvent.objects.filter(created_at__gte=now - timezone.timedelta(hours=24)).count()

        return context


def _normalize_url_path_to_prefix(url_path: str) -> str:
    raw = (url_path or "").strip()
    raw = raw.split("?", 1)[0].split("#", 1)[0]
    raw = raw.strip("/")
    if not raw:
        return "home"

    raw = raw.replace("/", "__")
    raw = re.sub(r"[^0-9A-Za-zА-Яа-я_-]+", "_", raw)
    raw = re.sub(r"_{3,}", "__", raw).strip("_")
    return raw or "home"


@require_POST
def save_page_screenshot(request):
    if "image" not in request.FILES or "url_path" not in request.POST:
        return JsonResponse({"ok": False, "error": "Missing required fields: image, url_path"}, status=400)

    image = request.FILES["image"]
    url_path = request.POST.get("url_path", "")
    prefix = _normalize_url_path_to_prefix(url_path)

    timestamp = timezone.localtime(timezone.now()).strftime("%Y%m%d_%H%M%S")
    filename = f"{prefix}_{timestamp}.png"

    target_dir = Path(settings.MEDIA_ROOT) / "auto_screenshots"
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / filename

    with target_path.open("wb") as out:
        for chunk in image.chunks():
            out.write(chunk)

    return JsonResponse({"ok": True, "filename": filename, "url_path": url_path})


@require_http_methods(["GET", "POST"])
def login_view(request):
    error = ""
    next_url = request.GET.get("next") or request.POST.get("next") or "/"

    if request.method == "POST":
        identifier = (request.POST.get("identifier") or "").strip()
        password = request.POST.get("password") or ""

        user = authenticate(request, username=identifier, password=password)
        if user is None and identifier:
            candidate = DjangoUser.objects.filter(email__iexact=identifier).only("username").first()
            if candidate:
                user = authenticate(request, username=candidate.username, password=password)

        if user is not None:
            login(request, user)
            return redirect(next_url)

        error = "Неверный логин или пароль."

    context = {
        "page_key": "auth_login",
        "title": "Вход в систему",
        "eyebrow": "Спортфитнес CRM",
        "db_tables": "",
        "page_type": "marketing",
        "global_menu": GLOBAL_MENU,
        "role_menus": ROLE_MENUS,
        "current_role": "client",
        "error": error,
        "next": next_url,
    }
    return render(request, "pages/auth_login.html", context)
