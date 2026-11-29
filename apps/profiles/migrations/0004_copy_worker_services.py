from django.db import migrations


def copy_categories_into_services(apps, schema_editor):
    WorkerProfile = apps.get_model("profiles", "WorkerProfile")
    WorkerService = apps.get_model("profiles", "WorkerService")
    for profile in WorkerProfile.objects.exclude(starting_price__isnull=True).iterator():
        offered = set(
            WorkerService.objects.filter(worker_profile=profile).values_list("category_id", flat=True)
        )
        WorkerService.objects.bulk_create(
            WorkerService(
                worker_profile=profile,
                category_id=category_id,
                price=profile.starting_price,
                years_experience=profile.years_experience,
            )
            for category_id in profile.categories.values_list("id", flat=True)
            if category_id not in offered
        )


class Migration(migrations.Migration):

    dependencies = [
        ("profiles", "0003_worker_services"),
    ]

    operations = [
        migrations.RunPython(copy_categories_into_services, migrations.RunPython.noop),
    ]
