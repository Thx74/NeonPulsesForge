from __future__ import annotations

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models import Q
from django.utils.text import slugify
from django.utils import timezone


def client_photo_upload_to(instance: "Client", filename: str) -> str:
    client_key = instance.pk or slugify(instance.full_name) or "new"
    return f"clients/{client_key}/{filename}"


def trainer_photo_upload_to(instance: "User", filename: str) -> str:
    trainer_key = instance.pk or slugify(instance.full_name) or "new"
    return f"trainers/{trainer_key}/{filename}"


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class LookupModel(models.Model):
    code = models.CharField(max_length=64, unique=True)
    label = models.CharField(max_length=120)

    class Meta:
        abstract = True
        ordering = ["label"]

    def __str__(self) -> str:
        return self.label


class Branch(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    city = models.CharField(max_length=120, blank=True, default="")
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.name


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("The given email must be set")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    username = None
    first_name = None
    last_name = None

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="users", null=True, blank=True)
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=160)
    phone = models.CharField(max_length=32, blank=True, default="")
    photo = models.ImageField(upload_to=trainer_photo_upload_to, blank=True, null=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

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


class ClientStatus(LookupModel):
    pass


class LeadStatus(LookupModel):
    pass


class LeadSource(LookupModel):
    pass


class InteractionKind(LookupModel):
    pass


class InteractionChannel(LookupModel):
    pass


class InteractionStatus(LookupModel):
    pass


class FreezeReason(LookupModel):
    pass


class ScheduleSlotStatus(LookupModel):
    pass


class BookingStatus(LookupModel):
    pass


class AttendanceStatus(LookupModel):
    pass


class PaymentMethod(LookupModel):
    pass


class PaymentStatus(LookupModel):
    pass


class TaskStatus(LookupModel):
    pass


class AuditAction(LookupModel):
    pass


class AuditEntity(LookupModel):
    pass


class AuditResult(LookupModel):
    pass


class ConsentChannel(LookupModel):
    pass


class Client(TimeStampedModel):
    STATUS_ACTIVE = "active"
    STATUS_PROSPECT = "prospect"
    STATUS_FROZEN = "freeze"
    STATUS_EXPIRED = "expired"

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="clients")
    full_name = models.CharField(max_length=160)
    phone = models.CharField(max_length=32, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    status_ref = models.ForeignKey(ClientStatus, on_delete=models.PROTECT, related_name="clients")
    joined_on = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    photo = models.ImageField(upload_to=client_photo_upload_to, blank=True, null=True)

    class Meta:
        indexes = [
            models.Index(fields=["branch", "status_ref"]),
            models.Index(fields=["full_name"]),
        ]

    @property
    def status(self) -> str:
        return self.status_ref.code if self.status_ref_id else ""

    @property
    def is_active(self) -> bool:
        return self.status != self.STATUS_EXPIRED

    def __str__(self) -> str:
        return self.full_name


class ClientConsent(TimeStampedModel):
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="consents")
    channel = models.ForeignKey(ConsentChannel, on_delete=models.PROTECT, related_name="client_consents")
    granted = models.BooleanField(default=True)
    granted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["client", "channel"], name="uniq_client_consent_channel"),
        ]


class Lead(TimeStampedModel):
    STATUS_NEW = "new"
    STATUS_QUALIFIED = "qualified"
    STATUS_WON = "won"
    STATUS_LOST = "lost"

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="leads")
    full_name = models.CharField(max_length=160)
    phone = models.CharField(max_length=32, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    source_ref = models.ForeignKey(LeadSource, on_delete=models.PROTECT, related_name="leads", null=True, blank=True)
    status_ref = models.ForeignKey(LeadStatus, on_delete=models.PROTECT, related_name="leads")
    client = models.ForeignKey(Client, on_delete=models.SET_NULL, related_name="leads", null=True, blank=True)
    manager = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="managed_leads", null=True, blank=True)

    @property
    def source(self) -> str:
        return self.source_ref.code if self.source_ref_id else ""

    @property
    def status(self) -> str:
        return self.status_ref.code if self.status_ref_id else ""

    def __str__(self) -> str:
        return self.full_name


class Interaction(TimeStampedModel):
    STATUS_PLANNED = "planned"
    STATUS_QUEUED = "queued"
    STATUS_SENT = "sent"
    STATUS_COMPLETED = "completed"

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="interactions")
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="interactions")
    lead = models.ForeignKey(Lead, on_delete=models.SET_NULL, related_name="interactions", null=True, blank=True)
    client = models.ForeignKey(Client, on_delete=models.SET_NULL, related_name="interactions", null=True, blank=True)
    kind_ref = models.ForeignKey(InteractionKind, on_delete=models.PROTECT, related_name="interactions")
    channel_ref = models.ForeignKey(InteractionChannel, on_delete=models.PROTECT, related_name="interactions")
    status_ref = models.ForeignKey(InteractionStatus, on_delete=models.PROTECT, related_name="interactions")
    occurred_at = models.DateTimeField()
    notes = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=Q(lead__isnull=False) | Q(client__isnull=False),
                name="interaction_has_target",
            ),
        ]

    @property
    def kind(self) -> str:
        return self.kind_ref.code if self.kind_ref_id else ""

    @property
    def channel(self) -> str:
        return self.channel_ref.code if self.channel_ref_id else ""

    @property
    def status(self) -> str:
        return self.status_ref.code if self.status_ref_id else ""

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

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="memberships")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="memberships")
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="memberships")
    manager = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="managed_memberships", null=True, blank=True)
    starts_on = models.DateField()
    ends_on = models.DateField()
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    visits_total = models.PositiveIntegerField(default=0)
    auto_renew = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(check=Q(ends_on__gte=models.F("starts_on")), name="membership_valid_period"),
        ]

    @property
    def visits_used(self) -> int:
        counted_codes = {Attendance.STATUS_COUNTED, Attendance.STATUS_COMPLETED}
        if hasattr(self, "_prefetched_objects_cache") and "attendances" in self._prefetched_objects_cache:
            return sum(1 for attendance in self.attendances.all() if attendance.status in counted_codes)
        return self.attendances.filter(status_ref__code__in=counted_codes).count()

    @property
    def status(self) -> str:
        return self.status_code

    @property
    def status_code(self) -> str:
        today = timezone.localdate()
        if self.ends_on < today:
            return self.STATUS_EXPIRED
        if self.starts_on <= today <= self.ends_on:
            if self._has_active_freeze(today):
                return self.STATUS_FROZEN
            if self.visits_total and self.visits_used >= self.visits_total:
                return self.STATUS_COMPLETED
            return self.STATUS_ACTIVE
        if self.visits_total and self.visits_used >= self.visits_total:
            return self.STATUS_COMPLETED
        return self.STATUS_ACTIVE

    def _has_active_freeze(self, today):
        if hasattr(self, "_prefetched_objects_cache") and "freezes" in self._prefetched_objects_cache:
            return any(freeze.starts_on <= today <= freeze.ends_on for freeze in self.freezes.all())
        return self.freezes.filter(starts_on__lte=today, ends_on__gte=today).exists()

    def __str__(self) -> str:
        return f"{self.client_id}:{self.plan_id}"


class Freeze(TimeStampedModel):
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name="freezes")
    starts_on = models.DateField()
    ends_on = models.DateField()
    reason_ref = models.ForeignKey(FreezeReason, on_delete=models.PROTECT, related_name="freezes", null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(check=Q(ends_on__gte=models.F("starts_on")), name="freeze_valid_period"),
        ]

    @property
    def reason(self) -> str:
        return self.reason_ref.code if self.reason_ref_id else ""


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

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="schedule_slots")
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="schedule_slots")
    trainer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="trainer_slots")
    title = models.CharField(max_length=120)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    capacity = models.PositiveIntegerField(default=16)
    status_ref = models.ForeignKey(ScheduleSlotStatus, on_delete=models.PROTECT, related_name="schedule_slots")

    class Meta:
        indexes = [
            models.Index(fields=["branch", "starts_at"]),
            models.Index(fields=["trainer", "starts_at"]),
        ]
        constraints = [
            models.CheckConstraint(check=Q(ends_at__gt=models.F("starts_at")), name="slot_valid_period"),
        ]

    @property
    def status(self) -> str:
        return self.status_ref.code if self.status_ref_id else ""

    def __str__(self) -> str:
        return f"{self.title} @ {self.starts_at}"


class Booking(TimeStampedModel):
    STATUS_BOOKED = "booked"
    STATUS_WAITLIST = "waitlist"
    STATUS_PLANNED = "planned"
    STATUS_CANCELED = "canceled"

    slot = models.ForeignKey(ScheduleSlot, on_delete=models.CASCADE, related_name="bookings")
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="bookings")
    membership = models.ForeignKey(Membership, on_delete=models.SET_NULL, related_name="bookings", null=True, blank=True)
    status_ref = models.ForeignKey(BookingStatus, on_delete=models.PROTECT, related_name="bookings")
    booked_at = models.DateTimeField()
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="created_bookings", null=True, blank=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["slot", "client"], name="uniq_booking_slot_client"),
        ]

    @property
    def status(self) -> str:
        return self.status_ref.code if self.status_ref_id else ""


class Attendance(TimeStampedModel):
    STATUS_COUNTED = "counted"
    STATUS_COMPLETED = "completed"
    STATUS_LATE = "late"
    STATUS_NO_SHOW = "no_show"

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="attendances")
    slot = models.ForeignKey(ScheduleSlot, on_delete=models.SET_NULL, related_name="attendances", null=True, blank=True)
    booking = models.ForeignKey(Booking, on_delete=models.SET_NULL, related_name="attendances", null=True, blank=True)
    membership = models.ForeignKey(Membership, on_delete=models.SET_NULL, related_name="attendances", null=True, blank=True)
    visited_at = models.DateTimeField()
    status_ref = models.ForeignKey(AttendanceStatus, on_delete=models.PROTECT, related_name="attendances")
    marked_by = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="marked_attendances", null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["client", "-visited_at"]),
        ]

    @property
    def status(self) -> str:
        return self.status_ref.code if self.status_ref_id else ""


class Payment(TimeStampedModel):
    STATUS_PAID = "paid"
    STATUS_PENDING = "pending"
    STATUS_FAILED = "failed"

    METHOD_CARD = "card"
    METHOD_SBP = "sbp"
    METHOD_CASH = "cash"

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="payments")
    membership = models.ForeignKey(Membership, on_delete=models.SET_NULL, related_name="payments", null=True, blank=True)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    paid_at = models.DateTimeField()
    method_ref = models.ForeignKey(PaymentMethod, on_delete=models.PROTECT, related_name="payments")
    status_ref = models.ForeignKey(PaymentStatus, on_delete=models.PROTECT, related_name="payments")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="created_payments", null=True, blank=True)
    comment = models.CharField(max_length=160, blank=True, default="")

    @property
    def method(self) -> str:
        return self.method_ref.code if self.method_ref_id else ""

    @property
    def status(self) -> str:
        return self.status_ref.code if self.status_ref_id else ""


class Task(TimeStampedModel):
    STATUS_OPEN = "open"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_DONE = "done"
    STATUS_CANCELED = "canceled"

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="tasks")
    lead = models.ForeignKey(Lead, on_delete=models.SET_NULL, related_name="tasks", null=True, blank=True)
    client = models.ForeignKey(Client, on_delete=models.SET_NULL, related_name="tasks", null=True, blank=True)
    author = models.ForeignKey(User, on_delete=models.PROTECT, related_name="authored_tasks")
    assignee = models.ForeignKey(User, on_delete=models.PROTECT, related_name="assigned_tasks")
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True, default="")
    status_ref = models.ForeignKey(TaskStatus, on_delete=models.PROTECT, related_name="tasks")
    due_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(check=Q(lead__isnull=False) | Q(client__isnull=False), name="task_has_target"),
        ]

    @property
    def status(self) -> str:
        return self.status_ref.code if self.status_ref_id else ""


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
    action_ref = models.ForeignKey(AuditAction, on_delete=models.PROTECT, related_name="audit_events")
    entity_ref = models.ForeignKey(AuditEntity, on_delete=models.PROTECT, related_name="audit_events")
    result_ref = models.ForeignKey(AuditResult, on_delete=models.PROTECT, related_name="audit_events")
    payload = models.TextField(blank=True, default="")

    class Meta:
        indexes = [models.Index(fields=["-created_at"])]

    @property
    def action(self) -> str:
        return self.action_ref.code if self.action_ref_id else ""

    @property
    def entity(self) -> str:
        return self.entity_ref.code if self.entity_ref_id else ""

    @property
    def result(self) -> str:
        return self.result_ref.code if self.result_ref_id else ""
