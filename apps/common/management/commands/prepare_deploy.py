import os

from django.conf import settings
from django.core.management import BaseCommand, call_command


class Command(BaseCommand):
    help = "Apply develop migrations before deployment; check other environments."

    def handle(self, *args, **options):
        is_develop = (
            settings.ENVIRONMENT == "development"
            and os.environ.get("VERCEL_GIT_COMMIT_REF") == "develop"
        )
        if is_develop:
            self.stdout.write("Applying migrations to the development database.")
            call_command("migrate", interactive=False, verbosity=options["verbosity"])
        else:
            self.stdout.write("Checking migrations; this build will not change the database.")

        # A failed or skipped migration must prevent deployment of incompatible code.
        call_command("migrate", check_unapplied=True, interactive=False, verbosity=options["verbosity"])
