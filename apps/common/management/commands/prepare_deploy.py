import os

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command


class Command(BaseCommand):
    help = "Migrate the matched develop and production deployments."

    def handle(self, *args, **options):
        branch = os.environ.get("VERCEL_GIT_COMMIT_REF")
        deploy_target = os.environ.get("VERCEL_ENV")
        required = {"main": "production", "develop": "development"}.get(branch)
        if required and settings.ENVIRONMENT != required:
            raise CommandError(f"{branch} requires ENVIRONMENT={required}.")
        if ((branch == "develop" and settings.ENVIRONMENT == "development") or
                (branch == "main" and settings.ENVIRONMENT == "production" and deploy_target == "production")):
            self.stdout.write(f"Applying migrations to the {settings.ENVIRONMENT} database.")
            call_command("migrate", interactive=False, verbosity=options["verbosity"])
        else:
            self.stdout.write("Checking migrations; this build will not change the database.")

        # A failed or skipped migration must prevent deployment of incompatible code.
        call_command("migrate", check_unapplied=True, interactive=False, verbosity=options["verbosity"])
