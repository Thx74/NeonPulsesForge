from django.db import migrations, models
import django.db.models.deletion


def migrate_domain_values(apps, schema_editor):
    app = "crm"
    Client = apps.get_model(app, "Client")
    ClientConsent = apps.get_model(app, "ClientConsent")
    ClientStatus = apps.get_model(app, "ClientStatus")
    ConsentChannel = apps.get_model(app, "ConsentChannel")
    Lead = apps.get_model(app, "Lead")
    LeadStatus = apps.get_model(app, "LeadStatus")
    LeadSource = apps.get_model(app, "LeadSource")
    Interaction = apps.get_model(app, "Interaction")
    InteractionKind = apps.get_model(app, "InteractionKind")
    InteractionChannel = apps.get_model(app, "InteractionChannel")
    InteractionStatus = apps.get_model(app, "InteractionStatus")
    Freeze = apps.get_model(app, "Freeze")
    FreezeReason = apps.get_model(app, "FreezeReason")
    ScheduleSlot = apps.get_model(app, "ScheduleSlot")
    ScheduleSlotStatus = apps.get_model(app, "ScheduleSlotStatus")
    Booking = apps.get_model(app, "Booking")
    BookingStatus = apps.get_model(app, "BookingStatus")
    Attendance = apps.get_model(app, "Attendance")
    AttendanceStatus = apps.get_model(app, "AttendanceStatus")
    Payment = apps.get_model(app, "Payment")
    PaymentMethod = apps.get_model(app, "PaymentMethod")
    PaymentStatus = apps.get_model(app, "PaymentStatus")
    Task = apps.get_model(app, "Task")
    TaskStatus = apps.get_model(app, "TaskStatus")
    AuditEvent = apps.get_model(app, "AuditEvent")
    AuditAction = apps.get_model(app, "AuditAction")
    AuditEntity = apps.get_model(app, "AuditEntity")
    AuditResult = apps.get_model(app, "AuditResult")

    def seed_lookup(model, pairs):
        result = {}
        for code, label in pairs:
            obj, _ = model.objects.get_or_create(code=code, defaults={"label": label})
            result[code] = obj
        return result

    client_statuses = seed_lookup(ClientStatus, [("active", "Active"), ("prospect", "Prospect"), ("freeze", "Frozen"), ("expired", "Expired")])
    consent_channels = seed_lookup(ConsentChannel, [("sms", "SMS"), ("email", "Email"), ("telegram", "Telegram")])
    lead_statuses = seed_lookup(LeadStatus, [("new", "New"), ("qualified", "Qualified"), ("won", "Won"), ("lost", "Lost")])
    lead_sources = seed_lookup(LeadSource, [("instagram", "Instagram"), ("referral", "Referral"), ("landing", "Landing"), ("walk_in", "Walk-in"), ("telegram", "Telegram")])
    interaction_kinds = seed_lookup(InteractionKind, [("retention", "Retention"), ("trial_follow_up", "Trial follow-up"), ("upsell_pt", "Upsell PT"), ("reminder", "Reminder"), ("booking_confirmation", "Подтверждение записи"), ("receipt_sent", "Отправлен чек")])
    interaction_channels = seed_lookup(InteractionChannel, [("call", "Call"), ("telegram", "Telegram"), ("email", "Email")])
    interaction_statuses = seed_lookup(InteractionStatus, [("planned", "Planned"), ("queued", "Queued"), ("sent", "Sent"), ("completed", "Completed")])
    freeze_reasons = seed_lookup(FreezeReason, [("vacation", "Vacation"), ("sick_leave", "Sick leave"), ("business_trip", "Business trip")])
    slot_statuses = seed_lookup(ScheduleSlotStatus, [("available", "Available"), ("planned", "Planned"), ("canceled", "Canceled")])
    booking_statuses = seed_lookup(BookingStatus, [("booked", "Booked"), ("waitlist", "Waitlist"), ("planned", "Planned"), ("canceled", "Canceled")])
    attendance_statuses = seed_lookup(AttendanceStatus, [("counted", "Counted"), ("completed", "Completed"), ("late", "Late"), ("no_show", "No show")])
    payment_methods = seed_lookup(PaymentMethod, [("card", "Card"), ("sbp", "SBP"), ("cash", "Cash")])
    payment_statuses = seed_lookup(PaymentStatus, [("paid", "Paid"), ("pending", "Pending"), ("failed", "Failed")])
    task_statuses = seed_lookup(TaskStatus, [("open", "Open"), ("in_progress", "In progress"), ("done", "Done"), ("canceled", "Canceled")])
    audit_actions = seed_lookup(AuditAction, [("create", "Create"), ("update", "Update"), ("sync", "Sync"), ("delete", "Delete"), ("import", "Import")])
    audit_entities = seed_lookup(AuditEntity, [("memberships", "Memberships"), ("payments", "Payments"), ("users", "Users"), ("attendances", "Attendances"), ("bookings", "Bookings"), ("leads", "Leads")])
    audit_results = seed_lookup(AuditResult, [("success", "Success"), ("processed", "Processed"), ("review", "Review"), ("failed", "Failed")])

    lead_source_aliases = {"instagram": "instagram", "referral": "referral", "landing": "landing", "walk-in": "walk_in", "telegram": "telegram", "": None}
    interaction_kind_aliases = {
        "retention": "retention",
        "trial follow-up": "trial_follow_up",
        "upsell pt": "upsell_pt",
        "reminder": "reminder",
        "подтверждение записи": "booking_confirmation",
        "отправлен чек": "receipt_sent",
    }
    interaction_channel_aliases = {"call": "call", "telegram": "telegram", "email": "email"}
    freeze_reason_aliases = {"vacation": "vacation", "sick leave": "sick_leave", "business trip": "business_trip", "": None}

    for client in Client.objects.all():
        client.status_ref_id = client_statuses.get(client.status or "active", client_statuses["active"]).id
        client.save(update_fields=["status_ref"])
        for channel_code, granted in (("sms", client.consent_sms), ("email", client.consent_email), ("telegram", client.consent_telegram)):
            ClientConsent.objects.create(
                client_id=client.id,
                channel_id=consent_channels[channel_code].id,
                granted=granted,
                granted_at=client.created_at if granted else None,
                revoked_at=None if granted else client.updated_at,
            )

    for lead in Lead.objects.all():
        source_key = lead_source_aliases.get((lead.source or "").strip().lower(), None)
        lead.status_ref_id = lead_statuses.get(lead.status or "new", lead_statuses["new"]).id
        lead.source_ref_id = lead_sources[source_key].id if source_key else None
        lead.save(update_fields=["status_ref", "source_ref"])

    for interaction in Interaction.objects.all():
        kind_key = interaction_kind_aliases.get((interaction.kind or "").strip().lower(), "reminder")
        channel_key = interaction_channel_aliases.get((interaction.channel or "").strip().lower(), "call")
        interaction.kind_ref_id = interaction_kinds[kind_key].id
        interaction.channel_ref_id = interaction_channels[channel_key].id
        interaction.status_ref_id = interaction_statuses.get(interaction.status or "planned", interaction_statuses["planned"]).id
        interaction.save(update_fields=["kind_ref", "channel_ref", "status_ref"])

    for freeze in Freeze.objects.all():
        reason_key = freeze_reason_aliases.get((freeze.reason or "").strip().lower(), None)
        freeze.reason_ref_id = freeze_reasons[reason_key].id if reason_key else None
        freeze.save(update_fields=["reason_ref"])

    for slot in ScheduleSlot.objects.all():
        slot.status_ref_id = slot_statuses.get(slot.status or "available", slot_statuses["available"]).id
        slot.save(update_fields=["status_ref"])

    for booking in Booking.objects.all():
        booking.status_ref_id = booking_statuses.get(booking.status or "booked", booking_statuses["booked"]).id
        booking.save(update_fields=["status_ref"])

    for attendance in Attendance.objects.all():
        attendance.status_ref_id = attendance_statuses.get(attendance.status or "counted", attendance_statuses["counted"]).id
        attendance.save(update_fields=["status_ref"])

    for payment in Payment.objects.all():
        payment.method_ref_id = payment_methods.get(payment.method or "card", payment_methods["card"]).id
        payment.status_ref_id = payment_statuses.get(payment.status or "paid", payment_statuses["paid"]).id
        payment.save(update_fields=["method_ref", "status_ref"])

    for task in Task.objects.all():
        task.status_ref_id = task_statuses.get(task.status or "open", task_statuses["open"]).id
        task.save(update_fields=["status_ref"])

    for event in AuditEvent.objects.all():
        event.action_ref_id = audit_actions.get(event.action or "update", audit_actions["update"]).id
        event.entity_ref_id = audit_entities.get(event.entity or "users", audit_entities["users"]).id
        event.result_ref_id = audit_results.get(event.result or "success", audit_results["success"]).id
        event.save(update_fields=["action_ref", "entity_ref", "result_ref"])


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0002_user_auth_fields"),
    ]

    operations = [
        migrations.CreateModel(
            name="AttendanceStatus",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="AuditAction",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="AuditEntity",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="AuditResult",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="BookingStatus",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="ClientStatus",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="ConsentChannel",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="FreezeReason",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="InteractionChannel",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="InteractionKind",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="InteractionStatus",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="LeadSource",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="LeadStatus",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="PaymentMethod",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="PaymentStatus",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="ScheduleSlotStatus",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="TaskStatus",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code", models.CharField(max_length=64, unique=True)), ("label", models.CharField(max_length=120))],
            options={"ordering": ["label"]},
        ),
        migrations.CreateModel(
            name="ClientConsent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("granted", models.BooleanField(default=True)),
                ("granted_at", models.DateTimeField(blank=True, null=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("channel", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="client_consents", to="crm.consentchannel")),
                ("client", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="consents", to="crm.client")),
            ],
        ),
        migrations.AddField(model_name="attendance", name="status_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="attendances", to="crm.attendancestatus")),
        migrations.AddField(model_name="auditevent", name="action_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="audit_events", to="crm.auditaction")),
        migrations.AddField(model_name="auditevent", name="entity_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="audit_events", to="crm.auditentity")),
        migrations.AddField(model_name="auditevent", name="result_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="audit_events", to="crm.auditresult")),
        migrations.AddField(model_name="booking", name="status_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="bookings", to="crm.bookingstatus")),
        migrations.AddField(model_name="client", name="status_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="clients", to="crm.clientstatus")),
        migrations.AddField(model_name="freeze", name="reason_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="freezes", to="crm.freezereason")),
        migrations.AddField(model_name="interaction", name="channel_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="interactions", to="crm.interactionchannel")),
        migrations.AddField(model_name="interaction", name="kind_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="interactions", to="crm.interactionkind")),
        migrations.AddField(model_name="interaction", name="status_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="interactions", to="crm.interactionstatus")),
        migrations.AddField(model_name="lead", name="source_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="leads", to="crm.leadsource")),
        migrations.AddField(model_name="lead", name="status_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="leads", to="crm.leadstatus")),
        migrations.AddField(model_name="payment", name="method_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="payments", to="crm.paymentmethod")),
        migrations.AddField(model_name="payment", name="status_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="payments", to="crm.paymentstatus")),
        migrations.AddField(model_name="scheduleslot", name="status_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="schedule_slots", to="crm.scheduleslotstatus")),
        migrations.AddField(model_name="task", name="status_ref", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="tasks", to="crm.taskstatus")),
        migrations.RunPython(migrate_domain_values, migrations.RunPython.noop),
        migrations.RemoveIndex(model_name="client", name="crm_client_branch__830459_idx"),
        migrations.RemoveIndex(model_name="membership", name="crm_members_client__78bbde_idx"),
        migrations.RemoveField(model_name="attendance", name="status"),
        migrations.RemoveField(model_name="auditevent", name="action"),
        migrations.RemoveField(model_name="auditevent", name="entity"),
        migrations.RemoveField(model_name="auditevent", name="result"),
        migrations.RemoveField(model_name="booking", name="status"),
        migrations.RemoveField(model_name="client", name="consent_email"),
        migrations.RemoveField(model_name="client", name="consent_sms"),
        migrations.RemoveField(model_name="client", name="consent_telegram"),
        migrations.RemoveField(model_name="client", name="is_active"),
        migrations.RemoveField(model_name="client", name="status"),
        migrations.RemoveField(model_name="freeze", name="reason"),
        migrations.RemoveField(model_name="interaction", name="channel"),
        migrations.RemoveField(model_name="interaction", name="kind"),
        migrations.RemoveField(model_name="interaction", name="status"),
        migrations.RemoveField(model_name="lead", name="source"),
        migrations.RemoveField(model_name="lead", name="status"),
        migrations.RemoveField(model_name="membership", name="status"),
        migrations.RemoveField(model_name="membership", name="visits_used"),
        migrations.RemoveField(model_name="payment", name="method"),
        migrations.RemoveField(model_name="payment", name="status"),
        migrations.RemoveField(model_name="scheduleslot", name="status"),
        migrations.RemoveField(model_name="task", name="status"),
        migrations.AlterField(model_name="attendance", name="status_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="attendances", to="crm.attendancestatus")),
        migrations.AlterField(model_name="auditevent", name="action_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="audit_events", to="crm.auditaction")),
        migrations.AlterField(model_name="auditevent", name="entity_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="audit_events", to="crm.auditentity")),
        migrations.AlterField(model_name="auditevent", name="result_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="audit_events", to="crm.auditresult")),
        migrations.AlterField(model_name="booking", name="status_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="bookings", to="crm.bookingstatus")),
        migrations.AlterField(model_name="client", name="status_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="clients", to="crm.clientstatus")),
        migrations.AlterField(model_name="interaction", name="channel_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="interactions", to="crm.interactionchannel")),
        migrations.AlterField(model_name="interaction", name="kind_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="interactions", to="crm.interactionkind")),
        migrations.AlterField(model_name="interaction", name="status_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="interactions", to="crm.interactionstatus")),
        migrations.AlterField(model_name="lead", name="status_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="leads", to="crm.leadstatus")),
        migrations.AlterField(model_name="payment", name="method_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="payments", to="crm.paymentmethod")),
        migrations.AlterField(model_name="payment", name="status_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="payments", to="crm.paymentstatus")),
        migrations.AlterField(model_name="scheduleslot", name="status_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="schedule_slots", to="crm.scheduleslotstatus")),
        migrations.AlterField(model_name="task", name="status_ref", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="tasks", to="crm.taskstatus")),
        migrations.AddConstraint(model_name="clientconsent", constraint=models.UniqueConstraint(fields=("client", "channel"), name="uniq_client_consent_channel")),
        migrations.AddIndex(model_name="client", index=models.Index(fields=["branch", "status_ref"], name="crm_client_branch__4482b7_idx")),
    ]
