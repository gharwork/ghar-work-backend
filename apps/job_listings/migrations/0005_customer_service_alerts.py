from django.conf import settings
from django.db import migrations, models
from django.db.models import OuterRef, Subquery
import django.db.models.deletion


def copy_device_owners(apps, schema_editor):
    alias = schema_editor.connection.alias
    profiles = apps.get_model("profiles", "WorkerProfile").objects.using(alias)
    devices = apps.get_model("job_listings", "PushDevice").objects.using(alias)
    devices.update(user_id=Subquery(profiles.filter(pk=OuterRef("worker_id")).values("user_id")[:1]))


def restore_worker_devices(apps, schema_editor):
    alias = schema_editor.connection.alias
    profiles = apps.get_model("profiles", "WorkerProfile").objects.using(alias)
    devices = apps.get_model("job_listings", "PushDevice").objects.using(alias)
    devices.exclude(user_id__in=profiles.values("user_id")).delete()
    devices.update(worker_id=Subquery(profiles.filter(user_id=OuterRef("user_id")).values("pk")[:1]))


def remove_customer_alerts(apps, schema_editor):
    apps.get_model("job_listings", "JobAlert").objects.using(schema_editor.connection.alias).filter(
        service__isnull=False,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("job_listings", "0004_jobalert_pushdevice_jobpushdelivery_and_more"),
        ("profiles", "0006_workerprofile_is_best_worker"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.AlterField("jobalert", "worker", models.ForeignKey(
            null=True, on_delete=django.db.models.deletion.CASCADE, related_name="job_alerts", to="profiles.workerprofile",
        )),
        migrations.AddField("jobalert", "service", models.ForeignKey(
            null=True, on_delete=django.db.models.deletion.CASCADE, related_name="+", to="profiles.workerservice",
        )),
        migrations.AddConstraint("jobalert", models.UniqueConstraint(fields=["service", "job"], name="one_service_alert_per_job")),
        migrations.AddConstraint("jobalert", models.CheckConstraint(condition=(
            models.Q(worker__isnull=False, service__isnull=True) |
            models.Q(worker__isnull=True, service__isnull=False)
        ), name="job_alert_has_one_recipient_type")),
        migrations.RunPython(migrations.RunPython.noop, remove_customer_alerts),
        migrations.AlterField("pushdevice", "worker", models.ForeignKey(
            null=True, on_delete=django.db.models.deletion.CASCADE, related_name="push_devices", to="profiles.workerprofile",
        )),
        migrations.AddField("pushdevice", "user", models.ForeignKey(
            null=True, on_delete=django.db.models.deletion.CASCADE, related_name="job_push_devices", to=settings.AUTH_USER_MODEL,
        )),
        migrations.RunPython(copy_device_owners, restore_worker_devices),
        migrations.AlterField("pushdevice", "user", models.ForeignKey(
            on_delete=django.db.models.deletion.CASCADE, related_name="job_push_devices", to=settings.AUTH_USER_MODEL,
        )),
        migrations.RemoveField("pushdevice", "worker"),
    ]
