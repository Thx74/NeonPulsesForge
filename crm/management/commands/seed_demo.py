from __future__ import annotations

import random
from datetime import datetime, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db import connection
from django.utils import timezone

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
    ClientConsent,
    ClientStatus,
    ConsentChannel,
    Freeze,
    FreezeReason,
    Interaction,
    InteractionChannel,
    InteractionKind,
    InteractionStatus,
    Lead,
    LeadSource,
    LeadStatus,
    Membership,
    MLModel,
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
    TaskComment,
    TaskStatus,
    User,
    UserRole,
)


class Command(BaseCommand):
    help = "Seed demo data for Спортфитнес CRM (NeonPulseCRM)."
    default_password = "PulseForgeDemo123!"

    @transaction.atomic
    def handle(self, *args, **options):
        rng = random.Random(42)
        now = timezone.now()

        self.stdout.write("Cleaning tables…")
        self._clear_all()

        self.stdout.write("Creating branches…")
        branches = [
            Branch.objects.create(name="Спортфитнес Центр", city="Moscow", is_active=True),
            Branch.objects.create(name="Спортфитнес Риверсайд", city="Moscow", is_active=True),
        ]

        self.stdout.write("Creating roles…")
        roles = {
            "admin": Role.objects.create(key="admin", label="Admin"),
            "staff": Role.objects.create(key="staff", label="Staff"),
            "trainer": Role.objects.create(key="trainer", label="Trainer"),
            "manager": Role.objects.create(key="manager", label="Manager"),
            "client": Role.objects.create(key="client", label="Client"),
        }

        self.stdout.write("Creating reference dictionaries…")
        refs = self._seed_reference_data()

        self.stdout.write("Creating users…")
        users = self._seed_users(rng, branches, roles)

        self.stdout.write("Creating clients…")
        clients = self._seed_clients(rng, branches, now, refs)

        self.stdout.write("Creating leads…")
        leads = self._seed_leads(rng, branches, clients, users["manager"], refs)

        self.stdout.write("Creating interactions…")
        interactions = self._seed_interactions(rng, branches, leads, clients, users["staff"] + users["manager"], now, refs)

        self.stdout.write("Creating plans…")
        plans = self._seed_plans(rng)

        self.stdout.write("Creating memberships + freezes…")
        memberships, freezes = self._seed_memberships_and_freezes(rng, clients, plans, users["manager"], now, refs)

        self.stdout.write("Creating rooms + schedule slots…")
        rooms = self._seed_rooms(rng, branches)
        slots = self._seed_slots(rng, branches, rooms, users["trainer"], now, refs)

        self.stdout.write("Creating bookings…")
        staff_users = users["staff"] + users["manager"]
        bookings = self._seed_bookings(rng, clients, memberships, slots, staff_users, now, refs)

        self.stdout.write("Creating attendances…")
        attendances = self._seed_attendances(rng, clients, memberships, slots, bookings, users["trainer"], refs)

        self.stdout.write("Creating payments…")
        payments = self._seed_payments(rng, clients, memberships, staff_users, plans, now, refs)

        self.stdout.write("Creating tasks + comments…")
        tasks, task_comments = self._seed_tasks_and_comments(rng, branches, leads, clients, users, now, refs)

        self.stdout.write("Creating ML models + results…")
        ml_models = self._seed_ml_models(rng)
        ml_results = self._seed_ml_results(rng, ml_models, clients, plans)

        self.stdout.write("Creating audit events…")
        audit_events = self._seed_audit_events(rng, users, now, refs)

        self.stdout.write(
            self.style.SUCCESS(
                "Seed complete: "
                f"branches={len(branches)}, users={User.objects.count()}, clients={len(clients)}, "
                f"leads={len(leads)}, interactions={len(interactions)}, plans={len(plans)}, "
                f"memberships={len(memberships)}, freezes={len(freezes)}, rooms={len(rooms)}, "
                f"slots={len(slots)}, bookings={len(bookings)}, attendances={len(attendances)}, "
                f"payments={len(payments)}, tasks={len(tasks)}, comments={len(task_comments)}, "
                f"ml_models={len(ml_models)}, ml_results={len(ml_results)}, audit={len(audit_events)}"
            )
        )

    def _clear_all(self) -> None:
        existing_tables = set(connection.introspection.table_names())
        for model in [
            TaskComment,
            Task,
            Attendance,
            Booking,
            ScheduleSlot,
            Room,
            Freeze,
            Payment,
            Membership,
            Interaction,
            Lead,
            MLResult,
            MLModel,
            AuditEvent,
            ClientConsent,
            Client,
            UserRole,
            User,
            Role,
            Branch,
            Plan,
            AttendanceStatus,
            AuditAction,
            AuditEntity,
            AuditResult,
            BookingStatus,
            ClientStatus,
            ConsentChannel,
            FreezeReason,
            InteractionChannel,
            InteractionKind,
            InteractionStatus,
            LeadSource,
            LeadStatus,
            PaymentMethod,
            PaymentStatus,
            ScheduleSlotStatus,
            TaskStatus,
        ]:
            if model._meta.db_table in existing_tables:
                model.objects.all().delete()

    def _seed_reference_data(self):
        def create_map(model, pairs):
            return {code: model.objects.create(code=code, label=label) for code, label in pairs}

        return {
            "client_status": create_map(ClientStatus, [("active", "Active"), ("prospect", "Prospect"), ("freeze", "Frozen"), ("expired", "Expired")]),
            "lead_status": create_map(LeadStatus, [("new", "New"), ("qualified", "Qualified"), ("won", "Won"), ("lost", "Lost")]),
            "lead_source": create_map(LeadSource, [("instagram", "Instagram"), ("referral", "Referral"), ("landing", "Landing"), ("walk_in", "Walk-in"), ("telegram", "Telegram")]),
            "interaction_kind": create_map(InteractionKind, [("retention", "Retention"), ("trial_follow_up", "Trial follow-up"), ("upsell_pt", "Upsell PT"), ("reminder", "Reminder"), ("booking_confirmation", "Подтверждение записи"), ("receipt_sent", "Отправлен чек")]),
            "interaction_channel": create_map(InteractionChannel, [("call", "Call"), ("telegram", "Telegram"), ("email", "Email")]),
            "interaction_status": create_map(InteractionStatus, [("planned", "Planned"), ("queued", "Queued"), ("sent", "Sent"), ("completed", "Completed")]),
            "freeze_reason": create_map(FreezeReason, [("vacation", "Vacation"), ("sick_leave", "Sick leave"), ("business_trip", "Business trip")]),
            "slot_status": create_map(ScheduleSlotStatus, [("available", "Available"), ("planned", "Planned"), ("canceled", "Canceled")]),
            "booking_status": create_map(BookingStatus, [("booked", "Booked"), ("waitlist", "Waitlist"), ("planned", "Planned"), ("canceled", "Canceled")]),
            "attendance_status": create_map(AttendanceStatus, [("counted", "Counted"), ("completed", "Completed"), ("late", "Late"), ("no_show", "No show")]),
            "payment_status": create_map(PaymentStatus, [("paid", "Paid"), ("pending", "Pending"), ("failed", "Failed")]),
            "payment_method": create_map(PaymentMethod, [("card", "Card"), ("sbp", "SBP"), ("cash", "Cash")]),
            "task_status": create_map(TaskStatus, [("open", "Open"), ("in_progress", "In progress"), ("done", "Done"), ("canceled", "Canceled")]),
            "audit_action": create_map(AuditAction, [("create", "Create"), ("update", "Update"), ("sync", "Sync"), ("delete", "Delete"), ("import", "Import")]),
            "audit_entity": create_map(AuditEntity, [("memberships", "Memberships"), ("payments", "Payments"), ("users", "Users"), ("attendances", "Attendances"), ("bookings", "Bookings"), ("leads", "Leads")]),
            "audit_result": create_map(AuditResult, [("success", "Success"), ("processed", "Processed"), ("review", "Review"), ("failed", "Failed")]),
            "consent_channel": create_map(ConsentChannel, [("sms", "SMS"), ("email", "Email"), ("telegram", "Telegram")]),
        }

    def _seed_users(self, rng: random.Random, branches: list[Branch], roles: dict[str, Role]):
        roster = [
            ("admin@pulseforge.club", "Админ Пульса", ["admin"], True, True),
            ("manager@pulseforge.club", "Менеджер Смены", ["manager"], False, False),
            ("staff@pulseforge.club", "Ресепшн Команда", ["staff"], False, False),
            ("client@pulseforge.club", "Клиент Демо", ["client"], False, False),
            ("trainer.marina@pulseforge.club", "Марина Белова", ["trainer"], False, False),
            ("trainer.ilya@pulseforge.club", "Илья Соколов", ["trainer"], False, False),
            ("trainer.sabina@pulseforge.club", "Сабина Каримова", ["trainer"], False, False),
            ("trainer.denis@pulseforge.club", "Денис Власов", ["trainer"], False, False),
            ("sales.anna@pulseforge.club", "Анна Смирнова", ["staff"], False, False),
            ("manager.artem@pulseforge.club", "Артём Никифоров", ["manager"], False, False),
            ("staff.pavel@pulseforge.club", "Павел Орлов", ["staff"], False, False),
        ]
        created: list[User] = []
        self.stdout.write(f"Using demo password for seeded users: {self.default_password}")
        for idx, (email, full_name, role_keys, is_staff, is_superuser) in enumerate(roster):
            branch = branches[idx % len(branches)]
            user = (
                User.objects.create_superuser(
                    email=email,
                    password=self.default_password,
                    full_name=full_name,
                    phone=f"+7 9{rng.randint(10, 99)} {rng.randint(100, 999)}-{rng.randint(10, 99)}-{rng.randint(10, 99)}",
                    branch=branch,
                )
                if is_superuser
                else User.objects.create_user(
                    email=email,
                    password=self.default_password,
                    full_name=full_name,
                    phone=f"+7 9{rng.randint(10, 99)} {rng.randint(100, 999)}-{rng.randint(10, 99)}-{rng.randint(10, 99)}",
                    branch=branch,
                    is_active=True,
                )
            )
            user.is_staff = is_staff or is_superuser
            user.is_superuser = is_superuser
            user.save(update_fields=["is_staff", "is_superuser"])
            created.append(user)
            for role_key in role_keys:
                UserRole.objects.create(user=user, role=roles[role_key])

        def by_role(key: str) -> list[User]:
            return list(User.objects.filter(user_roles__role=roles[key]).distinct())

        return {"all": created, "admin": by_role("admin"), "client": by_role("client"), "manager": by_role("manager"), "staff": by_role("staff"), "trainer": by_role("trainer")}

    def _seed_clients(self, rng: random.Random, branches: list[Branch], now, refs) -> list[Client]:
        base_names = ["Алина Ковалева", "Игорь Кочетов", "Мария Нейман", "Роман Дубровин", "Людмила Сова", "Екатерина Туманова", "Сергей Левин", "Полина Миронова", "Дмитрий Воронов", "Ольга Рысина"]
        first_names = ["Артём", "Наталья", "Кирилл", "Елена", "Станислав", "Виктория", "Илья", "Софья"]
        last_names = ["Кузнецов", "Савельева", "Романова", "Котов", "Андреев", "Синицина", "Громов", "Мельник"]
        clients: list[Client] = []
        for i in range(rng.randint(30, 60)):
            full_name = base_names[i] if i < len(base_names) else f"{rng.choice(first_names)} {rng.choice(last_names)}"
            client = Client.objects.create(
                branch=rng.choice(branches),
                full_name=full_name,
                phone=f"+7 9{rng.randint(10, 99)} {rng.randint(100, 999)}-{rng.randint(10, 99)}-{rng.randint(10, 99)}",
                email=f"client{i + 1}@pulseforge.club",
                status_ref=refs["client_status"][rng.choices([Client.STATUS_ACTIVE, Client.STATUS_PROSPECT, Client.STATUS_FROZEN, Client.STATUS_EXPIRED], weights=[70, 10, 10, 10], k=1)[0]],
                joined_on=(now - timedelta(days=rng.randint(10, 650))).date(),
                notes="Фокус на функциональном тренинге, удобные слоты после 18:00." if i == 0 else "",
            )
            clients.append(client)
            for channel_code, granted in {"sms": rng.random() > 0.05, "email": rng.random() > 0.1, "telegram": rng.random() > 0.2}.items():
                ClientConsent.objects.create(client=client, channel=refs["consent_channel"][channel_code], granted=granted, granted_at=now if granted else None, revoked_at=None if granted else now)
        return clients

    def _seed_leads(self, rng: random.Random, branches: list[Branch], clients: list[Client], managers: list[User], refs) -> list[Lead]:
        statuses = [Lead.STATUS_NEW, Lead.STATUS_QUALIFIED, Lead.STATUS_WON, Lead.STATUS_LOST]
        sources = ["instagram", "referral", "landing", "walk_in", "telegram"]
        leads: list[Lead] = []
        for _ in range(rng.randint(15, 30)):
            client = rng.choice(clients) if rng.random() < 0.4 else None
            leads.append(
                Lead.objects.create(
                    branch=rng.choice(branches),
                    full_name=client.full_name if client else f"Лид {rng.randint(1000, 9999)}",
                    phone=f"+7 9{rng.randint(10, 99)} {rng.randint(100, 999)}-{rng.randint(10, 99)}-{rng.randint(10, 99)}",
                    email=client.email if client else "",
                    source_ref=refs["lead_source"][rng.choice(sources)],
                    status_ref=refs["lead_status"][rng.choices(statuses, weights=[50, 25, 15, 10], k=1)[0]],
                    client=client,
                    manager=rng.choice(managers) if managers else None,
                )
            )
        return leads

    def _seed_interactions(self, rng: random.Random, branches: list[Branch], leads: list[Lead], clients: list[Client], performers: list[User], now, refs) -> list[Interaction]:
        kinds = ["retention", "trial_follow_up", "upsell_pt", "reminder", "booking_confirmation", "receipt_sent"]
        channels = ["call", "telegram", "email"]
        statuses = [Interaction.STATUS_PLANNED, Interaction.STATUS_QUEUED, Interaction.STATUS_SENT, Interaction.STATUS_COMPLETED]
        interactions: list[Interaction] = []
        for _ in range(rng.randint(80, 150)):
            if rng.random() < 0.55:
                lead = rng.choice(leads)
                client = lead.client if lead.client and rng.random() < 0.6 else None
            else:
                lead = None
                client = rng.choice(clients)
            interactions.append(
                Interaction.objects.create(
                    branch=rng.choice(branches),
                    user=rng.choice(performers) if performers else User.objects.first(),
                    lead=lead,
                    client=client,
                    kind_ref=refs["interaction_kind"][rng.choice(kinds)],
                    channel_ref=refs["interaction_channel"][rng.choice(channels)],
                    status_ref=refs["interaction_status"][rng.choice(statuses)],
                    occurred_at=now - timedelta(days=rng.randint(0, 30), hours=rng.randint(0, 23), minutes=rng.randint(0, 59)),
                    notes="",
                )
            )
        return interactions

    def _seed_plans(self, rng: random.Random) -> list[Plan]:
        catalog = [
            ("Unlimited Prime", "Доступ ко всем клубным занятиям + 2 персональные тренировки в месяц.", Decimal("16900.00"), 30),
            ("Smart Pass 16", "16 посещений, гибкий график.", Decimal("12500.00"), 30),
            ("Trial", "Пробное занятие / ознакомительный пакет.", Decimal("0.00"), 7),
            ("Intro Pack", "Стартовый пакет на месяц.", Decimal("5900.00"), 30),
            ("PT Bundle", "Набор персональных тренировок.", Decimal("21000.00"), 60),
            ("Recovery Plus", "Восстановление, мобилити и спа-кредиты.", Decimal("9900.00"), 30),
            ("Family Duo", "Пакет для двоих, семейный доступ.", Decimal("24900.00"), 30),
            ("Morning Boost", "Утренние слоты со скидкой.", Decimal("8900.00"), 30),
        ]
        rng.shuffle(catalog)
        return [Plan.objects.create(name=name, description=description, price=price, duration_days=duration, is_active=True) for name, description, price, duration in catalog[: rng.randint(6, 10)]]

    def _seed_memberships_and_freezes(self, rng: random.Random, clients: list[Client], plans: list[Plan], managers: list[User], now, refs):
        memberships: list[Membership] = []
        freezes: list[Freeze] = []
        for client in rng.sample(clients, k=min(len(clients), rng.randint(40, 80))):
            plan = rng.choice(plans)
            starts_on = (now - timedelta(days=rng.randint(0, 90))).date()
            membership = Membership.objects.create(
                client=client,
                plan=plan,
                branch=client.branch,
                manager=rng.choice(managers) if managers else None,
                starts_on=starts_on,
                ends_on=starts_on + timedelta(days=plan.duration_days),
                price=plan.price,
                visits_total=16 if "16" in plan.name else (0 if "Unlimited" in plan.name else rng.choice([8, 12, 24])),
                auto_renew=rng.random() < 0.25,
            )
            memberships.append(membership)
            if rng.random() < 0.1:
                for _ in range(rng.randint(1, 2)):
                    freeze_start = starts_on + timedelta(days=rng.randint(0, max(1, plan.duration_days // 2)))
                    freeze_end = min(freeze_start + timedelta(days=rng.randint(3, 10)), membership.ends_on)
                    freezes.append(Freeze.objects.create(membership=membership, starts_on=freeze_start, ends_on=freeze_end, reason_ref=refs["freeze_reason"][rng.choice(["vacation", "sick_leave", "business_trip"])]))
        return memberships, freezes

    def _seed_rooms(self, rng: random.Random, branches: list[Branch]) -> list[Room]:
        rooms: list[Room] = []
        for branch in branches:
            for name in rng.sample(["Blue", "Arena", "Zen", "Pulse Lab", "Cycle", "Studio A", "Studio B", "Box"], k=rng.randint(3, 6)):
                rooms.append(Room.objects.create(branch=branch, name=name, capacity=rng.choice([12, 16, 20, 24]), is_active=True))
        return rooms

    def _seed_slots(self, rng: random.Random, branches: list[Branch], rooms: list[Room], trainers: list[User], now, refs):
        titles = ["HIIT Pulse", "Boxing Pro", "Yoga Restore", "TRX Core", "Mobility Lab", "Functional", "Pilates", "Strength"]
        slots: list[ScheduleSlot] = []
        start_day = (now - timedelta(days=1)).date()
        for day_offset in range(14):
            day = start_day + timedelta(days=day_offset)
            for _ in range(rng.randint(4, 10)):
                branch = rng.choice(branches)
                room = rng.choice([r for r in rooms if r.branch_id == branch.id])
                starts_at = timezone.make_aware(datetime(day.year, day.month, day.day, rng.choice([7, 8, 9, 12, 13, 18, 19, 20]), rng.choice([0, 30])))
                slots.append(
                    ScheduleSlot.objects.create(
                        branch=branch,
                        room=room,
                        trainer=rng.choice(trainers) if trainers else User.objects.first(),
                        title=rng.choice(titles),
                        starts_at=starts_at,
                        ends_at=starts_at + timedelta(minutes=55),
                        capacity=room.capacity,
                        status_ref=refs["slot_status"][rng.choices([ScheduleSlot.STATUS_AVAILABLE, ScheduleSlot.STATUS_PLANNED, ScheduleSlot.STATUS_CANCELED], weights=[85, 10, 5], k=1)[0]],
                    )
                )
        return slots

    def _seed_bookings(self, rng: random.Random, clients: list[Client], memberships: list[Membership], slots: list[ScheduleSlot], staff_users: list[User], now, refs) -> list[Booking]:
        memberships_by_client: dict[int, list[Membership]] = {}
        for membership in memberships:
            memberships_by_client.setdefault(membership.client_id, []).append(membership)

        bookings: list[Booking] = []
        for slot in rng.sample(slots, k=min(len(slots), rng.randint(120, 240))):
            client = rng.choice(clients)
            client_memberships = memberships_by_client.get(client.id, [])
            membership = rng.choice(client_memberships) if client_memberships and rng.random() < 0.8 else None
            status_code = rng.choices([Booking.STATUS_BOOKED, Booking.STATUS_WAITLIST, Booking.STATUS_PLANNED, Booking.STATUS_CANCELED], weights=[70, 10, 10, 10], k=1)[0]
            try:
                bookings.append(
                    Booking.objects.create(
                        slot=slot,
                        client=client,
                        membership=membership,
                        status_ref=refs["booking_status"][status_code],
                        booked_at=now - timedelta(days=rng.randint(0, 10), hours=rng.randint(0, 23), minutes=rng.randint(0, 59)),
                        created_by=rng.choice(staff_users) if staff_users else None,
                        notes="",
                    )
                )
            except Exception:
                continue
        return bookings

    def _seed_attendances(self, rng: random.Random, clients: list[Client], memberships: list[Membership], slots: list[ScheduleSlot], bookings: list[Booking], trainers: list[User], refs) -> list[Attendance]:
        memberships_by_client: dict[int, list[Membership]] = {}
        for membership in memberships:
            memberships_by_client.setdefault(membership.client_id, []).append(membership)

        attendances: list[Attendance] = []
        for _ in range(rng.randint(80, 200)):
            if rng.random() < 0.7 and bookings:
                booking = rng.choice(bookings)
                client = booking.client
                slot = booking.slot
            else:
                booking = None
                client = rng.choice(clients)
                slot = rng.choice(slots)
            client_memberships = memberships_by_client.get(client.id, [])
            membership = booking.membership if booking and booking.membership else (rng.choice(client_memberships) if client_memberships and rng.random() < 0.8 else None)
            status_code = rng.choices([Attendance.STATUS_COUNTED, Attendance.STATUS_COMPLETED, Attendance.STATUS_LATE, Attendance.STATUS_NO_SHOW], weights=[60, 20, 10, 10], k=1)[0]
            attendances.append(
                Attendance.objects.create(
                    client=client,
                    slot=slot,
                    booking=booking,
                    membership=membership,
                    visited_at=slot.starts_at + timedelta(minutes=rng.choice([0, 0, 0, 2, 3, 5])),
                    status_ref=refs["attendance_status"][status_code],
                    marked_by=rng.choice(trainers) if trainers and rng.random() < 0.8 else None,
                )
            )
        return attendances

    def _seed_payments(self, rng: random.Random, clients: list[Client], memberships: list[Membership], staff_users: list[User], plans: list[Plan], now, refs) -> list[Payment]:
        memberships_by_client: dict[int, list[Membership]] = {}
        for membership in memberships:
            memberships_by_client.setdefault(membership.client_id, []).append(membership)

        payments: list[Payment] = []
        for _ in range(rng.randint(60, 160)):
            client = rng.choice(clients)
            client_memberships = memberships_by_client.get(client.id, [])
            membership = rng.choice(client_memberships) if client_memberships and rng.random() < 0.7 else None
            payments.append(
                Payment.objects.create(
                    client=client,
                    membership=membership,
                    branch=membership.branch if membership else client.branch,
                    amount=membership.price if membership else rng.choice(plans).price,
                    paid_at=now - timedelta(days=rng.randint(0, 45), hours=rng.randint(0, 23), minutes=rng.randint(0, 59)),
                    method_ref=refs["payment_method"][rng.choices([Payment.METHOD_CARD, Payment.METHOD_SBP, Payment.METHOD_CASH], weights=[70, 20, 10], k=1)[0]],
                    status_ref=refs["payment_status"][rng.choices([Payment.STATUS_PAID, Payment.STATUS_PENDING, Payment.STATUS_FAILED], weights=[80, 15, 5], k=1)[0]],
                    created_by=rng.choice(staff_users) if staff_users else None,
                    comment=rng.choice(["Продление", "Первый платёж", "Апгрейд", "PT", ""]),
                )
            )
        return payments

    def _seed_tasks_and_comments(self, rng: random.Random, branches: list[Branch], leads: list[Lead], clients: list[Client], users, now, refs):
        all_users: list[User] = users["all"]
        tasks: list[Task] = []
        comments: list[TaskComment] = []
        titles = ["Follow-up", "Upsell", "Reminder", "Подготовить предложение", "Назначить пробное", "Обновить статус"]
        for _ in range(rng.randint(40, 100)):
            lead = rng.choice(leads) if rng.random() < 0.55 else None
            client = (lead.client if lead and lead.client else rng.choice(clients)) if lead is None or rng.random() < 0.3 else None
            task = Task.objects.create(
                branch=rng.choice(branches),
                lead=lead,
                client=client,
                author=rng.choice(all_users),
                assignee=rng.choice(all_users),
                title=rng.choice(titles),
                description=rng.choice(["", "Связаться и уточнить цели.", "Подтвердить запись на слот.", "Отправить варианты тарифов."]),
                status_ref=refs["task_status"][rng.choices([Task.STATUS_OPEN, Task.STATUS_IN_PROGRESS, Task.STATUS_DONE, Task.STATUS_CANCELED], weights=[45, 25, 25, 5], k=1)[0]],
                due_at=now + timedelta(days=rng.randint(-3, 10), hours=rng.randint(0, 23)),
            )
            tasks.append(task)
            for _ in range(rng.randint(0, 3)):
                comments.append(TaskComment.objects.create(task=task, author=rng.choice(all_users), body=rng.choice(["Ок, взял.", "Нужна доп. информация.", "Клиент подтвердил.", "Перенесли на завтра."])))
        extra_comments_target = rng.randint(80, 160) - len(comments)
        for _ in range(max(0, extra_comments_target)):
            task = rng.choice(tasks)
            comments.append(TaskComment.objects.create(task=task, author=rng.choice(all_users), body="Комментарий из демо."))
        return tasks, comments

    def _seed_ml_models(self, rng: random.Random) -> list[MLModel]:
        models: list[MLModel] = []
        names = ["PulseChurn", "PulseSegment", "PulseRecommend"]
        for task_type, name in [(MLModel.TASK_CHURN, names[0]), (MLModel.TASK_SEGMENT, names[1]), (MLModel.TASK_RECOMMEND, names[2])]:
            if rng.random() < 0.9:
                models.append(MLModel.objects.create(name=name, task_type=task_type, version="v1", is_active=True))
        while len(models) < rng.randint(2, 5):
            models.append(MLModel.objects.create(name=rng.choice(names), task_type=rng.choice([MLModel.TASK_CHURN, MLModel.TASK_SEGMENT, MLModel.TASK_RECOMMEND]), version=f"v{rng.randint(2, 4)}", is_active=False))
        return models

    def _seed_ml_results(self, rng: random.Random, ml_models: list[MLModel], clients: list[Client], plans: list[Plan]):
        results: list[MLResult] = []
        for _ in range(rng.randint(60, 120)):
            model = rng.choice(ml_models)
            churn_score = None
            segment = ""
            recommendation_plan = None
            if model.task_type == MLModel.TASK_CHURN:
                churn_score = Decimal(str(round(rng.uniform(0.02, 0.95), 2)))
            elif model.task_type == MLModel.TASK_SEGMENT:
                segment = rng.choice(["prime", "value", "trial", "hybrid"])
            elif model.task_type == MLModel.TASK_RECOMMEND:
                recommendation_plan = rng.choice(plans)
            results.append(MLResult.objects.create(model=model, client=rng.choice(clients), churn_score=churn_score, segment_label=segment, recommendation_plan=recommendation_plan, raw_json=""))
        return results

    def _seed_audit_events(self, rng: random.Random, users, now, refs):
        all_users: list[User] = users["all"]
        events: list[AuditEvent] = []
        for _ in range(rng.randint(50, 150)):
            created_at = now - timedelta(days=rng.randint(0, 10), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
            event = AuditEvent.objects.create(
                actor_user=rng.choice(all_users) if rng.random() < 0.85 else None,
                action_ref=refs["audit_action"][rng.choice(["create", "update", "sync", "delete", "import"])],
                entity_ref=refs["audit_entity"][rng.choice(["memberships", "payments", "users", "attendances", "bookings", "leads"])],
                result_ref=refs["audit_result"][rng.choices(["success", "processed", "review", "failed"], weights=[70, 15, 10, 5], k=1)[0]],
                payload="",
            )
            AuditEvent.objects.filter(pk=event.pk).update(created_at=created_at)
            events.append(event)
        return events
