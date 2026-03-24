from __future__ import annotations

from django.db import models
from django.db.models import Q


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Branch(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    city = models.CharField(max_length=120, blank=True, default="")
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.name


class User(TimeStampedModel):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="users", null=True, blank=True)
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=160)
    phone = models.CharField(max_length=32, blank=True, default="")
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"{self.full_name} <{self.email}>"


class Role(models.Model):
    key = models.CharField(max_length=32, unique=True)
    label = models.CharField(max_length=80)

    def __str__(self) -> str:
        return self.key


class UserRole(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_roles")
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "role"], name="uniq_user_role"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.role_id}"


class Client(TimeStampedModel):
    STATUS_ACTIVE = "active"
    STATUS_PROSPECT = "prospect"
    STATUS_FROZEN = "freeze"
    STATUS_EXPIRED = "expired"

    STATUS_CHOICES = [
        (STATUS_ACTIVE, "active"),
        (STATUS_PROSPECT, "prospect"),
        (STATUS_FROZEN, "freeze"),
        (STATUS_EXPIRED, "expired"),
    ]

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="clients")
    full_name = models.CharField(max_length=160)
    phone = models.CharField(max_length=32, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    joined_on = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    consent_sms = models.BooleanField(default=True)
    consent_email = models.BooleanField(default=True)
    consent_telegram = models.BooleanField(default=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["branch", "status"]),
            models.Index(fields=["full_name"]),
        ]

    def __str__(self) -> str:
        return self.full_name


class Lead(TimeStampedModel):
    STATUS_NEW = "new"
    STATUS_QUALIFIED = "qualified"
    STATUS_WON = "won"
    STATUS_LOST = "lost"

    STATUS_CHOICES = [
        (STATUS_NEW, "new"),
        (STATUS_QUALIFIED, "qualified"),
        (STATUS_WON, "won"),
        (STATUS_LOST, "lost"),
    ]

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="leads")
    full_name = models.CharField(max_length=160)
    phone = models.CharField(max_length=32, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    source = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_NEW)
    client = models.ForeignKey(Client, on_delete=models.SET_NULL, related_name="leads", null=True, blank=True)
    manager = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="managed_leads", null=True, blank=True)

    def __str__(self) -> str:
        return self.full_name


class Interaction(TimeStampedModel):
    STATUS_PLANNED = "planned"
    STATUS_QUEUED = "queued"
    STATUS_SENT = "sent"
    STATUS_COMPLETED = "completed"

    STATUS_CHOICES = [
        (STATUS_PLANNED, "planned"),
        (STATUS_QUEUED, "queued"),
        (STATUS_SENT, "sent"),
        (STATUS_COMPLETED, "completed"),
    ]

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="interactions")
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="interactions")
    lead = models.ForeignKey(Lead, on_delete=models.SET_NULL, related_name="interactions", null=True, blank=True)
    client = models.ForeignKey(Client, on_delete=models.SET_NULL, related_name="interactions", null=True, blank=True)
    kind = models.CharField(max_length=64)
    channel = models.CharField(max_length=32)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PLANNED)
    occurred_at = models.DateTimeField()
    notes = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=Q(lead__isnull=False) | Q(client__isnull=False),
                name="interaction_has_target",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} ({self.channel})"


class Plan(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True, default="")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    duration_days = models.PositiveIntegerField(default=30)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.name


class Membership(TimeStampedModel):
    STATUS_ACTIVE = "active"
    STATUS_COMPLETED = "completed"
    STATUS_EXPIRED = "expired"
    STATUS_FROZEN = "freeze"

    STATUS_CHOICES = [
        (STATUS_ACTIVE, "active"),
        (STATUS_COMPLETED, "completed"),
        (STATUS_EXPIRED, "expired"),
        (STATUS_FROZEN, "freeze"),
    ]

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="memberships")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="memberships")
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="memberships")
    manager = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="managed_memberships", null=True, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    starts_on = models.DateField()
    ends_on = models.DateField()
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    visits_total = models.PositiveIntegerField(default=0)
    visits_used = models.PositiveIntegerField(default=0)
    auto_renew = models.BooleanField(default=False)

    class Meta:
        indexes = [
            models.Index(fields=["client", "status"]),
        ]
        constraints = [
            models.CheckConstraint(check=Q(ends_on__gte=models.F("starts_on")), name="membership_valid_period"),
        ]

    def __str__(self) -> str:
        return f"{self.client_id}:{self.plan_id}"


class Freeze(TimeStampedModel):
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name="freezes")
    starts_on = models.DateField()
    ends_on = models.DateField()
    reason = models.CharField(max_length=120, blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(check=Q(ends_on__gte=models.F("starts_on")), name="freeze_valid_period"),
        ]


class Room(TimeStampedModel):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="rooms")
    name = models.CharField(max_length=80)
    capacity = models.PositiveIntegerField(default=16)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["branch", "name"], name="uniq_room_per_branch"),
        ]

    def __str__(self) -> str:
        return f"{self.branch.name}: {self.name}"


class ScheduleSlot(TimeStampedModel):
    STATUS_AVAILABLE = "available"
    STATUS_PLANNED = "planned"
    STATUS_CANCELED = "canceled"

    STATUS_CHOICES = [
        (STATUS_AVAILABLE, "available"),
        (STATUS_PLANNED, "planned"),
        (STATUS_CANCELED, "canceled"),
    ]

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="schedule_slots")
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="schedule_slots")
    trainer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="trainer_slots")
    title = models.CharField(max_length=120)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    capacity = models.PositiveIntegerField(default=16)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_AVAILABLE)

    class Meta:
        indexes = [
            models.Index(fields=["branch", "starts_at"]),
            models.Index(fields=["trainer", "starts_at"]),
        ]
        constraints = [
            models.CheckConstraint(check=Q(ends_at__gt=models.F("starts_at")), name="slot_valid_period"),
        ]

    def __str__(self) -> str:
        return f"{self.title} @ {self.starts_at}"


class Booking(TimeStampedModel):
    STATUS_BOOKED = "booked"
    STATUS_WAITLIST = "waitlist"
    STATUS_PLANNED = "planned"
    STATUS_CANCELED = "canceled"

    STATUS_CHOICES = [
        (STATUS_BOOKED, "booked"),
        (STATUS_WAITLIST, "waitlist"),
        (STATUS_PLANNED, "planned"),
        (STATUS_CANCELED, "canceled"),
    ]

    slot = models.ForeignKey(ScheduleSlot, on_delete=models.CASCADE, related_name="bookings")
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="bookings")
    membership = models.ForeignKey(Membership, on_delete=models.SET_NULL, related_name="bookings", null=True, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_BOOKED)
    booked_at = models.DateTimeField()
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="created_bookings", null=True, blank=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["slot", "client"], name="uniq_booking_slot_client"),
        ]


class Attendance(TimeStampedModel):
    STATUS_COUNTED = "counted"
    STATUS_COMPLETED = "completed"
    STATUS_LATE = "late"
    STATUS_NO_SHOW = "no_show"

    STATUS_CHOICES = [
        (STATUS_COUNTED, "counted"),
        (STATUS_COMPLETED, "completed"),
        (STATUS_LATE, "late"),
        (STATUS_NO_SHOW, "no_show"),
    ]

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="attendances")
    slot = models.ForeignKey(ScheduleSlot, on_delete=models.SET_NULL, related_name="attendances", null=True, blank=True)
    booking = models.ForeignKey(Booking, on_delete=models.SET_NULL, related_name="attendances", null=True, blank=True)
    membership = models.ForeignKey(Membership, on_delete=models.SET_NULL, related_name="attendances", null=True, blank=True)
    visited_at = models.DateTimeField()
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_COUNTED)
    marked_by = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="marked_attendances", null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["client", "-visited_at"]),
        ]


class Payment(TimeStampedModel):
    STATUS_PAID = "paid"
    STATUS_PENDING = "pending"
    STATUS_FAILED = "failed"

    STATUS_CHOICES = [
        (STATUS_PAID, "paid"),
        (STATUS_PENDING, "pending"),
        (STATUS_FAILED, "failed"),
    ]

    METHOD_CARD = "card"
    METHOD_SBP = "sbp"
    METHOD_CASH = "cash"

    METHOD_CHOICES = [
        (METHOD_CARD, "card"),
        (METHOD_SBP, "sbp"),
        (METHOD_CASH, "cash"),
    ]

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="payments")
    membership = models.ForeignKey(Membership, on_delete=models.SET_NULL, related_name="payments", null=True, blank=True)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    paid_at = models.DateTimeField()
    method = models.CharField(max_length=16, choices=METHOD_CHOICES, default=METHOD_CARD)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PAID)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="created_payments", null=True, blank=True)
    comment = models.CharField(max_length=160, blank=True, default="")


class Task(TimeStampedModel):
    STATUS_OPEN = "open"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_DONE = "done"
    STATUS_CANCELED = "canceled"

    STATUS_CHOICES = [
        (STATUS_OPEN, "open"),
        (STATUS_IN_PROGRESS, "in_progress"),
        (STATUS_DONE, "done"),
        (STATUS_CANCELED, "canceled"),
    ]

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="tasks")
    lead = models.ForeignKey(Lead, on_delete=models.SET_NULL, related_name="tasks", null=True, blank=True)
    client = models.ForeignKey(Client, on_delete=models.SET_NULL, related_name="tasks", null=True, blank=True)
    author = models.ForeignKey(User, on_delete=models.PROTECT, related_name="authored_tasks")
    assignee = models.ForeignKey(User, on_delete=models.PROTECT, related_name="assigned_tasks")
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True, default="")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_OPEN)
    due_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(check=Q(lead__isnull=False) | Q(client__isnull=False), name="task_has_target"),
        ]


class TaskComment(TimeStampedModel):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(User, on_delete=models.PROTECT, related_name="task_comments")
    body = models.TextField()


class MLModel(TimeStampedModel):
    TASK_CHURN = "churn"
    TASK_SEGMENT = "segment"
    TASK_RECOMMEND = "recommend"

    TASK_CHOICES = [
        (TASK_CHURN, "churn"),
        (TASK_SEGMENT, "segment"),
        (TASK_RECOMMEND, "recommend"),
    ]

    name = models.CharField(max_length=120)
    task_type = models.CharField(max_length=16, choices=TASK_CHOICES)
    version = models.CharField(max_length=32, default="v1")
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["name", "version"], name="uniq_mlmodel_name_version"),
        ]

    def __str__(self) -> str:
        return f"{self.name}:{self.version}"


class MLResult(TimeStampedModel):
    model = models.ForeignKey(MLModel, on_delete=models.CASCADE, related_name="results")
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="ml_results")
    churn_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    segment_label = models.CharField(max_length=64, blank=True, default="")
    recommendation_plan = models.ForeignKey(
        Plan, on_delete=models.SET_NULL, related_name="recommended_results", null=True, blank=True
    )
    raw_json = models.TextField(blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["client", "-created_at"]),
        ]


class AuditEvent(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    actor_user = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="audit_events", null=True, blank=True)
    action = models.CharField(max_length=32)
    entity = models.CharField(max_length=64)
    result = models.CharField(max_length=32, default="success")
    payload = models.TextField(blank=True, default="")

    class Meta:
        indexes = [models.Index(fields=["-created_at"])]


# Create your models here.
