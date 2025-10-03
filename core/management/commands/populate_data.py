# core/management/commands/populate_data.py
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group
from django.utils import timezone
from datetime import date, time, timedelta
from decimal import Decimal
import random
from faker import Faker
from core.models import *
from django.db import IntegrityError

class Command(BaseCommand):
    help = 'Puebla la base de datos con datos de prueba para Santa Cruz, Bolivia'

    def handle(self, *args, **options):
        # Configurar Faker para español/Bolivia
        fake = Faker('es_ES')
        self.stdout.write('Creando datos de prueba para Santa Cruz, Bolivia...')

        # Crear grupos de usuarios
        self.create_user_groups()

        # Crear usuarios administradores
        self.create_admin_users()

        # Crear propietarios con datos bolivianos
        propietarios = self.create_propietarios_bolivia(fake)

        # Crear unidades habitacionales
        self.create_unidades_habitacionales(propietarios, fake)

        # Crear algunos vehículos (pocos para no llenar la BD)
        self.create_vehiculos_bolivia(propietarios, fake)

        # Crear mascotas
        self.create_mascotas(propietarios, fake)

        # Crear áreas comunes típicas de condominios en Santa Cruz
        areas = self.create_areas_comunes_bolivia()

        # Crear algunas reservas
        self.create_reservas_sample(propietarios, areas, fake)

        # Crear expensas
        self.create_expensas_bolivia(propietarios, fake)

        # Crear guardias
        guardias = self.create_guardias_bolivia(fake)

        # Crear algunas visitas
        self.create_visitas_sample(propietarios, fake)

        # Crear algunos registros de entrada/salida
        self.create_registros_sample(guardias, fake)

        # Crear reportes típicos
        self.create_reportes_bolivia(propietarios, fake)

        # Crear comunicados
        self.create_comunicados_bolivia(fake)

        # Crear ingresos de ejemplo
        self.create_ingresos_sample(propietarios, fake)

        self.stdout.write(
            self.style.SUCCESS('Datos de prueba creados exitosamente para Santa Cruz!')
        )
    def create_ingresos_sample(self, propietarios, fake):
        """Crear ingresos de ejemplo para la tabla Ingreso"""
        from datetime import date, timedelta
        from decimal import Decimal
        tipos = [
            ('mantenimiento', 'Mantenimiento general'),
            ('multa', 'Multa por ruido'),
            ('cuota_especial', 'Cuota especial de mejora'),
            ('alquiler_area', 'Alquiler de salón de eventos'),
            ('servicios_adicionales', 'Servicio de jardinería'),
            ('otros', 'Donación voluntaria')
        ]

        estados = ['pendiente', 'pagado', 'cancelado']

        # Crear 10 ingresos, algunos asociados a propietarios y otros generales
        for i in range(10):
            tipo, concepto = random.choice(tipos)
            monto = Decimal(str(random.randint(100, 1000)))
            fecha = date.today() - timedelta(days=random.randint(0, 60))
            estado = random.choice(estados)
            observaciones = fake.sentence()

            # 60% de los ingresos asociados a propietario
            propietario = random.choice(propietarios) if random.random() < 0.6 else None

            Ingreso.objects.create(
                concepto=concepto,
                monto=monto,
                tipo=tipo,
                fecha=fecha,
                propietario=propietario,
                estado=estado,
                observaciones=observaciones
            )
        self.stdout.write('Ingresos de ejemplo creados')

    def create_user_groups(self):
        """Crear grupos de usuarios"""
        grupos = ['Administradores', 'Guardias', 'Propietarios']
        for grupo in grupos:
            group, created = Group.objects.get_or_create(name=grupo)
            if created:
                self.stdout.write(f'Grupo {grupo} creado')
            else:
                self.stdout.write(f'Grupo {grupo} ya existe')

    def create_admin_users(self):
        """Crear usuarios administradores"""
        if not User.objects.filter(username='admin').exists():
            admin = User.objects.create_superuser(
                username='admin',
                email='admin@condominios-scz.com',
                password='admin123',
                first_name='Administrador',
                last_name='Sistema'
            )
            admin_group = Group.objects.get(name='Administradores')
            admin.groups.add(admin_group)
            self.stdout.write('Usuario administrador creado')

    def create_propietarios_bolivia(self, fake):
        """Crear propietarios con nombres y datos bolivianos"""
        propietarios = []
        nombres_bolivianos = [
            ('Carlos Alberto', 'Mendoza Vargas'),
            ('María Elena', 'Suárez Peña'),
            ('José Luis', 'Ribera Montaño'),
            ('Ana Patricia', 'Vásquez Rocha'),
            ('Roberto', 'Paz Zamora'),
            ('Carmen Rosa', 'Justiniano Flores'),
            ('Fernando', 'Antelo Ribera'),
            ('Silvia', 'Cronenbold Saavedra'),
            ('Eduardo', 'Banzer Ojopi'),
            ('Mónica', 'Roca Pereira'),
            ('Gonzalo', 'Sánchez Lozada'),
            ('Paola', 'Terán Nava'),
            ('Marcelo', 'Quiroga Santa Cruz'),
            ('Carla', 'Revollo Bravo'),
            ('Alejandro', 'Coímbra Saavedra')
        ]
        
        for i, (nombre, apellido) in enumerate(nombres_bolivianos[:12]):  # Solo 12 propietarios
            try:
                # Generar CI boliviano (7-8 dígitos)
                ci = str(random.randint(1000000, 99999999))
                
                user = User.objects.create_user(
                    username=f'propietario{i+1}',
                    email=f'{nombre.lower().replace(" ", "")}.{apellido.lower().split()[0]}@gmail.com',
                    password='prop123',
                    first_name=nombre,
                    last_name=apellido
                )
                
                propietario = Propietario.objects.create(
                    user=user,
                    documento_identidad=ci,
                    telefono=f'7{random.randint(1000000, 9999999)}',  # Celulares bolivianos
                    fecha_nacimiento=fake.date_between(start_date='-65y', end_date='-25y'),
                    meses_mora=random.choice([0, 0, 0, 1, 2])  # Mayoría sin mora
                )
                
                # Asignar grupo
                prop_group = Group.objects.get(name='Propietarios')
                user.groups.add(prop_group)
                
                propietarios.append(propietario)
                self.stdout.write(f'Propietario {nombre} {apellido} creado')
                
            except IntegrityError:
                self.stdout.write(f'Error al crear propietario {nombre} {apellido}')
                continue
        
        return propietarios

    def create_unidades_habitacionales(self, propietarios, fake):
        """Crear unidades habitacionales típicas de Santa Cruz"""
        edificios = ['Torre A', 'Torre B', 'Torre C', 'Bloque Norte', 'Bloque Sur']
        tipos_unidad = ['apartamento', 'apartamento', 'apartamento', 'casa']  # Más apartamentos
        
        for propietario in propietarios:
            edificio = random.choice(edificios)
            piso = random.randint(1, 12)
            depto = random.randint(1, 4)
            numero_unidad = f'{edificio[0]}-{piso}{depto:02d}'
            
            try:
                UnidadHabitacional.objects.create(
                    propietario=propietario,
                    numero_unidad=numero_unidad,
                    edificio=edificio,
                    area_m2=Decimal(str(random.randint(65, 180))),  # Metros cuadrados típicos
                    tipo_unidad=random.choice(tipos_unidad)
                )
            except IntegrityError:
                continue

    def create_vehiculos_bolivia(self, propietarios, fake):
        """Crear pocos vehículos con placas bolivianas"""
        marcas_populares = [
            'Toyota', 'Nissan', 'Hyundai', 'Chevrolet', 'Ford',
            'Honda', 'Mazda', 'Suzuki', 'KIA', 'Volkswagen'
        ]
        
        modelos_por_marca = {
            'Toyota': ['Corolla', 'Camry', 'RAV4', 'Hilux', 'Yaris'],
            'Nissan': ['Sentra', 'March', 'Frontier', 'X-Trail', 'Versa'],
            'Hyundai': ['Elantra', 'Tucson', 'Accent', 'Santa Fe', 'i10'],
            'Chevrolet': ['Cruze', 'Aveo', 'Captiva', 'Spark', 'Tracker'],
            'Ford': ['Focus', 'Fiesta', 'EcoSport', 'Ranger', 'Explorer'],
            'Honda': ['Civic', 'Accord', 'CR-V', 'Fit', 'Pilot'],
            'Mazda': ['Mazda3', 'CX-5', 'Mazda2', 'CX-3', 'Mazda6'],
            'Suzuki': ['Swift', 'Vitara', 'Baleno', 'Jimny', 'Celerio'],
            'KIA': ['Rio', 'Cerato', 'Sportage', 'Picanto', 'Sorento'],
            'Volkswagen': ['Golf', 'Jetta', 'Tiguan', 'Polo', 'Passat']
        }
        
        colores = ['Blanco', 'Negro', 'Gris', 'Plata', 'Rojo', 'Azul', 'Dorado']
        
        # Solo crear vehículos para algunos propietarios (máximo 6)
        propietarios_con_vehiculo = random.sample(propietarios, min(6, len(propietarios)))
        
        for propietario in propietarios_con_vehiculo:
            try:
                marca = random.choice(marcas_populares)
                modelo = random.choice(modelos_por_marca[marca])
                
                # Generar placa boliviana: 3 letras + 3 números
                letras = ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZ', k=3))
                numeros = ''.join(random.choices('0123456789', k=3))
                placa = f'{letras}-{numeros}'
                
                vehiculo = Vehiculo.objects.create(
                    propietario=propietario,
                    placa=placa,
                    marca=marca,
                    modelo=modelo,
                    color=random.choice(colores),
                    tipo_vehiculo=random.choices(
                        ['carro', 'moto', 'bicicleta'],
                        weights=[85, 10, 5]  # Mayoría autos
                    )[0]
                )
                
                self.stdout.write(f'Vehículo {placa} creado')
                
            except IntegrityError:
                continue

    def create_mascotas(self, propietarios, fake):
        """Crear mascotas"""
        nombres_mascotas = [
            'Max', 'Bella', 'Rocky', 'Luna', 'Charlie', 'Lola',
            'Toby', 'Mia', 'Rex', 'Coco', 'Simón', 'Nala'
        ]
        
        razas_perros = [
            'Labrador', 'Golden Retriever', 'Pastor Alemán', 'Bulldog',
            'Poodle', 'Schnauzer', 'Cocker Spaniel', 'Mestizo'
        ]
        
        razas_gatos = [
            'Persa', 'Siamés', 'Maine Coon', 'Mestizo', 'Angora'
        ]
        
        # Solo algunos propietarios tienen mascotas
        propietarios_con_mascotas = random.sample(propietarios, random.randint(4, 8))
        
        for propietario in propietarios_con_mascotas:
            tipo = random.choices(['perro', 'gato', 'ave'], weights=[70, 25, 5])[0]
            nombre = random.choice(nombres_mascotas)
            
            if tipo == 'perro':
                raza = random.choice(razas_perros)
            elif tipo == 'gato':
                raza = random.choice(razas_gatos)
            else:
                raza = random.choice(['Canario', 'Periquito', 'Loro'])
            
            Mascota.objects.create(
                propietario=propietario,
                nombre=nombre,
                tipo=tipo,
                raza=raza,
                edad=random.randint(1, 12),
                vacunas_al_dia=random.choice([True, True, True, False])  # Mayoría al día
            )

    def create_areas_comunes_bolivia(self):
        """Crear áreas comunes típicas de condominios cruceños"""
        areas_data = [
            {
                'nombre': 'Piscina',
                'descripcion': 'Piscina principal con área de descanso',
                'capacidad': 20,
                'tarifa_hora': Decimal('50.00'),
                'horario_apertura': time(8, 0),
                'horario_cierre': time(22, 0)
            },
            {
                'nombre': 'Salón de Eventos',
                'descripcion': 'Salón para fiestas y reuniones familiares',
                'capacidad': 40,
                'tarifa_hora': Decimal('80.00'),
                'horario_apertura': time(10, 0),
                'horario_cierre': time(23, 0)
            },
            {
                'nombre': 'Cancha de Fútbol',
                'descripcion': 'Cancha de césped sintético',
                'capacidad': 22,
                'tarifa_hora': Decimal('60.00'),
                'horario_apertura': time(6, 0),
                'horario_cierre': time(22, 0)
            },
            {
                'nombre': 'Quincho',
                'descripcion': 'Área de parrillas y quincho',
                'capacidad': 25,
                'tarifa_hora': Decimal('45.00'),
                'horario_apertura': time(9, 0),
                'horario_cierre': time(23, 0)
            },
            {
                'nombre': 'Gimnasio',
                'descripcion': 'Gimnasio con equipamiento básico',
                'capacidad': 10,
                'tarifa_hora': Decimal('25.00'),
                'horario_apertura': time(6, 0),
                'horario_cierre': time(22, 0)
            },
            {
                'nombre': 'Parque Infantil',
                'descripcion': 'Área de juegos para niños',
                'capacidad': 15,
                'tarifa_hora': Decimal('20.00'),
                'horario_apertura': time(7, 0),
                'horario_cierre': time(19, 0)
            }
        ]
        
        areas = []
        for area_data in areas_data:
            area, created = AreaComun.objects.get_or_create(
                nombre=area_data['nombre'],
                defaults=area_data
            )
            if created:
                self.stdout.write(f'Área común {area.nombre} creada')
            areas.append(area)
        
        return areas

    def create_reservas_sample(self, propietarios, areas, fake):
        """Crear algunas reservas de ejemplo"""
        for _ in range(8):  # Solo 8 reservas
            propietario = random.choice(propietarios)
            area = random.choice(areas)
            
            # Si el propietario está en mora, no puede reservar
            if propietario.restringido_por_mora:
                continue
            
            fecha_reserva = fake.date_between(start_date='+1d', end_date='+30d')
            hora_inicio = time(random.randint(8, 18), random.choice([0, 30]))
            hora_fin = time(
                min(22, hora_inicio.hour + random.randint(2, 4)),
                hora_inicio.minute
            )
            
            try:
                ReservaAreaComun.objects.create(
                    propietario=propietario,
                    area=area,
                    fecha_reserva=fecha_reserva,
                    hora_inicio=hora_inicio,
                    hora_fin=hora_fin,
                    num_personas=random.randint(5, area.capacidad),
                    estado=random.choice(['pendiente', 'confirmada']),
                    invitados=[
                        {'nombre': fake.name(), 'documento': str(random.randint(1000000, 9999999))}
                        for _ in range(random.randint(2, 5))
                    ]
                )
            except:
                continue

    def create_expensas_bolivia(self, propietarios, fake):
        """Crear expensas con montos bolivianos"""
        # Crear expensas para los últimos 3 meses
        meses = [
            date.today().replace(day=1) - timedelta(days=i*30)
            for i in range(3)
        ]
        
        for propietario in propietarios:
            for mes in meses:
                try:
                    # Montos típicos en bolivianos
                    cuota_basica = Decimal(str(random.randint(200, 400)))  # 200-400 Bs
                    multas = Decimal('0')
                    
                    # Algunos con multas
                    if random.random() < 0.15:  # 15% chance
                        multas = Decimal(str(random.randint(50, 150)))
                    
                    fecha_vencimiento = mes + timedelta(days=random.randint(15, 25))
                    
                    expensa = Expensa.objects.create(
                        propietario=propietario,
                        mes_referencia=mes,
                        cuota_basica=cuota_basica,
                        multas=multas,
                        fecha_vencimiento=fecha_vencimiento,
                        pagado=random.choice([True, True, False])  # Mayoría pagadas
                    )
                    
                    # Crear algunos pagos
                    if random.random() < 0.7:  # 70% tienen pagos
                        monto_pago = expensa.total
                        if random.random() < 0.3:  # 30% pagos parciales
                            monto_pago = expensa.total * Decimal('0.5')
                        
                        Pago.objects.create(
                            expensa=expensa,
                            fecha_pago=fecha_vencimiento - timedelta(days=random.randint(1, 10)),
                            monto=monto_pago,
                            metodo_pago=random.choice(['transferencia', 'efectivo', 'tarjeta']),
                            verificado=True,
                            verificado_por=User.objects.filter(is_staff=True).first()
                        )
                
                except IntegrityError as e:
                    self.stdout.write(f'Error al crear expensa: {e}')
                    continue

    def create_guardias_bolivia(self, fake):
        """Crear guardias de seguridad"""
        nombres_guardias = [
            ('Miguel', 'Fernández Sosa'),
            ('Pedro', 'Mamani Quispe'),
            ('Carlos', 'Vásquez Morales'),
            ('Juan', 'Pérez Gutiérrez'),
            ('Luis', 'Choque Condori')
        ]
        
        guardias = []
        for i, (nombre, apellido) in enumerate(nombres_guardias):
            try:
                user = User.objects.create_user(
                    username=f'guardia{i+1}',
                    email=f'guardia{i+1}@seguridad-scz.com',
                    password='guardia123',
                    first_name=nombre,
                    last_name=apellido
                )
                
                guardia = Guardia.objects.create(
                    user=user,
                    turno=random.choice(['dia', 'noche', 'mixto'])
                )
                
                # Asignar grupo
                guardia_group = Group.objects.get(name='Guardias')
                user.groups.add(guardia_group)
                
                guardias.append(guardia)
                self.stdout.write(f'Guardia {nombre} {apellido} creado')
                
            except IntegrityError:
                continue
        
        return guardias

    def create_visitas_sample(self, propietarios, fake):
        """Crear algunas visitas programadas"""
        nombres_visitantes = [
            'Ana García', 'Roberto Silva', 'Carmen López', 'José Martínez',
            'Patricia Rocha', 'Fernando Paz', 'Silvia Morales', 'Diego Vargas'
        ]
        
        for _ in range(10):  # Solo 10 visitas
            propietario = random.choice(propietarios)
            nombre = random.choice(nombres_visitantes)
            ci = str(random.randint(1000000, 9999999))
            
            Visita.objects.create(
                propietario=propietario,
                unidad=propietario.unidades.first() if propietario.unidades.exists() else None,
                nombre_visitante=nombre,
                documento_visitante=ci,
                telefono_visitante=f'7{random.randint(1000000, 9999999)}',
                fecha_visita=fake.date_between(start_date='-7d', end_date='+7d'),
                hora_entrada_esperada=time(random.randint(8, 20), random.choice([0, 30])),
                activa=True
            )

    def create_registros_sample(self, guardias, fake):
        """Crear algunos registros de entrada/salida"""
        if not guardias:
            return
        
        vehiculos = Vehiculo.objects.all()
        visitas = Visita.objects.all()
        
        # Registros de vehículos
        for vehiculo in vehiculos[:3]:  # Solo algunos
            guardia = random.choice(guardias)
            hora_entrada = timezone.make_aware(
                fake.date_time_between(start_date='-7d', end_date='now')
            )
            
            registro = RegistroVisita.objects.create(
                vehiculo=vehiculo,
                guardia_registro=guardia,
                tipo_acceso='vehiculo',
                codigo_qr_escaneado=vehiculo.qr_data,
                hora_entrada=hora_entrada
            )
            
            # Algunos tienen hora de salida
            if random.random() < 0.6:
                hora_salida = hora_entrada + timedelta(hours=random.randint(1, 8))
                registro.hora_salida = timezone.make_aware(
                    hora_salida.replace(tzinfo=None)
                ) if hora_salida.tzinfo else timezone.make_aware(hora_salida)
                registro.save()

    def create_reportes_bolivia(self, propietarios, fake):
        """Crear reportes típicos de condominios en Santa Cruz"""
        tipos_reportes = [
            ('mantenimiento', 'Problema con aire acondicionado', 'El aire acondicionado del pasillo no funciona correctamente'),
            ('limpieza', 'Basura en área común', 'Hay acumulación de basura cerca a la piscina'),
            ('seguridad', 'Puerta de emergencia', 'La puerta de emergencia no cierra bien'),
            ('ruido', 'Ruido excesivo', 'Vecinos con música muy fuerte en horarios de descanso'),
            ('mantenimiento', 'Fuga de agua', 'Hay una fuga de agua en el estacionamiento'),
            ('otro', 'Mascotas sin correa', 'Mascotas sueltas en áreas comunes')
        ]
        
        for _ in range(8):  # Solo 8 reportes
            propietario = random.choice(propietarios)
            tipo, titulo, descripcion = random.choice(tipos_reportes)
            
            Reporte.objects.create(
                propietario=propietario,
                tipo=tipo,
                titulo=titulo,
                descripcion=descripcion,
                ubicacion=f'Torre {random.choice(["A", "B", "C"])}, Piso {random.randint(1, 10)}',
                estado=random.choice(['pendiente', 'en_proceso', 'resuelto'])
            )

    def create_comunicados_bolivia(self, fake):
        """Crear comunicados típicos"""
        comunicados_data = [
            {
                'titulo': 'Reunión Ordinaria de Propietarios',
                'mensaje': 'Se convoca a todos los propietarios a la reunión ordinaria que se realizará el próximo sábado a las 10:00 AM en el salón de eventos.',
                'tipo': 'reunion'
            },
            {
                'titulo': 'Corte de Agua Programado',
                'mensaje': 'Se informa que habrá corte de agua el día miércoles de 9:00 AM a 2:00 PM por trabajos de mantenimiento.',
                'tipo': 'general'
            },
            {
                'titulo': 'Nueva Medida de Seguridad',
                'mensaje': 'A partir del próximo mes, todos los vehículos deben mostrar su sticker de identificación al ingresar al condominio.',
                'tipo': 'seguridad'
            }
        ]
        
        admin_user = User.objects.filter(is_staff=True).first()
        
        for comm_data in comunicados_data:
            Comunicado.objects.create(
                titulo=comm_data['titulo'],
                mensaje=comm_data['mensaje'],
                tipo=comm_data['tipo'],
                es_masivo=True,
                creado_por=admin_user
            )