from __future__ import annotations

from django import forms
from django.utils import timezone

from crm.models import (
    Attendance,
    AttendanceStatus,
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
    Payment,
    PaymentMethod,
    PaymentStatus,
    Plan,
    Role,
    Room,
    ScheduleSlot,
    ScheduleSlotStatus,
    Task,
    TaskStatus,
    User,
)


class ClientForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = ["full_name", "phone", "email", "branch", "status_ref", "joined_on", "notes", "photo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["branch"].queryset = Branch.objects.order_by("name")
        self.fields["status_ref"].queryset = ClientStatus.objects.order_by("label")


class ClientProfileForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = ["full_name", "phone", "email", "notes", "photo"]


class TrainerProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "phone", "email", "photo"]


class UserCreateForm(forms.Form):
    full_name = forms.CharField(max_length=160)
    email = forms.EmailField()
    phone = forms.CharField(max_length=32, required=False)
    branch = forms.ModelChoiceField(queryset=Branch.objects.order_by("name"))
    role = forms.ModelChoiceField(queryset=Role.objects.order_by("key"))
    password = forms.CharField(min_length=8, widget=forms.PasswordInput)
    is_active = forms.BooleanField(required=False, initial=True)

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("Пользователь с таким email уже существует.")
        return email

    def save(self):
        role = self.cleaned_data["role"]
        is_superuser = role.key == "admin"
        is_staff = role.key in {"admin", "staff", "manager"}
        user = (
            User.objects.create_superuser(
                email=self.cleaned_data["email"],
                password=self.cleaned_data["password"],
                full_name=self.cleaned_data["full_name"],
                phone=self.cleaned_data["phone"],
                branch=self.cleaned_data["branch"],
            )
            if is_superuser
            else User.objects.create_user(
                email=self.cleaned_data["email"],
                password=self.cleaned_data["password"],
                full_name=self.cleaned_data["full_name"],
                phone=self.cleaned_data["phone"],
                branch=self.cleaned_data["branch"],
                is_active=self.cleaned_data["is_active"],
            )
        )
        user.is_staff = is_staff or is_superuser
        user.is_superuser = is_superuser
        user.save(update_fields=["is_staff", "is_superuser"])
        user.user_roles.create(role=role)
        return user


class ScheduleSlotForm(forms.ModelForm):
    class Meta:
        model = ScheduleSlot
        fields = ["title", "trainer", "room", "branch", "starts_at", "ends_at", "capacity", "status_ref"]
        widgets = {
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["branch"].queryset = Branch.objects.order_by("name")
        self.fields["room"].queryset = Room.objects.select_related("branch").order_by("branch__name", "name")
        self.fields["trainer"].queryset = (
            User.objects.filter(user_roles__role__key="trainer").order_by("full_name").distinct()
        )
        self.fields["status_ref"].queryset = ScheduleSlotStatus.objects.order_by("label")

    def clean(self):
        cleaned = super().clean()
        branch = cleaned.get("branch")
        room = cleaned.get("room")
        starts_at = cleaned.get("starts_at")
        ends_at = cleaned.get("ends_at")
        if branch and room and room.branch_id != branch.id:
            self.add_error("room", "Зал должен относиться к выбранному филиалу.")
        if starts_at and ends_at and ends_at <= starts_at:
            self.add_error("ends_at", "Время окончания должно быть позже времени начала.")
        return cleaned


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ["client", "slot", "membership", "status_ref", "notes"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["client"].queryset = Client.objects.select_related("branch").order_by("full_name")
        self.fields["slot"].queryset = ScheduleSlot.objects.select_related("branch").order_by("starts_at")
        self.fields["membership"].queryset = (
            Membership.objects.select_related("plan", "client").order_by("-created_at")
        )
        self.fields["membership"].required = False
        self.fields["status_ref"].queryset = BookingStatus.objects.order_by("label")

    def clean(self):
        cleaned = super().clean()
        client = cleaned.get("client")
        membership = cleaned.get("membership")
        if client and membership and membership.client_id != client.id:
            self.add_error("membership", "Абонемент должен принадлежать выбранному клиенту.")
        return cleaned


class AttendanceForm(forms.ModelForm):
    class Meta:
        model = Attendance
        fields = ["client", "slot", "booking", "membership", "visited_at", "status_ref"]
        widgets = {
            "visited_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["client"].queryset = Client.objects.order_by("full_name")
        self.fields["slot"].queryset = ScheduleSlot.objects.order_by("-starts_at")
        self.fields["booking"].queryset = (
            Booking.objects.select_related("client", "slot").order_by("-booked_at")
        )
        self.fields["booking"].required = False
        self.fields["membership"].queryset = (
            Membership.objects.select_related("plan", "client").order_by("-created_at")
        )
        self.fields["membership"].required = False
        self.fields["status_ref"].queryset = AttendanceStatus.objects.order_by("label")
        if not self.initial.get("visited_at"):
            self.initial["visited_at"] = timezone.localtime().replace(second=0, microsecond=0)

    def clean(self):
        cleaned = super().clean()
        client = cleaned.get("client")
        booking = cleaned.get("booking")
        membership = cleaned.get("membership")
        slot = cleaned.get("slot")
        if booking:
            if client and booking.client_id != client.id:
                self.add_error("booking", "Бронирование должно принадлежать выбранному клиенту.")
            if slot and booking.slot_id != slot.id:
                self.add_error("slot", "Слот должен совпадать с выбранным бронированием.")
        if membership and client and membership.client_id != client.id:
            self.add_error("membership", "Абонемент должен принадлежать выбранному клиенту.")
        return cleaned


class MembershipRenewalForm(forms.Form):
    plan = forms.ModelChoiceField(queryset=Plan.objects.filter(is_active=True).order_by("name"))
    starts_on = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    amount = forms.DecimalField(min_value=0, decimal_places=2, max_digits=10, required=False)
    method_ref = forms.ModelChoiceField(queryset=PaymentMethod.objects.order_by("label"))
    auto_renew = forms.BooleanField(required=False)
    comment = forms.CharField(max_length=160, required=False)

    def save(self, *, client: Client, actor: User | None = None) -> Membership:
        plan = self.cleaned_data["plan"]
        starts_on = self.cleaned_data["starts_on"]
        amount = self.cleaned_data["amount"] or plan.price
        manager = actor if actor and (actor.is_superuser or actor.user_roles.filter(role__key__in=["staff", "manager", "admin"]).exists()) else None
        membership = Membership.objects.create(
            client=client,
            plan=plan,
            branch=client.branch,
            manager=manager,
            starts_on=starts_on,
            ends_on=starts_on + timezone.timedelta(days=max(plan.duration_days - 1, 0)),
            price=amount,
            visits_total=0,
            auto_renew=self.cleaned_data["auto_renew"],
        )
        Payment.objects.create(
            client=client,
            membership=membership,
            branch=client.branch,
            amount=amount,
            paid_at=timezone.now(),
            method_ref=self.cleaned_data["method_ref"],
            status_ref=PaymentStatus.objects.get(code=Payment.STATUS_PAID),
            created_by=actor,
            comment=self.cleaned_data["comment"] or f"Продление {plan.name}",
        )
        return membership


class PaymentCreateForm(forms.Form):
    membership = forms.ModelChoiceField(queryset=Membership.objects.none(), required=False)
    amount = forms.DecimalField(min_value=0, decimal_places=2, max_digits=10)
    method_ref = forms.ModelChoiceField(queryset=PaymentMethod.objects.order_by("label"))
    comment = forms.CharField(max_length=160, required=False)

    def __init__(self, *args, client: Client | None = None, **kwargs):
        self.client = client
        super().__init__(*args, **kwargs)
        memberships = Membership.objects.select_related("client", "plan").order_by("-created_at")
        if client is not None:
            memberships = memberships.filter(client=client)
        self.fields["membership"].queryset = memberships

    def clean_membership(self):
        membership = self.cleaned_data["membership"]
        if membership and self.client and membership.client_id != self.client.id:
            raise forms.ValidationError("Абонемент должен принадлежать текущему клиенту.")
        return membership

    def save(self, *, client: Client, actor: User | None = None) -> Payment:
        return Payment.objects.create(
            client=client,
            membership=self.cleaned_data["membership"],
            branch=client.branch,
            amount=self.cleaned_data["amount"],
            paid_at=timezone.now(),
            method_ref=self.cleaned_data["method_ref"],
            status_ref=PaymentStatus.objects.get(code=Payment.STATUS_PAID),
            created_by=actor,
            comment=self.cleaned_data["comment"],
        )


class MembershipSaleForm(forms.Form):
    client = forms.ModelChoiceField(queryset=Client.objects.select_related("branch").order_by("full_name"))
    plan = forms.ModelChoiceField(queryset=Plan.objects.filter(is_active=True).order_by("name"))
    starts_on = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    amount = forms.DecimalField(min_value=0, decimal_places=2, max_digits=10, required=False)
    method_ref = forms.ModelChoiceField(queryset=PaymentMethod.objects.order_by("label"))
    auto_renew = forms.BooleanField(required=False)
    comment = forms.CharField(max_length=160, required=False)

    def save(self, *, actor: User) -> Membership:
        client = self.cleaned_data["client"]
        plan = self.cleaned_data["plan"]
        starts_on = self.cleaned_data["starts_on"]
        amount = self.cleaned_data["amount"] or plan.price
        manager = actor if actor.is_superuser or actor.user_roles.filter(role__key__in=["staff", "manager", "admin"]).exists() else None
        membership = Membership.objects.create(
            client=client,
            plan=plan,
            branch=client.branch,
            manager=manager,
            starts_on=starts_on,
            ends_on=starts_on + timezone.timedelta(days=max(plan.duration_days - 1, 0)),
            price=amount,
            visits_total=0,
            auto_renew=self.cleaned_data["auto_renew"],
        )
        Payment.objects.create(
            client=client,
            membership=membership,
            branch=client.branch,
            amount=amount,
            paid_at=timezone.now(),
            method_ref=self.cleaned_data["method_ref"],
            status_ref=PaymentStatus.objects.get(code=Payment.STATUS_PAID),
            created_by=actor,
            comment=self.cleaned_data["comment"] or f"Продажа {plan.name}",
        )
        return membership


class InteractionForm(forms.ModelForm):
    class Meta:
        model = Interaction
        fields = ["client", "lead", "kind_ref", "channel_ref", "status_ref", "occurred_at", "notes"]
        widgets = {
            "occurred_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }

    def __init__(self, *args, branch: Branch | None = None, **kwargs):
        self.branch = branch
        super().__init__(*args, **kwargs)
        self.fields["client"].queryset = Client.objects.select_related("branch").order_by("full_name")
        self.fields["lead"].queryset = Lead.objects.select_related("branch").order_by("full_name")
        if branch is not None:
            self.fields["client"].queryset = self.fields["client"].queryset.filter(branch=branch)
            self.fields["lead"].queryset = self.fields["lead"].queryset.filter(branch=branch)
        self.fields["client"].required = False
        self.fields["lead"].required = False
        self.fields["kind_ref"].queryset = InteractionKind.objects.order_by("label")
        self.fields["channel_ref"].queryset = InteractionChannel.objects.order_by("label")
        self.fields["status_ref"].queryset = InteractionStatus.objects.order_by("label")
        self.initial.setdefault("occurred_at", timezone.localtime().replace(second=0, microsecond=0))

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("client") and not cleaned.get("lead"):
            raise forms.ValidationError("Нужно выбрать клиента или лида.")
        return cleaned

    def save(self, *, actor: User) -> Interaction:
        interaction = super().save(commit=False)
        interaction.user = actor
        if interaction.client_id:
            interaction.branch = interaction.client.branch
        elif interaction.lead_id:
            interaction.branch = interaction.lead.branch
        else:
            interaction.branch = actor.branch
        interaction.save()
        return interaction


class TrainerAttendanceForm(AttendanceForm):
    trainer_note = forms.CharField(max_length=240, required=False)

    def __init__(self, *args, trainer: User, **kwargs):
        super().__init__(*args, **kwargs)
        slot_queryset = ScheduleSlot.objects.filter(trainer=trainer).order_by("-starts_at")
        booking_queryset = (
            Booking.objects.select_related("client", "slot")
            .filter(slot__trainer=trainer)
            .order_by("-booked_at")
        )
        client_ids = booking_queryset.values_list("client_id", flat=True).distinct()
        self.fields["slot"].queryset = slot_queryset
        self.fields["booking"].queryset = booking_queryset
        self.fields["client"].queryset = Client.objects.filter(id__in=client_ids).order_by("full_name")
        self.fields["membership"].queryset = (
            Membership.objects.filter(client_id__in=client_ids)
            .select_related("client", "plan")
            .order_by("-created_at")
        )


class TrainerTaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["client", "title", "description", "due_at"]
        widgets = {
            "due_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }

    def __init__(self, *args, trainer: User, **kwargs):
        self.trainer = trainer
        super().__init__(*args, **kwargs)
        client_ids = Booking.objects.filter(slot__trainer=trainer).values_list("client_id", flat=True).distinct()
        self.fields["client"].queryset = Client.objects.filter(id__in=client_ids).order_by("full_name")
        self.initial.setdefault("due_at", timezone.localtime().replace(second=0, microsecond=0))

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("client"):
            self.add_error("client", "Нужно выбрать клиента для задачи дня.")
        return cleaned

    def save(self, *, actor: User) -> Task:
        task = super().save(commit=False)
        task.branch = actor.branch
        task.author = actor
        task.assignee = actor
        task.status_ref = TaskStatus.objects.get(code=Task.STATUS_OPEN)
        task.save()
        return task
