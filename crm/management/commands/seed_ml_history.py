from __future__ import annotations

import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from crm.models import (
    Attendance,
    AttendanceStatus,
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
    Membership,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Plan,
    Role,
    Room,
    ScheduleSlot,
    ScheduleSlotStatus,
    User,
    UserRole,
)


RUN_NOTE_PREFIX = "[ml-history]"
SYNTHETIC_EMAIL_DOMAIN = "ml.synthetic.local"
SYNTHETIC_BRANCH_PREFIX = "ML Synthetic"
SYNTHETIC_PLAN_PREFIX = "ML Synthetic"
SYNTHETIC_ROOM_PREFIX = "ML-"
SYNTHETIC_SLOT_PREFIX = "ML "
ACTIVE_CLIENT_STATUS = Client.STATUS_ACTIVE
EXPIRED_CLIENT_STATUS = Client.STATUS_EXPIRED
FROZEN_CLIENT_STATUS = Client.STATUS_FROZEN
PROSPECT_CLIENT_STATUS = Client.STATUS_PROSPECT


@dataclass(frozen=True)
class ProfileConfig:
    key: str
    label: str
    weight: float
    weekly_range: tuple[float, float]
    cancel_probability: float
    no_show_probability: float
    late_probability: float
    interaction_multiplier: float


@dataclass(frozen=True)
class MembershipScenario:
    plan: Plan
    starts_on: date
    ends_on: date
    created_at: datetime
    price: Decimal
    visits_total: int
    auto_renew: bool
    intensity_scale: float
    allow_freeze: bool
    profile_phase: str


PROFILE_LIBRARY: dict[str, ProfileConfig] = {
    "loyal": ProfileConfig("loyal", "Лояльный", 0.24, (2.2, 4.0), 0.05, 0.03, 0.05, 1.0),
    "fading": ProfileConfig("fading", "Затухающий", 0.20, (1.4, 3.2), 0.12, 0.08, 0.07, 1.3),
    "chaotic": ProfileConfig("chaotic", "Хаотичный", 0.18, (0.8, 2.8), 0.20, 0.12, 0.10, 1.15),
    "premium": ProfileConfig("premium", "Премиум", 0.14, (2.5, 4.5), 0.04, 0.02, 0.04, 0.9),
    "trial-drop": ProfileConfig("trial-drop", "Пробный и ушел", 0.12, (0.6, 1.6), 0.10, 0.06, 0.04, 0.8),
    "reactivated": ProfileConfig("reactivated", "Вернулся после паузы", 0.12, (1.2, 3.0), 0.09, 0.06, 0.06, 1.2),
}


class Command(BaseCommand):
    help = "Generate realistic synthetic history for churn-model training."

    def add_arguments(self, parser):
        parser.add_argument("--clients", type=int, default=3000)
        parser.add_argument("--months", type=int, default=18)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--reset", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        clients_count = options["clients"]
        months = options["months"]
        seed = options["seed"]
        reset = options["reset"]

        if clients_count <= 0:
            raise CommandError("--clients must be positive.")
        if months <= 0:
            raise CommandError("--months must be positive.")

        rng = random.Random(seed)
        today = timezone.localdate()
        history_start = today - timedelta(days=months * 30)

        if reset:
            self.stdout.write("Resetting previous synthetic ML history…")
            self._reset_existing_synthetic_history()

        refs = self._ensure_reference_data()
        roles = self._ensure_roles()
        branches = self._ensure_branches()
        users_by_branch = self._ensure_users(branches, roles)
        plans = self._ensure_plans()
        rooms_by_branch = self._ensure_rooms(branches)
        slots_by_branch_date = self._ensure_slots(
            branches=branches,
            rooms_by_branch=rooms_by_branch,
            users_by_branch=users_by_branch,
            refs=refs,
            start_date=history_start,
            end_date=today,
        )

        profile_sequence = self._build_profile_sequence(clients_count, rng)
        clients = self._seed_clients(
            branches=branches,
            refs=refs,
            profiles=profile_sequence,
            history_start=history_start,
            today=today,
            seed=seed,
            rng=rng,
        )
        self._seed_consents(clients, refs, rng)

        counts = Counter()
        profile_counts = Counter()
        churn_like_clients = 0
        profile_by_client_id = {client.id: profile for client, profile in zip(clients, profile_sequence)}
        synthetic_clients = list(Client.objects.filter(id__in=[client.id for client in clients]).select_related("branch"))
        for client in synthetic_clients:
            profile_key = profile_by_client_id.get(client.id, self._extract_profile(client.notes))
            profile_counts[profile_key] += 1
            result = self._seed_client_history(
                client=client,
                profile_key=profile_key,
                refs=refs,
                plans=plans,
                users_by_branch=users_by_branch,
                slots_by_branch_date=slots_by_branch_date,
                today=today,
                rng=rng,
            )
            counts.update(result["counts"])
            if result["is_churn_like"]:
                churn_like_clients += 1
            client.status_ref = refs["client_status"][result["current_status"]]

        Client.objects.bulk_update(synthetic_clients, ["status_ref"])

        summary = (
            f"ML history seed complete: clients={len(synthetic_clients)}, "
            f"memberships={counts['memberships']}, payments={counts['payments']}, "
            f"bookings={counts['bookings']}, attendances={counts['attendances']}, "
            f"interactions={counts['interactions']}, freezes={counts['freezes']}, "
            f"slots={sum(len(day_slots) for branch_slots in slots_by_branch_date.values() for day_slots in branch_slots.values())}, "
            f"churn_like_clients={churn_like_clients}"
        )
        self.stdout.write(self.style.SUCCESS(summary))
        self.stdout.write(
            "Profiles: " + ", ".join(f"{profile}={profile_counts[profile]}" for profile in PROFILE_LIBRARY)
        )

    def _batched(self, values: list[int], batch_size: int = 500):
        for start in range(0, len(values), batch_size):
            yield values[start : start + batch_size]

    def _raw_delete_batched(self, model, field_name: str, values: list[int], batch_size: int = 500) -> None:
        if not values:
            return
        for value_batch in self._batched(values, batch_size=batch_size):
            queryset = model.objects.filter(**{f"{field_name}__in": value_batch})
            queryset._raw_delete(queryset.db)

    def _reset_existing_synthetic_history(self) -> None:
        client_ids = list(Client.objects.filter(email__endswith=f"@{SYNTHETIC_EMAIL_DOMAIN}").values_list("id", flat=True))
        user_ids = list(User.objects.filter(email__endswith=f"@{SYNTHETIC_EMAIL_DOMAIN}").values_list("id", flat=True))
        membership_ids: list[int] = []
        for client_batch in self._batched(client_ids):
            membership_ids.extend(
                Membership.objects.filter(client_id__in=client_batch).values_list("id", flat=True)
            )
        slot_ids = list(
            ScheduleSlot.objects.filter(title__startswith=SYNTHETIC_SLOT_PREFIX).values_list("id", flat=True)
        )
        room_ids = list(Room.objects.filter(name__startswith=SYNTHETIC_ROOM_PREFIX).values_list("id", flat=True))
        branch_ids = list(Branch.objects.filter(name__startswith=SYNTHETIC_BRANCH_PREFIX).values_list("id", flat=True))

        self._raw_delete_batched(Attendance, "client_id", client_ids)
        self._raw_delete_batched(Booking, "client_id", client_ids)
        self._raw_delete_batched(Freeze, "membership_id", membership_ids)
        self._raw_delete_batched(Payment, "client_id", client_ids)
        self._raw_delete_batched(Membership, "client_id", client_ids)
        self._raw_delete_batched(Interaction, "client_id", client_ids)
        self._raw_delete_batched(ClientConsent, "client_id", client_ids)
        self._raw_delete_batched(Client, "id", client_ids)
        self._raw_delete_batched(ScheduleSlot, "id", slot_ids)
        self._raw_delete_batched(Room, "id", room_ids)
        self._raw_delete_batched(UserRole, "user_id", user_ids)
        self._raw_delete_batched(User, "id", user_ids)

        plan_queryset = Plan.objects.filter(name__startswith=SYNTHETIC_PLAN_PREFIX)
        plan_queryset._raw_delete(plan_queryset.db)
        self._raw_delete_batched(Branch, "id", branch_ids)

    def _ensure_reference_data(self):
        def create_map(model, pairs):
            mapping = {}
            for code, label in pairs:
                entry, _ = model.objects.get_or_create(code=code, defaults={"label": label})
                mapping[code] = entry
            return mapping

        return {
            "client_status": create_map(
                ClientStatus,
                [
                    (ACTIVE_CLIENT_STATUS, "Active"),
                    (PROSPECT_CLIENT_STATUS, "Prospect"),
                    (FROZEN_CLIENT_STATUS, "Frozen"),
                    (EXPIRED_CLIENT_STATUS, "Expired"),
                ],
            ),
            "slot_status": create_map(
                ScheduleSlotStatus,
                [
                    (ScheduleSlot.STATUS_AVAILABLE, "Available"),
                    (ScheduleSlot.STATUS_PLANNED, "Planned"),
                    (ScheduleSlot.STATUS_CANCELED, "Canceled"),
                ],
            ),
            "booking_status": create_map(
                BookingStatus,
                [
                    (Booking.STATUS_BOOKED, "Booked"),
                    (Booking.STATUS_WAITLIST, "Waitlist"),
                    (Booking.STATUS_PLANNED, "Planned"),
                    (Booking.STATUS_CANCELED, "Canceled"),
                ],
            ),
            "attendance_status": create_map(
                AttendanceStatus,
                [
                    (Attendance.STATUS_COUNTED, "Counted"),
                    (Attendance.STATUS_COMPLETED, "Completed"),
                    (Attendance.STATUS_LATE, "Late"),
                    (Attendance.STATUS_NO_SHOW, "No show"),
                ],
            ),
            "payment_status": create_map(
                PaymentStatus,
                [
                    (Payment.STATUS_PAID, "Paid"),
                    (Payment.STATUS_PENDING, "Pending"),
                    (Payment.STATUS_FAILED, "Failed"),
                ],
            ),
            "payment_method": create_map(
                PaymentMethod,
                [
                    (Payment.METHOD_CARD, "Card"),
                    (Payment.METHOD_SBP, "SBP"),
                    (Payment.METHOD_CASH, "Cash"),
                ],
            ),
            "interaction_kind": create_map(
                InteractionKind,
                [
                    ("retention", "Retention"),
                    ("trial_follow_up", "Trial follow-up"),
                    ("upsell_pt", "Upsell PT"),
                    ("reminder", "Reminder"),
                    ("booking_confirmation", "Booking confirmation"),
                    ("receipt_sent", "Receipt sent"),
                ],
            ),
            "interaction_channel": create_map(
                InteractionChannel,
                [("call", "Call"), ("telegram", "Telegram"), ("email", "Email")],
            ),
            "interaction_status": create_map(
                InteractionStatus,
                [
                    (Interaction.STATUS_PLANNED, "Planned"),
                    (Interaction.STATUS_QUEUED, "Queued"),
                    (Interaction.STATUS_SENT, "Sent"),
                    (Interaction.STATUS_COMPLETED, "Completed"),
                ],
            ),
            "freeze_reason": create_map(
                FreezeReason,
                [("vacation", "Vacation"), ("sick_leave", "Sick leave"), ("business_trip", "Business trip")],
            ),
            "consent_channel": create_map(
                ConsentChannel,
                [("sms", "SMS"), ("email", "Email"), ("telegram", "Telegram")],
            ),
        }

    def _ensure_roles(self):
        mapping = {}
        for key, label in (
            ("admin", "Admin"),
            ("staff", "Staff"),
            ("trainer", "Trainer"),
            ("manager", "Manager"),
            ("client", "Client"),
        ):
            role, _ = Role.objects.get_or_create(key=key, defaults={"label": label})
            mapping[key] = role
        return mapping

    def _ensure_branches(self) -> list[Branch]:
        branches: list[Branch] = []
        for name, city in (
            (f"{SYNTHETIC_BRANCH_PREFIX} Центр", "Moscow"),
            (f"{SYNTHETIC_BRANCH_PREFIX} Север", "Moscow"),
            (f"{SYNTHETIC_BRANCH_PREFIX} Юг", "Moscow"),
        ):
            branch, _ = Branch.objects.get_or_create(name=name, defaults={"city": city, "is_active": True})
            branches.append(branch)
        return branches

    def _ensure_users(self, branches: list[Branch], roles: dict[str, Role]):
        users_by_branch: dict[int, dict[str, list[User]]] = defaultdict(lambda: {"manager": [], "staff": [], "trainer": []})
        start_index = User.objects.filter(email__endswith=f"@{SYNTHETIC_EMAIL_DOMAIN}").count()
        for branch_index, branch in enumerate(branches, start=1):
            for role_key, total in (("manager", 1), ("staff", 2), ("trainer", 3)):
                for role_offset in range(total):
                    unique_index = start_index + branch_index * 10 + role_offset
                    email = f"ml.synthetic.{role_key}.{unique_index}@{SYNTHETIC_EMAIL_DOMAIN}"
                    defaults = {
                        "full_name": f"ML {role_key.title()} {branch_index}-{role_offset + 1}",
                        "phone": f"+7 999 {branch_index}{role_offset}0-00-00",
                        "branch": branch,
                        "is_active": True,
                        "is_staff": role_key in {"manager", "staff"},
                    }
                    user, created = User.objects.get_or_create(email=email, defaults=defaults)
                    if created:
                        user.set_password("PulseForgeDemo123!")
                        user.save(update_fields=["password"])
                    UserRole.objects.get_or_create(user=user, role=roles[role_key])
                    users_by_branch[branch.id][role_key].append(user)
        return users_by_branch

    def _ensure_plans(self) -> dict[str, Plan]:
        plan_specs = {
            "trial": ("14 Intro", Decimal("1490.00"), 14),
            "basic": ("30 Base", Decimal("3290.00"), 30),
            "plus": ("30 Plus", Decimal("3990.00"), 30),
            "quarter": ("90 Flow", Decimal("9490.00"), 90),
            "premium": ("180 Premium", Decimal("17990.00"), 180),
        }
        plans: dict[str, Plan] = {}
        for key, (label, price, duration) in plan_specs.items():
            plan, _ = Plan.objects.get_or_create(
                name=f"{SYNTHETIC_PLAN_PREFIX} {label}",
                defaults={
                    "description": "Synthetic plan for ML training history.",
                    "price": price,
                    "duration_days": duration,
                    "is_active": True,
                },
            )
            plans[key] = plan
        return plans

    def _ensure_rooms(self, branches: list[Branch]) -> dict[int, list[Room]]:
        rooms_by_branch: dict[int, list[Room]] = defaultdict(list)
        for branch in branches:
            for room_name, capacity in (
                (f"{SYNTHETIC_ROOM_PREFIX} Studio A", 18),
                (f"{SYNTHETIC_ROOM_PREFIX} Studio B", 16),
                (f"{SYNTHETIC_ROOM_PREFIX} Gym Floor", 24),
            ):
                room, _ = Room.objects.get_or_create(
                    branch=branch,
                    name=room_name,
                    defaults={"capacity": capacity, "is_active": True},
                )
                rooms_by_branch[branch.id].append(room)
        return rooms_by_branch

    def _ensure_slots(self, *, branches, rooms_by_branch, users_by_branch, refs, start_date, end_date):
        existing_slots = ScheduleSlot.objects.filter(
            title__startswith=SYNTHETIC_SLOT_PREFIX,
            starts_at__date__gte=start_date,
            starts_at__date__lte=end_date,
        )
        existing_keys = set(existing_slots.values_list("branch_id", "starts_at", "title"))

        slot_templates_weekday = [
            ("Morning Boost", 7, 0, 60),
            ("Lunch Flow", 12, 30, 60),
            ("Prime Strength", 18, 30, 60),
            ("Late Cardio", 20, 0, 60),
        ]
        slot_templates_weekend = [
            ("Weekend Core", 10, 0, 60),
            ("Family Fit", 12, 0, 60),
            ("Recovery Mobility", 16, 0, 60),
        ]
        slot_objects: list[ScheduleSlot] = []
        current_day = start_date
        while current_day <= end_date:
            templates = slot_templates_weekend if current_day.weekday() >= 5 else slot_templates_weekday
            for branch in branches:
                trainers = users_by_branch[branch.id]["trainer"]
                rooms = rooms_by_branch[branch.id]
                for template_index, (title, hour, minute, duration) in enumerate(templates):
                    starts_at = timezone.make_aware(datetime.combine(current_day, time(hour, minute)))
                    full_title = f"{SYNTHETIC_SLOT_PREFIX}{title}"
                    if (branch.id, starts_at, full_title) in existing_keys:
                        continue
                    slot_objects.append(
                        ScheduleSlot(
                            branch=branch,
                            room=rooms[template_index % len(rooms)],
                            trainer=trainers[(current_day.toordinal() + template_index) % len(trainers)],
                            title=full_title,
                            starts_at=starts_at,
                            ends_at=starts_at + timedelta(minutes=duration),
                            capacity=16 + (template_index % 3) * 2,
                            status_ref=refs["slot_status"][
                                ScheduleSlot.STATUS_PLANNED if current_day >= timezone.localdate() - timedelta(days=3) else ScheduleSlot.STATUS_AVAILABLE
                            ],
                        )
                    )
            current_day += timedelta(days=1)

        if slot_objects:
            ScheduleSlot.objects.bulk_create(slot_objects, batch_size=1000)
        queryset = ScheduleSlot.objects.filter(
            title__startswith=SYNTHETIC_SLOT_PREFIX,
            starts_at__date__gte=start_date,
            starts_at__date__lte=end_date,
        ).select_related("branch")
        return self._build_slot_lookup(queryset)

    def _build_slot_lookup(self, queryset):
        slots_by_branch_date: dict[int, dict[date, list[ScheduleSlot]]] = defaultdict(lambda: defaultdict(list))
        for slot in queryset.order_by("starts_at", "id"):
            slots_by_branch_date[slot.branch_id][slot.starts_at.date()].append(slot)
        return slots_by_branch_date

    def _build_profile_sequence(self, clients_count: int, rng: random.Random) -> list[str]:
        profile_keys = list(PROFILE_LIBRARY)
        sequence = profile_keys[: min(clients_count, len(profile_keys))]
        while len(sequence) < clients_count:
            sequence.append(
                rng.choices(
                    population=profile_keys,
                    weights=[PROFILE_LIBRARY[key].weight for key in profile_keys],
                    k=1,
                )[0]
            )
        rng.shuffle(sequence)
        return sequence

    def _seed_clients(self, *, branches, refs, profiles, history_start, today, seed, rng):
        start_index = Client.objects.filter(email__endswith=f"@{SYNTHETIC_EMAIL_DOMAIN}").count()
        clients: list[Client] = []
        for index, profile_key in enumerate(profiles, start=1):
            joined_on = self._pick_joined_on(
                profile_key=profile_key,
                history_start=history_start,
                today=today,
                rng=rng,
            )
            branch = rng.choice(branches)
            current_status = self._initial_status_for_profile(profile_key)
            clients.append(
                Client(
                    branch=branch,
                    full_name=f"ML Client {start_index + index:05d}",
                    phone=f"+7 999 {(start_index + index) % 900:03d}-{(seed + index) % 90:02d}-{(index * 7) % 90:02d}",
                    email=f"ml.client.{seed}.{start_index + index}@{SYNTHETIC_EMAIL_DOMAIN}",
                    status_ref=refs["client_status"][current_status],
                    joined_on=joined_on,
                    notes=f"{RUN_NOTE_PREFIX} profile={profile_key}; seed={seed}",
                )
            )
        Client.objects.bulk_create(clients, batch_size=1000)
        return clients

    def _seed_consents(self, clients: list[Client], refs, rng: random.Random) -> None:
        consent_objects: list[ClientConsent] = []
        now = timezone.now()
        for client in clients:
            for channel_code, chance in (("sms", 0.96), ("email", 0.92), ("telegram", 0.85)):
                granted = rng.random() < chance
                consent_objects.append(
                    ClientConsent(
                        client=client,
                        channel=refs["consent_channel"][channel_code],
                        granted=granted,
                        granted_at=now if granted else None,
                        revoked_at=None if granted else now,
                    )
                )
        ClientConsent.objects.bulk_create(consent_objects, batch_size=1000)

    def _pick_joined_on(self, *, profile_key: str, history_start: date, today: date, rng: random.Random) -> date:
        history_days = max((today - history_start).days, 90)
        min_days = {
            "loyal": min(history_days - 10, max(180, history_days // 2)),
            "fading": min(history_days - 10, max(150, history_days // 2)),
            "chaotic": min(history_days - 10, max(120, history_days // 3)),
            "premium": min(history_days - 10, max(210, history_days // 2)),
            "trial-drop": min(history_days - 10, max(120, history_days // 2)),
            "reactivated": min(history_days - 10, max(180, history_days // 2)),
        }[profile_key]
        max_days = max(min_days + 5, history_days - 5)
        age_days = rng.randint(min_days, max_days)
        return today - timedelta(days=age_days)

    def _initial_status_for_profile(self, profile_key: str) -> str:
        if profile_key in {"trial-drop", "fading"}:
            return EXPIRED_CLIENT_STATUS
        return ACTIVE_CLIENT_STATUS

    def _seed_client_history(self, *, client, profile_key, refs, plans, users_by_branch, slots_by_branch_date, today, rng):
        manager = users_by_branch[client.branch_id]["manager"][0]
        staff_pool = users_by_branch[client.branch_id]["staff"]
        trainer_pool = users_by_branch[client.branch_id]["trainer"]
        scenarios = self._plan_memberships(
            profile_key=profile_key,
            joined_on=client.joined_on or today,
            today=today,
            plans=plans,
            rng=rng,
        )
        if not scenarios:
            return {"counts": Counter(), "current_status": PROSPECT_CLIENT_STATUS, "is_churn_like": True}

        memberships = [
            Membership(
                client=client,
                plan=scenario.plan,
                branch=client.branch,
                manager=manager,
                starts_on=scenario.starts_on,
                ends_on=scenario.ends_on,
                price=scenario.price,
                visits_total=scenario.visits_total,
                auto_renew=scenario.auto_renew,
            )
            for scenario in scenarios
        ]
        Membership.objects.bulk_create(memberships, batch_size=200)
        for membership, scenario in zip(memberships, scenarios):
            membership.created_at = scenario.created_at
            membership.updated_at = scenario.created_at
        Membership.objects.bulk_update(memberships, ["created_at", "updated_at"], batch_size=200)

        payments: list[Payment] = []
        interactions: list[Interaction] = []
        freezes: list[Freeze] = []
        bookings: list[Booking] = []
        attendances: list[Attendance] = []
        last_activity_date = client.joined_on or today
        used_slot_ids: set[int] = set()

        for membership, scenario in zip(memberships, scenarios):
            payment_dt = max(
                scenario.created_at + timedelta(hours=rng.randint(1, 12)),
                timezone.make_aware(datetime.combine(scenario.starts_on, time(8, 0))),
            )
            payments.append(
                Payment(
                    client=client,
                    membership=membership,
                    branch=client.branch,
                    amount=scenario.price,
                    paid_at=payment_dt,
                    method_ref=refs["payment_method"][rng.choices(
                        [Payment.METHOD_CARD, Payment.METHOD_SBP, Payment.METHOD_CASH],
                        weights=[0.7, 0.2, 0.1],
                        k=1,
                    )[0]],
                    status_ref=refs["payment_status"][
                        Payment.STATUS_PENDING if rng.random() < 0.08 else Payment.STATUS_PAID
                    ],
                    created_by=rng.choice(staff_pool),
                    comment=f"Synthetic {profile_key} payment",
                )
            )
            interactions.extend(
                self._build_interactions(
                    client=client,
                    membership=membership,
                    scenario=scenario,
                    refs=refs,
                    performers=staff_pool + [manager],
                    profile_key=profile_key,
                    rng=rng,
                )
            )
            freezes.extend(self._build_freezes(membership=membership, scenario=scenario, refs=refs, today=today, rng=rng))

            session_days = self._build_session_days(profile_key=profile_key, scenario=scenario, today=today, rng=rng)
            for session_day in session_days:
                available_slots = [
                    slot
                    for slot in slots_by_branch_date[client.branch_id].get(session_day, [])
                    if slot.id not in used_slot_ids
                ]
                if not available_slots:
                    continue
                slot = rng.choice(available_slots)
                used_slot_ids.add(slot.id)
                booked_at = slot.starts_at - timedelta(days=rng.randint(1, 10), hours=rng.randint(0, 20))
                booking_status_code = self._pick_booking_status(profile_key=profile_key, rng=rng)
                booking = Booking(
                    slot=slot,
                    client=client,
                    membership=membership,
                    status_ref=refs["booking_status"][booking_status_code],
                    booked_at=booked_at,
                    created_by=rng.choice(staff_pool),
                    notes=f"Synthetic {profile_key} booking",
                )
                bookings.append(booking)
                if booking_status_code == Booking.STATUS_CANCELED:
                    continue
                attendance_status_code = self._pick_attendance_status(profile_key=profile_key, rng=rng)
                attendance_dt = slot.starts_at + timedelta(minutes=rng.randint(0, 15))
                attendances.append(
                    Attendance(
                        client=client,
                        slot=slot,
                        booking=booking,
                        membership=membership,
                        visited_at=attendance_dt,
                        status_ref=refs["attendance_status"][attendance_status_code],
                        marked_by=rng.choice(trainer_pool),
                    )
                )
                last_activity_date = max(last_activity_date, attendance_dt.date())
            last_activity_date = max(last_activity_date, payment_dt.date(), scenario.ends_on)

        Booking.objects.bulk_create(bookings, batch_size=500)
        Attendance.objects.bulk_create(attendances, batch_size=500)
        Payment.objects.bulk_create(payments, batch_size=500)
        Interaction.objects.bulk_create(interactions, batch_size=500)
        Freeze.objects.bulk_create(freezes, batch_size=200)

        current_status = self._derive_current_status(memberships, freezes, today)
        is_churn_like = current_status == EXPIRED_CLIENT_STATUS and last_activity_date <= today - timedelta(days=45)
        return {
            "counts": Counter(
                memberships=len(memberships),
                payments=len(payments),
                bookings=len(bookings),
                attendances=len(attendances),
                interactions=len(interactions),
                freezes=len(freezes),
            ),
            "current_status": current_status,
            "is_churn_like": is_churn_like,
        }

    def _plan_memberships(self, *, profile_key: str, joined_on: date, today: date, plans, rng: random.Random) -> list[MembershipScenario]:
        scenarios: list[MembershipScenario] = []
        if joined_on >= today:
            return scenarios

        current_start = joined_on + timedelta(days=rng.randint(0, 7))
        fade_cutoff = today - timedelta(days=rng.randint(60, 180))
        reactivation_gap_days = rng.randint(60, 150)
        reactivated = False
        membership_index = 0

        while current_start < today + timedelta(days=1):
            plan = self._pick_plan(profile_key, membership_index, plans, rng)
            ends_on = current_start + timedelta(days=plan.duration_days - 1)
            created_at = timezone.make_aware(
                datetime.combine(current_start - timedelta(days=rng.randint(1, 8)), time(9, rng.randint(0, 50)))
            )
            intensity_scale = rng.uniform(0.85, 1.15)
            allow_freeze = plan.duration_days >= 60
            auto_renew = rng.random() < (0.68 if profile_key in {"loyal", "premium"} else 0.28)
            profile_phase = "steady"

            if profile_key == "trial-drop":
                ends_on = min(ends_on, current_start + timedelta(days=rng.randint(10, 24)))
                scenarios.append(
                    self._build_membership_scenario(
                        plan=plan,
                        starts_on=current_start,
                        ends_on=ends_on,
                        created_at=created_at,
                        intensity_scale=rng.uniform(0.15, 0.45),
                        auto_renew=False,
                        allow_freeze=False,
                        profile_phase="trial",
                        rng=rng,
                    )
                )
                break

            if profile_key == "fading":
                if current_start >= fade_cutoff:
                    break
                if ends_on >= fade_cutoff:
                    intensity_scale = rng.uniform(0.2, 0.55)
                    profile_phase = "fading"
                scenarios.append(
                    self._build_membership_scenario(
                        plan=plan,
                        starts_on=current_start,
                        ends_on=min(ends_on, fade_cutoff - timedelta(days=1)),
                        created_at=created_at,
                        intensity_scale=intensity_scale,
                        auto_renew=False if ends_on >= fade_cutoff else auto_renew,
                        allow_freeze=allow_freeze and rng.random() < 0.4,
                        profile_phase=profile_phase,
                        rng=rng,
                    )
                )
                current_start = scenarios[-1].ends_on + timedelta(days=rng.randint(3, 18))
                membership_index += 1
                continue

            if profile_key == "reactivated":
                if membership_index == 1 and not reactivated:
                    current_start = ends_on + timedelta(days=reactivation_gap_days)
                    reactivated = True
                    membership_index += 1
                    continue
                if reactivated:
                    intensity_scale = rng.uniform(0.9, 1.2)
                    profile_phase = "reactivated"
            elif profile_key == "chaotic":
                intensity_scale = rng.uniform(0.35, 0.95)
                profile_phase = "sporadic"
                auto_renew = rng.random() < 0.2
            elif profile_key == "premium":
                intensity_scale = rng.uniform(1.1, 1.35)
                profile_phase = "premium"
                auto_renew = rng.random() < 0.8

            scenarios.append(
                self._build_membership_scenario(
                    plan=plan,
                    starts_on=current_start,
                    ends_on=ends_on,
                    created_at=created_at,
                    intensity_scale=intensity_scale,
                    auto_renew=auto_renew,
                    allow_freeze=allow_freeze and rng.random() < 0.45,
                    profile_phase=profile_phase,
                    rng=rng,
                )
            )
            membership_index += 1
            if profile_key == "chaotic" and rng.random() < 0.22:
                break
            if profile_key == "reactivated" and reactivated and rng.random() < 0.34:
                break
            if profile_key in {"loyal", "premium"} and membership_index >= 8 and current_start >= today - timedelta(days=45):
                break
            current_start = ends_on + timedelta(days=rng.randint(0, 10 if profile_key != "chaotic" else 30))

        return [scenario for scenario in scenarios if scenario.starts_on <= today]

    def _build_membership_scenario(
        self,
        *,
        plan: Plan,
        starts_on: date,
        ends_on: date,
        created_at: datetime,
        intensity_scale: float,
        auto_renew: bool,
        allow_freeze: bool,
        profile_phase: str,
        rng: random.Random,
    ) -> MembershipScenario:
        return MembershipScenario(
            plan=plan,
            starts_on=starts_on,
            ends_on=ends_on,
            created_at=created_at,
            price=self._price_with_variation(plan.price, rng),
            visits_total=self._visits_total_for_plan(plan.duration_days),
            auto_renew=auto_renew,
            intensity_scale=intensity_scale,
            allow_freeze=allow_freeze,
            profile_phase=profile_phase,
        )

    def _pick_plan(self, profile_key: str, membership_index: int, plans, rng: random.Random) -> Plan:
        if profile_key == "trial-drop":
            return plans["trial"]
        if profile_key == "premium":
            return rng.choices([plans["quarter"], plans["premium"]], weights=[0.55, 0.45], k=1)[0]
        if profile_key == "loyal":
            return rng.choices([plans["basic"], plans["plus"], plans["quarter"]], weights=[0.45, 0.30, 0.25], k=1)[0]
        if profile_key == "fading":
            return rng.choices([plans["basic"], plans["plus"], plans["quarter"]], weights=[0.55, 0.25, 0.20], k=1)[0]
        if profile_key == "reactivated" and membership_index >= 2:
            return rng.choices([plans["plus"], plans["quarter"]], weights=[0.60, 0.40], k=1)[0]
        return rng.choices([plans["basic"], plans["plus"], plans["quarter"]], weights=[0.55, 0.25, 0.20], k=1)[0]

    def _build_interactions(self, *, client, membership, scenario, refs, performers, profile_key, rng: random.Random):
        interaction_kind_codes = ["booking_confirmation", "receipt_sent"]
        if profile_key in {"fading", "reactivated", "chaotic"}:
            interaction_kind_codes.append("retention")
        interactions = []
        limit = max(1, int(round(PROFILE_LIBRARY[profile_key].interaction_multiplier + 0.25)))
        for offset, kind_code in enumerate(interaction_kind_codes[:limit]):
            occurred_at = timezone.make_aware(
                datetime.combine(
                    min(membership.ends_on, membership.starts_on + timedelta(days=min(offset * 12 + 1, 20))),
                    time(11 + offset, rng.randint(0, 55)),
                )
            )
            interactions.append(
                Interaction(
                    branch=client.branch,
                    user=rng.choice(performers),
                    client=client,
                    lead=None,
                    kind_ref=refs["interaction_kind"][kind_code],
                    channel_ref=refs["interaction_channel"][rng.choice(["call", "telegram", "email"])],
                    status_ref=refs["interaction_status"][Interaction.STATUS_COMPLETED],
                    occurred_at=occurred_at,
                    notes=f"Synthetic {profile_key} interaction ({scenario.profile_phase})",
                )
            )
        return interactions

    def _build_freezes(self, *, membership, scenario, refs, today, rng: random.Random):
        if not scenario.allow_freeze or rng.random() >= 0.10:
            return []
        if (membership.ends_on - membership.starts_on).days < 45:
            return []
        freeze_start = membership.starts_on + timedelta(
            days=rng.randint(10, max(11, min(50, (membership.ends_on - membership.starts_on).days - 10)))
        )
        freeze_end = min(freeze_start + timedelta(days=rng.randint(5, 14)), membership.ends_on, today)
        if freeze_end < freeze_start:
            return []
        return [
            Freeze(
                membership=membership,
                starts_on=freeze_start,
                ends_on=freeze_end,
                reason_ref=refs["freeze_reason"][rng.choice(["vacation", "sick_leave", "business_trip"])],
            )
        ]

    def _build_session_days(self, *, profile_key: str, scenario: MembershipScenario, today: date, rng: random.Random) -> list[date]:
        profile = PROFILE_LIBRARY[profile_key]
        last_day = min(scenario.ends_on, today)
        total_days = max((last_day - scenario.starts_on).days + 1, 0)
        if total_days <= 0:
            return []
        if profile_key == "trial-drop":
            target_sessions = rng.randint(1, min(4, total_days))
        else:
            weekly_frequency = rng.uniform(*profile.weekly_range) * scenario.intensity_scale
            target_sessions = int(round((total_days / 7.0) * weekly_frequency))
        target_sessions = max(1, min(target_sessions, total_days))
        candidate_days = [scenario.starts_on + timedelta(days=offset) for offset in range(total_days)]
        sampled_days = sorted(rng.sample(candidate_days, target_sessions))
        if profile_key == "fading":
            cutoff = scenario.starts_on + timedelta(days=int(total_days * 0.65))
            sampled_days = [day for day in sampled_days if day <= cutoff or rng.random() < 0.35]
        return sampled_days

    def _pick_booking_status(self, *, profile_key: str, rng: random.Random) -> str:
        profile = PROFILE_LIBRARY[profile_key]
        roll = rng.random()
        if roll < profile.cancel_probability:
            return Booking.STATUS_CANCELED
        if roll < profile.cancel_probability + 0.08:
            return rng.choice([Booking.STATUS_WAITLIST, Booking.STATUS_PLANNED])
        return Booking.STATUS_BOOKED

    def _pick_attendance_status(self, *, profile_key: str, rng: random.Random) -> str:
        profile = PROFILE_LIBRARY[profile_key]
        roll = rng.random()
        if roll < profile.no_show_probability:
            return Attendance.STATUS_NO_SHOW
        if roll < profile.no_show_probability + profile.late_probability:
            return Attendance.STATUS_LATE
        return rng.choice([Attendance.STATUS_COUNTED, Attendance.STATUS_COMPLETED])

    def _derive_current_status(self, memberships: list[Membership], freezes: list[Freeze], today: date) -> str:
        for membership in memberships:
            if membership.starts_on <= today <= membership.ends_on:
                if any(freeze.starts_on <= today <= freeze.ends_on and freeze.membership_id == membership.id for freeze in freezes):
                    return FROZEN_CLIENT_STATUS
                return ACTIVE_CLIENT_STATUS
        if memberships and max(membership.ends_on for membership in memberships) < today:
            return EXPIRED_CLIENT_STATUS
        return PROSPECT_CLIENT_STATUS

    def _price_with_variation(self, base_price: Decimal, rng: random.Random) -> Decimal:
        multiplier = Decimal(str(rng.uniform(0.94, 1.08)))
        return (base_price * multiplier).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def _visits_total_for_plan(self, duration_days: int) -> int:
        if duration_days <= 14:
            return 4
        if duration_days <= 30:
            return 12
        if duration_days <= 90:
            return 36
        return 72

    def _extract_profile(self, notes: str) -> str:
        for fragment in notes.split(";"):
            fragment = fragment.strip()
            if "profile=" in fragment:
                return fragment.split("profile=", 1)[1]
        return "loyal"
