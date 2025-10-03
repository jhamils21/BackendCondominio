
# admin.py
from django.contrib import admin
from django.contrib.sessions.models import Session
from django.contrib.auth import get_user_model
from django.utils import timezone
from .models import *
from .models import Ingreso
admin.site.register(Ingreso)

@admin.register(Propietario)
class PropietarioAdmin(admin.ModelAdmin):
    list_display = ['documento_identidad', 'get_full_name', 'restringido_por_mora', 'meses_mora', 'created_at']
    list_filter = ['restringido_por_mora', 'created_at']
    search_fields = ['documento_identidad', 'user__first_name', 'user__last_name', 'user__email']
    
    def get_full_name(self, obj):
        return obj.user.get_full_name()
    get_full_name.short_description = 'Nombre Completo'

@admin.register(Inquilino)
class InquilinoAdmin(admin.ModelAdmin):
    list_display = ['get_full_name', 'activo', 'created_at', 'updated_at']
    list_filter = ['activo', 'fecha_inicio', 'fecha_fin']
    search_fields = ['user__first_name', 'user__last_name', 'propietario__user__first_name']

    def get_full_name(self, obj):
        return obj.user.get_full_name()
    get_full_name.short_description = 'Nombre Completo'

@admin.register(UnidadHabitacional)
class UnidadHabitacionalAdmin(admin.ModelAdmin):
    list_display = ['numero_unidad', 'edificio', 'propietario', 'tipo_unidad', 'area_m2']
    list_filter = ['tipo_unidad', 'edificio']
    search_fields = ['numero_unidad', 'propietario__user__first_name', 'propietario__user__last_name']

@admin.register(Vehiculo)
class VehiculoAdmin(admin.ModelAdmin):
    list_display = ['placa', 'marca', 'modelo', 'propietario', 'tipo_vehiculo', 'activo']
    list_filter = ['tipo_vehiculo', 'activo', 'marca']
    search_fields = ['placa', 'marca', 'modelo', 'propietario__user__first_name']

@admin.register(Mascota)
class MascotaAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'tipo', 'raza', 'propietario', 'vacunas_al_dia']
    list_filter = ['tipo', 'vacunas_al_dia']
    search_fields = ['nombre', 'raza', 'propietario__user__first_name']

@admin.register(AreaComun)
class AreaComunAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'capacidad', 'tarifa_hora', 'horario_apertura', 'horario_cierre', 'activa']
    list_filter = ['activa']
    search_fields = ['nombre']

@admin.register(ReservaAreaComun)
class ReservaAreaComunAdmin(admin.ModelAdmin):
    list_display = ['area', 'propietario', 'fecha_reserva', 'hora_inicio', 'hora_fin', 'estado', 'costo_total']
    list_filter = ['estado', 'area', 'fecha_reserva']
    search_fields = ['propietario__user__first_name', 'area__nombre']

@admin.register(Expensa)
class ExpensaAdmin(admin.ModelAdmin):
    list_display = ['propietario', 'mes_referencia', 'get_total', 'get_total_pagado_verificado', 'get_saldo_pendiente', 'pagado', 'fecha_vencimiento', 'get_esta_vencida']
    list_filter = ['pagado', 'mes_referencia', 'fecha_vencimiento']
    search_fields = ['propietario__user__first_name', 'propietario__documento_identidad']
    readonly_fields = ['created_at', 'updated_at']
    
    def get_total(self, obj):
        return obj.total
    get_total.short_description = 'Total'
    
    def get_total_pagado_verificado(self, obj):
        return obj.total_pagado_verificado
    get_total_pagado_verificado.short_description = 'Total Pagado Verificado'
    
    def get_saldo_pendiente(self, obj):
        return obj.saldo_pendiente
    get_saldo_pendiente.short_description = 'Saldo Pendiente'
    
    def get_esta_vencida(self, obj):
        return obj.esta_vencida
    get_esta_vencida.short_description = 'Vencida'
    get_esta_vencida.boolean = True

@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    list_display = ['expensa', 'monto', 'metodo_pago', 'verificado', 'fecha_pago', 'verificado_por']
    list_filter = ['verificado', 'metodo_pago', 'fecha_pago']
    search_fields = ['expensa__propietario__user__first_name', 'expensa__propietario__user__last_name', 'comprobante']
    readonly_fields = ['created_at', 'updated_at', 'fecha_verificacion', 'verificado_por']
    actions = ['verificar_pagos', 'rechazar_verificacion']
    
    def verificar_pagos(self, request, queryset):
        count = 0
        for pago in queryset.filter(verificado=False):
            pago.verificado = True
            pago.fecha_verificacion = timezone.now()
            pago.verificado_por = request.user
            pago.save()
            count += 1
        self.message_user(request, f'{count} pagos verificados')
    verificar_pagos.short_description = "Verificar pagos seleccionados"
    
    def rechazar_verificacion(self, request, queryset):
        count = 0
        for pago in queryset.filter(verificado=True):
            pago.verificado = False
            pago.fecha_verificacion = None
            pago.verificado_por = None
            pago.save()
            count += 1
        self.message_user(request, f'{count} verificaciones rechazadas')
    rechazar_verificacion.short_description = "Rechazar verificación de pagos seleccionados"

@admin.register(Visita)
class VisitaAdmin(admin.ModelAdmin):
    list_display = ['nombre_visitante', 'ya_ingreso', 'documento_visitante', 'propietario', 'fecha_visita', 'activa']
    list_filter = ['activa', 'fecha_visita']
    search_fields = ['nombre_visitante', 'documento_visitante', 'propietario__user__first_name']

@admin.register(Guardia)
class GuardiaAdmin(admin.ModelAdmin):
    list_display = ['user', 'turno', 'activo']
    list_filter = ['turno', 'activo']
    search_fields = ['user__username', 'user__first_name', 'user__last_name']

@admin.register(RegistroVisita)
class RegistroVisitaAdmin(admin.ModelAdmin):
    list_display = ['tipo_acceso', 'get_relacion', 'guardia_registro', 'hora_entrada', 'hora_salida', 'codigo_qr_escaneado']
    list_filter = ['tipo_acceso', 'hora_entrada', 'hora_salida']
    search_fields = ['codigo_qr_escaneado', 'guardia_registro__user__username', 'vehiculo__placa', 'visita__documento_visitante']
    actions = ['marcar_salida_ahora']
    autocomplete_fields = ['vehiculo', 'visita', 'reserva']

    def get_relacion(self, obj):
        if obj.vehiculo:
            return f"Vehículo {obj.vehiculo.placa}"
        if obj.visita:
            return f"Visita {obj.visita.documento_visitante}"
        if obj.reserva:
            return f"Reserva {obj.reserva.id}"
        return '-'
    get_relacion.short_description = 'Objeto'

    def marcar_salida_ahora(self, request, queryset):
        count = 0
        now = timezone.now()
        for reg in queryset.filter(hora_salida__isnull=True):
            reg.hora_salida = now
            reg.save(update_fields=['hora_salida'])
            count += 1
        self.message_user(request, f"{count} registros actualizados con hora de salida")
    marcar_salida_ahora.short_description = 'Marcar salida (ahora)'


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ['session_key', 'user', 'expire_date']
    search_fields = ['session_key']
    list_filter = ['expire_date']
    readonly_fields = ['session_key', 'expire_date', 'session_data_pretty']

    def user(self, obj):
        data = obj.get_decoded()
        uid = data.get('_auth_user_id') if data else None
        if not uid:
            return '(anónimo)'
        User = get_user_model()
        try:
            u = User.objects.get(pk=uid)
            return u.get_username()
        except User.DoesNotExist:
            return '(usuario borrado)'

    def session_data_pretty(self, obj):  # simple debug view
        try:
            return obj.get_decoded()
        except Exception:
            return '(no decodificable)'
    session_data_pretty.short_description = 'Datos decodificados'

@admin.register(Reporte)
class ReporteAdmin(admin.ModelAdmin):
    list_display = ['titulo', 'tipo', 'propietario', 'estado', 'created_at']
    list_filter = ['tipo', 'estado', 'created_at']
    search_fields = ['titulo', 'descripcion', 'propietario__user__first_name']


@admin.register(Comunicado)
class ComunicadoAdmin(admin.ModelAdmin):
    list_display = ['titulo', 'tipo', 'es_masivo', 'propietario', 'creado_por', 'fecha_envio']
    list_filter = ['tipo', 'es_masivo', 'fecha_envio']
    search_fields = ['titulo', 'mensaje', 'propietario__user__first_name', 'propietario__user__last_name']
    autocomplete_fields = ['propietario']

@admin.register(ComunicadoLectura)
class ComunicadoLecturaAdmin(admin.ModelAdmin):
    list_display = ['comunicado', 'propietario', 'fecha_leido', 'created_at']
    list_filter = ['fecha_leido', 'created_at']
    search_fields = ['comunicado__titulo', 'propietario__user__first_name', 'propietario__user__last_name']