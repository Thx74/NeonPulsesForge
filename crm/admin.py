from django.contrib import admin

from .models import (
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
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "full_name", "branch", "is_active", "created_at")
    search_fields = ("email", "full_name")
    list_filter = ("is_active", "branch")


@admin.register(UserRole)
class UserRoleAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "assigned_at")
    list_filter = ("role",)


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("full_name", "branch", "status", "is_active", "joined_on")
    search_fields = ("full_name", "phone", "email")
    list_filter = ("branch", "status", "is_active")


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("full_name", "branch", "status", "manager", "client", "created_at")
    search_fields = ("full_name", "phone", "email")
    list_filter = ("branch", "status")


@admin.register(Interaction)
class InteractionAdmin(admin.ModelAdmin):
    list_display = ("occurred_at", "branch", "user", "client", "lead", "kind", "channel", "status")
    list_filter = ("branch", "channel", "status")
    search_fields = ("kind", "notes")


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "duration_days", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("client", "plan", "branch", "status", "starts_on", "ends_on", "price")
    list_filter = ("branch", "status", "plan")
    search_fields = ("client__full_name", "plan__name")


@admin.register(Freeze)
class FreezeAdmin(admin.ModelAdmin):
    list_display = ("membership", "starts_on", "ends_on", "reason")
    search_fields = ("reason",)


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("name", "branch", "capacity", "is_active")
    list_filter = ("branch", "is_active")


@admin.register(ScheduleSlot)
class ScheduleSlotAdmin(admin.ModelAdmin):
    list_display = ("starts_at", "title", "branch", "room", "trainer", "status", "capacity")
    list_filter = ("branch", "trainer", "status")
    search_fields = ("title",)


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("booked_at", "client", "slot", "status", "created_by")
    list_filter = ("status", "slot__branch")
    search_fields = ("client__full_name", "slot__title")


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("visited_at", "client", "slot", "status", "membership", "marked_by")
    list_filter = ("status",)
    search_fields = ("client__full_name", "slot__title")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("paid_at", "client", "branch", "amount", "status", "method", "membership", "created_by")
    list_filter = ("branch", "status", "method")
    search_fields = ("client__full_name",)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "branch", "status", "assignee", "author", "due_at", "created_at")
    list_filter = ("branch", "status")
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
    list_display = ("created_at", "actor_user", "action", "entity", "result")
    list_filter = ("action", "entity", "result")

# Register your models here.
