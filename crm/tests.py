from __future__ import annotations

import importlib.util
import json
import sys
import types
from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import Client as HttpClient
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from crm.management.commands.seed_ml_history import PROFILE_LIBRARY
from crm.models import (
    Attendance,
    AttendanceStatus,
    Booking,
    BookingStatus,
    Branch,
    Client,
    ClientConsent,
    ClientStatus,
    Freeze,
    FreezeReason,
    Interaction,
    InteractionChannel,
    InteractionKind,
    InteractionStatus,
    Membership,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Plan,
    Role,
    Room,
    ScheduleSlot,
    ScheduleSlotStatus,
    Task,
    MLModel,
    MLResult,
    User,
)
from ml.churn import build_churn_target
from ml.churn.dataset import build_training_dataset, generate_observation_dates
from ml.churn.features import build_client_features, build_feature_frame
from ml.churn.persistence import build_artifact_path, load_artifact, next_model_version, save_artifact
from ml.churn.score import risk_band


DEMO_PASSWORD = "PulseForgeDemo123!"


class SeededApplicationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        out = StringIO()
        call_command("seed_demo", stdout=out)

    def login_as(self, email: str) -> HttpClient:
        client = HttpClient()
        response = client.post("/auth/login", {"identifier": email, "password": DEMO_PASSWORD}, follow=False)
        self.assertEqual(response.status_code, 302)
        return client

    def test_smoke_public_routes(self):
        for route in ["/", "/demo", "/auth/login"]:
            with self.subTest(route=route):
                self.assertEqual(self.client.get(route).status_code, 200)

    def test_smoke_protected_routes_by_role(self):
        route_groups = {
            "client@pulseforge.club": ["/client/profile", "/client/memberships", "/client/schedule", "/client/bookings", "/client/attendances", "/client/payments"],
            "staff@pulseforge.club": ["/staff/clients", "/staff/sales", "/staff/schedule", "/staff/bookings", "/staff/attendances", "/staff/crm"],
            "trainer.marina@pulseforge.club": ["/trainer/profile", "/trainer/schedule", "/trainer/groups", "/trainer/attendances"],
            "manager@pulseforge.club": ["/manager/kpis", "/manager/reports"],
            "admin@pulseforge.club": ["/admin/users", "/admin/audit", "/dj-admin/"],
        }
        for email, routes in route_groups.items():
            scoped_client = self.login_as(email)
            for route in routes:
                with self.subTest(email=email, route=route):
                    self.assertEqual(scoped_client.get(route).status_code, 200)

    def test_anonymous_users_are_redirected_from_protected_routes(self):
        for route in ["/client/profile", "/staff/clients", "/trainer/schedule", "/manager/kpis", "/admin/users"]:
            with self.subTest(route=route):
                response = self.client.get(route)
                self.assertEqual(response.status_code, 302)
                self.assertIn("/auth/login", response.headers["Location"])

    def test_role_restrictions_are_enforced(self):
        client_user = self.login_as("client@pulseforge.club")
        manager_user = self.login_as("manager@pulseforge.club")
        self.assertEqual(client_user.get("/staff/clients").status_code, 403)
        self.assertEqual(client_user.get("/admin/users").status_code, 403)
        self.assertEqual(manager_user.get("/admin/users").status_code, 403)

    def test_login_and_logout_flow(self):
        response = self.client.post("/auth/login", {"identifier": "admin@pulseforge.club", "password": DEMO_PASSWORD}, follow=False)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/demo")

        response = self.client.post("/auth/logout", follow=False)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")

    def test_seed_demo_creates_demo_users_reference_data_and_consents(self):
        self.assertEqual(Role.objects.count(), 5)
        self.assertGreater(User.objects.count(), 0)
        self.assertGreater(ClientStatus.objects.count(), 0)
        self.assertGreater(PaymentMethod.objects.count(), 0)
        self.assertGreater(ClientConsent.objects.count(), 0)
        self.assertEqual(self.login_as("admin@pulseforge.club").get("/dj-admin/").status_code, 200)

    def test_crud_create_and_update_client(self):
        staff = self.login_as("staff@pulseforge.club")
        branch = Branch.objects.first()
        status = ClientStatus.objects.get(code=Client.STATUS_ACTIVE)
        existing = Client.objects.first()

        response = staff.post(
            "/staff/clients/save",
            {
                "client_id": existing.id,
                "full_name": "Клиент Обновлен Тестом",
                "phone": existing.phone,
                "email": existing.email,
                "branch": branch.id,
                "status_ref": status.id,
                "joined_on": "2026-04-01",
                "notes": "updated by test",
            },
            follow=False,
        )
        self.assertEqual(response.status_code, 302)
        existing.refresh_from_db()
        self.assertEqual(existing.full_name, "Клиент Обновлен Тестом")

        before = Client.objects.count()
        staff.post(
            "/staff/clients/save",
            {
                "full_name": "Новый Клиент Из Теста",
                "phone": "+7 999 100-10-10",
                "email": "new.client.test@pulseforge.club",
                "branch": branch.id,
                "status_ref": status.id,
                "joined_on": "2026-04-10",
                "notes": "created by test",
            },
            follow=False,
        )
        self.assertEqual(Client.objects.count(), before + 1)

    def test_crud_create_slot_booking_attendance_and_user(self):
        staff = self.login_as("staff@pulseforge.club")
        admin = self.login_as("admin@pulseforge.club")
        branch = Branch.objects.first()
        trainer = User.objects.filter(user_roles__role__key="trainer").first()
        room = Room.objects.filter(branch=branch).first()
        slot_status = ScheduleSlotStatus.objects.get(code=ScheduleSlot.STATUS_AVAILABLE)
        booking_status = BookingStatus.objects.get(code=Booking.STATUS_BOOKED)
        attendance_status = AttendanceStatus.objects.get(code=Attendance.STATUS_COUNTED)
        role = Role.objects.get(key="staff")
        membership = Membership.objects.select_related("client").first()

        slots_before = ScheduleSlot.objects.count()
        staff.post(
            "/staff/schedule/save",
            {
                "title": "Тестовый слот",
                "trainer": trainer.id,
                "room": room.id,
                "branch": branch.id,
                "starts_at": "2026-04-25T10:00",
                "ends_at": "2026-04-25T11:00",
                "capacity": "12",
                "status_ref": slot_status.id,
            },
            follow=False,
        )
        self.assertEqual(ScheduleSlot.objects.count(), slots_before + 1)
        slot = ScheduleSlot.objects.order_by("-id").first()

        bookings_before = Booking.objects.count()
        staff.post(
            "/staff/bookings/save",
            {
                "client": membership.client_id,
                "slot": slot.id,
                "membership": membership.id,
                "status_ref": booking_status.id,
                "notes": "booking by test",
            },
            follow=False,
        )
        self.assertEqual(Booking.objects.count(), bookings_before + 1)
        booking = Booking.objects.order_by("-id").first()
        self.assertEqual(booking.created_by.email, "staff@pulseforge.club")

        attendances_before = Attendance.objects.count()
        staff.post(
            "/staff/attendances/save",
            {
                "client": booking.client_id,
                "slot": booking.slot_id,
                "booking": booking.id,
                "membership": booking.membership_id,
                "visited_at": "2026-04-25T10:05",
                "status_ref": attendance_status.id,
            },
            follow=False,
        )
        self.assertEqual(Attendance.objects.count(), attendances_before + 1)
        attendance = Attendance.objects.order_by("-id").first()
        self.assertEqual(attendance.marked_by.email, "staff@pulseforge.club")

        users_before = User.objects.count()
        admin.post(
            "/admin/users/save",
            {
                "full_name": "Stage 6 User",
                "email": "stage6.user@pulseforge.club",
                "phone": "+7 999 111-22-33",
                "branch": branch.id,
                "role": role.id,
                "password": "Stage6Pass123",
                "is_active": "on",
            },
            follow=False,
        )
        self.assertEqual(User.objects.count(), users_before + 1)
        self.assertTrue(User.objects.filter(email="stage6.user@pulseforge.club", user_roles__role__key="staff").exists())

    def test_client_self_service_staff_sales_trainer_and_exports(self):
        client_user = self.login_as("client@pulseforge.club")
        staff_user = self.login_as("staff@pulseforge.club")
        trainer_user = self.login_as("trainer.marina@pulseforge.club")
        manager_user = self.login_as("manager@pulseforge.club")

        current_client = Client.objects.exclude(status_ref__code=Client.STATUS_EXPIRED).order_by("id").first()
        plan = Plan.objects.filter(is_active=True).first()
        payment_method = PaymentMethod.objects.first()
        interaction_kind = InteractionKind.objects.first()
        interaction_channel = InteractionChannel.objects.first()
        interaction_status = InteractionStatus.objects.first()
        attendance_status = AttendanceStatus.objects.get(code=Attendance.STATUS_COMPLETED)

        profile_response = client_user.post(
            "/client/profile/save",
            {
                "full_name": "Client Self Service Updated",
                "phone": "+7 900 111-22-33",
                "email": current_client.email,
                "notes": "updated via self service",
            },
            follow=False,
        )
        self.assertEqual(profile_response.status_code, 302)
        current_client.refresh_from_db()
        self.assertEqual(current_client.full_name, "Client Self Service Updated")

        memberships_before = Membership.objects.count()
        payments_before = Payment.objects.count()
        renew_response = client_user.post(
            "/client/memberships/renew",
            {
                "plan": plan.id,
                "starts_on": timezone.localdate().isoformat(),
                "amount": "3490.00",
                "method_ref": payment_method.id,
                "auto_renew": "on",
                "comment": "self renewal",
            },
            follow=False,
        )
        self.assertEqual(renew_response.status_code, 302)
        self.assertEqual(Membership.objects.count(), memberships_before + 1)
        self.assertEqual(Payment.objects.count(), payments_before + 1)

        payment_response = client_user.post(
            "/client/payments/save",
            {
                "membership": "",
                "amount": "990.00",
                "method_ref": payment_method.id,
                "comment": "repeat payment",
            },
            follow=False,
        )
        self.assertEqual(payment_response.status_code, 302)
        self.assertTrue(Payment.objects.filter(client=current_client, amount=Decimal("990.00"), comment="repeat payment").exists())

        export_attendance_response = client_user.get("/client/attendances/export")
        self.assertEqual(export_attendance_response.status_code, 200)
        self.assertEqual(export_attendance_response["Content-Type"], "text/csv; charset=utf-8")

        sale_client = Client.objects.exclude(status_ref__code=Client.STATUS_EXPIRED).order_by("id").last()
        sales_memberships_before = Membership.objects.count()
        sale_response = staff_user.post(
            "/staff/sales/save",
            {
                "client": sale_client.id,
                "plan": plan.id,
                "starts_on": timezone.localdate().isoformat(),
                "amount": "4990.00",
                "method_ref": payment_method.id,
                "comment": "front desk sale",
            },
            follow=False,
        )
        self.assertEqual(sale_response.status_code, 302)
        self.assertEqual(Membership.objects.count(), sales_memberships_before + 1)

        interactions_before = Interaction.objects.count()
        crm_response = staff_user.post(
            "/staff/crm/save",
            {
                "client": sale_client.id,
                "lead": "",
                "kind_ref": interaction_kind.id,
                "channel_ref": interaction_channel.id,
                "status_ref": interaction_status.id,
                "occurred_at": "2026-04-25T12:00",
                "notes": "crm follow-up",
            },
            follow=False,
        )
        self.assertEqual(crm_response.status_code, 302)
        self.assertEqual(Interaction.objects.count(), interactions_before + 1)

        trainer_slot = ScheduleSlot.objects.filter(trainer__email="trainer.marina@pulseforge.club").order_by("starts_at").first()
        trainer_booking = Booking.objects.filter(slot=trainer_slot).select_related("client", "membership").first()
        trainer_attendance_before = Attendance.objects.count()
        trainer_attendance_response = trainer_user.post(
            "/trainer/attendances/save",
            {
                "client": trainer_booking.client_id,
                "slot": trainer_booking.slot_id,
                "booking": trainer_booking.id,
                "membership": trainer_booking.membership_id or "",
                "visited_at": "2026-04-25T12:05",
                "status_ref": attendance_status.id,
                "trainer_note": "good session",
            },
            follow=False,
        )
        self.assertEqual(trainer_attendance_response.status_code, 302)
        self.assertEqual(Attendance.objects.count(), trainer_attendance_before + 1)

        trainer_profile_response = trainer_user.post(
            "/trainer/profile/save",
            {
                "full_name": "Trainer Self Service Updated",
                "phone": "+7 900 222-33-44",
                "email": "trainer.marina@pulseforge.club",
            },
            follow=False,
        )
        self.assertEqual(trainer_profile_response.status_code, 302)
        self.assertTrue(User.objects.filter(email="trainer.marina@pulseforge.club", full_name="Trainer Self Service Updated").exists())

        trainer_client = trainer_booking.client
        tasks_before = Task.objects.count()
        trainer_task_response = trainer_user.post(
            "/trainer/schedule/task",
            {
                "client": trainer_client.id,
                "title": "Проверить технику приседа",
                "description": "Фокус на коленях и корпусе",
                "due_at": "2026-04-25T18:00",
            },
            follow=False,
        )
        self.assertEqual(trainer_task_response.status_code, 302)
        self.assertEqual(Task.objects.count(), tasks_before + 1)

        kpi_export_response = manager_user.get("/manager/kpis/export")
        self.assertEqual(kpi_export_response.status_code, 200)
        report_export_response = manager_user.get("/manager/reports/export?month=2026-04&group_by=week")
        self.assertEqual(report_export_response.status_code, 200)
        grouped_report_response = manager_user.get("/manager/reports?month=2026-04&group_by=week")
        self.assertEqual(grouped_report_response.status_code, 200)

    def test_client_is_active_is_derived_from_status(self):
        branch = Branch.objects.first()
        active = Client(branch=branch, full_name="A", status_ref=ClientStatus.objects.get(code=Client.STATUS_ACTIVE))
        expired = Client(branch=branch, full_name="B", status_ref=ClientStatus.objects.get(code=Client.STATUS_EXPIRED))
        self.assertTrue(active.is_active)
        self.assertFalse(expired.is_active)

    def test_membership_status_and_visits_used_are_computed(self):
        branch = Branch.objects.first()
        manager = User.objects.filter(user_roles__role__key="manager").first()
        counted = AttendanceStatus.objects.get(code=Attendance.STATUS_COUNTED)
        freeze_reason = FreezeReason.objects.first()
        client = Client.objects.create(
            branch=branch,
            full_name="Integrity Client",
            email="integrity.client@pulseforge.club",
            status_ref=ClientStatus.objects.get(code=Client.STATUS_ACTIVE),
        )
        plan = Plan.objects.create(name="Integrity Plan", price=Decimal("1000.00"), duration_days=30)
        today = timezone.localdate()

        active = Membership.objects.create(client=client, plan=plan, branch=branch, manager=manager, starts_on=today - timedelta(days=1), ends_on=today + timedelta(days=7), price=plan.price, visits_total=10)
        expired = Membership.objects.create(client=client, plan=plan, branch=branch, manager=manager, starts_on=today - timedelta(days=10), ends_on=today - timedelta(days=1), price=plan.price, visits_total=10)
        frozen = Membership.objects.create(client=client, plan=plan, branch=branch, manager=manager, starts_on=today - timedelta(days=1), ends_on=today + timedelta(days=7), price=plan.price, visits_total=10)
        completed = Membership.objects.create(client=client, plan=plan, branch=branch, manager=manager, starts_on=today - timedelta(days=1), ends_on=today + timedelta(days=7), price=plan.price, visits_total=1)
        Freeze.objects.create(membership=frozen, starts_on=today, ends_on=today, reason_ref=freeze_reason)
        Attendance.objects.create(client=client, membership=completed, slot=None, booking=None, visited_at=timezone.now(), status_ref=counted, marked_by=manager)

        self.assertEqual(active.status, Membership.STATUS_ACTIVE)
        self.assertEqual(expired.status, Membership.STATUS_EXPIRED)
        self.assertEqual(frozen.status, Membership.STATUS_FROZEN)
        self.assertEqual(completed.visits_used, 1)
        self.assertEqual(completed.status, Membership.STATUS_COMPLETED)

    def test_unique_constraints_guard_duplicates(self):
        consent = ClientConsent.objects.first()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ClientConsent.objects.create(client=consent.client, channel=consent.channel, granted=True)

        booking = Booking.objects.first()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Booking.objects.create(
                    slot=booking.slot,
                    client=booking.client,
                    membership=booking.membership,
                    status_ref=booking.status_ref,
                    booked_at=timezone.now(),
                    created_by=booking.created_by,
                )


class ChurnTargetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.branch = Branch.objects.create(name="ML Branch", city="Moscow", is_active=True)
        cls.client_status, _ = ClientStatus.objects.get_or_create(code=Client.STATUS_ACTIVE, defaults={"label": "Active"})
        cls.attendance_counted, _ = AttendanceStatus.objects.get_or_create(
            code=Attendance.STATUS_COUNTED,
            defaults={"label": "Counted"},
        )
        cls.attendance_completed, _ = AttendanceStatus.objects.get_or_create(
            code=Attendance.STATUS_COMPLETED,
            defaults={"label": "Completed"},
        )
        cls.payment_paid, _ = PaymentStatus.objects.get_or_create(code=Payment.STATUS_PAID, defaults={"label": "Paid"})
        cls.payment_pending, _ = PaymentStatus.objects.get_or_create(
            code=Payment.STATUS_PENDING,
            defaults={"label": "Pending"},
        )
        cls.payment_method, _ = PaymentMethod.objects.get_or_create(
            code=Payment.METHOD_CARD,
            defaults={"label": "Card"},
        )
        cls.plan, _ = Plan.objects.get_or_create(
            name="ML Test Plan",
            defaults={"price": Decimal("1000.00"), "duration_days": 30},
        )

    def create_client(self, email: str) -> Client:
        return Client.objects.create(
            branch=self.branch,
            full_name=email.split("@", 1)[0],
            email=email,
            status_ref=self.client_status,
        )

    def create_membership(self, client: Client, *, created_at=None) -> Membership:
        membership = Membership.objects.create(
            client=client,
            plan=self.plan,
            branch=self.branch,
            manager=None,
            starts_on=timezone.localdate() - timedelta(days=10),
            ends_on=timezone.localdate() + timedelta(days=20),
            price=self.plan.price,
            visits_total=0,
        )
        if created_at is not None:
            Membership.objects.filter(id=membership.id).update(created_at=created_at)
            membership.refresh_from_db()
        return membership

    def test_churn_target_is_one_when_activity_stops_completely(self):
        client = self.create_client("churn.positive@pulseforge.club")
        self.create_membership(client, created_at=timezone.now() - timedelta(days=90))
        as_of_date = timezone.localdate()
        self.assertEqual(build_churn_target(client.id, as_of_date), 1)

    def test_churn_target_is_zero_when_future_attendance_exists(self):
        client = self.create_client("future.attendance@pulseforge.club")
        membership = self.create_membership(client, created_at=timezone.now() - timedelta(days=90))
        Attendance.objects.create(
            client=client,
            membership=membership,
            slot=None,
            booking=None,
            visited_at=timezone.make_aware(datetime.combine(timezone.localdate() + timedelta(days=5), time.min)),
            status_ref=self.attendance_counted,
            marked_by=None,
        )
        self.assertEqual(build_churn_target(client.id, timezone.localdate()), 0)

    def test_churn_target_is_zero_when_future_payment_exists(self):
        client = self.create_client("future.payment@pulseforge.club")
        membership = self.create_membership(client, created_at=timezone.now() - timedelta(days=90))
        Payment.objects.create(
            client=client,
            membership=membership,
            branch=self.branch,
            amount=Decimal("2500.00"),
            paid_at=timezone.make_aware(datetime.combine(timezone.localdate() + timedelta(days=7), time.min)),
            method_ref=self.payment_method,
            status_ref=self.payment_paid,
            created_by=None,
            comment="future payment",
        )
        self.assertEqual(build_churn_target(client.id, timezone.localdate()), 0)

    def test_churn_target_is_zero_when_future_membership_created(self):
        client = self.create_client("future.membership@pulseforge.club")
        self.create_membership(client, created_at=timezone.now() - timedelta(days=120))
        self.create_membership(client, created_at=timezone.now() + timedelta(days=3))
        self.assertEqual(build_churn_target(client.id, timezone.localdate()), 0)

    def test_churn_target_is_zero_when_recent_activity_exists_even_without_future_events(self):
        client = self.create_client("recent.activity@pulseforge.club")
        membership = self.create_membership(client, created_at=timezone.now() - timedelta(days=90))
        Attendance.objects.create(
            client=client,
            membership=membership,
            slot=None,
            booking=None,
            visited_at=timezone.make_aware(datetime.combine(timezone.localdate() - timedelta(days=5), time.min)),
            status_ref=self.attendance_completed,
            marked_by=None,
        )
        self.assertEqual(build_churn_target(client.id, timezone.localdate()), 0)


class ChurnFeatureTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.branch = Branch.objects.create(name="Feature Branch", city="Moscow", is_active=True)
        cls.client_status, _ = ClientStatus.objects.get_or_create(code=Client.STATUS_ACTIVE, defaults={"label": "Active"})
        cls.attendance_counted, _ = AttendanceStatus.objects.get_or_create(
            code=Attendance.STATUS_COUNTED,
            defaults={"label": "Counted"},
        )
        cls.attendance_completed, _ = AttendanceStatus.objects.get_or_create(
            code=Attendance.STATUS_COMPLETED,
            defaults={"label": "Completed"},
        )
        cls.attendance_no_show, _ = AttendanceStatus.objects.get_or_create(
            code=Attendance.STATUS_NO_SHOW,
            defaults={"label": "No show"},
        )
        cls.booking_booked, _ = BookingStatus.objects.get_or_create(code=Booking.STATUS_BOOKED, defaults={"label": "Booked"})
        cls.booking_canceled, _ = BookingStatus.objects.get_or_create(
            code=Booking.STATUS_CANCELED,
            defaults={"label": "Canceled"},
        )
        cls.payment_paid, _ = PaymentStatus.objects.get_or_create(code=Payment.STATUS_PAID, defaults={"label": "Paid"})
        cls.payment_method, _ = PaymentMethod.objects.get_or_create(
            code=Payment.METHOD_CARD,
            defaults={"label": "Card"},
        )
        cls.plan, _ = Plan.objects.get_or_create(
            name="Feature Test Plan",
            defaults={"price": Decimal("3000.00"), "duration_days": 30},
        )
        cls.freeze_reason, _ = FreezeReason.objects.get_or_create(code="vacation", defaults={"label": "Vacation"})
        cls.interaction_kind_retention, _ = InteractionKind.objects.get_or_create(
            code="retention",
            defaults={"label": "Retention"},
        )
        cls.interaction_kind_reminder, _ = InteractionKind.objects.get_or_create(
            code="reminder",
            defaults={"label": "Reminder"},
        )
        cls.interaction_channel, _ = InteractionChannel.objects.get_or_create(code="call", defaults={"label": "Call"})
        cls.interaction_status, _ = InteractionStatus.objects.get_or_create(
            code=Interaction.STATUS_COMPLETED,
            defaults={"label": "Completed"},
        )

    def test_build_client_features_returns_expected_snapshot_without_future_leakage(self):
        as_of_date = timezone.localdate()
        client = Client.objects.create(
            branch=self.branch,
            full_name="Feature Client",
            email="feature.client@pulseforge.club",
            status_ref=self.client_status,
            joined_on=as_of_date - timedelta(days=100),
        )
        membership = Membership.objects.create(
            client=client,
            plan=self.plan,
            branch=self.branch,
            manager=None,
            starts_on=as_of_date - timedelta(days=20),
            ends_on=as_of_date + timedelta(days=10),
            price=self.plan.price,
            visits_total=20,
            auto_renew=True,
        )
        Membership.objects.filter(id=membership.id).update(created_at=timezone.now() - timedelta(days=25))
        membership.refresh_from_db()
        Freeze.objects.create(
            membership=membership,
            starts_on=as_of_date - timedelta(days=1),
            ends_on=as_of_date + timedelta(days=1),
            reason_ref=self.freeze_reason,
        )

        past_attendances = [
            (as_of_date - timedelta(days=2), self.attendance_counted),
            (as_of_date - timedelta(days=10), self.attendance_completed),
            (as_of_date - timedelta(days=35), self.attendance_counted),
            (as_of_date - timedelta(days=40), self.attendance_completed),
            (as_of_date - timedelta(days=55), self.attendance_counted),
            (as_of_date - timedelta(days=80), self.attendance_no_show),
        ]
        for visited_on, status in past_attendances:
            Attendance.objects.create(
                client=client,
                membership=membership,
                slot=None,
                booking=None,
                visited_at=timezone.make_aware(datetime.combine(visited_on, time(hour=9))),
                status_ref=status,
                marked_by=None,
            )
        Attendance.objects.create(
            client=client,
            membership=membership,
            slot=None,
            booking=None,
            visited_at=timezone.make_aware(datetime.combine(as_of_date + timedelta(days=3), time(hour=9))),
            status_ref=self.attendance_counted,
            marked_by=None,
        )

        Booking.objects.create(
            client=client,
            membership=membership,
            slot=ScheduleSlot.objects.create(
                branch=self.branch,
                room=Room.objects.create(branch=self.branch, name="Feature Room", capacity=10),
                trainer=User.objects.create_user(
                    email="feature.trainer@pulseforge.club",
                    password="FeaturePass123",
                    full_name="Feature Trainer",
                    branch=self.branch,
                ),
                title="Feature Slot A",
                starts_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=5), time(hour=18))),
                ends_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=5), time(hour=19))),
                capacity=10,
                status_ref=ScheduleSlotStatus.objects.get_or_create(
                    code=ScheduleSlot.STATUS_AVAILABLE,
                    defaults={"label": "Available"},
                )[0],
            ),
            status_ref=self.booking_booked,
            booked_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=5), time(hour=12))),
            created_by=None,
        )
        Booking.objects.create(
            client=client,
            membership=membership,
            slot=ScheduleSlot.objects.create(
                branch=self.branch,
                room=Room.objects.get(name="Feature Room"),
                trainer=User.objects.get(email="feature.trainer@pulseforge.club"),
                title="Feature Slot B",
                starts_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=15), time(hour=18))),
                ends_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=15), time(hour=19))),
                capacity=10,
                status_ref=ScheduleSlotStatus.objects.get(code=ScheduleSlot.STATUS_AVAILABLE),
            ),
            status_ref=self.booking_booked,
            booked_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=15), time(hour=12))),
            created_by=None,
        )
        Booking.objects.create(
            client=client,
            membership=membership,
            slot=ScheduleSlot.objects.create(
                branch=self.branch,
                room=Room.objects.get(name="Feature Room"),
                trainer=User.objects.get(email="feature.trainer@pulseforge.club"),
                title="Feature Slot C",
                starts_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=20), time(hour=18))),
                ends_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=20), time(hour=19))),
                capacity=10,
                status_ref=ScheduleSlotStatus.objects.get(code=ScheduleSlot.STATUS_AVAILABLE),
            ),
            status_ref=self.booking_canceled,
            booked_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=20), time(hour=12))),
            created_by=None,
        )

        Payment.objects.create(
            client=client,
            membership=membership,
            branch=self.branch,
            amount=Decimal("1000.00"),
            paid_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=5), time(hour=10))),
            method_ref=self.payment_method,
            status_ref=self.payment_paid,
            created_by=None,
            comment="recent payment",
        )
        Payment.objects.create(
            client=client,
            membership=membership,
            branch=self.branch,
            amount=Decimal("1500.00"),
            paid_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=50), time(hour=10))),
            method_ref=self.payment_method,
            status_ref=self.payment_paid,
            created_by=None,
            comment="older payment",
        )
        Payment.objects.create(
            client=client,
            membership=membership,
            branch=self.branch,
            amount=Decimal("9999.00"),
            paid_at=timezone.make_aware(datetime.combine(as_of_date + timedelta(days=2), time(hour=10))),
            method_ref=self.payment_method,
            status_ref=self.payment_paid,
            created_by=None,
            comment="future payment should be ignored",
        )

        Interaction.objects.create(
            branch=self.branch,
            user=User.objects.get(email="feature.trainer@pulseforge.club"),
            client=client,
            lead=None,
            kind_ref=self.interaction_kind_retention,
            channel_ref=self.interaction_channel,
            status_ref=self.interaction_status,
            occurred_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=3), time(hour=11))),
            notes="retention call",
        )
        Interaction.objects.create(
            branch=self.branch,
            user=User.objects.get(email="feature.trainer@pulseforge.club"),
            client=client,
            lead=None,
            kind_ref=self.interaction_kind_reminder,
            channel_ref=self.interaction_channel,
            status_ref=self.interaction_status,
            occurred_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=12), time(hour=11))),
            notes="reminder call",
        )
        Interaction.objects.create(
            branch=self.branch,
            user=User.objects.get(email="feature.trainer@pulseforge.club"),
            client=client,
            lead=None,
            kind_ref=self.interaction_kind_retention,
            channel_ref=self.interaction_channel,
            status_ref=self.interaction_status,
            occurred_at=timezone.make_aware(datetime.combine(as_of_date + timedelta(days=4), time(hour=11))),
            notes="future interaction should be ignored",
        )

        features = build_client_features(client, as_of_date)

        self.assertEqual(features["client_id"], client.id)
        self.assertEqual(features["as_of_date"], as_of_date.isoformat())
        self.assertEqual(features["days_since_joined"], 100)
        self.assertEqual(features["days_since_last_attendance"], 2)
        self.assertEqual(features["attendances_7d"], 1)
        self.assertEqual(features["attendances_30d"], 2)
        self.assertEqual(features["attendances_90d"], 5)
        self.assertEqual(features["attendance_trend_30_vs_prev_30"], -0.333333)
        self.assertEqual(features["bookings_30d"], 2)
        self.assertEqual(features["cancel_rate_90d"], 0.333333)
        self.assertEqual(features["no_show_rate_90d"], 0.166667)
        self.assertEqual(features["payments_90d_count"], 2)
        self.assertEqual(features["payments_90d_sum"], 2500.0)
        self.assertEqual(features["days_since_last_payment"], 5)
        self.assertEqual(features["memberships_total"], 1)
        self.assertEqual(features["days_to_membership_end"], 10)
        self.assertEqual(features["membership_auto_renew"], 1)
        self.assertEqual(features["active_freeze_now"], 1)
        self.assertEqual(features["interactions_30d"], 2)
        self.assertEqual(features["retention_interactions_30d"], 1)
        self.assertEqual(features["branch"], self.branch.name)
        self.assertEqual(features["client_status"], "freeze")

    def test_build_feature_frame_requires_pandas_in_current_environment(self):
        client = Client.objects.create(
            branch=self.branch,
            full_name="Feature Frame Client",
            email="feature.frame.client@pulseforge.club",
            status_ref=self.client_status,
            joined_on=timezone.localdate() - timedelta(days=5),
        )
        if importlib.util.find_spec("pandas") is None:
            with self.assertRaises(RuntimeError):
                build_feature_frame([timezone.localdate(), timezone.localdate() - timedelta(days=1)])
        else:
            frame = build_feature_frame([timezone.localdate(), timezone.localdate() - timedelta(days=1)])
            self.assertGreaterEqual(len(frame), 1)
            self.assertIn("client_id", frame.columns)
        self.assertTrue(Client.objects.filter(id=client.id).exists())


class _FakeDataFrame:
    def __init__(self, rows=None, columns=None):
        self.rows = list(rows or [])
        self.columns = list(columns or [])

    def __len__(self):
        return len(self.rows)


class _FakeProbabilityMatrix:
    def __init__(self, rows):
        self.rows = rows

    def __getitem__(self, key):
        if isinstance(key, tuple):
            row_selector, column_selector = key
            if isinstance(row_selector, slice):
                selected_rows = self.rows[row_selector]
            else:
                selected_rows = [self.rows[row_selector]]
            if isinstance(column_selector, int):
                return [row[column_selector] for row in selected_rows]
        return self.rows[key]


class _FakePipelineForScore:
    def predict_proba(self, frame):
        probabilities = []
        for row in frame.rows:
            if int(row.get("client_id", 0)) % 2 == 0:
                probabilities.append([0.18, 0.82])
            else:
                probabilities.append([0.76, 0.24])
        return _FakeProbabilityMatrix(probabilities)


class _FakeScoringFrame:
    def __init__(self, rows):
        self.rows = [dict(row) for row in rows]
        self.columns = list(self.rows[0].keys()) if self.rows else []
        self.iloc = self

    @property
    def empty(self):
        return not self.rows

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, key):
        return self

    def __iter__(self):
        return iter(self.rows)

    def iterrows(self):
        for index, row in enumerate(self.rows):
            yield index, row


class ChurnDatasetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.branch = Branch.objects.create(name="Dataset Branch", city="Moscow", is_active=True)
        cls.client_status, _ = ClientStatus.objects.get_or_create(code=Client.STATUS_ACTIVE, defaults={"label": "Active"})
        cls.attendance_counted, _ = AttendanceStatus.objects.get_or_create(
            code=Attendance.STATUS_COUNTED,
            defaults={"label": "Counted"},
        )
        cls.payment_paid, _ = PaymentStatus.objects.get_or_create(code=Payment.STATUS_PAID, defaults={"label": "Paid"})
        cls.payment_method, _ = PaymentMethod.objects.get_or_create(
            code=Payment.METHOD_CARD,
            defaults={"label": "Card"},
        )
        cls.plan, _ = Plan.objects.get_or_create(
            name="Dataset Plan",
            defaults={"price": Decimal("2500.00"), "duration_days": 30},
        )

    def test_generate_observation_dates_returns_weekly_inclusive_grid(self):
        start = date(2026, 1, 1)
        end = date(2026, 1, 29)
        self.assertEqual(
            generate_observation_dates(start, end, step_days=7),
            [date(2026, 1, 1), date(2026, 1, 8), date(2026, 1, 15), date(2026, 1, 22), date(2026, 1, 29)],
        )

    def test_generate_observation_dates_validates_step(self):
        with self.assertRaises(ValueError):
            generate_observation_dates(date(2026, 1, 1), date(2026, 1, 10), step_days=0)

    def test_build_training_dataset_builds_historical_rows_with_target(self):
        as_of_date = date(2026, 2, 1)
        client = Client.objects.create(
            branch=self.branch,
            full_name="Dataset Client",
            email="dataset.client@pulseforge.club",
            status_ref=self.client_status,
            joined_on=as_of_date - timedelta(days=20),
        )
        membership = Membership.objects.create(
            client=client,
            plan=self.plan,
            branch=self.branch,
            manager=None,
            starts_on=as_of_date - timedelta(days=10),
            ends_on=as_of_date + timedelta(days=40),
            price=self.plan.price,
            visits_total=10,
            auto_renew=False,
        )
        Membership.objects.filter(id=membership.id).update(created_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=10), time(hour=12))))
        Attendance.objects.create(
            client=client,
            membership=membership,
            slot=None,
            booking=None,
            visited_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=3), time(hour=9))),
            status_ref=self.attendance_counted,
            marked_by=None,
        )
        Attendance.objects.create(
            client=client,
            membership=membership,
            slot=None,
            booking=None,
            visited_at=timezone.make_aware(datetime.combine(as_of_date + timedelta(days=5), time(hour=9))),
            status_ref=self.attendance_counted,
            marked_by=None,
        )
        Payment.objects.create(
            client=client,
            membership=membership,
            branch=self.branch,
            amount=Decimal("2500.00"),
            paid_at=timezone.make_aware(datetime.combine(as_of_date + timedelta(days=35), time(hour=10))),
            method_ref=self.payment_method,
            status_ref=self.payment_paid,
            created_by=None,
            comment="late future payment to make horizon safe",
        )

        fake_pandas = types.SimpleNamespace(DataFrame=_FakeDataFrame)
        with patch.dict(sys.modules, {"pandas": fake_pandas}):
            dataset = build_training_dataset(start=as_of_date, end=as_of_date, step_days=7, horizon_days=30)

        self.assertEqual(len(dataset), 1)
        self.assertIn("client_id", dataset.columns)
        self.assertIn("target_churn_30d", dataset.columns)
        row = dataset.rows[0]
        self.assertEqual(row["client_id"], client.id)
        self.assertEqual(row["as_of_date"], as_of_date.isoformat())
        self.assertEqual(row["target_churn_30d"], 0)

    def test_build_training_dataset_skips_dates_before_client_joined_on(self):
        joined_on = date(2026, 3, 10)
        client = Client.objects.create(
            branch=self.branch,
            full_name="Late Join Client",
            email="late.join.client@pulseforge.club",
            status_ref=self.client_status,
            joined_on=joined_on,
        )
        Payment.objects.create(
            client=client,
            membership=None,
            branch=self.branch,
            amount=Decimal("100.00"),
            paid_at=timezone.make_aware(datetime.combine(joined_on + timedelta(days=40), time(hour=10))),
            method_ref=self.payment_method,
            status_ref=self.payment_paid,
            created_by=None,
            comment="future payment to keep safe horizon",
        )

        fake_pandas = types.SimpleNamespace(DataFrame=_FakeDataFrame)
        with patch.dict(sys.modules, {"pandas": fake_pandas}):
            dataset = build_training_dataset(
                start=joined_on - timedelta(days=14),
                end=joined_on + timedelta(days=7),
                step_days=7,
                horizon_days=30,
            )

        snapshot_dates = [row["as_of_date"] for row in dataset.rows if row["client_id"] == client.id]
        self.assertEqual(snapshot_dates, [joined_on.isoformat(), (joined_on + timedelta(days=7)).isoformat()])

    def test_build_training_dataset_reports_progress(self):
        as_of_date = date(2026, 2, 1)
        client = Client.objects.create(
            branch=self.branch,
            full_name="Progress Dataset Client",
            email="progress.dataset.client@pulseforge.club",
            status_ref=self.client_status,
            joined_on=as_of_date - timedelta(days=10),
        )
        membership = Membership.objects.create(
            client=client,
            plan=self.plan,
            branch=self.branch,
            manager=None,
            starts_on=as_of_date - timedelta(days=5),
            ends_on=as_of_date + timedelta(days=35),
            price=self.plan.price,
            visits_total=10,
            auto_renew=False,
        )
        Membership.objects.filter(id=membership.id).update(
            created_at=timezone.make_aware(datetime.combine(as_of_date - timedelta(days=7), time(hour=12)))
        )
        Payment.objects.create(
            client=client,
            membership=membership,
            branch=self.branch,
            amount=Decimal("2500.00"),
            paid_at=timezone.make_aware(datetime.combine(as_of_date + timedelta(days=40), time(hour=10))),
            method_ref=self.payment_method,
            status_ref=self.payment_paid,
            created_by=None,
            comment="progress test payment",
        )

        messages: list[str] = []
        fake_pandas = types.SimpleNamespace(DataFrame=_FakeDataFrame)
        with patch.dict(sys.modules, {"pandas": fake_pandas}):
            dataset = build_training_dataset(
                start=as_of_date,
                end=as_of_date + timedelta(days=7),
                step_days=7,
                horizon_days=30,
                progress=messages.append,
            )

        self.assertEqual(len(dataset), 2)
        self.assertTrue(any(message.startswith("Dataset build started:") for message in messages))
        self.assertTrue(any(message.startswith("Dataset progress:") for message in messages))
        self.assertTrue(any(message.startswith("Dataset build finished:") for message in messages))


class SeedMlHistoryCommandTests(TestCase):
    def test_seed_ml_history_generates_profiled_history_and_positive_churn_targets(self):
        out = StringIO()
        call_command("seed_ml_history", clients=24, months=8, seed=17, reset=True, stdout=out)

        synthetic_clients = Client.objects.filter(email__endswith="@ml.synthetic.local").order_by("id")
        self.assertEqual(synthetic_clients.count(), 24)
        self.assertGreater(Membership.objects.count(), 24)
        self.assertGreater(Payment.objects.count(), 24)
        self.assertGreater(Booking.objects.count(), 120)
        self.assertGreater(Attendance.objects.count(), 100)
        self.assertGreater(Interaction.objects.count(), 24)

        profile_counts = Counter()
        for notes in synthetic_clients.values_list("notes", flat=True):
            marker = notes.split("profile=", 1)[1].split(";", 1)[0]
            profile_counts[marker] += 1
        self.assertEqual(set(profile_counts), set(PROFILE_LIBRARY))

        fake_pandas = types.SimpleNamespace(DataFrame=_FakeDataFrame)
        with patch.dict(sys.modules, {"pandas": fake_pandas}):
            dataset = build_training_dataset(
                start=timezone.localdate() - timedelta(days=120),
                end=timezone.localdate() - timedelta(days=40),
                step_days=14,
                horizon_days=30,
            )

        positives = sum(row["target_churn_30d"] for row in dataset.rows)
        self.assertGreater(len(dataset), 0)
        self.assertGreater(positives, 0)


class ChurnTrainingAndScoringUtilityTests(TestCase):
    def tearDown(self):
        for model_name in ("test_churn_model", "score_test_model"):
            artifact_path = build_artifact_path(model_name, "v1")
            if artifact_path.exists():
                artifact_path.unlink()
        super().tearDown()

    def test_next_model_version_and_artifact_roundtrip(self):
        self.assertEqual(next_model_version("test_churn_model"), "v1")
        MLModel.objects.create(name="test_churn_model", task_type=MLModel.TASK_CHURN, version="v1", is_active=True)
        self.assertEqual(next_model_version("test_churn_model"), "v2")

        bundle = {"metrics": {"roc_auc": 0.91}, "model_type": "logistic_regression"}
        save_artifact(bundle, model_name="test_churn_model", version="v1")
        loaded = load_artifact(model_name="test_churn_model", version="v1")
        self.assertEqual(loaded["metrics"]["roc_auc"], 0.91)

    def test_risk_band_thresholds(self):
        self.assertEqual(risk_band(0.12), "low")
        self.assertEqual(risk_band(0.35), "medium")
        self.assertEqual(risk_band(0.65), "high")

    def test_train_command_fails_cleanly_without_ml_dependencies(self):
        if importlib.util.find_spec("sklearn") is None or importlib.util.find_spec("pandas") is None:
            with self.assertRaises(CommandError):
                call_command("train_churn_model")

    def test_score_command_requires_active_model(self):
        with self.assertRaises(CommandError):
            call_command("score_churn")
        self.assertEqual(MLResult.objects.count(), 0)

    def test_train_command_creates_artifact_and_mlmodel(self):
        fake_bundle = {
            "pipeline": "serialized-model",
            "model_type": "logistic_regression",
            "task_type": "churn",
            "metrics": {"roc_auc": 0.82, "precision": 0.7, "recall": 0.66, "f1": 0.68},
            "dataset_rows": 120,
            "train_rows": 90,
            "valid_rows": 30,
            "train_dates": ["2026-01-01"],
            "valid_dates": ["2026-02-01"],
            "feature_columns": ["days_since_joined", "branch"],
            "numeric_features": ["days_since_joined"],
            "categorical_features": ["branch"],
            "transformed_feature_names": ["num__days_since_joined", "cat__branch_A"],
            "horizon_days": 30,
            "step_days": 14,
        }
        with patch("crm.management.commands.train_churn_model.train_churn_logistic_regression", return_value=fake_bundle):
            call_command("train_churn_model", model_name="test_churn_model")

        model = MLModel.objects.get(name="test_churn_model", version="v1")
        self.assertTrue(model.is_active)
        self.assertTrue(build_artifact_path("test_churn_model", "v1").exists())

    def test_score_command_creates_mlresults_from_active_model(self):
        branch = Branch.objects.create(name="Score Branch", city="Moscow", is_active=True)
        status, _ = ClientStatus.objects.get_or_create(code=Client.STATUS_ACTIVE, defaults={"label": "Active"})
        clients = [
            Client.objects.create(branch=branch, full_name="Score Client 1", email="score1@test.local", status_ref=status, joined_on=timezone.localdate() - timedelta(days=10)),
            Client.objects.create(branch=branch, full_name="Score Client 2", email="score2@test.local", status_ref=status, joined_on=timezone.localdate() - timedelta(days=20)),
        ]
        MLModel.objects.filter(task_type=MLModel.TASK_CHURN).update(is_active=False)
        model = MLModel.objects.create(name="score_test_model", task_type=MLModel.TASK_CHURN, version="v1", is_active=True)
        save_artifact(
            {
                "pipeline": _FakePipelineForScore(),
                "transformed_feature_names": ["num__days_since_joined"],
            },
            model_name="score_test_model",
            version="v1",
        )
        scoring_rows = [
            {
                "client_id": clients[0].id,
                "as_of_date": timezone.localdate().isoformat(),
                "days_since_joined": 10,
                "days_since_last_attendance": 50,
                "attendances_7d": 0,
                "attendances_30d": 0,
                "attendances_90d": 1,
                "attendance_trend_30_vs_prev_30": -1.0,
                "bookings_30d": 0,
                "cancel_rate_90d": 0.0,
                "no_show_rate_90d": 0.0,
                "payments_90d_count": 0,
                "payments_90d_sum": 0.0,
                "days_since_last_payment": 40,
                "memberships_total": 1,
                "days_to_membership_end": -5,
                "membership_auto_renew": 0,
                "active_freeze_now": 0,
                "interactions_30d": 1,
                "retention_interactions_30d": 1,
                "branch": branch.name,
                "client_status": "expired",
            },
            {
                "client_id": clients[1].id,
                "as_of_date": timezone.localdate().isoformat(),
                "days_since_joined": 20,
                "days_since_last_attendance": 5,
                "attendances_7d": 2,
                "attendances_30d": 6,
                "attendances_90d": 10,
                "attendance_trend_30_vs_prev_30": 0.2,
                "bookings_30d": 2,
                "cancel_rate_90d": 0.0,
                "no_show_rate_90d": 0.0,
                "payments_90d_count": 1,
                "payments_90d_sum": 3990.0,
                "days_since_last_payment": 7,
                "memberships_total": 1,
                "days_to_membership_end": 20,
                "membership_auto_renew": 1,
                "active_freeze_now": 0,
                "interactions_30d": 0,
                "retention_interactions_30d": 0,
                "branch": branch.name,
                "client_status": "active",
            },
        ]
        with patch("ml.churn.score.build_scoring_frame", return_value=_FakeScoringFrame(scoring_rows)):
            with patch("ml.churn.score.top_logistic_factors", return_value=[{"feature": "days_since_last_payment", "contribution": 1.23}]):
                call_command("score_churn")

        self.assertEqual(MLResult.objects.filter(model=model).count(), 2)
        first_result = MLResult.objects.filter(model=model).select_related("client").order_by("-churn_score").first()
        payload = json.loads(first_result.raw_json)
        self.assertIn(payload["risk_band"], {"high", "low", "medium"})
        self.assertEqual(payload["top_factors"][0]["feature"], "days_since_last_payment")


class MlUiIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        out = StringIO()
        call_command("seed_demo", stdout=out)

    def login_as(self, email: str) -> HttpClient:
        client = HttpClient()
        response = client.post("/auth/login", {"identifier": email, "password": DEMO_PASSWORD}, follow=False)
        self.assertEqual(response.status_code, 302)
        return client

    def test_client_profile_manager_kpi_and_staff_crm_render_churn_predictions(self):
        active_client = (
            Client.objects.select_related("branch", "status_ref")
            .exclude(status_ref__code=Client.STATUS_EXPIRED)
            .order_by("id")
            .first()
        )
        other_client = (
            Client.objects.select_related("branch", "status_ref")
            .exclude(id=active_client.id)
            .exclude(status_ref__code=Client.STATUS_EXPIRED)
            .order_by("id")
            .first()
        )
        model = MLModel.objects.create(name="ui_test_model", task_type=MLModel.TASK_CHURN, version="v1", is_active=True)
        MLResult.objects.create(
            model=model,
            client=active_client,
            churn_score=Decimal("0.91"),
            raw_json=json.dumps(
                {
                    "risk_band": "high",
                    "top_factors": [
                        {"feature": "num__attendances_30d", "contribution": 16.56},
                        {"feature": "cat__client_status_active", "contribution": -4.99},
                    ],
                    "features_snapshot": {"client_status": "active", "attendances_30d": 12},
                    "as_of_date": timezone.localdate().isoformat(),
                },
                ensure_ascii=False,
            ),
        )
        MLResult.objects.create(
            model=model,
            client=other_client,
            churn_score=Decimal("0.20"),
            raw_json=json.dumps(
                {
                    "risk_band": "low",
                    "top_factors": [{"feature": "attendances_30d", "contribution": -0.65}],
                    "features_snapshot": {"client_status": "active"},
                    "as_of_date": timezone.localdate().isoformat(),
                },
                ensure_ascii=False,
            ),
        )
        high_interaction = Interaction.objects.create(
            branch=active_client.branch,
            user=User.objects.filter(user_roles__role__key="staff").first(),
            client=active_client,
            lead=None,
            kind_ref=InteractionKind.objects.first(),
            channel_ref=InteractionChannel.objects.first(),
            status_ref=InteractionStatus.objects.first(),
            occurred_at=timezone.now(),
            notes="high risk follow-up",
        )
        Interaction.objects.create(
            branch=other_client.branch,
            user=User.objects.filter(user_roles__role__key="staff").first(),
            client=other_client,
            lead=None,
            kind_ref=InteractionKind.objects.first(),
            channel_ref=InteractionChannel.objects.first(),
            status_ref=InteractionStatus.objects.first(),
            occurred_at=timezone.now() - timedelta(hours=1),
            notes="other interaction",
        )

        client_response = self.login_as("client@pulseforge.club").get("/client/profile")
        self.assertContains(client_response, "Risk score")
        self.assertContains(client_response, "91%")
        self.assertContains(client_response, "высокий")
        self.assertContains(client_response, "Посещений за 30 дней")
        self.assertContains(client_response, "текущее значение: 12")
        self.assertContains(client_response, "Статус клиента: активный")
        self.assertContains(client_response, "Снижает риск")
        self.assertEqual(client_response.context["latest_churn_result"].client_id, active_client.id)

        manager_response = self.login_as("manager@pulseforge.club").get("/manager/kpis")
        self.assertContains(manager_response, "Топ клиентов с высоким риском")
        self.assertContains(manager_response, active_client.full_name)
        self.assertTrue(all(result.churn_score >= Decimal("0.65") for result in manager_response.context["high_churn_clients"]))

        staff_response = self.login_as("staff@pulseforge.club").get("/staff/crm?risk=high")
        self.assertContains(staff_response, "Клиенты высокого риска")
        self.assertContains(staff_response, high_interaction.client.full_name)
        self.assertTrue(all(interaction.client_id != other_client.id for interaction in staff_response.context["interactions"] if interaction.client_id))

    def test_manager_kpi_revenue_chart_uses_real_payment_series(self):
        client = Client.objects.select_related("branch").order_by("id").first()
        creator = User.objects.filter(user_roles__role__key="staff").first()
        method = PaymentMethod.objects.filter(code=Payment.METHOD_CARD).first() or PaymentMethod.objects.first()
        status = PaymentStatus.objects.filter(code=Payment.STATUS_PAID).first() or PaymentStatus.objects.first()
        now = timezone.now()
        for day_offset, amount in ((0, Decimal("1111.00")), (2, Decimal("2222.00")), (5, Decimal("3333.00"))):
            Payment.objects.create(
                client=client,
                membership=None,
                branch=client.branch,
                amount=amount,
                paid_at=now - timedelta(days=day_offset),
                method_ref=method,
                status_ref=status,
                created_by=creator,
                comment=f"chart-seed-{day_offset}",
            )

        response = self.login_as("manager@pulseforge.club").get("/manager/kpis")
        self.assertEqual(response.status_code, 200)
        chart = response.context["revenue_chart"]
        self.assertEqual(len(chart["points"]), 7)
        self.assertContains(response, chart["line_path"])

        end_date = timezone.localdate()
        start_date = end_date - timedelta(days=6)
        expected_by_day = {start_date + timedelta(days=index): Decimal("0") for index in range(7)}
        payments = Payment.objects.filter(paid_at__date__gte=start_date, paid_at__date__lte=end_date).only("paid_at", "amount")
        for payment in payments:
            expected_by_day[timezone.localtime(payment.paid_at).date()] += payment.amount

        point_map = {point["date"]: point["value"] for point in chart["points"]}
        self.assertEqual(point_map, expected_by_day)
        self.assertEqual(chart["total_amount"], sum(expected_by_day.values(), Decimal("0")))


class NormalizeLookupsMigrationTests(TransactionTestCase):
    reset_sequences = True
    migrate_from = [("crm", "0002_user_auth_fields")]
    migrate_to = [("crm", "0004_sync_user_state")]

    def setUp(self):
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.migrate_from).apps
        self._create_old_state_data(old_apps)

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.migrate_to)
        self.apps = executor.loader.project_state(self.migrate_to).apps

    def _create_old_state_data(self, apps):
        Branch = apps.get_model("crm", "Branch")
        User = apps.get_model("crm", "User")
        ClientModel = apps.get_model("crm", "Client")
        Lead = apps.get_model("crm", "Lead")
        Interaction = apps.get_model("crm", "Interaction")
        Payment = apps.get_model("crm", "Payment")
        AuditEvent = apps.get_model("crm", "AuditEvent")

        now = timezone.now()
        branch = Branch.objects.create(name="Legacy Branch", city="Moscow", is_active=True)
        user = User.objects.create(
            email="legacy.user@pulseforge.club",
            full_name="Legacy User",
            phone="",
            password="!",
            branch=branch,
            is_active=True,
            is_staff=False,
            is_superuser=False,
            date_joined=now,
        )
        client = ClientModel.objects.create(
            branch=branch,
            full_name="Legacy Client",
            phone="+7 999 000-00-00",
            email="legacy.client@pulseforge.club",
            status="expired",
            joined_on=now.date(),
            is_active=False,
            consent_sms=True,
            consent_email=False,
            consent_telegram=True,
            notes="legacy",
        )
        lead = Lead.objects.create(
            branch=branch,
            full_name="Legacy Lead",
            phone="+7 999 111-11-11",
            email="legacy.lead@pulseforge.club",
            source="Walk-in",
            status="qualified",
            manager=user,
        )
        Interaction.objects.create(
            branch=branch,
            user=user,
            lead=lead,
            client=client,
            kind="Reminder",
            channel="Email",
            status="completed",
            occurred_at=now,
            notes="legacy interaction",
        )
        Payment.objects.create(
            client=client,
            membership=None,
            branch=branch,
            amount=Decimal("1000.00"),
            paid_at=now,
            method="card",
            status="paid",
            created_by=user,
            comment="legacy payment",
        )
        AuditEvent.objects.create(actor_user=user, action="create", entity="payments", result="success", payload="{}")

    def test_legacy_values_are_migrated_to_lookup_tables(self):
        ClientModel = self.apps.get_model("crm", "Client")
        ClientConsent = self.apps.get_model("crm", "ClientConsent")
        Payment = self.apps.get_model("crm", "Payment")
        Lead = self.apps.get_model("crm", "Lead")
        Interaction = self.apps.get_model("crm", "Interaction")
        AuditEvent = self.apps.get_model("crm", "AuditEvent")

        client = ClientModel.objects.get(email="legacy.client@pulseforge.club")
        self.assertEqual(client.status_ref.code, "expired")
        self.assertEqual({c.channel.code: c.granted for c in ClientConsent.objects.filter(client_id=client.id)}, {"sms": True, "email": False, "telegram": True})

        payment = Payment.objects.get(comment="legacy payment")
        self.assertEqual(payment.method_ref.code, "card")
        self.assertEqual(payment.status_ref.code, "paid")

        lead = Lead.objects.get(email="legacy.lead@pulseforge.club")
        self.assertEqual(lead.status_ref.code, "qualified")
        self.assertEqual(lead.source_ref.code, "walk_in")

        interaction = Interaction.objects.get(notes="legacy interaction")
        self.assertEqual(interaction.kind_ref.code, "reminder")
        self.assertEqual(interaction.channel_ref.code, "email")
        self.assertEqual(interaction.status_ref.code, "completed")

        event = AuditEvent.objects.get(payload="{}")
        self.assertEqual(event.action_ref.code, "create")
        self.assertEqual(event.entity_ref.code, "payments")
        self.assertEqual(event.result_ref.code, "success")

        client_field_names = {field.name for field in ClientModel._meta.fields}
        self.assertIn("status_ref", client_field_names)
        self.assertNotIn("status", client_field_names)
