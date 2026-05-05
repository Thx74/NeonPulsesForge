import csv
import json
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.views import redirect_to_login
from django.db.utils import OperationalError, ProgrammingError
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic import TemplateView
from django.db.models import Count, Prefetch, Q, Sum
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.decorators.http import require_http_methods

from crm.models import (
    Attendance,
    AttendanceStatus,
    AuditAction,
    AuditEntity,
    AuditEvent,
    AuditResult,
    Booking,
    BookingStatus,
    Branch,
    Client,
    ClientStatus,
    Interaction,
    InteractionChannel,
    InteractionKind,
    InteractionStatus,
    Lead,
    Membership,
    MLResult,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Plan,
    Role,
    Room,
    ScheduleSlot,
    ScheduleSlotStatus,
    Task,
    User,
)
from .forms import (
    AttendanceForm,
    BookingForm,
    ClientForm,
    ClientProfileForm,
    InteractionForm,
    MembershipRenewalForm,
    MembershipSaleForm,
    PaymentCreateForm,
    ScheduleSlotForm,
    TrainerProfileForm,
    TrainerAttendanceForm,
    TrainerTaskForm,
    UserCreateForm,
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
        {'url': '/trainer/profile', 'label': 'Профиль', 'icon': '◈'},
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

PUBLIC_PAGE_KEYS = {"landing", "demo"}

ROLE_ACCESS = {
    "client": {"client"},
    "staff": {"staff", "manager", "admin"},
    "trainer": {"trainer", "manager", "admin"},
    "manager": {"manager", "admin"},
    "admin": {"admin"},
}

ML_FEATURE_LABELS = {
    "days_since_joined": "Дней с момента вступления",
    "days_since_last_attendance": "Дней с последнего посещения",
    "attendances_7d": "Посещений за 7 дней",
    "attendances_30d": "Посещений за 30 дней",
    "attendances_90d": "Посещений за 90 дней",
    "attendance_trend_30_vs_prev_30": "Тренд посещений 30 к предыдущим 30 дням",
    "bookings_30d": "Бронирований за 30 дней",
    "cancel_rate_90d": "Доля отмен за 90 дней",
    "no_show_rate_90d": "Доля неявок за 90 дней",
    "payments_90d_count": "Платежей за 90 дней",
    "payments_90d_sum": "Сумма платежей за 90 дней",
    "days_since_last_payment": "Дней с последнего платежа",
    "memberships_total": "Всего абонементов",
    "days_to_membership_end": "Дней до окончания абонемента",
    "membership_auto_renew": "Автопродление абонемента",
    "active_freeze_now": "Активная заморозка сейчас",
    "interactions_30d": "Взаимодействий за 30 дней",
    "retention_interactions_30d": "Retention-взаимодействий за 30 дней",
    "branch": "Филиал",
    "client_status": "Статус клиента",
}

ML_CATEGORY_VALUE_LABELS = {
    "client_status": {
        "active": "активный",
        "expired": "истекший",
        "freeze": "заморожен",
        "prospect": "потенциальный",
    },
}

ML_RISK_BAND_LABELS = {
    "low": "низкий",
    "medium": "средний",
    "high": "высокий",
}


def _membership_prefetch():
    return Prefetch("attendances", queryset=Attendance.objects.select_related("status_ref"))


def _count_memberships_by_status(status_code: str) -> int:
    memberships = Membership.objects.prefetch_related("freezes", _membership_prefetch())
    return sum(1 for membership in memberships if membership.status_code == status_code)


def _first_membership_by_status(memberships, status_code: str):
    for membership in memberships:
        if membership.status_code == status_code:
            return membership
    return None


def _parse_ml_payload(raw_json: str) -> dict:
    if not raw_json:
        return {}
    try:
        payload = json.loads(raw_json)
    except (TypeError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _normalize_ml_feature_name(feature_name: str) -> tuple[str, str]:
    if feature_name.startswith("num__"):
        return feature_name[5:], "numeric"
    if feature_name.startswith("cat__"):
        raw_name = feature_name[5:]
        for base_name in sorted(ML_FEATURE_LABELS.keys(), key=len, reverse=True):
            prefix = f"{base_name}_"
            if raw_name.startswith(prefix):
                return base_name, raw_name[len(prefix):]
        return raw_name, "categorical"
    return feature_name, "raw"


def _format_ml_snapshot_value(value) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, bool):
        return "да" if value else "нет"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return str(value)


def _build_ml_factor_metadata(feature_name: str, contribution, features_snapshot: dict) -> dict:
    base_name, variant = _normalize_ml_feature_name(feature_name)
    feature_label = ML_FEATURE_LABELS.get(base_name, base_name or "Фактор")
    value_label = ""

    if variant not in {"numeric", "raw", "categorical"} and base_name:
        category_label = ML_CATEGORY_VALUE_LABELS.get(base_name, {}).get(variant, variant)
        feature_label = f"{feature_label}: {category_label}"
        snapshot_value = features_snapshot.get(base_name)
        if snapshot_value not in (None, ""):
            value_label = _format_ml_snapshot_value(snapshot_value)
    else:
        snapshot_value = features_snapshot.get(base_name)
        if snapshot_value not in (None, ""):
            value_label = _format_ml_snapshot_value(snapshot_value)

    contribution_value = Decimal(str(contribution or 0))
    if contribution_value > 0:
        impact_label = "Повышает риск"
    elif contribution_value < 0:
        impact_label = "Снижает риск"
    else:
        impact_label = "Нейтральное влияние"

    strength_label = "слабо"
    abs_contribution = abs(contribution_value)
    if abs_contribution >= Decimal("10"):
        strength_label = "очень сильно"
    elif abs_contribution >= Decimal("5"):
        strength_label = "сильно"
    elif abs_contribution >= Decimal("2"):
        strength_label = "заметно"

    return {
        "feature_label": feature_label,
        "value_label": value_label,
        "impact_label": impact_label,
        "strength_label": strength_label,
        "contribution_display": f"{contribution_value:.2f}".replace(".", ","),
    }


def _decorate_ml_result(result: MLResult) -> MLResult:
    payload = _parse_ml_payload(result.raw_json)
    result.ml_payload = payload
    result.risk_band = payload.get("risk_band") or (
        "high" if result.churn_score is not None and result.churn_score >= Decimal("0.65")
        else "medium" if result.churn_score is not None and result.churn_score >= Decimal("0.35")
        else "low" if result.churn_score is not None
        else ""
    )
    result.risk_band_label = ML_RISK_BAND_LABELS.get(result.risk_band, result.risk_band or "unknown")
    result.churn_score_percent = (
        int((Decimal(str(result.churn_score)) * 100).quantize(Decimal("1")))
        if result.churn_score is not None
        else None
    )
    features_snapshot = payload.get("features_snapshot") or {}
    top_factors = []
    for factor in payload.get("top_factors") or []:
        if isinstance(factor, dict):
            feature_name = factor.get("feature") or ""
            factor_meta = _build_ml_factor_metadata(feature_name, factor.get("contribution"), features_snapshot)
            factor = {
                **factor,
                **factor_meta,
            }
        top_factors.append(factor)
    result.top_factors = top_factors
    result.features_snapshot = features_snapshot
    result.ml_as_of_date = payload.get("as_of_date") or ""
    return result


def _decorate_ml_results(results):
    return [_decorate_ml_result(result) for result in results]


def _build_revenue_chart(now, days: int = 7) -> dict:
    chart_days = max(int(days or 0), 2)
    end_date = timezone.localdate(now)
    start_date = end_date - timezone.timedelta(days=chart_days - 1)
    dates = [start_date + timezone.timedelta(days=index) for index in range(chart_days)]
    revenue_by_day = {day: Decimal("0") for day in dates}

    payments = Payment.objects.filter(paid_at__date__gte=start_date, paid_at__date__lte=end_date).only("paid_at", "amount")
    for payment in payments:
        paid_at = timezone.localtime(payment.paid_at) if timezone.is_aware(payment.paid_at) else payment.paid_at
        paid_on = paid_at.date()
        if paid_on in revenue_by_day:
            revenue_by_day[paid_on] += payment.amount or Decimal("0")

    left = 24.0
    right = 396.0
    top = 28.0
    bottom = 172.0
    usable_width = right - left
    usable_height = bottom - top
    max_amount = max(revenue_by_day.values()) if revenue_by_day else Decimal("0")
    divisor = float(max_amount) if max_amount > 0 else 1.0
    step_x = usable_width / (chart_days - 1)
    weekday_labels = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]

    points = []
    for index, day in enumerate(dates):
        value = revenue_by_day[day]
        x = left + (step_x * index)
        ratio = float(value) / divisor if max_amount > 0 else 0.0
        y = bottom - (ratio * usable_height)
        points.append(
            {
                "date": day,
                "value": value,
                "x": round(x, 1),
                "y": round(y, 1),
                "label": weekday_labels[day.weekday()],
                "tooltip": f"{day.strftime('%d.%m')} · ₽ {value:.2f}",
            }
        )

    line_path = ""
    area_path = ""
    if points:
        line_path = "M " + " L ".join(f"{point['x']} {point['y']}" for point in points)
        area_path = (
            f"{line_path} L {points[-1]['x']} {bottom:.1f} "
            f"L {points[0]['x']} {bottom:.1f} Z"
        )

    total_amount = sum((point["value"] for point in points), Decimal("0"))
    peak_point = max(points, key=lambda point: point["value"]) if points else None
    return {
        "points": points,
        "line_path": line_path,
        "area_path": area_path,
        "total_amount": total_amount,
        "max_amount": max_amount,
        "peak_label": peak_point["label"] if peak_point else "",
        "peak_value": peak_point["value"] if peak_point else Decimal("0"),
        "has_data": any(point["value"] > 0 for point in points),
    }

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
    'trainer_profile': {
        'template_name': 'pages/trainer_profile.html',
        'title': 'Профиль тренера',
        'eyebrow': 'Тренер',
        'db_tables': 'users',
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


def _get_user_role_keys(user) -> set[str]:
    if not getattr(user, "is_authenticated", False):
        return set()
    if getattr(user, "is_superuser", False):
        return set(ROLE_MENUS.keys()) | {"admin"}
    return set(user.user_roles.values_list("role__key", flat=True))


def _get_visible_role_menus(request) -> dict[str, list[dict[str, str]]]:
    if not getattr(request.user, "is_authenticated", False):
        return ROLE_MENUS
    allowed_roles = _get_user_role_keys(request.user)
    return {role: items for role, items in ROLE_MENUS.items() if role in allowed_roles}


def _role_guard(request, required_role: str):
    if not getattr(request.user, "is_authenticated", False):
        return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
    if required_role and not _get_user_role_keys(request.user).intersection(ROLE_ACCESS[required_role]):
        return HttpResponseForbidden("Forbidden")
    return None


def _flash_form_errors(request, form):
    for field, errors in form.errors.items():
        label = form.fields.get(field).label if field in form.fields else field
        for error in errors:
            messages.error(request, f"{label}: {error}")


def _as_local_input(dt):
    if not dt:
        return ""
    return timezone.localtime(dt).strftime("%Y-%m-%dT%H:%M")


def _slot_badge_class(status_code: str) -> str:
    return {
        ScheduleSlot.STATUS_AVAILABLE: "badge--success",
        ScheduleSlot.STATUS_PLANNED: "badge--info",
        ScheduleSlot.STATUS_CANCELED: "badge--danger",
    }.get(status_code, "badge--neutral")


def _task_badge_class(status_code: str) -> str:
    return {
        Task.STATUS_OPEN: "badge--warn",
        Task.STATUS_IN_PROGRESS: "badge--info",
        Task.STATUS_DONE: "badge--success",
        Task.STATUS_CANCELED: "badge--danger",
    }.get(status_code, "badge--neutral")


def _has_role(user, role_key: str) -> bool:
    return role_key in _get_user_role_keys(user)


def _resolve_demo_client(request) -> Client | None:
    base_qs = (
        Client.objects.select_related("branch", "status_ref")
        .exclude(status_ref__code=Client.STATUS_EXPIRED)
        .order_by("id")
    )
    if _has_role(request.user, "client"):
        matched = base_qs.filter(Q(email__iexact=request.user.email) | Q(full_name=request.user.full_name)).first()
        if matched:
            return matched
    client_id = request.GET.get("client_id")
    if client_id and client_id.isdigit():
        selected = base_qs.filter(id=int(client_id)).first()
        if selected:
            return selected
    return base_qs.first()


def _resolve_role_user(request, role_key: str) -> User | None:
    if _has_role(request.user, role_key):
        return request.user
    return (
        User.objects.filter(is_active=True, user_roles__role__key=role_key)
        .select_related("branch")
        .distinct()
        .order_by("id")
        .first()
    )


def _lookup(model, code: str):
    return model.objects.get(code=code)


def _log_audit_event(*, actor: User | None, action_code: str, entity_code: str, result_code: str, payload: str):
    AuditEvent.objects.create(
        actor_user=actor,
        action_ref=_lookup(AuditAction, action_code),
        entity_ref=_lookup(AuditEntity, entity_code),
        result_ref=_lookup(AuditResult, result_code),
        payload=payload,
    )


def _csv_response(filename: str, headers: list[str], rows: list[list[object]]) -> HttpResponse:
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(headers)
    writer.writerows(rows)
    return response


def _manager_report_rows(*, now, month_value: str, group_by: str, branch: Branch | None, search_query: str):
    if month_value:
        year, month = [int(part) for part in month_value.split("-")]
        period_start = timezone.make_aware(datetime(year, month, 1))
    else:
        month_value = now.strftime("%Y-%m")
        period_start = timezone.make_aware(datetime(now.year, now.month, 1))
    next_month = (period_start + timezone.timedelta(days=32)).replace(day=1)

    payments_qs = Payment.objects.filter(paid_at__gte=period_start, paid_at__lt=next_month)
    memberships_qs = Membership.objects.filter(created_at__gte=period_start, created_at__lt=next_month)
    attendances_qs = Attendance.objects.filter(visited_at__gte=period_start, visited_at__lt=next_month)
    bookings_qs = Booking.objects.filter(booked_at__gte=period_start, booked_at__lt=next_month)
    if branch:
        payments_qs = payments_qs.filter(branch=branch)
        memberships_qs = memberships_qs.filter(branch=branch)
        attendances_qs = attendances_qs.filter(slot__branch=branch)
        bookings_qs = bookings_qs.filter(slot__branch=branch)
    payment_field = {"day": "paid_at", "week": "paid_at__date", "month": "paid_at__date"}[group_by]
    attendance_field = {"day": "visited_at", "week": "visited_at__date", "month": "visited_at__date"}[group_by]
    booking_field = {"day": "booked_at", "week": "booked_at__date", "month": "booked_at__date"}[group_by]
    membership_field = {"day": "created_at", "week": "created_at__date", "month": "created_at__date"}[group_by]

    def bucket_label(date_value):
        if group_by == "day":
            return date_value.strftime("%d.%m.%Y")
        if group_by == "week":
            start = date_value - timezone.timedelta(days=date_value.weekday())
            end = start + timezone.timedelta(days=6)
            return f"{start.strftime('%d.%m')} - {end.strftime('%d.%m')}"
        return date_value.strftime("%m.%Y")

    def aggregate_bucket(queryset, dt_field, amount=False):
        buckets = {}
        for item in queryset.values_list(dt_field, "amount" if amount else "id"):
            raw_date = item[0]
            if raw_date is None:
                continue
            date_value = raw_date if hasattr(raw_date, "weekday") else raw_date.date()
            if group_by == "week":
                key = date_value - timezone.timedelta(days=date_value.weekday())
            elif group_by == "month":
                key = date_value.replace(day=1)
            else:
                key = date_value
            buckets.setdefault(key, 0)
            buckets[key] += item[1] if amount else 1
        return buckets

    payments_by_bucket = aggregate_bucket(payments_qs, payment_field, amount=True)
    memberships_by_bucket = aggregate_bucket(memberships_qs, membership_field)
    attendances_by_bucket = aggregate_bucket(attendances_qs, attendance_field)
    bookings_by_bucket = aggregate_bucket(bookings_qs, booking_field)
    all_keys = sorted(
        set(payments_by_bucket) | set(memberships_by_bucket) | set(attendances_by_bucket) | set(bookings_by_bucket)
    )
    rows = [
        {
            "bucket": key,
            "label": bucket_label(key),
            "payments_amount": payments_by_bucket.get(key, 0) or 0,
            "memberships_count": memberships_by_bucket.get(key, 0),
            "attendances_count": attendances_by_bucket.get(key, 0),
            "bookings_count": bookings_by_bucket.get(key, 0),
        }
        for key in all_keys
    ]
    if search_query:
        search_lower = search_query.lower()
        rows = [row for row in rows if search_lower in row["label"].lower()]
    return month_value, rows


class PulseForgePageView(TemplateView):
    page_key = None

    def get_template_names(self):
        return [PAGES[self.page_key]['template_name']]

    def dispatch(self, request, *args, **kwargs):
        page = PAGES[self.page_key]
        required_role = page.get("role")

        if self.page_key not in PUBLIC_PAGE_KEYS and not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)

        if required_role:
            user_roles = _get_user_role_keys(request.user)
            if not user_roles.intersection(ROLE_ACCESS[required_role]):
                return HttpResponseForbidden("Forbidden")

        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        page = PAGES[self.page_key]
        context.update(page)
        context['page_key'] = self.page_key
        context['global_menu'] = GLOBAL_MENU
        context['role_menus'] = _get_visible_role_menus(self.request)
        context['current_role'] = page.get('role', 'client')
        context['db_error'] = ""
        context["user_role_keys"] = _get_user_role_keys(self.request.user)

        now = timezone.now()

        try:
            # Demo selection (no auth):
            # - current_client: first active client or ?client_id=
            # - current_* user: first active user by role
            current_client = _resolve_demo_client(self.request)
            context["current_client"] = current_client

            current_trainer = _resolve_role_user(self.request, "trainer")
            current_staff = _resolve_role_user(self.request, "staff")
            current_manager = _resolve_role_user(self.request, "manager")
            current_admin = _resolve_role_user(self.request, "admin")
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
                    "active_memberships": _count_memberships_by_status(Membership.STATUS_ACTIVE),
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
                    .prefetch_related("freezes", _membership_prefetch())
                    .order_by("-starts_on")
                )
                memberships = list(context["memberships"])
                context["memberships"] = memberships
                context["current_membership"] = _first_membership_by_status(memberships, Membership.STATUS_ACTIVE) or (
                    memberships[0] if memberships else None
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
                ml_results = list(
                    MLResult.objects.filter(client=current_client)
                    .select_related("model", "recommendation_plan", "client")
                    .order_by("-created_at")[:10]
                )
                context["ml_results"] = _decorate_ml_results(ml_results)
                context["latest_churn_result"] = next(
                    (result for result in context["ml_results"] if result.churn_score is not None),
                    None,
                )
                context["profile_form"] = ClientProfileForm(instance=current_client)

            elif self.page_key == "client_memberships" and current_client:
                # models: Membership, Plan, Freeze, Payment
                # optimization:
                #   memberships.select_related('plan','branch','manager').prefetch_related('freezes')
                #   payments.select_related('membership','branch').filter(client=current_client)
                context["memberships"] = (
                    Membership.objects.filter(client=current_client)
                    .select_related("plan", "branch", "manager")
                    .prefetch_related("freezes", _membership_prefetch())
                    .order_by("-starts_on")
                )
                memberships = list(context["memberships"])
                context["memberships"] = memberships
                context["current_membership"] = _first_membership_by_status(memberships, Membership.STATUS_ACTIVE) or (
                    memberships[0] if memberships else None
                )
                context["plans"] = Plan.objects.filter(is_active=True).order_by("name")
                context["payment_methods"] = PaymentMethod.objects.order_by("label")
                context["payments"] = (
                    Payment.objects.select_related("membership", "branch")
                    .filter(client=current_client)
                    .order_by("-paid_at")[:20]
                )
                current_price = context["current_membership"].plan.price if context["current_membership"] else ""
                context["renewal_form"] = MembershipRenewalForm(
                    initial={"starts_on": timezone.localdate().isoformat(), "amount": current_price}
                )
                context["renewal_defaults"] = {"starts_on": timezone.localdate().isoformat(), "amount": current_price}

            elif self.page_key == "client_schedule" and current_client:
                # models: ScheduleSlot, Room, User(trainer), Booking
                # optimization:
                #   schedule_slots.select_related('branch','room','trainer')
                #   bookings.select_related('slot','client').filter(client=current_client)
                start = now
                end = now + timezone.timedelta(days=7)
                search_query = (self.request.GET.get("q") or "").strip()
                slot_status = (self.request.GET.get("status") or "").strip()
                schedule_slots = (
                    ScheduleSlot.objects.filter(branch=current_client.branch, starts_at__gte=start, starts_at__lt=end)
                    .select_related("branch", "room", "trainer")
                    .order_by("starts_at")
                )
                if search_query:
                    schedule_slots = schedule_slots.filter(
                        Q(title__icontains=search_query) | Q(room__name__icontains=search_query) | Q(trainer__full_name__icontains=search_query)
                    )
                if slot_status:
                    schedule_slots = schedule_slots.filter(status_ref__code=slot_status)
                context["schedule_slots"] = schedule_slots[:120]
                client_bookings = (
                    Booking.objects.select_related("slot", "client")
                    .filter(client=current_client, slot__in=context["schedule_slots"])
                )
                context["booked_slot_ids"] = set(client_bookings.values_list("slot_id", flat=True))
                context["slot_statuses"] = ScheduleSlotStatus.objects.order_by("label")
                context["schedule_window_label"] = f"{start.date().strftime('%d.%m')} - {end.date().strftime('%d.%m')}"

            elif self.page_key == "client_bookings" and current_client:
                # models: Booking
                # optimization:
                #   Booking.objects.select_related('client','slot__room','slot__trainer','slot__branch','created_by')
                search_query = (self.request.GET.get("q") or "").strip()
                bookings_qs = (
                    Booking.objects.filter(client=current_client)
                    .select_related("client", "slot__room", "slot__trainer", "slot__branch", "created_by", "membership")
                    .order_by("-slot__starts_at")
                )
                if search_query:
                    bookings_qs = bookings_qs.filter(
                        Q(slot__title__icontains=search_query)
                        | Q(slot__trainer__full_name__icontains=search_query)
                        | Q(status_ref__label__icontains=search_query)
                    )
                context["bookings"] = bookings_qs[:200]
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
                context["attendance_export_url"] = "/client/attendances/export"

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
                context["payment_methods"] = PaymentMethod.objects.order_by("label")
                context["payment_form"] = PaymentCreateForm(client=current_client)
                context["payment_memberships"] = Membership.objects.filter(client=current_client).select_related("plan").order_by("-created_at")

            elif self.page_key == "staff_clients":
                # models: Client, Branch
                # optimization: Client.objects.select_related('branch')
                search_query = (self.request.GET.get("q") or "").strip()
                qs = Client.objects.select_related("branch", "status_ref").order_by("full_name")
                if selected_branch:
                    qs = qs.filter(branch=selected_branch)
                if search_query:
                    qs = qs.filter(Q(full_name__icontains=search_query) | Q(phone__icontains=search_query) | Q(email__icontains=search_query))
                context["clients"] = qs[:200]
                context["branches"] = Branch.objects.order_by("name")
                context["client_statuses"] = ClientStatus.objects.order_by("label")
                edit_client_id = self.request.GET.get("edit_client_id")
                context["editing_client"] = Client.objects.filter(id=edit_client_id).select_related("branch", "status_ref").first() if edit_client_id and edit_client_id.isdigit() else None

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
                context["payment_methods"] = PaymentMethod.objects.order_by("label")
                context["sales_clients"] = Client.objects.select_related("branch").order_by("full_name")[:200]
                context["sale_form_defaults"] = {"starts_on": timezone.localdate().isoformat()}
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
                context["slot_statuses"] = ScheduleSlotStatus.objects.order_by("label")
                context["slot_form_defaults"] = {
                    "starts_at": _as_local_input(now.replace(minute=0, second=0, microsecond=0) + timezone.timedelta(hours=1)),
                    "ends_at": _as_local_input(now.replace(minute=0, second=0, microsecond=0) + timezone.timedelta(hours=2)),
                }

            elif self.page_key == "staff_bookings":
                # models: Booking, Client, ScheduleSlot
                # optimization: Booking.objects.select_related('client','slot__branch','slot__room','slot__trainer','created_by')
                start = now - timezone.timedelta(days=1)
                end = now + timezone.timedelta(days=1)
                search_query = (self.request.GET.get("q") or "").strip()
                qs = (
                    Booking.objects.select_related("client", "slot__branch", "slot__room", "slot__trainer", "created_by", "membership")
                    .filter(slot__starts_at__gte=start, slot__starts_at__lt=end)
                    .order_by("-booked_at")
                )
                if selected_branch:
                    qs = qs.filter(slot__branch=selected_branch)
                if search_query:
                    qs = qs.filter(Q(client__full_name__icontains=search_query) | Q(slot__title__icontains=search_query) | Q(status_ref__label__icontains=search_query))
                context["bookings"] = qs[:200]
                context["booking_statuses"] = BookingStatus.objects.order_by("label")
                context["booking_clients"] = Client.objects.select_related("branch").order_by("full_name")[:100]
                context["booking_slots"] = ScheduleSlot.objects.select_related("branch").order_by("starts_at")[:100]
                context["booking_memberships"] = Membership.objects.select_related("client", "plan").order_by("-created_at")[:100]

            elif self.page_key == "staff_attendances":
                # models: Attendance
                # optimization: Attendance.objects.select_related('client','slot__branch','slot__room','slot__trainer','booking','membership','marked_by')
                start = now - timezone.timedelta(days=7)
                end = now + timezone.timedelta(days=1)
                search_query = (self.request.GET.get("q") or "").strip()
                qs = (
                    Attendance.objects.select_related(
                        "client", "slot__branch", "slot__room", "slot__trainer", "booking", "membership", "marked_by"
                    )
                    .filter(visited_at__gte=start, visited_at__lt=end)
                    .order_by("-visited_at")
                )
                if selected_branch:
                    qs = qs.filter(slot__branch=selected_branch)
                if search_query:
                    qs = qs.filter(Q(client__full_name__icontains=search_query) | Q(slot__title__icontains=search_query) | Q(status_ref__label__icontains=search_query))
                context["attendances"] = qs[:200]
                sliced = list(context["attendances"])
                context["staff_attendance_stats"] = {
                    "no_show": sum(1 for a in sliced if a.status == Attendance.STATUS_NO_SHOW),
                    "counted": sum(1 for a in sliced if a.status in {Attendance.STATUS_COUNTED, Attendance.STATUS_COMPLETED}),
                }
                context["attendance_statuses"] = AttendanceStatus.objects.order_by("label")
                context["attendance_clients"] = Client.objects.order_by("full_name")[:100]
                context["attendance_bookings"] = Booking.objects.select_related("client", "slot").order_by("-booked_at")[:100]
                context["attendance_memberships"] = Membership.objects.select_related("client", "plan").order_by("-created_at")[:100]
                context["attendance_slots"] = ScheduleSlot.objects.order_by("-starts_at")[:100]
                context["attendance_defaults"] = {"visited_at": _as_local_input(now)}

            elif self.page_key == "staff_crm":
                # models: Interaction, Lead, Client, User
                # optimization:
                #   Interaction.objects.select_related('user','lead','client')
                #   Lead.objects.select_related('branch','manager','client')
                start = now - timezone.timedelta(days=14)
                risk_filter = (self.request.GET.get("risk") or "").strip()
                interactions_qs = (
                    Interaction.objects.select_related("user", "lead", "client")
                    .filter(occurred_at__gte=start)
                    .order_by("-occurred_at")
                )
                leads_qs = Lead.objects.select_related("branch", "manager", "client").order_by("-created_at")
                high_churn_qs = (
                    MLResult.objects.select_related("client", "model", "recommendation_plan")
                    .filter(churn_score__gte=Decimal("0.65"))
                    .exclude(client__isnull=True)
                    .order_by("-churn_score", "-created_at")
                )
                if selected_branch:
                    interactions_qs = interactions_qs.filter(branch=selected_branch)
                    leads_qs = leads_qs.filter(branch=selected_branch)
                    high_churn_qs = high_churn_qs.filter(client__branch=selected_branch)
                high_churn_clients = _decorate_ml_results(list(high_churn_qs[:20]))
                high_risk_client_ids = {result.client_id for result in high_churn_clients}
                if risk_filter == "high":
                    interactions_qs = interactions_qs.filter(client_id__in=high_risk_client_ids)
                context["interactions"] = interactions_qs[:40]
                context["leads"] = leads_qs[:10]
                context["crm_clients"] = (
                    Client.objects.filter(branch=selected_branch).order_by("full_name")[:100]
                    if selected_branch
                    else Client.objects.order_by("full_name")[:100]
                )
                context["risk_filter"] = risk_filter
                context["high_churn_clients"] = high_churn_clients
                context["interaction_kinds"] = InteractionKind.objects.order_by("label")
                context["interaction_channels"] = InteractionChannel.objects.order_by("label")
                context["interaction_statuses"] = InteractionStatus.objects.order_by("label")
                context["crm_defaults"] = {"occurred_at": _as_local_input(now)}

            elif self.page_key == "trainer_profile" and current_trainer:
                context["trainer_profile_form"] = TrainerProfileForm(instance=current_trainer)

            elif self.page_key == "trainer_schedule" and current_trainer:
                # models: ScheduleSlot
                # optimization: ScheduleSlot.objects.select_related('branch','room','trainer').filter(trainer=current_trainer)
                start = now
                end = now + timezone.timedelta(days=7)
                schedule_slots = list(
                    ScheduleSlot.objects.select_related("branch", "room", "trainer")
                    .select_related("status_ref")
                    .annotate(booking_count=Count("bookings"))
                    .filter(trainer=current_trainer, starts_at__gte=start, starts_at__lt=end)
                    .order_by("starts_at")
                )
                schedule_days = []
                slots_today = 0
                booked_clients_total = 0
                for slot in schedule_slots:
                    slot.local_starts_at = timezone.localtime(slot.starts_at)
                    slot.local_ends_at = timezone.localtime(slot.ends_at)
                    slot.badge_class = _slot_badge_class(slot.status)
                    booked_clients_total += slot.booking_count or 0
                    if slot.local_starts_at.date() == timezone.localdate(now):
                        slots_today += 1
                    if not schedule_days or schedule_days[-1]["date"] != slot.local_starts_at.date():
                        schedule_days.append(
                            {
                                "date": slot.local_starts_at.date(),
                                "weekday": slot.local_starts_at.strftime("%A"),
                                "slots": [],
                            }
                        )
                    schedule_days[-1]["slots"].append(slot)
                context["schedule_slots"] = schedule_slots
                context["schedule_days"] = schedule_days
                context["trainer_schedule_stats"] = {
                    "slots_total": len(schedule_slots),
                    "slots_today": slots_today,
                    "booked_clients_total": booked_clients_total,
                }
                trainer_focus_tasks = list(
                    Task.objects.select_related("assignee", "author", "client", "lead")
                    .filter(assignee=current_trainer)
                    .order_by("due_at", "-created_at")[:5]
                )
                for task in trainer_focus_tasks:
                    task.local_due_at = timezone.localtime(task.due_at) if task.due_at else None
                    task.badge_class = _task_badge_class(task.status)
                context["trainer_focus_tasks"] = trainer_focus_tasks
                context["trainer_open_tasks_count"] = Task.objects.filter(
                    assignee=current_trainer,
                    status_ref__code__in=[Task.STATUS_OPEN, Task.STATUS_IN_PROGRESS],
                ).count()
                context["trainer_task_form"] = TrainerTaskForm(trainer=current_trainer)
                trainer_client_ids = Booking.objects.filter(slot__trainer=current_trainer).values_list("client_id", flat=True).distinct()
                context["trainer_task_clients"] = Client.objects.filter(id__in=trainer_client_ids).order_by("full_name")[:120]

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
                trainer_bookings = (
                    Booking.objects.select_related("client", "slot", "membership__plan")
                    .filter(slot__trainer=current_trainer)
                    .order_by("-booked_at")
                )
                context["trainer_attendance_bookings"] = trainer_bookings[:120]
                context["trainer_attendance_statuses"] = AttendanceStatus.objects.order_by("label")
                context["trainer_attendance_defaults"] = {"visited_at": _as_local_input(now)}

            elif self.page_key == "manager_kpis":
                # models: Lead, Payment, Attendance, Booking, Membership, MLResult
                # optimization:
                #   aggregates via aggregate/annotate
                #   MLResult.objects.select_related('client','model','recommendation_plan').order_by('-churn_score')[:10]
                start_7d = now - timezone.timedelta(days=7)
                revenue_chart = _build_revenue_chart(now=now, days=7)
                context["kpis"] = {
                    "active_memberships": _count_memberships_by_status(Membership.STATUS_ACTIVE),
                    "bookings_today": Booking.objects.filter(slot__starts_at__date=now.date()).count(),
                    "attendances_today": Attendance.objects.filter(visited_at__date=now.date()).count(),
                    "payments_7d_amount": Payment.objects.filter(paid_at__gte=start_7d).aggregate(total=Sum("amount"))["total"] or 0,
                }
                context["revenue_chart"] = revenue_chart
                context["attention_points"] = [
                {"metric": "Продления", "value": "68%", "trend": "up", "comment": "Сильные upsell сценарии на ресепшн."},
                {"metric": "No-show", "value": "4.8%", "trend": "watch", "comment": "Нужны SMS-reminders на вечерние слоты."},
                {"metric": "PT attach rate", "value": "12%", "trend": "stable", "comment": "Есть потенциал у премиального сегмента."},
                ]
                high_churn_clients = list(
                    MLResult.objects.select_related("client", "model", "recommendation_plan")
                    .exclude(churn_score__isnull=True)
                    .filter(churn_score__gte=Decimal("0.65"))
                    .order_by("-churn_score")[:10]
                )
                context["high_churn_clients"] = _decorate_ml_results(high_churn_clients)
                context["kpi_export_url"] = "/manager/kpis/export"

            elif self.page_key == "manager_reports":
                # models: Payment, Lead, Attendance, Membership
                # optimization: select_related on client/branch + aggregates
                month_value = (self.request.GET.get("month") or "").strip()
                search_query = (self.request.GET.get("q") or "").strip()
                group_by = (self.request.GET.get("group_by") or "day").strip()
                if group_by not in {"day", "week", "month"}:
                    group_by = "day"
                if month_value:
                    year, month = [int(part) for part in month_value.split("-")]
                    start = timezone.make_aware(datetime(year, month, 1))
                else:
                    month_value = now.strftime("%Y-%m")
                    start = timezone.make_aware(datetime(now.year, now.month, 1))
                payments_qs = Payment.objects.select_related("client", "branch").filter(paid_at__gte=start).order_by("-paid_at")
                leads_qs = Lead.objects.select_related("branch", "manager", "client").filter(created_at__gte=start).order_by("-created_at")
                attendances_qs = Attendance.objects.select_related("client", "slot__branch").filter(visited_at__gte=start).order_by("-visited_at")
                if selected_branch:
                    payments_qs = payments_qs.filter(branch=selected_branch)
                    leads_qs = leads_qs.filter(branch=selected_branch)
                    attendances_qs = attendances_qs.filter(slot__branch=selected_branch)
                if search_query:
                    payments_qs = payments_qs.filter(Q(client__full_name__icontains=search_query) | Q(comment__icontains=search_query))
                    leads_qs = leads_qs.filter(Q(full_name__icontains=search_query) | Q(email__icontains=search_query))
                    attendances_qs = attendances_qs.filter(Q(client__full_name__icontains=search_query) | Q(slot__title__icontains=search_query))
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
                month_value, report_rows = _manager_report_rows(
                    now=now,
                    month_value=month_value,
                    group_by=group_by,
                    branch=selected_branch,
                    search_query=search_query,
                )
                context["report_rows"] = report_rows
                context["report_month"] = month_value
                context["report_group_by"] = group_by
                context["report_export_url"] = "/manager/reports/export"

            elif self.page_key == "admin_users":
                # models: User, Branch, Role, UserRole
                # optimization: User.objects.select_related('branch').prefetch_related('user_roles__role')
                context["users"] = User.objects.select_related("branch").prefetch_related("user_roles__role").order_by("full_name")[:200]
                context["roles"] = Role.objects.order_by("key")
                context["branches"] = Branch.objects.order_by("name")

            elif self.page_key == "admin_audit":
                # models: AuditEvent
                # optimization: AuditEvent.objects.select_related('actor_user')
                user_query = (self.request.GET.get("user") or "").strip()
                entity_query = (self.request.GET.get("entity") or "").strip()
                action_query = (self.request.GET.get("action") or "").strip()
                result_query = (self.request.GET.get("result") or "").strip()
                date_query = (self.request.GET.get("date") or "").strip()
                search_query = (self.request.GET.get("q") or "").strip()
                audit_qs = AuditEvent.objects.select_related("actor_user", "action_ref", "entity_ref", "result_ref").order_by("-created_at")
                if user_query:
                    audit_qs = audit_qs.filter(actor_user__email__icontains=user_query)
                if entity_query:
                    audit_qs = audit_qs.filter(entity_ref__code=entity_query)
                if action_query:
                    audit_qs = audit_qs.filter(action_ref__code=action_query)
                if result_query:
                    audit_qs = audit_qs.filter(result_ref__code=result_query)
                if date_query:
                    audit_qs = audit_qs.filter(created_at__date=date_query)
                if search_query:
                    audit_qs = audit_qs.filter(Q(payload__icontains=search_query) | Q(entity_ref__label__icontains=search_query))
                context["audit_events"] = audit_qs[:200]
                context["audit_24h_count"] = AuditEvent.objects.filter(created_at__gte=now - timezone.timedelta(hours=24)).count()
                context["audit_actions"] = AuditAction.objects.order_by("label")
                context["audit_entities"] = AuditEntity.objects.order_by("label")
                context["audit_results"] = AuditResult.objects.order_by("label")
        except (OperationalError, ProgrammingError) as exc:
            context["db_error"] = str(exc)
            context.setdefault("branches", [])
            context.setdefault("plans", [])
            context.setdefault("payments", [])
            context.setdefault("bookings", [])
            context.setdefault("attendances", [])
            context.setdefault("users", [])
            context.setdefault("roles", [])
            context.setdefault("schedule_slots", [])
            context.setdefault("interactions", [])
            context.setdefault("leads", [])
            context.setdefault("memberships", [])
            context.setdefault("audit_events", [])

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


@require_http_methods(["POST"])
def save_client_view(request):
    guard = _role_guard(request, "staff")
    if guard:
        return guard
    client_id = request.POST.get("client_id")
    instance = Client.objects.filter(id=client_id).first() if client_id and client_id.isdigit() else None
    form = ClientForm(request.POST, request.FILES, instance=instance)
    if form.is_valid():
        client = form.save()
        messages.success(request, "Клиент обновлен." if instance else "Клиент создан.")
        return redirect(f"/staff/clients?edit_client_id={client.id}")
    _flash_form_errors(request, form)
    return redirect(f"/staff/clients?edit_client_id={client_id}" if client_id else "/staff/clients")


@require_http_methods(["POST"])
def create_slot_view(request):
    guard = _role_guard(request, "staff")
    if guard:
        return guard
    form = ScheduleSlotForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, "Слот создан.")
    else:
        _flash_form_errors(request, form)
    return redirect("/staff/schedule")


@require_http_methods(["POST"])
def create_booking_view(request):
    guard = _role_guard(request, "staff")
    if guard:
        return guard
    form = BookingForm(request.POST)
    if form.is_valid():
        booking = form.save(commit=False)
        booking.booked_at = timezone.now()
        booking.created_by = request.user
        booking.save()
        _log_audit_event(
            actor=request.user,
            action_code="create",
            entity_code="bookings",
            result_code="success",
            payload=f"booking={booking.id};slot={booking.slot_id};client={booking.client_id}",
        )
        messages.success(request, "Бронирование создано.")
    else:
        _flash_form_errors(request, form)
    return redirect("/staff/bookings")


@require_http_methods(["POST"])
def create_attendance_view(request):
    guard = _role_guard(request, "staff")
    if guard:
        return guard
    form = AttendanceForm(request.POST)
    if form.is_valid():
        attendance = form.save(commit=False)
        attendance.marked_by = request.user
        attendance.save()
        _log_audit_event(
            actor=request.user,
            action_code="create",
            entity_code="attendances",
            result_code="success",
            payload=f"attendance={attendance.id};slot={attendance.slot_id or ''}",
        )
        messages.success(request, "Посещение отмечено.")
    else:
        _flash_form_errors(request, form)
    return redirect("/staff/attendances")


@require_http_methods(["POST"])
def create_user_view(request):
    guard = _role_guard(request, "admin")
    if guard:
        return guard
    form = UserCreateForm(request.POST)
    if form.is_valid():
        user = form.save()
        _log_audit_event(
            actor=request.user,
            action_code="create",
            entity_code="users",
            result_code="success",
            payload=f"user={user.email}",
        )
        messages.success(request, f"Пользователь {user.full_name} создан.")
    else:
        _flash_form_errors(request, form)
    return redirect("/admin/users")


@require_http_methods(["POST"])
def save_client_profile_view(request):
    guard = _role_guard(request, "client")
    if guard:
        return guard
    current_client = _resolve_demo_client(request)
    if not current_client:
        messages.error(request, "Клиентский профиль не найден.")
        return redirect("/client/profile")
    form = ClientProfileForm(request.POST, request.FILES, instance=current_client)
    if form.is_valid():
        form.save()
        messages.success(request, "Профиль обновлен.")
    else:
        _flash_form_errors(request, form)
    return redirect("/client/profile")


@require_http_methods(["POST"])
def save_trainer_profile_view(request):
    guard = _role_guard(request, "trainer")
    if guard:
        return guard
    current_trainer = _resolve_role_user(request, "trainer")
    if not current_trainer:
        messages.error(request, "Профиль тренера не найден.")
        return redirect("/trainer/profile")
    form = TrainerProfileForm(request.POST, request.FILES, instance=current_trainer)
    if form.is_valid():
        form.save()
        messages.success(request, "Профиль тренера обновлен.")
    else:
        _flash_form_errors(request, form)
    return redirect("/trainer/profile")


@require_http_methods(["POST"])
def renew_membership_view(request):
    guard = _role_guard(request, "client")
    if guard:
        return guard
    current_client = _resolve_demo_client(request)
    if not current_client:
        messages.error(request, "Клиент не найден.")
        return redirect("/client/memberships")
    form = MembershipRenewalForm(request.POST)
    if form.is_valid():
        membership = form.save(client=current_client, actor=request.user)
        _log_audit_event(
            actor=request.user,
            action_code="create",
            entity_code="memberships",
            result_code="success",
            payload=f"membership={membership.id};client={current_client.id}",
        )
        _log_audit_event(
            actor=request.user,
            action_code="create",
            entity_code="payments",
            result_code="success",
            payload=f"client={current_client.id};membership={membership.id}",
        )
        messages.success(request, "Продление оформлено и оплачено.")
    else:
        _flash_form_errors(request, form)
    return redirect("/client/memberships")


@require_http_methods(["POST"])
def create_client_payment_view(request):
    guard = _role_guard(request, "client")
    if guard:
        return guard
    current_client = _resolve_demo_client(request)
    if not current_client:
        messages.error(request, "Клиент не найден.")
        return redirect("/client/payments")
    form = PaymentCreateForm(request.POST, client=current_client)
    if form.is_valid():
        payment = form.save(client=current_client, actor=request.user)
        _log_audit_event(
            actor=request.user,
            action_code="create",
            entity_code="payments",
            result_code="success",
            payload=f"payment={payment.id};client={current_client.id}",
        )
        messages.success(request, "Платеж создан.")
    else:
        _flash_form_errors(request, form)
    return redirect("/client/payments")


@require_http_methods(["GET"])
def export_client_attendances_view(request):
    guard = _role_guard(request, "client")
    if guard:
        return guard
    current_client = _resolve_demo_client(request)
    rows = []
    if current_client:
        attendances = (
            Attendance.objects.filter(client=current_client)
            .select_related("slot__trainer", "membership__plan", "status_ref")
            .order_by("-visited_at")
        )
        rows = [
            [
                attendance.visited_at.strftime("%Y-%m-%d %H:%M"),
                attendance.slot.title if attendance.slot_id else "",
                attendance.slot.trainer.full_name if attendance.slot_id else "",
                attendance.membership.plan.name if attendance.membership_id else "",
                attendance.status,
            ]
            for attendance in attendances
        ]
    return _csv_response(
        "client_attendances.csv",
        ["visited_at", "slot", "trainer", "membership", "status"],
        rows,
    )


@require_http_methods(["POST"])
def create_sale_view(request):
    guard = _role_guard(request, "staff")
    if guard:
        return guard
    form = MembershipSaleForm(request.POST)
    if form.is_valid():
        membership = form.save(actor=request.user)
        _log_audit_event(
            actor=request.user,
            action_code="create",
            entity_code="memberships",
            result_code="success",
            payload=f"membership={membership.id};client={membership.client_id}",
        )
        _log_audit_event(
            actor=request.user,
            action_code="create",
            entity_code="payments",
            result_code="success",
            payload=f"client={membership.client_id};membership={membership.id}",
        )
        messages.success(request, "Продажа абонемента оформлена.")
    else:
        _flash_form_errors(request, form)
    return redirect("/staff/sales")


@require_http_methods(["POST"])
def create_interaction_view(request):
    guard = _role_guard(request, "staff")
    if guard:
        return guard
    form = InteractionForm(request.POST, branch=request.user.branch)
    if form.is_valid():
        interaction = form.save(actor=request.user)
        _log_audit_event(
            actor=request.user,
            action_code="create",
            entity_code="leads",
            result_code="success",
            payload=f"interaction={interaction.id};lead={interaction.lead_id or ''};client={interaction.client_id or ''}",
        )
        messages.success(request, "CRM-событие сохранено.")
    else:
        _flash_form_errors(request, form)
    return redirect("/staff/crm")


@require_http_methods(["POST"])
def trainer_create_attendance_view(request):
    guard = _role_guard(request, "trainer")
    if guard:
        return guard
    form = TrainerAttendanceForm(request.POST, trainer=request.user)
    if form.is_valid():
        attendance = form.save(commit=False)
        attendance.marked_by = request.user
        attendance.save()
        _log_audit_event(
            actor=request.user,
            action_code="create",
            entity_code="attendances",
            result_code="success",
            payload=f"attendance={attendance.id};slot={attendance.slot_id or ''}",
        )
        messages.success(request, "Посещение отмечено тренером.")
    else:
        _flash_form_errors(request, form)
    return redirect("/trainer/attendances")


@require_http_methods(["POST"])
def trainer_create_task_view(request):
    guard = _role_guard(request, "trainer")
    if guard:
        return guard
    form = TrainerTaskForm(request.POST, trainer=request.user)
    if form.is_valid():
        task = form.save(actor=request.user)
        _log_audit_event(
            actor=request.user,
            action_code="create",
            entity_code="leads",
            result_code="review",
            payload=f"task={task.id};client={task.client_id or ''}",
        )
        messages.success(request, "План дня сохранен.")
    else:
        _flash_form_errors(request, form)
    return redirect("/trainer/schedule")


@require_http_methods(["GET"])
def export_manager_kpis_view(request):
    guard = _role_guard(request, "manager")
    if guard:
        return guard
    now = timezone.now()
    start_7d = now - timezone.timedelta(days=7)
    rows = [
        ["active_memberships", _count_memberships_by_status(Membership.STATUS_ACTIVE), "current"],
        ["bookings_today", Booking.objects.filter(slot__starts_at__date=now.date()).count(), now.date().isoformat()],
        ["attendances_today", Attendance.objects.filter(visited_at__date=now.date()).count(), now.date().isoformat()],
        ["payments_7d_amount", Payment.objects.filter(paid_at__gte=start_7d).aggregate(total=Sum("amount"))["total"] or 0, "7d"],
    ]
    return _csv_response("manager_kpis.csv", ["metric", "value", "period"], rows)


@require_http_methods(["GET"])
def export_manager_reports_view(request):
    guard = _role_guard(request, "manager")
    if guard:
        return guard
    branch = None
    branch_id = request.GET.get("branch_id")
    if branch_id and branch_id.isdigit():
        branch = Branch.objects.filter(id=int(branch_id)).first()
    group_by = (request.GET.get("group_by") or "day").strip()
    if group_by not in {"day", "week", "month"}:
        group_by = "day"
    month_value, report_rows = _manager_report_rows(
        now=timezone.now(),
        month_value=(request.GET.get("month") or "").strip(),
        group_by=group_by,
        branch=branch,
        search_query=(request.GET.get("q") or "").strip(),
    )
    rows = [
        [row["label"], row["payments_amount"], row["memberships_count"], row["attendances_count"], row["bookings_count"]]
        for row in report_rows
    ]
    filename = f"manager_reports_{month_value}_{group_by}.csv"
    return _csv_response(
        filename,
        ["period", "payments_amount", "memberships_count", "attendances_count", "bookings_count"],
        rows,
    )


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
    next_url = request.GET.get("next") or request.POST.get("next") or settings.LOGIN_REDIRECT_URL
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        next_url = settings.LOGIN_REDIRECT_URL

    if request.user.is_authenticated:
        return redirect(next_url)

    if request.method == "POST":
        identifier = (request.POST.get("identifier") or "").strip()
        password = request.POST.get("password") or ""

        user = authenticate(request, username=identifier, password=password)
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
        "role_menus": _get_visible_role_menus(request),
        "current_role": "client",
        "user_role_keys": _get_user_role_keys(request.user),
        "error": error,
        "next": next_url,
    }
    return render(request, "pages/auth_login.html", context)


@require_http_methods(["POST"])
def logout_view(request):
    logout(request)
    return redirect(settings.LOGOUT_REDIRECT_URL)
