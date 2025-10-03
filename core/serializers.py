
# serializers.py
from rest_framework import serializers
from django.contrib.auth.models import User
from .models import *

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'is_active']

class PropietarioSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_data = serializers.JSONField(write_only=True, required=False)
    nombre_completo = serializers.CharField(source='user.get_full_name', read_only=True)
    
    class Meta:
        model = Propietario
        fields = '__all__'
    
    def create(self, validated_data):
        user_data = validated_data.pop('user_data', {})
        if user_data:
            user = User.objects.create_user(**user_data)
            validated_data['user'] = user
        return super().create(validated_data)

class UnidadHabitacionalSerializer(serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)
    
    class Meta:
        model = UnidadHabitacional
        fields = '__all__'

class VehiculoSerializer(serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)
    qr_code_url = serializers.SerializerMethodField()
    
    class Meta:
        model = Vehiculo
        fields = '__all__'
        read_only_fields = ['propietario', 'qr_code', 'qr_code_url', 'created_at', 'qr_data']
    
    def get_qr_code_url(self, obj):
        """Obtener URL del QR Code de forma segura"""
        if obj.qr_code:
            return obj.qr_code.url
        return None

class MascotaSerializer(serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)
    
    class Meta:
        model = Mascota
        fields = '__all__'
        read_only_fields = ['propietario', 'created_at']

class InquilinoSerializer(serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)
    user = UserSerializer(read_only=True)
    user_data = serializers.JSONField(write_only=True, required=False, help_text="Datos para crear el usuario del inquilino (username, password, email, first_name, last_name)")

    class Meta:
        model = Inquilino
        fields = '__all__'
        read_only_fields = ['propietario', 'created_at', 'updated_at']

    def create(self, validated_data):
        user_data = validated_data.pop('user_data', None)
        request = self.context.get('request')
        # Asignar propietario a partir del usuario autenticado
        if request and hasattr(request.user, 'propietario'):
            validated_data['propietario'] = request.user.propietario
        if user_data:
            # Forzar username único; si ya existe lanzar error
            username = user_data.get('username')
            if not username:
                raise serializers.ValidationError({'user_data': 'username es requerido'})
            if User.objects.filter(username=username).exists():
                raise serializers.ValidationError({'user_data': 'username ya existe'})
            password = user_data.pop('password', None)
            user = User(**{k: v for k, v in user_data.items() if k in ['username', 'email', 'first_name', 'last_name']})
            if password:
                user.set_password(password)
            else:
                user.set_password(User.objects.make_random_password())
            user.is_active = True
            user.save()
            validated_data['user'] = user
        else:
            raise serializers.ValidationError({'user_data': 'Debes enviar datos de usuario para crear el inquilino'})
        return super().create(validated_data)

class AreaComunSerializer(serializers.ModelSerializer):
    class Meta:
        model = AreaComun
        fields = '__all__'

class ReservaAreaComunSerializer(serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)
    area_nombre = serializers.CharField(source='area.nombre', read_only=True)
    
    class Meta:
        model = ReservaAreaComun
        fields = '__all__'
        read_only_fields = ['propietario', 'qr_anfitrion', 'qr_invitados', 'created_at', 'updated_at', 'costo_total', 'estado']
    
    def validate(self, data):
        hora_inicio = data.get('hora_inicio')
        hora_fin = data.get('hora_fin')
        area = data.get('area')
        num_personas = data.get('num_personas')
        if hora_inicio and hora_fin and hora_inicio >= hora_fin:
            raise serializers.ValidationError("La hora de inicio debe ser menor que la hora de fin")
        if area and num_personas and num_personas > area.capacidad:
            raise serializers.ValidationError("El número de personas excede la capacidad del área")
        # Evitar que el cliente intente imponer costo_total
        if 'costo_total' in self.initial_data:
            # Ignorar silenciosamente o lanzar error — optamos por ignorar y advertir
            pass
        return data

class ExpensaSerializer(serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)
    total = serializers.ReadOnlyField()
    total_pagado_verificado = serializers.ReadOnlyField()
    saldo_pendiente = serializers.ReadOnlyField()
    esta_vencida = serializers.ReadOnlyField()
    
    class Meta:
        model = Expensa
        fields = '__all__'
        read_only_fields = ['pagado', 'created_at', 'updated_at']

class PagoSerializer(serializers.ModelSerializer):
    expensa_info = serializers.CharField(source='expensa.__str__', read_only=True)
    propietario_nombre = serializers.CharField(source='expensa.propietario.user.get_full_name', read_only=True)
    puede_verificar = serializers.SerializerMethodField()
    saldo_pendiente_expensa = serializers.SerializerMethodField()
    
    class Meta:
        model = Pago
        fields = '__all__'
        read_only_fields = ['verificado_por', 'fecha_verificacion', 'verificado']
    
    def get_puede_verificar(self, obj):
        """Determinar si el pago puede ser verificado"""
        return not obj.verificado
    
    def get_saldo_pendiente_expensa(self, obj):
        """Obtener saldo pendiente de la expensa"""
        return float(obj.expensa.saldo_pendiente)
    
    def validate(self, data):
        """Validaciones adicionales"""
        if 'monto' in data and 'expensa' in data:
            expensa = data['expensa']
            monto = data['monto']
            
            # Verificar saldo pendiente
            if monto > expensa.saldo_pendiente:
                raise serializers.ValidationError({
                    'monto': f'El monto excede el saldo pendiente de {expensa.saldo_pendiente}'
                })
        
        return data

class VisitaSerializer(serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)
    unidad_numero = serializers.CharField(source='unidad.numero_unidad', read_only=True)
    
    class Meta:
        model = Visita
        fields = '__all__'
        # El propietario y el qr_code se asignan automáticamente en el backend
        read_only_fields = ['propietario', 'qr_code', 'created_at']

    def validate_unidad(self, unidad):
        request = self.context.get('request')
        if unidad is None:
            return unidad
        if request is None or not request.user.is_authenticated:
            return unidad
        # Solo validar propiedad si no es staff
        if request.user.is_staff or request.user.is_superuser:
            return unidad
        try:
            propietario = Propietario.objects.get(user=request.user)
        except Propietario.DoesNotExist:
            raise serializers.ValidationError('El usuario no tiene perfil de propietario')
        if unidad.propietario != propietario:
            raise serializers.ValidationError('La unidad seleccionada no pertenece al propietario autenticado')
        return unidad

class GuardiaSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    
    class Meta:
        model = Guardia
        fields = '__all__'

class RegistroVisitaSerializer(serializers.ModelSerializer):
    guardia_nombre = serializers.CharField(source='guardia.user.get_full_name', read_only=True)
    
    class Meta:
        model = RegistroVisita
        fields = '__all__'

class ReporteSerializer(serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)
    
    class Meta:
        model = Reporte
        fields = '__all__'

class ComunicadoLecturaSerializer(serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)

    class Meta:
        model = ComunicadoLectura
        fields = ['id', 'comunicado', 'propietario', 'propietario_nombre', 'leido', 'fecha_leido', 'created_at']
        read_only_fields = ['propietario', 'created_at', 'fecha_leido']


class ComunicadoSerializer(serializers.ModelSerializer):
    creado_por_nombre = serializers.CharField(source='creado_por.get_full_name', read_only=True)
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)
    # Campo derivado: indica si el propietario autenticado lo tiene leído
    leido = serializers.SerializerMethodField()

    class Meta:
        model = Comunicado
        fields = ['id', 'titulo', 'mensaje', 'tipo', 'es_masivo', 'propietario', 'propietario_nombre', 'creado_por', 'creado_por_nombre', 'fecha_envio', 'leido']
        read_only_fields = ['creado_por', 'fecha_envio']

    def get_leido(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return False
        # Solo aplica para propietarios
        if not hasattr(request.user, 'propietario'):
            return True  # Staff lo verá como leído por defecto
        propietario = request.user.propietario
        lectura = ComunicadoLectura.objects.filter(comunicado=obj, propietario=propietario, leido=True).first()
        return lectura is not None

    def create(self, validated_data):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            validated_data['creado_por'] = request.user
        comunicado = super().create(validated_data)
        # Si es masivo, opcionalmente se podrían crear lecturas en falso diferidas (no necesario ahora)
        return comunicado


class PushSubscriptionSerializer(serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)

    class Meta:
        model = PushSubscription
        fields = ['id', 'propietario', 'propietario_nombre', 'endpoint', 'p256dh', 'auth', 'user_agent', 'activo', 'created_at']
        read_only_fields = ['propietario', 'activo', 'created_at']

    def create(self, validated_data):
        request = self.context.get('request')
        if request and hasattr(request.user, 'propietario'):
            validated_data['propietario'] = request.user.propietario
        return super().create(validated_data)


class IngresoSerializer(serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source='propietario.user.get_full_name', read_only=True)
    
    class Meta:
        model = Ingreso
        fields = [
            'id', 'concepto', 'monto', 'tipo', 'fecha', 'propietario', 
            'propietario_nombre', 'estado', 'observaciones', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']
