from datetime import timedelta

from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.utils.timezone import now

from archive.models import Upload
from archive.records import discard


class Command(BaseCommand):
    help = "Initialize a private installation or clean expired sessions and uploads"

    def handle(self, **options):
        with connection.cursor() as c:
            c.execute("PRAGMA journal_mode=WAL")
        with transaction.atomic():
            Session.objects.filter(expire_date__lt=now()).delete()
            for u in Upload.objects.filter(updated__lt=now() - timedelta(days=7)):
                discard(u)
