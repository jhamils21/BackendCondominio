# core/views.py
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.db.models import Q
from datetime import datetime
from .models import *
from .serializers import *
from .utils.push import broadcast_push

from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response
from core.integrations.luxand import add_person, add_face, recognize_face

@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
def enroll_person(request):
    name = request.data.get("name")
    collections = request.data.get("collections", "")
    photo = request.FILES.get("photo")
    photo_url = request.data.get("photo_url")

    if not name or (not photo and not photo_url):
        return Response({"detail": "name y photo (archivo) o photo_url (URL) son requeridos"}, status=400)

    image_input = photo if photo else photo_url  # <-- file-like o URL
    try:
        result = add_person(name, image_input, collections)
        return Response(result, status=200)
    except Exception as e:
        return Response({"error": str(e)}, status=400)

@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
def add_person_face(request, person_uuid):
    photo = request.FILES.get("photo")
    photo_url = request.data.get("photo_url")
    if not photo and not photo_url:
        return Response({"detail": "photo (archivo) o photo_url (URL) requerido"}, status=400)
    image_input = photo if photo else photo_url
    try:
        result = add_face(person_uuid, image_input)
        return Response(result, status=200)
    except Exception as e:
        return Response({"error": str(e)}, status=400)

@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
def recognize(request):
    photo = request.FILES.get("photo")
    photo_url = request.data.get("photo_url")
    if not photo and not photo_url:
        return Response({"detail": "photo (archivo) o photo_url (URL) requerido"}, status=400)
    image_input = photo if photo else photo_url
    try:
        result = recognize_face(image_input)
        return Response(result, status=200)
    except Exception as e:
        return Response({"error": str(e)}, status=400)

# -----------------------------------------------------------------------


def resolve_propietario(user):
    """Devuelve el objeto Propietario asociado ya sea directamentre o via inquilino.
    Retorna None si no aplica.
    """
    if hasattr(user, 'propietario'):
        return user.propietario
    if hasattr(user, 'inquilino') and user.inquilino.activo:
        return user.inquilino.propietario
    return None

class PropietarioViewSet(viewsets.ModelViewSet):
    queryset = Propietario.objects.all()
    serializer_class = PropietarioSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        """Admins ven todos; propietarios ven solo su propio perfil"""
        qs = super().get_queryset()
        user = self.request.user
        if user.is_staff or user.is_superuser:
            return qs
        return qs.filter(user=user)
    
    def destroy(self, request, *args, **kwargs):
        """Solo admins pueden eliminar propietarios"""
        if not (request.user.is_staff or request.user.is_superuser):
            raise PermissionDenied('Solo los administradores pueden eliminar propietarios')
        return super().destroy(request, *args, **kwargs)
    
    @action(detail=True, methods=['post'])
    def inquilinos(self, request, pk=None):
        """Crear cuenta familiar/inquilino"""
        propietario = self.get_object()
        user = request.user
        if not (user.is_staff or user.is_superuser or (hasattr(user, 'propietario') and user.propietario == propietario)):
            raise PermissionDenied('No tienes permiso para agregar inquilinos a este propietario')
        serializer = InquilinoSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save(propietario=propietario)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'])
    def listar_inquilinos(self, request, pk=None):
        propietario = self.get_object()
        user = request.user
        if not (user.is_staff or user.is_superuser or (hasattr(user, 'propietario') and user.propietario == propietario)):
            raise PermissionDenied('No tienes permiso para ver los inquilinos de este propietario')
        inquilinos = propietario.inquilinos.select_related('user').all()
        serializer = InquilinoSerializer(inquilinos, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def me(self, request):
        """Devuelve el perfil de propietario del usuario autenticado"""
        user = request.user
        propietario_directo = getattr(user, 'propietario', None)
        if propietario_directo:
            propietario = propietario_directo
            rol = 'propietario'
            inquilino_actual = None
        else:
            inquilino_actual = getattr(user, 'inquilino', None)
            if not inquilino_actual:
                return Response({'detail': 'El usuario no está asociado a un propietario'}, status=status.HTTP_404_NOT_FOUND)
            propietario = inquilino_actual.propietario
            rol = 'inquilino'
        data = self.get_serializer(propietario).data
        data['rol'] = rol
        data['es_inquilino'] = rol == 'inquilino'
        data['inquilinos'] = InquilinoSerializer(propietario.inquilinos.select_related('user').all(), many=True).data
        if inquilino_actual:
            data['inquilino_actual'] = InquilinoSerializer(inquilino_actual).data
        return Response(data)

class InquilinoViewSet(viewsets.ModelViewSet):
    queryset = Inquilino.objects.all().select_related('propietario__user', 'user')
    serializer_class = InquilinoSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = super().get_queryset()
        if user.is_staff or user.is_superuser:
            return qs
        # Si es propietario, ver solo sus inquilinos
        if hasattr(user, 'propietario'):
            return qs.filter(propietario=user.propietario)
        # Si es inquilino, solo a sí mismo
        if hasattr(user, 'inquilino'):
            return qs.filter(pk=user.inquilino.pk)
        return qs.none()

    def perform_create(self, serializer):
        user = self.request.user
        if not hasattr(user, 'propietario') and not (user.is_staff or user.is_superuser):
            raise PermissionDenied('Solo propietarios pueden crear inquilinos')
        propietario = user.propietario if hasattr(user, 'propietario') else serializer.validated_data.get('propietario')
        serializer.save(propietario=propietario)

class UnidadHabitacionalViewSet(viewsets.ModelViewSet):
    queryset = UnidadHabitacional.objects.all()
    serializer_class = UnidadHabitacionalSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_staff or user.is_superuser:
            return qs
        propietario = resolve_propietario(user)
        if propietario:
            return qs.filter(propietario=propietario)
        return qs.none()

class VehiculoViewSet(viewsets.ModelViewSet):
    queryset = Vehiculo.objects.all()
    serializer_class = VehiculoSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_staff or user.is_superuser:
            return qs
        propietario = resolve_propietario(user)
        if propietario:
            return qs.filter(propietario=propietario)
        return qs.none()

    def perform_create(self, serializer):
        try:
            propietario = Propietario.objects.get(user=self.request.user)
        except Propietario.DoesNotExist:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('El usuario autenticado no tiene perfil de propietario')
        serializer.save(propietario=propietario)
    
    @action(detail=True, methods=['post'])
    def generate_qr(self, request, pk=None):
        """Generar código QR para vehículo"""
        vehiculo = self.get_object()
        try:
            vehiculo.generate_qr_code()
            vehiculo.save()
            return Response({'detail': 'QR generado', 'qr_url': vehiculo.qr_code.url})
        except Exception as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

class MascotaViewSet(viewsets.ModelViewSet):
    queryset = Mascota.objects.all()
    serializer_class = MascotaSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_staff or user.is_superuser:
            return qs
        propietario = resolve_propietario(user)
        if propietario:
            return qs.filter(propietario=propietario)
        return qs.none()

    def perform_create(self, serializer):
        try:
            propietario = Propietario.objects.get(user=self.request.user)
        except Propietario.DoesNotExist:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('El usuario autenticado no tiene perfil de propietario')
        serializer.save(propietario=propietario)

class AreaComunViewSet(viewsets.ModelViewSet):
    queryset = AreaComun.objects.all()
    serializer_class = AreaComunSerializer
    permission_classes = [IsAuthenticated]

class ReservaAreaComunViewSet(viewsets.ModelViewSet):
    queryset = ReservaAreaComun.objects.all()
    serializer_class = ReservaAreaComunSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        qs = super().get_queryset().select_related('propietario__user', 'area')
        user = self.request.user
        if user.is_staff or user.is_superuser:
            base = qs
        else:
            propietario = resolve_propietario(user)
            if not propietario:
                return qs.none()
            base = qs.filter(propietario=propietario)
        # Filtros opcionales
        estado = self.request.query_params.get('estado')
        area_id = self.request.query_params.get('area')
        fecha = self.request.query_params.get('fecha')  # formato YYYY-MM-DD
        if estado:
            base = base.filter(estado=estado)
        if area_id:
            base = base.filter(area_id=area_id)
        if fecha:
            from datetime import datetime as _dt
            try:
                f = _dt.strptime(fecha, '%Y-%m-%d').date()
                base = base.filter(fecha_reserva=f)
            except ValueError:
                pass
        return base.order_by('-fecha_reserva', 'hora_inicio')
    
    def perform_create(self, serializer):
        from rest_framework.exceptions import PermissionDenied
        try:
            propietario = Propietario.objects.get(user=self.request.user)
        except Propietario.DoesNotExist:
            raise PermissionDenied('El usuario autenticado no tiene perfil de propietario')
        # Restricción por mora
        if propietario.restringido_por_mora:
            raise PermissionDenied('No puede crear reservas mientras está en mora')
        serializer.save(propietario=propietario)
    
    @action(detail=True, methods=['patch'])
    def confirm(self, request, pk=None):
        """Confirmar reserva y generar cargo en expensa"""
        reserva = self.get_object()
        # Bloquear si propietario ahora está en mora
        if reserva.propietario.restringido_por_mora:
            return Response({'detail': 'Propietario en mora: no puede confirmar la reserva'}, status=status.HTTP_403_FORBIDDEN)
        
        if reserva.estado == 'confirmada':
            return Response({'detail': 'Reserva ya confirmada'})
        
        # Confirmar reserva
        reserva.estado = 'confirmada'
        reserva.save()
        
        # Agregar costo a expensa del mes
        mes_referencia = reserva.fecha_reserva.replace(day=1)
        expensa, created = Expensa.objects.get_or_create(
            propietario=reserva.propietario,
            mes_referencia=mes_referencia,
            defaults={
                'cuota_basica': 100000,  # Valor por defecto
                'fecha_vencimiento': mes_referencia.replace(day=15)  # Vence el 15 del mes
            }
        )
        
        # Agregar costo de reserva
        expensa.reservas += reserva.costo_total
        expensa.save()
        
        return Response({
            'detail': 'Reserva confirmada y cargo agregado a expensa',
            'reserva_id': reserva.id,
            'expensa_id': expensa.id
        })

    @action(detail=True, methods=['patch'])
    def cancelar(self, request, pk=None):
        """Cancelar una reserva (propietario: si está pendiente o confirmada; admin siempre)."""
        reserva = self.get_object()
        user = request.user
        es_admin = user.is_staff or user.is_superuser
        es_dueno = hasattr(user, 'propietario') and reserva.propietario == user.propietario
        if not (es_admin or es_dueno):
            return Response({'detail': 'No autorizado para cancelar esta reserva'}, status=status.HTTP_403_FORBIDDEN)
        if reserva.estado in ['rechazada', 'cancelada']:
            return Response({'detail': f'Reserva ya está {reserva.estado}'}, status=status.HTTP_400_BAD_REQUEST)
        if reserva.estado == 'confirmada' and not es_admin and not es_dueno:
            return Response({'detail': 'No puede cancelar una reserva confirmada'}, status=status.HTTP_403_FORBIDDEN)
        # Permitir que el propietario cancele confirmado también? Depende de reglas. Aquí sí lo permitimos antes del día.
        from datetime import date as _date
        if reserva.fecha_reserva <= _date.today() and not es_admin:
            return Response({'detail': 'No puede cancelar reservas del día o pasadas'}, status=status.HTTP_400_BAD_REQUEST)
        reserva.estado = 'cancelada'
        reserva.save(update_fields=['estado'])
        return Response({'detail': 'Reserva cancelada', 'estado': reserva.estado})

class ExpensaViewSet(viewsets.ModelViewSet):
    queryset = Expensa.objects.all()
    serializer_class = ExpensaSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        user = self.request.user
        queryset = Expensa.objects.select_related('propietario__user')
        if not (user.is_staff or user.is_superuser):
            propietario = resolve_propietario(user)
            if not propietario:
                return Expensa.objects.none()
            queryset = queryset.filter(propietario=propietario)
        propietario_id = self.request.query_params.get('propietario_id')
        pagado = self.request.query_params.get('pagado')
        mes = self.request.query_params.get('mes')
        vencida = self.request.query_params.get('vencida')
        
        if propietario_id:
            # Solo permitir forzar otro propietario si user es staff
            if user.is_staff or user.is_superuser:
                queryset = queryset.filter(propietario_id=propietario_id)
        
        if pagado is not None:
            pagado_bool = pagado.lower() == 'true'
            queryset = queryset.filter(pagado=pagado_bool)
            
        if mes:
            try:
                mes_date = datetime.strptime(mes, '%Y-%m')
                queryset = queryset.filter(mes_referencia__year=mes_date.year, 
                                          mes_referencia__month=mes_date.month)
            except ValueError:
                pass
        
        if vencida is not None:
            vencida_bool = vencida.lower() == 'true'
            if vencida_bool:
                queryset = queryset.filter(
                    pagado=False,
                    fecha_vencimiento__lt=timezone.now().date()
                )
                
        return queryset
    
    @action(detail=False, methods=['post'])
    def generar_masivas(self, request):
        """Generar expensas masivamente para todos los propietarios"""
        mes_referencia_str = request.data.get('mes_referencia')
        cuota_basica = request.data.get('cuota_basica')
        
        try:
            mes_referencia = datetime.strptime(mes_referencia_str, '%Y-%m-%d').date()
            
            # Verificar que no existan expensas para ese mes
            if Expensa.objects.filter(mes_referencia=mes_referencia).exists():
                return Response(
                    {'detail': 'Ya existen expensas para el mes seleccionado'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Crear expensas para todos los propietarios
            propietarios = Propietario.objects.all()
            expensas_creadas = 0
            
            for propietario in propietarios:
                Expensa.objects.create(
                    propietario=propietario,
                    mes_referencia=mes_referencia,
                    cuota_basica=cuota_basica,
                    fecha_vencimiento=mes_referencia.replace(day=15)
                )
                expensas_creadas += 1
                
            return Response({
                'detail': f'Se han generado {expensas_creadas} expensas',
                'count': expensas_creadas
            })
            
        except (ValueError, TypeError):
            return Response(
                {'detail': 'Formato de fecha o monto inválido'},
                status=status.HTTP_400_BAD_REQUEST
            )

class PagoViewSet(viewsets.ModelViewSet):
    queryset = Pago.objects.all()
    serializer_class = PagoSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        user = self.request.user
        queryset = Pago.objects.select_related('expensa', 'expensa__propietario__user')
        if not (user.is_staff or user.is_superuser):
            propietario = resolve_propietario(user)
            if not propietario:
                return Pago.objects.none()
            queryset = queryset.filter(expensa__propietario=propietario)
        
        # Filtros
        expensa_id = self.request.query_params.get('expensa')
        verificado = self.request.query_params.get('verificado')
        metodo_pago = self.request.query_params.get('metodo_pago')
        propietario_id = self.request.query_params.get('propietario')
        
        if expensa_id:
            queryset = queryset.filter(expensa_id=expensa_id)
        
        if verificado is not None:
            verificado_bool = verificado.lower() == 'true'
            queryset = queryset.filter(verificado=verificado_bool)
        
        if metodo_pago:
            queryset = queryset.filter(metodo_pago=metodo_pago)
        
        if propietario_id:
            if user.is_staff or user.is_superuser:
                queryset = queryset.filter(expensa__propietario_id=propietario_id)
        
        return queryset
    
    def perform_create(self, serializer):
        """Crear pago solo sobre expensas propias (no staff)"""
        user = self.request.user
        expensa = serializer.validated_data.get('expensa')
        if not (user.is_staff or user.is_superuser):
            propietario = resolve_propietario(user)
            if not propietario:
                raise PermissionDenied('No tiene perfil de propietario asociado')
            if expensa.propietario != propietario:
                raise PermissionDenied('No puede registrar pagos para expensas de otro propietario')
        pago = serializer.save()
        # El modelo ya maneja la actualización automática
        return pago
    
    def perform_update(self, serializer):
        """Actualizar pago y recalcular estado de expensa"""
        pago = serializer.save()
        # El modelo ya maneja la actualización automática
        return pago
    
    @action(detail=True, methods=['patch'])
    def verificar(self, request, pk=None):
        """Verificar un pago manualmente"""
        if not (request.user.is_staff or request.user.is_superuser):
            return Response({'detail': 'Solo staff puede verificar pagos'}, status=status.HTTP_403_FORBIDDEN)
        pago = self.get_object()
        
        if pago.verificado:
            return Response({
                'detail': 'El pago ya está verificado'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        pago.verificado = True
        pago.fecha_verificacion = timezone.now()
        pago.verificado_por = request.user
        pago.save()
        
        return Response({
            'detail': 'Pago verificado correctamente',
            'pago': self.get_serializer(pago).data
        })
    
    @action(detail=True, methods=['patch'])
    def rechazar_verificacion(self, request, pk=None):
        """Rechazar verificación de un pago"""
        if not (request.user.is_staff or request.user.is_superuser):
            return Response({'detail': 'Solo staff puede modificar verificación'}, status=status.HTTP_403_FORBIDDEN)
        pago = self.get_object()
        
        if not pago.verificado:
            return Response({
                'detail': 'El pago no está verificado'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        pago.verificado = False
        pago.fecha_verificacion = None
        pago.verificado_por = None
        pago.save()
        
        return Response({
            'detail': 'Verificación del pago rechazada',
            'pago': self.get_serializer(pago).data
        })

class VisitaViewSet(viewsets.ModelViewSet):
    queryset = Visita.objects.all()
    serializer_class = VisitaSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        """Admins ven todas; propietarios ven solo sus visitas"""
        qs = super().get_queryset()
        user = self.request.user
        if user.is_staff or user.is_superuser:
            return qs
        try:
            propietario = Propietario.objects.get(user=user)
            return qs.filter(propietario=propietario)
        except Propietario.DoesNotExist:
            return qs.none()
    
    def perform_create(self, serializer):
        """Asignar automáticamente el propietario si no es staff"""
        if self.request.user.is_staff or self.request.user.is_superuser:
            # Staff puede crear visitas para cualquier propietario
            serializer.save()
        else:
            try:
                propietario = Propietario.objects.get(user=self.request.user)
            except Propietario.DoesNotExist:
                raise PermissionDenied('El usuario autenticado no tiene perfil de propietario')
            serializer.save(propietario=propietario)

class GuardiaViewSet(viewsets.ModelViewSet):
    queryset = Guardia.objects.all()
    serializer_class = GuardiaSerializer
    permission_classes = [IsAuthenticated]

class RegistroVisitaViewSet(viewsets.ModelViewSet):
    queryset = RegistroVisita.objects.all()
    serializer_class = RegistroVisitaSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        """Guardias ven todos; propietarios ven solo registros relacionados a sus visitas/vehículos/reservas"""
        qs = super().get_queryset().select_related('visita__propietario__user', 'vehiculo__propietario__user', 'reserva__propietario__user')
        user = self.request.user
        # Si es guardia, puede ver todos los registros
        if Guardia.objects.filter(user=user).exists() or user.is_staff or user.is_superuser:
            return qs
        # Si es propietario, limitar a sus propios registros
        try:
            propietario = Propietario.objects.get(user=user)
            return qs.filter(
                Q(visita__propietario=propietario) |
                Q(vehiculo__propietario=propietario) |
                Q(reserva__propietario=propietario)
            )
        except Propietario.DoesNotExist:
            return qs.none()
    
    @action(detail=False, methods=['post'])
    def register_entry(self, request):
        """Registrar entrada por QR escaneado"""
        qr_code = request.data.get('qr_code')
        guardia_id = request.data.get('guardia_id')
        
        if not qr_code or not guardia_id:
            return Response({'detail': 'QR code y guardia_id requeridos'}, 
                          status=status.HTTP_400_BAD_REQUEST)
        
        try:
            guardia = Guardia.objects.get(id=guardia_id)
        except Guardia.DoesNotExist:
            return Response({'detail': 'Guardia no encontrado'}, 
                          status=status.HTTP_404_NOT_FOUND)
        
        # Procesar diferentes tipos de QR
        if qr_code.startswith('VEH:'):
            # QR de vehículo
            try:
                vehiculo = Vehiculo.objects.get(qr_data=qr_code)
                if vehiculo.propietario.restringido_por_mora:
                    return Response({'detail': 'Propietario restringido por mora'}, 
                                  status=status.HTTP_403_FORBIDDEN)
                
                registro = RegistroVisita.objects.create(
                    vehiculo=vehiculo,
                    guardia_registro=guardia,
                    tipo_acceso='vehiculo',
                    codigo_qr_escaneado=qr_code
                )
                return Response({
                    'detail': 'Entrada registrada exitosamente',
                    'registro_id': registro.id,
                    'propietario': vehiculo.propietario.user.get_full_name(),
                    'vehiculo': f"{vehiculo.marca} {vehiculo.modelo} - {vehiculo.placa}"
                })
            except Vehiculo.DoesNotExist:
                return Response({'detail': 'Vehículo no encontrado'}, 
                              status=status.HTTP_404_NOT_FOUND)
        
        elif qr_code.startswith('VIS:'):
            # QR de visita
            try:
                visita = Visita.objects.get(qr_code=qr_code, activa=True)
                if visita.propietario.restringido_por_mora:
                    return Response({'detail': 'Propietario restringido por mora'}, 
                                  status=status.HTTP_403_FORBIDDEN)
                
                registro = RegistroVisita.objects.create(
                    visita=visita,
                    guardia_registro=guardia,
                    tipo_acceso='visitante',
                    codigo_qr_escaneado=qr_code
                )
                return Response({
                    'detail': 'Entrada de visitante registrada',
                    'registro_id': registro.id,
                    'visitante': visita.nombre_visitante,
                    'propietario': visita.propietario.user.get_full_name()
                })
            except Visita.DoesNotExist:
                return Response({'detail': 'Visita no encontrada o inactiva'}, 
                              status=status.HTTP_404_NOT_FOUND)
        
        elif qr_code.startswith('RES:'):
            # QR de reserva (anfitrión o invitado)
            parts = qr_code.split(':')
            if len(parts) >= 3:
                if 'HOST' in qr_code:
                    # Anfitrión
                    try:
                        reserva = ReservaAreaComun.objects.get(
                            qr_anfitrion=qr_code, 
                            estado='confirmada'
                        )
                        if reserva.propietario.restringido_por_mora:
                            return Response({'detail': 'Propietario restringido por mora'}, 
                                          status=status.HTTP_403_FORBIDDEN)
                        
                        registro = RegistroVisita.objects.create(
                            reserva=reserva,
                            guardia_registro=guardia,
                            tipo_acceso='anfitrion_reserva',
                            codigo_qr_escaneado=qr_code
                        )
                        return Response({
                            'detail': 'Entrada de anfitrión registrada',
                            'registro_id': registro.id,
                            'reserva': str(reserva),
                            'area': reserva.area.nombre
                        })
                    except ReservaAreaComun.DoesNotExist:
                        return Response({'detail': 'Reserva no encontrada o no confirmada'}, 
                                      status=status.HTTP_404_NOT_FOUND)
                
                elif 'INV' in qr_code:
                    # Invitado de reserva
                    try:
                        reserva = ReservaAreaComun.objects.filter(
                            qr_invitados__contains=[{'qr_code': qr_code}],
                            estado='confirmada'
                        ).first()
                        
                        if not reserva:
                            return Response({'detail': 'QR de invitado no válido'}, 
                                          status=status.HTTP_404_NOT_FOUND)
                        
                        if reserva.propietario.restringido_por_mora:
                            return Response({'detail': 'Propietario restringido por mora'}, 
                                          status=status.HTTP_403_FORBIDDEN)
                        
                        registro = RegistroVisita.objects.create(
                            reserva=reserva,
                            guardia_registro=guardia,
                            tipo_acceso='invitado_reserva',
                            codigo_qr_escaneado=qr_code
                        )
                        return Response({
                            'detail': 'Entrada de invitado registrada',
                            'registro_id': registro.id,
                            'reserva': str(reserva),
                            'area': reserva.area.nombre
                        })
                    except Exception as e:
                        return Response({'detail': f'Error procesando QR de invitado: {str(e)}'}, 
                                      status=status.HTTP_400_BAD_REQUEST)
        
        return Response({'detail': 'Código QR no válido'}, 
                      status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['patch'])
    def register_exit(self, request, pk=None):
        """Registrar salida"""
        registro = self.get_object()
        if registro.hora_salida:
            return Response({'detail': 'Salida ya registrada'})
        
        registro.hora_salida = timezone.now()
        registro.observaciones = request.data.get('observaciones', registro.observaciones)
        registro.save()
        
        return Response({
            'detail': 'Salida registrada exitosamente',
            'hora_salida': registro.hora_salida
        })

class ReporteViewSet(viewsets.ModelViewSet):
    queryset = Reporte.objects.all()
    serializer_class = ReporteSerializer
    permission_classes = [IsAuthenticated]


class ComunicadoViewSet(viewsets.ModelViewSet):
    queryset = Comunicado.objects.all().select_related('propietario__user', 'creado_por')
    serializer_class = ComunicadoSerializer
    permission_classes = [IsAuthenticated]

    def list(self, request, *args, **kwargs):
        """Override list para registrar automáticamente comunicados como vistos cuando se lista (opcional)"""
        response = super().list(request, *args, **kwargs)
        
        # Si es un propietario (no staff), opcionalmente marcar como vistos los comunicados que aparecen en la lista
        # Solo si el query param 'auto_mark_read' está presente
        auto_mark = request.query_params.get('auto_mark_read', '').lower() == 'true'
        
        if auto_mark and not (request.user.is_staff or request.user.is_superuser):
            propietario = resolve_propietario(request.user)
            if propietario and hasattr(response, 'data') and 'results' in response.data:
                for comunicado_data in response.data['results']:
                    try:
                        comunicado = Comunicado.objects.get(id=comunicado_data['id'])
                        es_para_propietario = (comunicado.es_masivo or 
                                             (not comunicado.es_masivo and comunicado.propietario == propietario))
                        
                        if es_para_propietario:
                            ComunicadoLectura.objects.get_or_create(
                                comunicado=comunicado,
                                propietario=propietario,
                                defaults={'leido': True, 'fecha_leido': timezone.now()}
                            )
                    except Comunicado.DoesNotExist:
                        continue
        
        return response

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        # Staff ve todos
        if user.is_staff or user.is_superuser:
            base = qs
        else:
            propietario = resolve_propietario(user)
            if propietario:
                base = qs.filter(models.Q(es_masivo=True) | models.Q(propietario=propietario))
            else:
                base = qs.none()

        # Filtros
        tipo = self.request.query_params.get('tipo')
        leidos = self.request.query_params.get('leidos')  # 'true'/'false'
        if tipo:
            base = base.filter(tipo=tipo)
        if leidos is not None:
            prop = resolve_propietario(user)
            if not prop:
                return base.none()
            if leidos.lower() == 'true':
                base = base.filter(lecturas__propietario=prop, lecturas__leido=True)
            elif leidos.lower() == 'false':
                # Excluir los leídos
                base = base.exclude(lecturas__propietario=prop, lecturas__leido=True)
        return base.order_by('-fecha_envio')

    def perform_create(self, serializer):
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            raise PermissionDenied('Solo administración puede crear comunicados')
        comunicado = serializer.save(creado_por=self.request.user)
        # Intentar enviar push (best-effort). Payload minimalista.
        try:
            payload = {
                'type': 'comunicado',
                'id': comunicado.id,
                'titulo': comunicado.titulo[:80],
                'mensaje': comunicado.mensaje[:120],
                'es_masivo': comunicado.es_masivo,
                'timestamp': comunicado.fecha_envio.isoformat(),
            }
            if comunicado.es_masivo:
                subs = PushSubscription.objects.filter(activo=True).select_related('propietario')
            else:
                subs = PushSubscription.objects.filter(propietario=comunicado.propietario, activo=True)
            broadcast_push(subs, payload)
        except Exception:
            # No bloquear creación si push falla
            pass

    def perform_update(self, serializer):
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            raise PermissionDenied('Solo administración puede editar comunicados')
        serializer.save()

    def perform_destroy(self, instance):
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            raise PermissionDenied('Solo administración puede eliminar comunicados')
        return super().perform_destroy(instance)

    def retrieve(self, request, *args, **kwargs):
        """Override retrieve para registrar automáticamente la lectura cuando un propietario ve un comunicado"""
        instance = self.get_object()
        
        # Si es un propietario (no staff), registrar automáticamente como leído
        if not (request.user.is_staff or request.user.is_superuser):
            propietario = resolve_propietario(request.user)
            if propietario:
                # Verificar si el comunicado es para este propietario (masivo o dirigido a él)
                es_para_propietario = (instance.es_masivo or 
                                     (not instance.es_masivo and instance.propietario == propietario))
                
                if es_para_propietario:
                    # Crear o actualizar registro de lectura
                    lectura, created = ComunicadoLectura.objects.get_or_create(
                        comunicado=instance, 
                        propietario=propietario,
                        defaults={'leido': True, 'fecha_leido': timezone.now()}
                    )
                    if not created and not lectura.leido:
                        lectura.leido = True
                        lectura.fecha_leido = timezone.now()
                        lectura.save(update_fields=['leido', 'fecha_leido'])
        
        return super().retrieve(request, *args, **kwargs)

    @action(detail=True, methods=['post'])
    def marcar_leido(self, request, pk=None):
        comunicado = self.get_object()
        propietario = resolve_propietario(request.user)
        if not propietario:
            return Response({'detail': 'Solo propietarios/inquilinos asociados pueden marcar lectura'}, status=status.HTTP_403_FORBIDDEN)
        lectura, created = ComunicadoLectura.objects.get_or_create(
            comunicado=comunicado, propietario=propietario,
            defaults={'leido': True, 'fecha_leido': timezone.now()}
        )
        if not created and not lectura.leido:
            lectura.leido = True
            lectura.fecha_leido = timezone.now()
            lectura.save(update_fields=['leido', 'fecha_leido'])
        return Response({'detail': 'Marcado como leído'})

    @action(detail=True, methods=['post'])
    def marcar_no_leido(self, request, pk=None):
        comunicado = self.get_object()
        propietario = resolve_propietario(request.user)
        if not propietario:
            return Response({'detail': 'Solo propietarios/inquilinos asociados pueden cambiar lectura'}, status=status.HTTP_403_FORBIDDEN)
        try:
            lectura = ComunicadoLectura.objects.get(comunicado=comunicado, propietario=propietario)
            lectura.leido = False
            lectura.fecha_leido = None
            lectura.save(update_fields=['leido', 'fecha_leido'])
        except ComunicadoLectura.DoesNotExist:
            pass
        return Response({'detail': 'Marcado como no leído'})

    @action(detail=False, methods=['get'])
    def resumen(self, request):
        """Devuelve conteo de comunicados (totales, leídos, no leídos) para el propietario actual.
        Útil para badge en PWA."""
        if not hasattr(request.user, 'propietario'):
            return Response({'detail': 'Solo propietarios'}, status=status.HTTP_403_FORBIDDEN)
        propietario = request.user.propietario
        base = self.get_queryset()
        total = base.count()
        leidos = base.filter(lecturas__propietario=propietario, lecturas__leido=True).count()
        no_leidos = total - leidos
        return Response({'total': total, 'leidos': leidos, 'no_leidos': no_leidos})

    @action(detail=False, methods=['get'])
    def morosos(self, request):
        """Lista simple de propietarios en mora (>= umbral) para facilitar selección en frontend.
        Solo staff. Devuelve estructura ligera para checkboxes.
        """
        if not (request.user.is_staff or request.user.is_superuser):
            return Response({'detail': 'Solo staff'}, status=status.HTTP_403_FORBIDDEN)
        threshold = request.query_params.get('threshold')
        try:
            threshold = int(threshold) if threshold is not None else MORA_THRESHOLD
        except ValueError:
            threshold = MORA_THRESHOLD
        qs = Propietario.objects.filter(restringido_por_mora=True, meses_mora__gte=threshold).select_related('user')
        data = [
            {
                'id': p.id,
                'nombre': p.user.get_full_name() or p.user.username,
                'documento': p.documento_identidad,
                'meses_mora': p.meses_mora,
            }
            for p in qs
        ]
        return Response({'threshold': threshold, 'count': len(data), 'propietarios': data})

    @action(detail=False, methods=['post'])
    def enviar_morosos(self, request):
        """Crea comunicados individuales para todos los propietarios morosos actuales.
        Body opcional: {"titulo":..., "mensaje":..., "tipo":"mora", "threshold":N}
        Si no se proveen campos se usan defaults simples.
        """
        if not (request.user.is_staff or request.user.is_superuser):
            return Response({'detail': 'Solo staff'}, status=status.HTTP_403_FORBIDDEN)
        titulo = request.data.get('titulo') or 'Aviso de Mora'
        mensaje = request.data.get('mensaje') or 'Tiene expensas pendientes. Regularice para evitar restricciones.'
        tipo = request.data.get('tipo') or 'mora'
        threshold = request.data.get('threshold')
        try:
            threshold = int(threshold) if threshold is not None else MORA_THRESHOLD
        except ValueError:
            threshold = MORA_THRESHOLD
        morosos = Propietario.objects.filter(restringido_por_mora=True, meses_mora__gte=threshold)
        creados = 0
        for p in morosos:
            Comunicado.objects.create(
                titulo=titulo,
                mensaje=mensaje,
                tipo=tipo,
                es_masivo=False,
                propietario=p,
                creado_por=request.user
            )
            creados += 1
        return Response({'detail': 'Comunicados generados', 'creados': creados, 'threshold': threshold})

    @action(detail=False, methods=['post'])
    def enviar_propietarios(self, request):
        """Crear comunicados dirigidos a una lista de propietarios (bulk dirigido).
        Body: {"propietarios": [1,2,...], "titulo": "...", "mensaje": "...", "tipo": "general"}
        Devuelve conteo y errores (ids no válidos).
        """
        if not (request.user.is_staff or request.user.is_superuser):
            return Response({'detail': 'Solo staff'}, status=status.HTTP_403_FORBIDDEN)
        ids = request.data.get('propietarios') or []
        if not isinstance(ids, list) or not ids:
            return Response({'detail': 'Lista propietarios requerida'}, status=status.HTTP_400_BAD_REQUEST)
        titulo = request.data.get('titulo') or 'Comunicado'
        mensaje = request.data.get('mensaje') or 'Mensaje'
        tipo = request.data.get('tipo') or 'general'
        existentes = Propietario.objects.filter(id__in=ids)
        encontrados_ids = set(existentes.values_list('id', flat=True))
        no_encontrados = [pid for pid in ids if pid not in encontrados_ids]
        creados = 0
        for p in existentes:
            Comunicado.objects.create(
                titulo=titulo,
                mensaje=mensaje,
                tipo=tipo,
                es_masivo=False,
                propietario=p,
                creado_por=request.user
            )
            creados += 1
        return Response({'detail': 'Proceso completado', 'creados': creados, 'no_encontrados': no_encontrados})

    @action(detail=False, methods=['get'])
    def morosos_pdf(self, request):
        """Genera un PDF simple con la lista de morosos (para impresión o archivo).
        Si reportlab no está instalado devuelve 501 con instrucción.
        """
        if not (request.user.is_staff or request.user.is_superuser):
            return Response({'detail': 'Solo staff'}, status=status.HTTP_403_FORBIDDEN)
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas
        except ImportError:
            return Response({'detail': 'Dependencia reportlab no instalada', 'pip': 'pip install reportlab'}, status=501)
        from io import BytesIO
        threshold = request.query_params.get('threshold')
        try:
            threshold = int(threshold) if threshold is not None else MORA_THRESHOLD
        except ValueError:
            threshold = MORA_THRESHOLD
        morosos = Propietario.objects.filter(restringido_por_mora=True, meses_mora__gte=threshold).select_related('user')
        buffer = BytesIO()
        c = canvas.Canvas(buffer, pagesize=A4)
        width, height = A4
        y = height - 50
        c.setFont('Helvetica-Bold', 14)
        c.drawString(40, y, f"Listado de Morosos (>= {threshold} meses)")
        y -= 30
        c.setFont('Helvetica', 10)
        if not morosos:
            c.drawString(40, y, "No hay propietarios morosos con el criterio actual.")
        else:
            for p in morosos:
                line = f"{p.user.get_full_name() or p.user.username} | Doc: {p.documento_identidad} | Meses: {p.meses_mora}"
                c.drawString(40, y, line[:110])
                y -= 15
                if y < 60:
                    c.showPage()
                    y = height - 50
                    c.setFont('Helvetica', 10)
        c.showPage()
        c.save()
        buffer.seek(0)
        from django.http import HttpResponse
        response = HttpResponse(buffer.read(), content_type='application/pdf')
        response['Content-Disposition'] = 'inline; filename="morosos.pdf"'
        return response

    @action(detail=True, methods=['get'])
    def vistos(self, request, pk=None):
        """Devuelve la lista de propietarios que han leído el comunicado."""
        comunicado = self.get_object()
        lecturas = ComunicadoLectura.objects.filter(comunicado=comunicado, leido=True).select_related('propietario__user')
        data = [
            {
                'id': l.propietario.id,
                'nombre': l.propietario.user.get_full_name() or l.propietario.user.username,
                'documento': l.propietario.documento_identidad,
                'fecha_leido': l.fecha_leido,
            }
            for l in lecturas
        ]
        return Response({'comunicado_id': comunicado.id, 'vistos': data})


class PushSubscriptionViewSet(viewsets.ModelViewSet):
    queryset = PushSubscription.objects.all().select_related('propietario__user')
    serializer_class = PushSubscriptionSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_staff or user.is_superuser:
            return qs
        if hasattr(user, 'propietario'):
            return qs.filter(propietario=user.propietario)
        return qs.none()

    def perform_create(self, serializer):
        if not hasattr(self.request.user, 'propietario') and not (self.request.user.is_staff or self.request.user.is_superuser):
            raise PermissionDenied('Solo propietarios o staff pueden registrar suscripciones')
        serializer.save()

    @action(detail=True, methods=['post'])
    def desactivar(self, request, pk=None):
        sub = self.get_object()
        if not (request.user.is_staff or request.user.is_superuser) and (not hasattr(request.user, 'propietario') or sub.propietario != request.user.propietario):
            return Response({'detail': 'No autorizado'}, status=status.HTTP_403_FORBIDDEN)
        sub.activo = False
        sub.save(update_fields=['activo'])
        return Response({'detail': 'Suscripción desactivada'})

    @action(detail=False, methods=['post'])
    def unregister(self, request):
        """Eliminar/desactivar por endpoint (cuando el navegador hace unsubscribe)."""
        endpoint = request.data.get('endpoint')
        if not endpoint:
            return Response({'detail': 'endpoint requerido'}, status=status.HTTP_400_BAD_REQUEST)
        qs = PushSubscription.objects.filter(endpoint=endpoint)
        count = 0
        for sub in qs:
            sub.activo = False
            sub.save(update_fields=['activo'])
            count += 1
        return Response({'detail': 'Suscripciones desactivadas', 'count': count})


class IngresoViewSet(viewsets.ModelViewSet):
    queryset = Ingreso.objects.all().select_related('propietario__user')
    serializer_class = IngresoSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        
        # Staff puede ver todos los ingresos
        if user.is_staff or user.is_superuser:
            base = qs
        else:
            # Propietarios solo ven sus propios ingresos
            propietario = resolve_propietario(user)
            if propietario:
                base = qs.filter(propietario=propietario)
            else:
                base = qs.none()
        
        # Filtros disponibles
        tipo = self.request.query_params.get('tipo')
        estado = self.request.query_params.get('estado')
        mes = self.request.query_params.get('mes')  # YYYY-MM
        propietario_id = self.request.query_params.get('propietario_id')
        
        if tipo:
            base = base.filter(tipo=tipo)
        
        if estado:
            base = base.filter(estado=estado)
            
        if mes:
            try:
                year, month = mes.split('-')
                base = base.filter(fecha__year=int(year), fecha__month=int(month))
            except (ValueError, IndexError):
                pass
                
        if propietario_id and (user.is_staff or user.is_superuser):
            base = base.filter(propietario_id=propietario_id)
        
        return base.order_by('-fecha', '-created_at')
    
    def perform_create(self, serializer):
        # Solo staff puede crear ingresos
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            raise PermissionDenied('Solo administración puede crear ingresos')
        serializer.save()
    
    def perform_update(self, serializer):
        # Solo staff puede editar ingresos
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            raise PermissionDenied('Solo administración puede editar ingresos')
        serializer.save()
    
    def perform_destroy(self, instance):
        # Solo staff puede eliminar ingresos
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            raise PermissionDenied('Solo administración puede eliminar ingresos')
        return super().perform_destroy(instance)
