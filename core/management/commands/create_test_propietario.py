from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from core.models import Propietario

class Command(BaseCommand):
    help = 'Crea un propietario de prueba para testing'

    def add_arguments(self, parser):
        parser.add_argument('--username', type=str, default='propietario1')
        parser.add_argument('--password', type=str, default='123456')
        parser.add_argument('--email', type=str, default='propietario@test.com')
        parser.add_argument('--nombre', type=str, default='Juan')
        parser.add_argument('--apellido', type=str, default='Pérez')
        parser.add_argument('--documento', type=str, default='12345678')

    def handle(self, *args, **options):
        username = options['username']
        password = options['password']
        email = options['email']
        first_name = options['nombre']
        last_name = options['apellido']
        documento = options['documento']

        # Crear usuario si no existe
        user, user_created = User.objects.get_or_create(
            username=username,
            defaults={
                'email': email,
                'first_name': first_name,
                'last_name': last_name,
                'is_active': True
            }
        )

        if user_created:
            user.set_password(password)
            user.save()
            self.stdout.write(self.style.SUCCESS(f'Usuario "{username}" creado'))
        else:
            self.stdout.write(self.style.WARNING(f'Usuario "{username}" ya existe'))

        # Crear propietario si no existe
        propietario, prop_created = Propietario.objects.get_or_create(
            user=user,
            defaults={
                'documento_identidad': documento,
                'telefono': '555-1234'
            }
        )

        if prop_created:
            self.stdout.write(self.style.SUCCESS(f'Propietario creado con documento "{documento}"'))
        else:
            self.stdout.write(self.style.WARNING(f'Propietario ya existe'))

        self.stdout.write(
            self.style.SUCCESS(
                f'\n✅ Propietario de prueba listo:\n'
                f'   Usuario: {username}\n'
                f'   Contraseña: {password}\n'
                f'   Email: {email}\n'
                f'   Documento: {documento}\n'
                f'\n🔗 Obtener token JWT:\n'
                f'   POST http://localhost:8000/api/token/\n'
                f'   Body: {{"username": "{username}", "password": "{password}"}}'
            )
        )