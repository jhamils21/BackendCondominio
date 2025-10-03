from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from core.models import Comunicado

class Command(BaseCommand):
    help = 'Crea comunicados de prueba'

    def handle(self, *args, **options):
        # Buscar un usuario staff/admin para crear los comunicados
        admin_user = User.objects.filter(is_staff=True).first()
        if not admin_user:
            self.stdout.write(self.style.ERROR('No hay usuarios admin/staff. Crear primero un superusuario.'))
            return

        # Crear algunos comunicados de ejemplo
        comunicados = [
            {
                'titulo': 'Corte de agua programado',
                'mensaje': 'Se realizará mantenimiento en las tuberías el próximo martes de 9:00 AM a 3:00 PM. Por favor, almacenen agua suficiente.',
                'tipo': 'general',
                'es_masivo': True
            },
            {
                'titulo': 'Reunión ordinaria de propietarios',
                'mensaje': 'Se convoca a reunión ordinaria para el día sábado 15 de octubre a las 10:00 AM en el salón comunal.',
                'tipo': 'reunion',
                'es_masivo': True
            },
            {
                'titulo': 'Nueva medida de seguridad',
                'mensaje': 'A partir del lunes se implementará un nuevo sistema de control de acceso. Todos los vehículos deben registrar su QR.',
                'tipo': 'seguridad',
                'es_masivo': True
            }
        ]

        created_count = 0
        for comm_data in comunicados:
            comunicado, created = Comunicado.objects.get_or_create(
                titulo=comm_data['titulo'],
                defaults={
                    'mensaje': comm_data['mensaje'],
                    'tipo': comm_data['tipo'],
                    'es_masivo': comm_data['es_masivo'],
                    'creado_por': admin_user
                }
            )
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f'✅ Comunicado creado: "{comm_data["titulo"]}"'))
            else:
                self.stdout.write(self.style.WARNING(f'⚠️  Comunicado ya existe: "{comm_data["titulo"]}"'))

        self.stdout.write(
            self.style.SUCCESS(
                f'\n🎉 Proceso completado! Se crearon {created_count} comunicados nuevos.\n'
                f'\n📋 Para probar:\n'
                f'   1. Obtener token de propietario: POST http://localhost:8000/api/token/\n'
                f'   2. Ver comunicados: GET http://localhost:8000/comunicados/ (con token)\n'
                f'   3. Ver detalle: GET http://localhost:8000/comunicados/{{id}}/ (se marca automáticamente como leído)\n'
                f'   4. Verificar lecturas: GET http://localhost:8000/comunicados/{{id}}/vistos/ (con token admin)'
            )
        )