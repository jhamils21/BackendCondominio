from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.apps import apps

class Command(BaseCommand):
    help = "Elimina todos los datos de la base de datos excepto el superusuario"

    def handle(self, *args, **kwargs):
        User = get_user_model()
        superusers = User.objects.filter(is_superuser=True)

        if not superusers.exists():
            self.stdout.write(self.style.ERROR("⚠️ No hay superusuario en la base de datos"))
            return

        # Guardamos los IDs de los superusuarios
        superuser_ids = list(superusers.values_list("id", flat=True))

        # Eliminamos todos los datos de cada modelo
        for model in apps.get_models():
            if model is User:
                model.objects.exclude(id__in=superuser_ids).delete()
            else:
                model.objects.all().delete()

        self.stdout.write(self.style.SUCCESS("✅ Base de datos limpiada, solo quedan los superusuarios"))
