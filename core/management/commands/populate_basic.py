# core/management/commands/populate_basic.py
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group
from decimal import Decimal
from datetime import date, time, timedelta
from core.models import *

class Command(BaseCommand):
    help = 'Puebla la base de datos con datos básicos mínimos'

    def handle(self, *args, **options):
        self.stdout.write('Creando datos básicos...')
        
        # Crear grupos básicos
        self.create_groups()
        
        # Crear usuario admin
        self.create_admin()
        
        # Crear algunos propietarios básicos
        propietarios = self.create_basic_propietarios()
        
        # Crear áreas comunes básicas
        areas = self.create_basic_areas()
        
        # Crear expensas básicas
        self.create_basic_expensas(propietarios)
        
        self.stdout.write(
            self.style.SUCCESS('✅ Datos básicos creados exitosamente!')
        )

    def create_groups(self):
        """Crear grupos básicos"""
        grupos = ['Administradores', 'Guardias', 'Propietarios']
        for grupo in grupos:
            Group.objects.get_or_create(name=grupo)
        self.stdout.write('✓ Grupos creados')

    def create_admin(self):
        """Crear usuario administrador básico"""
        if not User.objects.filter(username='admin').exists():
            admin = User.objects.create_superuser(
                username='admin',
                email='admin@condominio.com',
                password='admin123',
                first_name='Admin',
                last_name='Sistema'
            )
            admin_group = Group.objects.get(name='Administradores')
            admin.groups.add(admin_group)
            self.stdout.write('✓ Usuario admin creado (admin/admin123)')

    def create_basic_propietarios(self):
        """Crear 5 propietarios básicos"""
        propietarios_data = [
            {
                'username': 'prop1',
                'email': 'prop1@test.com',
                'first_name': 'Juan',
                'last_name': 'Pérez',
                'ci': '12345678',
                'telefono': '75555001'
            },
            {
                'username': 'prop2', 
                'email': 'prop2@test.com',
                'first_name': 'María',
                'last_name': 'García',
                'ci': '87654321',
                'telefono': '75555002'
            },
            {
                'username': 'prop3',
                'email': 'prop3@test.com', 
                'first_name': 'Carlos',
                'last_name': 'López',
                'ci': '11111111',
                'telefono': '75555003'
            },
            {
                'username': 'prop4',
                'email': 'prop4@test.com',
                'first_name': 'Ana',
                'last_name': 'Martínez',
                'ci': '22222222',
                'telefono': '75555004'
            },
            {
                'username': 'prop5',
                'email': 'prop5@test.com',
                'first_name': 'Luis',
                'last_name': 'Rodríguez',
                'ci': '33333333',
                'telefono': '75555005'
            }
        ]
        
        propietarios = []
        prop_group = Group.objects.get(name='Propietarios')
        
        for data in propietarios_data:
            if not User.objects.filter(username=data['username']).exists():
                user = User.objects.create_user(
                    username=data['username'],
                    email=data['email'],
                    password='123456',
                    first_name=data['first_name'],
                    last_name=data['last_name']
                )
                
                propietario = Propietario.objects.create(
                    user=user,
                    documento_identidad=data['ci'],
                    telefono=data['telefono'],
                    fecha_nacimiento=date(1985, 1, 1)
                )
                
                user.groups.add(prop_group)
                propietarios.append(propietario)
                
                # Crear unidad para cada propietario
                UnidadHabitacional.objects.create(
                    propietario=propietario,
                    numero_unidad=f'A-{len(propietarios):02d}1',
                    edificio='Torre A',
                    area_m2=Decimal('80.00'),
                    tipo_unidad='apartamento'
                )
        
        self.stdout.write(f'✓ {len(propietarios)} propietarios básicos creados')
        return propietarios

    def create_basic_areas(self):
        """Crear áreas comunes básicas"""
        areas_data = [
            {
                'nombre': 'Piscina',
                'descripcion': 'Piscina del condominio',
                'capacidad': 20,
                'tarifa_hora': Decimal('50.00'),
                'horario_apertura': time(8, 0),
                'horario_cierre': time(22, 0)
            },
            {
                'nombre': 'Salón de Eventos',
                'descripcion': 'Salón para eventos',
                'capacidad': 50,
                'tarifa_hora': Decimal('100.00'),
                'horario_apertura': time(10, 0),
                'horario_cierre': time(23, 0)
            },
            {
                'nombre': 'Cancha',
                'descripcion': 'Cancha deportiva',
                'capacidad': 22,
                'tarifa_hora': Decimal('60.00'),
                'horario_apertura': time(6, 0),
                'horario_cierre': time(22, 0)
            }
        ]
        
        areas = []
        for area_data in areas_data:
            area, created = AreaComun.objects.get_or_create(
                nombre=area_data['nombre'],
                defaults=area_data
            )
            areas.append(area)
        
        self.stdout.write('✓ Áreas comunes básicas creadas')
        return areas

    def create_basic_expensas(self, propietarios):
        """Crear expensas básicas para el mes actual"""
        mes_actual = date.today().replace(day=1)
        
        for propietario in propietarios:
            if not Expensa.objects.filter(
                propietario=propietario, 
                mes_referencia=mes_actual
            ).exists():
                Expensa.objects.create(
                    propietario=propietario,
                    mes_referencia=mes_actual,
                    cuota_basica=Decimal('300.00'),
                    fecha_vencimiento=mes_actual + timedelta(days=15),
                    pagado=False
                )
        
        self.stdout.write('✓ Expensas básicas del mes actual creadas')