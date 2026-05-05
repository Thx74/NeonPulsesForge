from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import (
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


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "is_active", "created_at")
    search_fields = ("name", "city")
    list_filter = ("is_active",)


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("key", "label")
    search_fields = ("key", "label")


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("email", "full_name", "branch", "photo", "is_active", "is_staff", "is_superuser", "created_at")
    search_fields = ("email", "full_name")
    list_filter = ("is_active", "is_staff", "is_superuser", "branch")
    ordering = ("email",)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("full_name", "phone", "branch", "photo")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important dates", {"fields": ("last_login", "date_joined", "created_at", "updated_at")}),
    )
    readonly_fields = ("created_at", "updated_at", "last_login", "date_joined")
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "full_name", "phone", "branch", "photo", "password1", "password2", "is_active", "is_staff"),
            },
        ),
    )


@admin.register(UserRole)
class UserRoleAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "assigned_at")
    list_filter = ("role",)


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("full_name", "branch", "status_ref", "photo", "joined_on")
    search_fields = ("full_name", "phone", "email")
    list_filter = ("branch", "status_ref")


@admin.register(ClientConsent)
class ClientConsentAdmin(admin.ModelAdmin):
    list_display = ("client", "channel", "granted", "granted_at", "revoked_at")
    list_filter = ("channel", "granted")


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("full_name", "branch", "status_ref", "source_ref", "manager", "client", "created_at")
    search_fields = ("full_name", "phone", "email")
    list_filter = ("branch", "status_ref", "source_ref")


@admin.register(Interaction)
class InteractionAdmin(admin.ModelAdmin):
    list_display = ("occurred_at", "branch", "user", "client", "lead", "kind_ref", "channel_ref", "status_ref")
    list_filter = ("branch", "channel_ref", "status_ref")
    search_fields = ("notes",)


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "duration_days", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("client", "plan", "branch", "computed_status", "starts_on", "ends_on", "price")
    list_filter = ("branch", "plan")
    search_fields = ("client__full_name", "plan__name")

    @admin.display(description="status")
    def computed_status(self, obj):
        return obj.status


@admin.register(Freeze)
class FreezeAdmin(admin.ModelAdmin):
    list_display = ("membership", "starts_on", "ends_on", "reason_ref")
    list_filter = ("reason_ref",)


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("name", "branch", "capacity", "is_active")
    list_filter = ("branch", "is_active")


@admin.register(ScheduleSlot)
class ScheduleSlotAdmin(admin.ModelAdmin):
    list_display = ("starts_at", "title", "branch", "room", "trainer", "status_ref", "capacity")
    list_filter = ("branch", "trainer", "status_ref")
    search_fields = ("title",)


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("booked_at", "client", "slot", "status_ref", "created_by")
    list_filter = ("status_ref", "slot__branch")
    search_fields = ("client__full_name", "slot__title")


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("visited_at", "client", "slot", "status_ref", "membership", "marked_by")
    list_filter = ("status_ref",)
    search_fields = ("client__full_name", "slot__title")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("paid_at", "client", "branch", "amount", "status_ref", "method_ref", "membership", "created_by")
    list_filter = ("branch", "status_ref", "method_ref")
    search_fields = ("client__full_name",)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "branch", "status_ref", "assignee", "author", "due_at", "created_at")
    list_filter = ("branch", "status_ref")
    search_fields = ("title", "description")


@admin.register(TaskComment)
class TaskCommentAdmin(admin.ModelAdmin):
    list_display = ("task", "author", "created_at")


@admin.register(MLModel)
class MLModelAdmin(admin.ModelAdmin):
    list_display = ("name", "task_type", "version", "is_active", "created_at")
    list_filter = ("task_type", "is_active")


@admin.register(MLResult)
class MLResultAdmin(admin.ModelAdmin):
    list_display = ("client", "model", "churn_score", "segment_label", "recommendation_plan", "created_at")
    list_filter = ("model",)


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor_user", "action_ref", "entity_ref", "result_ref")
    list_filter = ("action_ref", "entity_ref", "result_ref")


for model in [
    ClientStatus,
    LeadStatus,
    LeadSource,
    InteractionKind,
    InteractionChannel,
    InteractionStatus,
    FreezeReason,
    ScheduleSlotStatus,
    BookingStatus,
    AttendanceStatus,
    PaymentMethod,
    PaymentStatus,
    TaskStatus,
    AuditAction,
    AuditEntity,
    AuditResult,
    ConsentChannel,
]:
    admin.site.register(model)
