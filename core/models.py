# models.py
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
import uuid
import qrcode
from io import BytesIO
from django.core.files import File
from PIL import Image
import base64
from datetime import date
from decimal import Decimal

# Umbral unificado para marcar restricción por mora
MORA_THRESHOLD = 3

class Propietario(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='propietario')
    documento_identidad = models.CharField(max_length=20, unique=True, help_text="Número de documento único")
    telefono = models.CharField(max_length=15, blank=True, null=True)
    fecha_nacimiento = models.DateField(blank=True, null=True)
    restringido_por_mora = models.BooleanField(default=False, help_text="Propietario restringido por mora")
    meses_mora = models.PositiveIntegerField(default=0, help_text="Número de meses en mora")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"{self.user.get_full_name()} - {self.documento_identidad}"

    class Meta:
        verbose_name = "Propietario"
        verbose_name_plural = "Propietarios"
        ordering = ['user__last_name', 'user__first_name']

class Inquilino(models.Model):
    """Inquilino (tenant) vinculado a un Propietario. Usa una cuenta de usuario separada."""
    propietario = models.ForeignKey(Propietario, on_delete=models.CASCADE, related_name='inquilinos')
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='inquilino')
    fecha_inicio = models.DateField(blank=True, null=True, help_text="Fecha de inicio del contrato/ocupación")
    fecha_fin = models.DateField(blank=True, null=True, help_text="Fecha de fin del contrato/ocupación")
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Inquilino {self.user.get_full_name()} de {self.propietario.user.get_full_name()}"

    class Meta:
        verbose_name = "Inquilino"
        verbose_name_plural = "Inquilinos"
        ordering = ['propietario__user__last_name', 'user__last_name']

class UnidadHabitacional(models.Model):
    propietario = models.ForeignKey(Propietario, on_delete=models.CASCADE, related_name='unidades')
    numero_unidad = models.CharField(max_length=10, help_text="Ej: A-101, B-203")
    edificio = models.CharField(max_length=50, blank=True, null=True)
    area_m2 = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(1)])
    tipo_unidad = models.CharField(max_length=20, choices=[
        ('apartamento', 'Apartamento'),
        ('casa', 'Casa'),
        ('oficina', 'Oficina'),
        ('local', 'Local Comercial')
    ], default='apartamento')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.numero_unidad} - {self.propietario}"

    class Meta:
        verbose_name = "Unidad Habitacional"
        verbose_name_plural = "Unidades Habitacionales"
        unique_together = ['numero_unidad', 'edificio']
        ordering = ['numero_unidad']

class Vehiculo(models.Model):
    propietario = models.ForeignKey(Propietario, on_delete=models.CASCADE, related_name='vehiculos')
    placa = models.CharField(max_length=10, unique=True, help_text="Placa única del vehículo")
    marca = models.CharField(max_length=50)
    modelo = models.CharField(max_length=50)
    color = models.CharField(max_length=30)
    tipo_vehiculo = models.CharField(max_length=20, choices=[
        ('carro', 'Automóvil'),
        ('moto', 'Motocicleta'),
        ('bicicleta', 'Bicicleta')
    ], default='carro')
    qr_code = models.ImageField(upload_to='qr_vehiculos/', blank=True, null=True)
    qr_data = models.TextField(blank=True, help_text="Datos del código QR")
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.qr_data:
            self.qr_data = f"VEH:{self.placa}:{uuid.uuid4().hex[:8]}"
        
        if not self.qr_code and self.qr_data:
            self.generate_qr_code()
        
        super().save(*args, **kwargs)

    def generate_qr_code(self):
        """Genera código QR para el vehículo"""
        qr = qrcode.QRCode(version=1, box_size=10, border=5)
        qr.add_data(self.qr_data)
        qr.make(fit=True)
        
        qr_image = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        qr_image.save(buffer, format='PNG')
        
        filename = f'vehiculo_{self.placa}_{uuid.uuid4().hex[:8]}.png'
        self.qr_code.save(filename, File(buffer), save=False)
        buffer.close()

    def __str__(self):
        return f"{self.placa} - {self.marca} {self.modelo}"

    class Meta:
        verbose_name = "Vehículo"
        verbose_name_plural = "Vehículos"
        ordering = ['placa']

class Mascota(models.Model):
    propietario = models.ForeignKey(Propietario, on_delete=models.CASCADE, related_name='mascotas')
    nombre = models.CharField(max_length=100)
    tipo = models.CharField(max_length=20, choices=[
        ('perro', 'Perro'),
        ('gato', 'Gato'),
        ('ave', 'Ave'),
        ('otro', 'Otro')
    ])
    raza = models.CharField(max_length=100, blank=True, null=True)
    edad = models.PositiveIntegerField(blank=True, null=True)
    foto = models.ImageField(upload_to='mascotas/', blank=True, null=True)
    vacunas_al_dia = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.nombre} ({self.tipo}) - {self.propietario}"

    class Meta:
        verbose_name = "Mascota"
        verbose_name_plural = "Mascotas"
        ordering = ['nombre']

class AreaComun(models.Model):
    nombre = models.CharField(max_length=100, help_text="Ej: Piscina, Salón Social, Cancha")
    descripcion = models.TextField(blank=True, null=True)
    capacidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    tarifa_hora = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    horario_apertura = models.TimeField(help_text="Hora de apertura")
    horario_cierre = models.TimeField(help_text="Hora de cierre")
    activa = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.nombre

    class Meta:
        verbose_name = "Área Común"
        verbose_name_plural = "Áreas Comunes"
        ordering = ['nombre']

class ReservaAreaComun(models.Model):
    ESTADO_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('confirmada', 'Confirmada'),
        ('rechazada', 'Rechazada'),
        ('cancelada', 'Cancelada')
    ]
    
    propietario = models.ForeignKey(Propietario, on_delete=models.CASCADE, related_name='reservas')
    area = models.ForeignKey(AreaComun, on_delete=models.CASCADE, related_name='reservas')
    fecha_reserva = models.DateField(help_text="Fecha de la reserva")
    hora_inicio = models.TimeField(help_text="Hora de inicio")
    hora_fin = models.TimeField(help_text="Hora de finalización")
    num_personas = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    costo_total = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='pendiente')
    invitados = models.JSONField(default=list, help_text="Lista de invitados con nombres y documentos")
    qr_anfitrion = models.TextField(blank=True, help_text="QR para el anfitrión")
    qr_invitados = models.JSONField(default=list, help_text="Lista de QRs para invitados")
    observaciones = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.hora_inicio >= self.hora_fin:
            raise ValidationError("La hora de inicio debe ser menor que la hora de fin")
        if self.num_personas > self.area.capacidad:
            raise ValidationError(f"El número de personas ({self.num_personas}) excede la capacidad del área ({self.area.capacidad})")

    def save(self, *args, **kwargs):
        """Calcula automáticamente el costo_total antes de guardar si la reserva está pendiente.

        Lógica:
        - Duración en horas = (hora_fin - hora_inicio) en segundos / 3600.
        - Se usa Decimal para evitar errores de tipo con tarifa_hora (DecimalField).
        - Si los datos base no están completos, no se sobreescribe costo_total.
        - Ignora cualquier costo_total enviado por el cliente (lo recalcula siempre en estado pendiente).
        """
        from datetime import datetime as _dt
        from decimal import Decimal, ROUND_HALF_UP

        if self.estado == 'pendiente' and self.hora_inicio and self.hora_fin and self.area_id and self.fecha_reserva:
            base_date = self.fecha_reserva
            hi = _dt.combine(base_date, self.hora_inicio)
            hf = _dt.combine(base_date, self.hora_fin)
            total_seconds = (hf - hi).total_seconds()
            if total_seconds > 0:
                horas = Decimal(total_seconds) / Decimal('3600')
                bruto = (self.area.tarifa_hora * horas).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                self.costo_total = bruto

        if not self.qr_anfitrion:
            self.qr_anfitrion = f"RES:{self.id or uuid.uuid4().hex[:8]}:HOST:{uuid.uuid4().hex[:8]}"
        # Generar QRs invitados solo si aún no existen
        if self.invitados and (not self.qr_invitados or len(self.qr_invitados) == 0):
            qr_list = []
            for i, invitado in enumerate(self.invitados):
                qr_code = f"RES:{self.id or uuid.uuid4().hex[:8]}:INV:{i}:{uuid.uuid4().hex[:6]}"
                qr_list.append({'invitado': invitado.get('nombre', f'Invitado {i+1}'), 'qr_code': qr_code})
            self.qr_invitados = qr_list
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.area.nombre} - {self.propietario} - {self.fecha_reserva}"

    class Meta:
        verbose_name = "Reserva de Área Común"
        verbose_name_plural = "Reservas de Áreas Comunes"
        unique_together = ['area', 'fecha_reserva', 'hora_inicio']
        ordering = ['-fecha_reserva', 'hora_inicio']

class Expensa(models.Model):
    propietario = models.ForeignKey(Propietario, on_delete=models.CASCADE, related_name='expensas')
    mes_referencia = models.DateField(help_text="Primer día del mes de referencia")
    cuota_basica = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    reservas = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    multas = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    fecha_vencimiento = models.DateField()
    pagado = models.BooleanField(default=False)
    observaciones = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    @property
    def total(self):
        return self.cuota_basica + self.reservas + self.multas
    
    @property
    def total_pagado_verificado(self):
        return self.pagos.filter(verificado=True).aggregate(
            total=models.Sum('monto')
        )['total'] or 0
    
    @property
    def saldo_pendiente(self):
        return max(0, self.total - self.total_pagado_verificado)
    
    @property
    def esta_vencida(self):
        return not self.pagado and self.fecha_vencimiento < timezone.now().date()
    
    def actualizar_restriccion_propietario(self):
        """Actualizar restricción del propietario basado en expensas vencidas"""
        expensas_vencidas = self.propietario.expensas.filter(
            pagado=False,
            fecha_vencimiento__lt=timezone.now().date()
        ).count()
        
        # Restringir si alcanza el umbral unificado
        self.propietario.restringido_por_mora = expensas_vencidas >= MORA_THRESHOLD
        self.propietario.meses_mora = expensas_vencidas
        self.propietario.save(update_fields=['restringido_por_mora', 'meses_mora'])
    
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.actualizar_restriccion_propietario()

    def __str__(self):
        fecha_str = self.mes_referencia.strftime('%B %Y')
        return f"Expensa {fecha_str} - {self.propietario.user.get_full_name()}"

    class Meta:
        ordering = ['-mes_referencia', '-created_at']
        unique_together = ['propietario', 'mes_referencia']
        verbose_name = "Expensa"
        verbose_name_plural = "Expensas"

class Pago(models.Model):
    METODO_CHOICES = [
        ('efectivo', 'Efectivo'),
        ('transferencia', 'Transferencia'),
        ('tarjeta', 'Tarjeta'),
        ('cheque', 'Cheque'),
    ]
    
    expensa = models.ForeignKey(Expensa, on_delete=models.CASCADE, related_name='pagos')
    fecha_pago = models.DateField(default=timezone.now)
    # Usar Decimal en vez de float para evitar warning de DRF: "min_value should be an integer or Decimal instance"
    monto = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    metodo_pago = models.CharField(max_length=20, choices=METODO_CHOICES, default='transferencia')
    comprobante = models.CharField(max_length=200, blank=True, null=True, 
                                   help_text="Número de comprobante, referencia, etc.")
    notas = models.TextField(blank=True, null=True)
    verificado = models.BooleanField(default=False, help_text="Si el pago ha sido verificado")
    fecha_verificacion = models.DateTimeField(blank=True, null=True)
    verificado_por = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True,
                                       related_name='pagos_verificados')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def clean(self):
        from django.core.exceptions import ValidationError
        # Validar que el monto no exceda el saldo pendiente
        if self.expensa:
            total_expensa = (
                self.expensa.cuota_basica + 
                self.expensa.reservas + 
                self.expensa.multas
            )
            pagos_verificados = self.expensa.pagos.filter(verificado=True)
            if self.pk:  # Si estamos editando, excluir este pago
                pagos_verificados = pagos_verificados.exclude(pk=self.pk)
            
            total_pagado = pagos_verificados.aggregate(
                total=models.Sum('monto')
            )['total'] or 0
            
            saldo_pendiente = total_expensa - total_pagado
            
            if self.monto > saldo_pendiente:
                raise ValidationError(
                    f'El monto ({self.monto}) excede el saldo pendiente ({saldo_pendiente})'
                )
    
    def save(self, *args, **kwargs):
        self.clean()
        # Ya no se auto-verifica aunque el monto complete la expensa.
        # La verificación debe realizarla un usuario staff mediante la acción dedicada.
        super().save(*args, **kwargs)
        
        # Actualizar estado de la expensa
        self.actualizar_estado_expensa()
    
    def actualizar_estado_expensa(self):
        """Actualizar el estado pagado de la expensa basado en pagos verificados"""
        total_expensa = (
            self.expensa.cuota_basica + 
            self.expensa.reservas + 
            self.expensa.multas
        )
        
        total_pagado = self.expensa.pagos.filter(verificado=True).aggregate(
            total=models.Sum('monto')
        )['total'] or 0
        
        # Marcar como pagada si el total verificado >= total expensa
        self.expensa.pagado = total_pagado >= total_expensa
        self.expensa.save(update_fields=['pagado'])
        
        # Actualizar estado de mora del propietario
        self.actualizar_estado_mora(self.expensa.propietario)

    @staticmethod
    def actualizar_estado_mora(propietario):
        """Actualiza el estado de mora del propietario basado en expensas vencidas"""
        hoy = date.today()
        expensas_vencidas = Expensa.objects.filter(
            propietario=propietario,
            fecha_vencimiento__lt=hoy,
            pagado=False
        ).count()
        
        propietario.meses_mora = expensas_vencidas
        propietario.restringido_por_mora = expensas_vencidas >= MORA_THRESHOLD
        propietario.save(update_fields=['restringido_por_mora', 'meses_mora'])

    def __str__(self):
        return f"Pago {self.monto} - {self.metodo_pago} - {self.expensa}"
    
    class Meta:
        ordering = ['-fecha_pago', '-created_at']
        verbose_name = "Pago"
        verbose_name_plural = "Pagos"

class Visita(models.Model):
    propietario = models.ForeignKey(Propietario, on_delete=models.CASCADE, related_name='visitas')
    unidad = models.ForeignKey(UnidadHabitacional, on_delete=models.SET_NULL, related_name='visitas', blank=True, null=True, help_text="Unidad asociada a la visita")
    nombre_visitante = models.CharField(max_length=100)
    documento_visitante = models.CharField(max_length=20)
    telefono_visitante = models.CharField(max_length=15, blank=True, null=True)
    fecha_visita = models.DateField()
    hora_entrada_esperada = models.TimeField(blank=True, null=True)
    observaciones = models.TextField(blank=True, null=True)
    qr_code = models.TextField(blank=True, help_text="Código QR para la visita")
    activa = models.BooleanField(default=True)
    ya_ingreso = models.BooleanField(default=False, help_text="Marcado en True cuando el visitante ya ingresó")
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.qr_code:
            self.qr_code = f"VIS:{self.documento_visitante}:{uuid.uuid4().hex[:8]}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nombre_visitante} - {self.propietario}"

    class Meta:
        verbose_name = "Visita"
        verbose_name_plural = "Visitas"
        ordering = ['-fecha_visita', '-created_at']

class Guardia(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='guardia')
    turno = models.CharField(max_length=20, choices=[
        ('dia', 'Diurno (6:00-18:00)'),
        ('noche', 'Nocturno (18:00-6:00)'),
        ('mixto', 'Mixto')
    ])
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Guardia {self.user.get_full_name()} - {self.turno}"

    class Meta:
        verbose_name = "Guardia"
        verbose_name_plural = "Guardias"
        ordering = ['user__last_name']

class RegistroVisita(models.Model):
    visita = models.ForeignKey(Visita, on_delete=models.CASCADE, related_name='registros', blank=True, null=True)
    vehiculo = models.ForeignKey(Vehiculo, on_delete=models.CASCADE, related_name='registros', blank=True, null=True)
    reserva = models.ForeignKey(ReservaAreaComun, on_delete=models.CASCADE, related_name='registros', blank=True, null=True)
    guardia_registro = models.ForeignKey(Guardia, on_delete=models.CASCADE, related_name='registros')
    tipo_acceso = models.CharField(max_length=20, choices=[
        ('vehiculo', 'Vehículo'),
        ('visitante', 'Visitante'),
        ('invitado_reserva', 'Invitado de Reserva'),
        ('anfitrion_reserva', 'Anfitrión de Reserva')
    ])
    codigo_qr_escaneado = models.TextField(help_text="Código QR que se escaneó")
    hora_entrada = models.DateTimeField(auto_now_add=True)
    hora_salida = models.DateTimeField(blank=True, null=True)
    observaciones = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"Registro {self.tipo_acceso} - {self.hora_entrada.strftime('%Y-%m-%d %H:%M')}"

    class Meta:
        verbose_name = "Registro de Visita"
        verbose_name_plural = "Registros de Visitas"
        ordering = ['-hora_entrada']

class Reporte(models.Model):
    TIPO_CHOICES = [
        ('mantenimiento', 'Mantenimiento'),
        ('ruido', 'Ruido Excesivo'),
        ('seguridad', 'Seguridad'),
        ('limpieza', 'Limpieza'),
        ('otro', 'Otro')
    ]
    
    ESTADO_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('en_proceso', 'En Proceso'),
        ('resuelto', 'Resuelto'),
        ('cerrado', 'Cerrado')
    ]
    
    propietario = models.ForeignKey(Propietario, on_delete=models.CASCADE, related_name='reportes')
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES)
    titulo = models.CharField(max_length=200)
    descripcion = models.TextField()
    ubicacion = models.CharField(max_length=200, blank=True, null=True)
    foto = models.ImageField(upload_to='reportes/', blank=True, null=True)
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='pendiente')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.titulo} - {self.propietario}"

    class Meta:
        verbose_name = "Reporte"
        verbose_name_plural = "Reportes"
        ordering = ['-created_at']


class Comunicado(models.Model):
    """Avisos/comunicados emitidos por administración o secretaría.

    Puede ser masivo (todos los propietarios existentes al momento de creación) o dirigido a
    un propietario específico. El frontend de propietarios (PWA) consumirá estos registros
    para mostrar un inbox tipo 'comunicados'. Más adelante se pueden disparar notificaciones push.
    """
    TIPO_CHOICES = [
        ("reunion", "Reunión"),
        ("mora", "Aviso de Mora"),
        ("expensa", "Expensa Disponible"),
        ("general", "General"),
        ("seguridad", "Seguridad"),
    ]

    titulo = models.CharField(max_length=200)
    mensaje = models.TextField()
    tipo = models.CharField(max_length=30, choices=TIPO_CHOICES, default="general")
    es_masivo = models.BooleanField(default=True, help_text="Si es masivo llega a todos los propietarios")
    propietario = models.ForeignKey(Propietario, on_delete=models.CASCADE, related_name='comunicados', blank=True, null=True,
                                    help_text="Propietario específico si no es masivo")
    creado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='comunicados_creados')
    fecha_envio = models.DateTimeField(auto_now_add=True)
    # Futuro: campos para programación diferida o envío push id externo

    def clean(self):
        from django.core.exceptions import ValidationError
        if not self.es_masivo and not self.propietario:
            raise ValidationError("Debe seleccionar un propietario si el comunicado no es masivo")
        if self.es_masivo and self.propietario:
            raise ValidationError("No debe asociar propietario cuando es masivo")

    def __str__(self):
        scope = "(Masivo)" if self.es_masivo else f"(Dirigido a {self.propietario})"
        return f"{self.titulo} {scope}"

    class Meta:
        ordering = ['-fecha_envio']
        verbose_name = "Comunicado"
        verbose_name_plural = "Comunicados"

class ComunicadoLectura(models.Model):
    comunicado = models.ForeignKey(Comunicado, on_delete=models.CASCADE, related_name='lecturas')
    propietario = models.ForeignKey(Propietario, on_delete=models.CASCADE, related_name='lecturas_comunicados')
    leido = models.BooleanField(default=False)
    fecha_leido = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['comunicado', 'propietario']
        verbose_name = "Lectura de Comunicado"
        verbose_name_plural = "Lecturas de Comunicados"
        ordering = ['-fecha_leido', '-created_at']

    def __str__(self):
        estado = "leído" if self.leido else "pendiente"
        return f"{self.propietario} -> {self.comunicado.titulo} [{estado}]"

class PushSubscription(models.Model):
    """Suscripción Web Push para PWA propietario.

    Un propietario puede tener varias (distintos navegadores/dispositivos).
    endpoint es único globalmente.
    """
    propietario = models.ForeignKey(Propietario, on_delete=models.CASCADE, related_name='push_subscriptions')
    endpoint = models.URLField(unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=128)
    user_agent = models.CharField(max_length=300, blank=True, null=True)
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_failure = models.DateTimeField(blank=True, null=True)

    class Meta:
        verbose_name = "Suscripción Push"
        verbose_name_plural = "Suscripciones Push"
        indexes = [
            models.Index(fields=['propietario', 'activo']),
        ]

    def __str__(self):
        return f"PushSub {self.propietario.id} - {'activo' if self.activo else 'inactivo'}"


class Ingreso(models.Model):
    """Modelo para gestionar ingresos del condominio.
    
    Representa diferentes tipos de     from .models import Ingreso
    admin.site.register(Ingreso) como mantenimiento, multas, 
    cuotas especiales, etc. Puede estar asociado a un propietario específico
    o ser un ingreso general del condominio.
    """
    TIPO_CHOICES = [
        ('mantenimiento', 'Mantenimiento'),
        ('multa', 'Multa'),
        ('cuota_especial', 'Cuota Especial'),
        ('alquiler_area', 'Alquiler Área Común'),
        ('servicios_adicionales', 'Servicios Adicionales'),
        ('otros', 'Otros')
    ]
    
    ESTADO_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('pagado', 'Pagado'),
        ('cancelado', 'Cancelado')
    ]
    
    concepto = models.CharField(max_length=200, help_text="Descripción del ingreso")
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    tipo = models.CharField(max_length=30, choices=TIPO_CHOICES, default='otros')
    fecha = models.DateField(help_text="Fecha del ingreso")
    propietario = models.ForeignKey(
        Propietario, 
        on_delete=models.CASCADE, 
        related_name='ingresos',
        blank=True, 
        null=True,
        help_text="Propietario específico, si es aplicable"
    )
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='pendiente')
    observaciones = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        propietario_str = f" - {self.propietario}" if self.propietario else " (General)"
        return f"{self.concepto}{propietario_str} - ${self.monto}"
    
    class Meta:
        verbose_name = "Ingreso"
        verbose_name_plural = "Ingresos"
        ordering = ['-fecha', '-created_at']
