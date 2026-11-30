from django.core.management.base import BaseCommand
from apps.job_listings.services.push import dispatch


class Command(BaseCommand):
    help = "Deliver queued Web Push job alerts. Run once a minute for retries and overflow."

    def handle(self, *args, **options):
        self.stdout.write(f"Delivered {dispatch(limit=100)} job alerts.")
