import os
from django.core.management.base import BaseCommand
from core.models import User

class Command(BaseCommand):
    def handle(self, *args, **options):
        nom = os.environ.get("ADMIN_IDENTIFIANT", "").strip().lower()
        secret = os.environ.get("ADMIN_MOT_DE_PASSE", "")
        if nom and len(secret) >= 12 and not User.objects.filter(username=nom).exists():
            User.objects.create_superuser(nom, "", secret)
            self.stdout.write("Administrateur de la plateforme créé.")
