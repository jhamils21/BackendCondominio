# core/management/commands/reset_demo.py
from django.core.management.base import BaseCommand
from django.core.management import call_command

class Command(BaseCommand):
    help = 'Resetear completamente la base de datos y cargar datos demo'
    
    def handle(self, *args, **options):
        self.stdout.write(self.style.WARNING('🔄 Reseteando base de datos...'))
        
        # Eliminar y recrear migraciones
        call_command('flush', '--noinput')
        
        # Aplicar migraciones
        call_command('migrate')
        
        # Poblar con datos demo
        call_command('populate_data')
        
        self.stdout.write(self.style.SUCCESS('✅ Base de datos reseteada y poblada con datos demo'))