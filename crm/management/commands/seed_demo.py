from __future__ import annotations

import random
from datetime import datetime, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from crm.models import (
    Attendance,
    AuditEvent,
    Booking,
    Branch,
    Client,
    Freeze,
    Interaction,
    Lead,
    Membership,
    MLModel,
    MLResult,
    Payment,
    Plan,
    Role,
    Room,
    ScheduleSlot,
    Task,
    TaskComment,
    User,
    UserRole,
)


class Command(BaseCommand):
    help = "Seed demo data for Спортфитнес CRM (NeonPulseCRM)."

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

        self.stdout.write("Creating users…")
        users = self._seed_users(rng, branches, roles)

        self.stdout.write("Creating clients…")
        clients = self._seed_clients(rng, branches, now)

        self.stdout.write("Creating leads…")
        managers = users["manager"]
        leads = self._seed_leads(rng, branches, clients, managers, now)

        self.stdout.write("Creating interactions…")
        performers = users["staff"] + users["manager"]
        interactions = self._seed_interactions(rng, branches, leads, clients, performers, now)

        self.stdout.write("Creating plans…")
        plans = self._seed_plans(rng)

        self.stdout.write("Creating memberships + freezes…")
        memberships, freezes = self._seed_memberships_and_freezes(rng, branches, clients, plans, managers, now)

        self.stdout.write("Creating rooms + schedule slots…")
        trainers = users["trainer"]
        rooms = self._seed_rooms(rng, branches)
        slots = self._seed_slots(rng, branches, rooms, trainers, now)

        self.stdout.write("Creating bookings…")
        staff_users = users["staff"] + users["manager"]
        bookings = self._seed_bookings(rng, clients, memberships, slots, staff_users, now)

        self.stdout.write("Creating attendances…")
        attendances = self._seed_attendances(rng, clients, memberships, slots, bookings, trainers, now)

        self.stdout.write("Creating payments…")
        payments = self._seed_payments(rng, branches, clients, memberships, staff_users, plans, now)

        self.stdout.write("Creating tasks + comments…")
        tasks, task_comments = self._seed_tasks_and_comments(rng, branches, leads, clients, users, now)

        self.stdout.write("Creating ML models + results…")
        ml_models = self._seed_ml_models(rng)
        ml_results = self._seed_ml_results(rng, ml_models, clients, plans, now)

        self.stdout.write("Creating audit events…")
        audit_events = self._seed_audit_events(rng, users, now)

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
        TaskComment.objects.all().delete()
        Task.objects.all().delete()
        Attendance.objects.all().delete()
        Booking.objects.all().delete()
        ScheduleSlot.objects.all().delete()
        Room.objects.all().delete()
        Freeze.objects.all().delete()
        Payment.objects.all().delete()
        Membership.objects.all().delete()
        Interaction.objects.all().delete()
        Lead.objects.all().delete()
        MLResult.objects.all().delete()
        MLModel.objects.all().delete()
        AuditEvent.objects.all().delete()
        Client.objects.all().delete()
        UserRole.objects.all().delete()
        User.objects.all().delete()
        Role.objects.all().delete()
        Branch.objects.all().delete()
        Plan.objects.all().delete()

    def _seed_users(self, rng: random.Random, branches: list[Branch], roles: dict[str, Role]):
        roster = [
            ("admin@pulseforge.club", "Админ Пульса", ["admin"]),
            ("manager@pulseforge.club", "Менеджер Смены", ["manager"]),
            ("staff@pulseforge.club", "Ресепшн Команда", ["staff"]),
            ("trainer.marina@pulseforge.club", "Марина Белова", ["trainer"]),
            ("trainer.ilya@pulseforge.club", "Илья Соколов", ["trainer"]),
            ("trainer.sabina@pulseforge.club", "Сабина Каримова", ["trainer"]),
            ("trainer.denis@pulseforge.club", "Денис Власов", ["trainer"]),
            ("sales.anna@pulseforge.club", "Анна Смирнова", ["staff"]),
            ("manager.artem@pulseforge.club", "Артём Никифоров", ["manager"]),
            ("staff.pavel@pulseforge.club", "Павел Орлов", ["staff"]),
        ]
        created: list[User] = []
        for idx, (email, full_name, role_keys) in enumerate(roster):
            branch = branches[idx % len(branches)]
            created.append(
                User.objects.create(
                    email=email,
                    full_name=full_name,
                    phone=f"+7 9{rng.randint(10, 99)} {rng.randint(100, 999)}-{rng.randint(10, 99)}-{rng.randint(10, 99)}",
                    branch=branch,
                    is_active=True,
                )
            )
            for role_key in role_keys:
                UserRole.objects.create(user=created[-1], role=roles[role_key])

        def by_role(key: str) -> list[User]:
            role = roles[key]
            return list(User.objects.filter(user_roles__role=role).distinct())

        return {
            "all": created,
            "admin": by_role("admin"),
            "manager": by_role("manager"),
            "staff": by_role("staff"),
            "trainer": by_role("trainer"),
        }

    def _seed_clients(self, rng: random.Random, branches: list[Branch], now) -> list[Client]:
        base_names = [
            "Алина Ковалева",
            "Игорь Кочетов",
            "Мария Нейман",
            "Роман Дубровин",
            "Людмила Сова",
            "Екатерина Туманова",
            "Сергей Левин",
            "Полина Миронова",
            "Дмитрий Воронов",
            "Ольга Рысина",
        ]
        first_names = ["Артём", "Наталья", "Кирилл", "Елена", "Станислав", "Виктория", "Илья", "Софья"]
        last_names = ["Кузнецов", "Савельева", "Романова", "Котов", "Андреев", "Синицина", "Громов", "Мельник"]

        clients: list[Client] = []
        for i in range(rng.randint(30, 60)):
            if i < len(base_names):
                full_name = base_names[i]
            else:
                full_name = f"{rng.choice(first_names)} {rng.choice(last_names)}"
            branch = rng.choice(branches)
            status = rng.choices(
                [Client.STATUS_ACTIVE, Client.STATUS_PROSPECT, Client.STATUS_FROZEN, Client.STATUS_EXPIRED],
                weights=[70, 10, 10, 10],
                k=1,
            )[0]
            joined_on = (now - timedelta(days=rng.randint(10, 650))).date()
            safe_email = f"client{i+1}@pulseforge.club"
            clients.append(
                Client.objects.create(
                    branch=branch,
                    full_name=full_name,
                    phone=f"+7 9{rng.randint(10, 99)} {rng.randint(100, 999)}-{rng.randint(10, 99)}-{rng.randint(10, 99)}",
                    email=safe_email,
                    status=status,
                    joined_on=joined_on,
                    is_active=status != Client.STATUS_EXPIRED,
                    consent_sms=rng.random() > 0.05,
                    consent_email=rng.random() > 0.1,
                    consent_telegram=rng.random() > 0.2,
                    notes="Фокус на функциональном тренинге, удобные слоты после 18:00." if i == 0 else "",
                )
            )
        return clients

    def _seed_leads(
        self,
        rng: random.Random,
        branches: list[Branch],
        clients: list[Client],
        managers: list[User],
        now,
    ) -> list[Lead]:
        statuses = [Lead.STATUS_NEW, Lead.STATUS_QUALIFIED, Lead.STATUS_WON, Lead.STATUS_LOST]
        sources = ["Instagram", "Referral", "Landing", "Walk-in", "Telegram"]
        leads: list[Lead] = []
        for _ in range(rng.randint(15, 30)):
            branch = rng.choice(branches)
            manager = rng.choice(managers) if managers else None
            attach_client = rng.random() < 0.4
            client = rng.choice(clients) if attach_client else None
            full_name = (client.full_name if client else f"Лид {rng.randint(1000, 9999)}")
            leads.append(
                Lead.objects.create(
                    branch=branch,
                    full_name=full_name,
                    phone=f"+7 9{rng.randint(10, 99)} {rng.randint(100, 999)}-{rng.randint(10, 99)}-{rng.randint(10, 99)}",
                    email=(client.email if client else ""),
                    source=rng.choice(sources),
                    status=rng.choices(statuses, weights=[50, 25, 15, 10], k=1)[0],
                    client=client,
                    manager=manager,
                )
            )
        return leads

    def _seed_interactions(
        self,
        rng: random.Random,
        branches: list[Branch],
        leads: list[Lead],
        clients: list[Client],
        performers: list[User],
        now,
    ) -> list[Interaction]:
        kinds = ["Retention", "Trial follow-up", "Upsell PT", "Reminder", "Подтверждение записи", "Отправлен чек"]
        channels = ["Call", "Telegram", "Email"]
        statuses = [
            Interaction.STATUS_PLANNED,
            Interaction.STATUS_QUEUED,
            Interaction.STATUS_SENT,
            Interaction.STATUS_COMPLETED,
        ]
        interactions: list[Interaction] = []
        for _ in range(rng.randint(80, 150)):
            branch = rng.choice(branches)
            user = rng.choice(performers) if performers else User.objects.first()
            occurred_at = now - timedelta(days=rng.randint(0, 30), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
            if rng.random() < 0.55:
                lead = rng.choice(leads)
                client = lead.client if lead.client and rng.random() < 0.6 else None
            else:
                lead = None
                client = rng.choice(clients)
            interactions.append(
                Interaction.objects.create(
                    branch=branch,
                    user=user,
                    lead=lead,
                    client=client,
                    kind=rng.choice(kinds),
                    channel=rng.choice(channels),
                    status=rng.choice(statuses),
                    occurred_at=occurred_at,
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
        plans: list[Plan] = []
        for name, description, price, duration in catalog[: rng.randint(6, 10)]:
            plans.append(Plan.objects.create(name=name, description=description, price=price, duration_days=duration, is_active=True))
        return plans

    def _seed_memberships_and_freezes(
        self,
        rng: random.Random,
        branches: list[Branch],
        clients: list[Client],
        plans: list[Plan],
        managers: list[User],
        now,
    ):
        memberships: list[Membership] = []
        freezes: list[Freeze] = []
        for client in rng.sample(clients, k=min(len(clients), rng.randint(40, 80))):
            plan = rng.choice(plans)
            branch = client.branch
            manager = rng.choice(managers) if managers else None
            starts_on = (now - timedelta(days=rng.randint(0, 90))).date()
            ends_on = starts_on + timedelta(days=plan.duration_days)
            status = rng.choices(
                [Membership.STATUS_ACTIVE, Membership.STATUS_COMPLETED, Membership.STATUS_EXPIRED, Membership.STATUS_FROZEN],
                weights=[65, 15, 10, 10],
                k=1,
            )[0]
            visits_total = 16 if "16" in plan.name else (0 if "Unlimited" in plan.name else rng.choice([8, 12, 24]))
            visits_used = 0 if visits_total == 0 else rng.randint(0, visits_total)
            membership = Membership.objects.create(
                client=client,
                plan=plan,
                branch=branch,
                manager=manager,
                status=status,
                starts_on=starts_on,
                ends_on=ends_on,
                price=plan.price,
                visits_total=visits_total,
                visits_used=visits_used,
                auto_renew=rng.random() < 0.25,
            )
            memberships.append(membership)

            if status == Membership.STATUS_FROZEN and rng.random() < 0.7:
                for _ in range(rng.randint(1, 2)):
                    freeze_start = starts_on + timedelta(days=rng.randint(0, max(1, plan.duration_days // 2)))
                    freeze_end = freeze_start + timedelta(days=rng.randint(3, 10))
                    freezes.append(
                        Freeze.objects.create(
                            membership=membership,
                            starts_on=freeze_start,
                            ends_on=min(freeze_end, ends_on),
                            reason=rng.choice(["Vacation", "Sick leave", "Business trip"]),
                        )
                    )
        return memberships, freezes

    def _seed_rooms(self, rng: random.Random, branches: list[Branch]) -> list[Room]:
        room_names = ["Blue", "Arena", "Zen", "Pulse Lab", "Cycle", "Studio A", "Studio B", "Box"]
        rooms: list[Room] = []
        for branch in branches:
            for name in rng.sample(room_names, k=rng.randint(3, 6)):
                rooms.append(Room.objects.create(branch=branch, name=name, capacity=rng.choice([12, 16, 20, 24]), is_active=True))
        return rooms

    def _seed_slots(self, rng: random.Random, branches: list[Branch], rooms: list[Room], trainers: list[User], now):
        titles = ["HIIT Pulse", "Boxing Pro", "Yoga Restore", "TRX Core", "Mobility Lab", "Functional", "Pilates", "Strength"]
        slots: list[ScheduleSlot] = []
        start_day = (now - timedelta(days=1)).date()
        for day_offset in range(0, 14):
            day = start_day + timedelta(days=day_offset)
            for _ in range(rng.randint(4, 10)):
                branch = rng.choice(branches)
                room = rng.choice([r for r in rooms if r.branch_id == branch.id])
                trainer = rng.choice(trainers) if trainers else User.objects.first()
                start_hour = rng.choice([7, 8, 9, 12, 13, 18, 19, 20])
                start_minute = rng.choice([0, 30])
                starts_at = timezone.make_aware(datetime(day.year, day.month, day.day, start_hour, start_minute))
                ends_at = starts_at + timedelta(minutes=55)
                slots.append(
                    ScheduleSlot.objects.create(
                        branch=branch,
                        room=room,
                        trainer=trainer,
                        title=rng.choice(titles),
                        starts_at=starts_at,
                        ends_at=ends_at,
                        capacity=room.capacity,
                        status=rng.choices(
                            [ScheduleSlot.STATUS_AVAILABLE, ScheduleSlot.STATUS_PLANNED, ScheduleSlot.STATUS_CANCELED],
                            weights=[85, 10, 5],
                            k=1,
                        )[0],
                    )
                )
        return slots

    def _seed_bookings(
        self,
        rng: random.Random,
        clients: list[Client],
        memberships: list[Membership],
        slots: list[ScheduleSlot],
        staff_users: list[User],
        now,
    ) -> list[Booking]:
        memberships_by_client: dict[int, list[Membership]] = {}
        for m in memberships:
            memberships_by_client.setdefault(m.client_id, []).append(m)

        bookings: list[Booking] = []
        chosen_slots = rng.sample(slots, k=min(len(slots), rng.randint(120, 240)))
        for slot in chosen_slots:
            client = rng.choice(clients)
            membership = rng.choice(memberships_by_client.get(client.id, [])) if rng.random() < 0.8 else None
            created_by = rng.choice(staff_users) if staff_users else None
            booked_at = now - timedelta(days=rng.randint(0, 10), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
            status = rng.choices(
                [Booking.STATUS_BOOKED, Booking.STATUS_WAITLIST, Booking.STATUS_PLANNED, Booking.STATUS_CANCELED],
                weights=[70, 10, 10, 10],
                k=1,
            )[0]
            try:
                bookings.append(
                    Booking.objects.create(
                        slot=slot,
                        client=client,
                        membership=membership,
                        status=status,
                        booked_at=booked_at,
                        created_by=created_by,
                        notes="",
                    )
                )
            except Exception:
                continue
        return bookings

    def _seed_attendances(
        self,
        rng: random.Random,
        clients: list[Client],
        memberships: list[Membership],
        slots: list[ScheduleSlot],
        bookings: list[Booking],
        trainers: list[User],
        now,
    ) -> list[Attendance]:
        memberships_by_client: dict[int, list[Membership]] = {}
        for m in memberships:
            memberships_by_client.setdefault(m.client_id, []).append(m)

        attendances: list[Attendance] = []
        for _ in range(rng.randint(80, 200)):
            with_booking = rng.random() < 0.7 and bookings
            if with_booking:
                booking = rng.choice(bookings)
                client = booking.client
                slot = booking.slot
            else:
                booking = None
                client = rng.choice(clients)
                slot = rng.choice(slots)
            membership = booking.membership if booking and booking.membership else (
                rng.choice(memberships_by_client.get(client.id, [])) if rng.random() < 0.8 else None
            )
            visited_at = slot.starts_at + timedelta(minutes=rng.choice([0, 2, 5, 0, 0, 3]))
            status = rng.choices(
                [Attendance.STATUS_COUNTED, Attendance.STATUS_COMPLETED, Attendance.STATUS_LATE, Attendance.STATUS_NO_SHOW],
                weights=[60, 20, 10, 10],
                k=1,
            )[0]
            marked_by = rng.choice(trainers) if trainers and rng.random() < 0.8 else None
            attendances.append(
                Attendance.objects.create(
                    client=client,
                    slot=slot,
                    booking=booking,
                    membership=membership,
                    visited_at=visited_at,
                    status=status,
                    marked_by=marked_by,
                )
            )
            if membership and membership.visits_total > 0 and status in {Attendance.STATUS_COUNTED, Attendance.STATUS_COMPLETED}:
                membership.visits_used = min(membership.visits_total, membership.visits_used + 1)
                membership.save(update_fields=["visits_used"])
        return attendances

    def _seed_payments(
        self,
        rng: random.Random,
        branches: list[Branch],
        clients: list[Client],
        memberships: list[Membership],
        staff_users: list[User],
        plans: list[Plan],
        now,
    ) -> list[Payment]:
        memberships_by_client: dict[int, list[Membership]] = {}
        for m in memberships:
            memberships_by_client.setdefault(m.client_id, []).append(m)

        payments: list[Payment] = []
        for _ in range(rng.randint(60, 160)):
            client = rng.choice(clients)
            membership = rng.choice(memberships_by_client.get(client.id, [])) if rng.random() < 0.7 else None
            branch = membership.branch if membership else client.branch
            created_by = rng.choice(staff_users) if staff_users else None
            paid_at = now - timedelta(days=rng.randint(0, 45), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
            status = rng.choices([Payment.STATUS_PAID, Payment.STATUS_PENDING, Payment.STATUS_FAILED], weights=[80, 15, 5], k=1)[0]
            method = rng.choices([Payment.METHOD_CARD, Payment.METHOD_SBP, Payment.METHOD_CASH], weights=[70, 20, 10], k=1)[0]
            if membership:
                amount = membership.price
            else:
                amount = rng.choice(plans).price
            payments.append(
                Payment.objects.create(
                    client=client,
                    membership=membership,
                    branch=branch,
                    amount=amount,
                    paid_at=paid_at,
                    method=method,
                    status=status,
                    created_by=created_by,
                    comment=rng.choice(["Продление", "Первый платеж", "Апгрейд", "PT", ""]),
                )
            )
        return payments

    def _seed_tasks_and_comments(self, rng: random.Random, branches: list[Branch], leads: list[Lead], clients: list[Client], users, now):
        all_users: list[User] = users["all"]
        tasks: list[Task] = []
        comments: list[TaskComment] = []
        titles = ["Follow-up", "Upsell", "Reminder", "Подготовить предложение", "Назначить пробное", "Обновить статус"]
        for _ in range(rng.randint(40, 100)):
            branch = rng.choice(branches)
            author = rng.choice(all_users)
            assignee = rng.choice(all_users)
            attach_to_lead = rng.random() < 0.55
            lead = rng.choice(leads) if attach_to_lead else None
            client = (lead.client if lead and lead.client else rng.choice(clients)) if not attach_to_lead or rng.random() < 0.3 else None
            due_at = now + timedelta(days=rng.randint(-3, 10), hours=rng.randint(0, 23))
            task = Task.objects.create(
                branch=branch,
                lead=lead,
                client=client,
                author=author,
                assignee=assignee,
                title=rng.choice(titles),
                description=rng.choice(["", "Связаться и уточнить цели.", "Подтвердить запись на слот.", "Отправить варианты тарифов."]),
                status=rng.choices(
                    [Task.STATUS_OPEN, Task.STATUS_IN_PROGRESS, Task.STATUS_DONE, Task.STATUS_CANCELED],
                    weights=[45, 25, 25, 5],
                    k=1,
                )[0],
                due_at=due_at,
            )
            tasks.append(task)
            for _ in range(rng.randint(0, 3)):
                comments.append(
                    TaskComment.objects.create(
                        task=task,
                        author=rng.choice(all_users),
                        body=rng.choice(["Ок, взял.", "Нужна доп. информация.", "Клиент подтвердил.", "Перенесли на завтра."]),
                    )
                )
        extra_comments_target = rng.randint(80, 160) - len(comments)
        for _ in range(max(0, extra_comments_target)):
            task = rng.choice(tasks)
            comments.append(TaskComment.objects.create(task=task, author=rng.choice(all_users), body="Коммент из демо."))
        return tasks, comments

    def _seed_ml_models(self, rng: random.Random) -> list[MLModel]:
        models: list[MLModel] = []
        names = ["PulseChurn", "PulseSegment", "PulseRecommend"]
        for task_type, name in [
            (MLModel.TASK_CHURN, names[0]),
            (MLModel.TASK_SEGMENT, names[1]),
            (MLModel.TASK_RECOMMEND, names[2]),
        ]:
            if rng.random() < 0.9:
                models.append(MLModel.objects.create(name=name, task_type=task_type, version="v1", is_active=True))
        while len(models) < rng.randint(2, 5):
            models.append(
                MLModel.objects.create(
                    name=rng.choice(names),
                    task_type=rng.choice([MLModel.TASK_CHURN, MLModel.TASK_SEGMENT, MLModel.TASK_RECOMMEND]),
                    version=f"v{rng.randint(2,4)}",
                    is_active=False,
                )
            )
        return models

    def _seed_ml_results(self, rng: random.Random, ml_models: list[MLModel], clients: list[Client], plans: list[Plan], now):
        results: list[MLResult] = []
        for _ in range(rng.randint(60, 120)):
            model = rng.choice(ml_models)
            client = rng.choice(clients)
            churn_score = None
            segment = ""
            recommendation_plan = None
            if model.task_type == MLModel.TASK_CHURN:
                churn_score = Decimal(str(round(rng.uniform(0.02, 0.95), 2)))
            elif model.task_type == MLModel.TASK_SEGMENT:
                segment = rng.choice(["prime", "value", "trial", "hybrid"])
            elif model.task_type == MLModel.TASK_RECOMMEND:
                recommendation_plan = rng.choice(plans)
            results.append(
                MLResult.objects.create(
                    model=model,
                    client=client,
                    churn_score=churn_score,
                    segment_label=segment,
                    recommendation_plan=recommendation_plan,
                    raw_json="",
                )
            )
        return results

    def _seed_audit_events(self, rng: random.Random, users, now):
        all_users: list[User] = users["all"]
        actions = ["create", "update", "sync", "delete", "import"]
        entities = ["memberships", "payments", "users", "attendances", "bookings", "leads"]
        results = ["success", "processed", "review", "failed"]
        events: list[AuditEvent] = []
        for _ in range(rng.randint(50, 150)):
            actor = rng.choice(all_users) if rng.random() < 0.85 else None
            created_at = now - timedelta(days=rng.randint(0, 10), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
            events.append(
                AuditEvent.objects.create(
                    actor_user=actor,
                    action=rng.choice(actions),
                    entity=rng.choice(entities),
                    result=rng.choices(results, weights=[70, 15, 10, 5], k=1)[0],
                    payload="",
                )
            )
            # backdate (auto_now_add prevents direct set on create in admin UI; adjust post-save)
            AuditEvent.objects.filter(pk=events[-1].pk).update(created_at=created_at)
        return events
