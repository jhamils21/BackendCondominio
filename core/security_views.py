"""Flujo simple de control de acceso para el guardia.

Objetivo: Reutilizar modelos existentes (Vehiculo, Visita, ReservaAreaComun, RegistroVisita)
para crear registros rápidos a partir de QR u OCR sin tocar los viewsets.

Endpoints (POST) bajo /api/seguridad/ :
 - scan/placa/  (imagen o texto) -> valida vehículo y crea RegistroVisita tipo 'vehiculo'
 - scan/visitante/  (imagen carnet o documento texto) -> busca Visita futura/activa y crea RegistroVisita tipo 'visitante'
 - scan/qr/  (imagen o texto qr_code) -> determina si es VIS, VEH, RES (anfitrión/invitado) y registra.
 - salida/<id_registro>/  (PATCH) marca hora_salida.

Respuestas coherentes:
{
  ok: bool,
  action: 'entrada' | 'salida' | 'error',
  tipo: 'vehiculo'|'visitante'|'invitado_reserva'|'anfitrion_reserva',
  registro: {...} (si procede),
  detail: texto
}
"""
from django.utils import timezone
from django.db import transaction
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404

from .models import Vehiculo, Visita, ReservaAreaComun, RegistroVisita, Guardia, Propietario
from .utils.ocr_utils import extract_plate_text, extract_id_text, decode_qr
from .utils.push import broadcast_push

# Serialización mínima inline (para no crear otro serializer grande)

def _serialize_registro(r: RegistroVisita):
    return {
        'id': r.id,
        'tipo_acceso': r.tipo_acceso,
        'hora_entrada': r.hora_entrada.isoformat(),
        'hora_salida': r.hora_salida.isoformat() if r.hora_salida else None,
        'codigo_qr_escaneado': r.codigo_qr_escaneado,
        'vehiculo': r.vehiculo.placa if r.vehiculo else None,
        'visita': r.visita.id if r.visita else None,
        'reserva': r.reserva.id if r.reserva else None,
    }


def _get_guardia(user):
    return getattr(user, 'guardia', None)

def _notify_propietario_ingreso(registro: RegistroVisita):
    """Envía notificación push al propietario asociado cuando hay un ingreso.
    Determina el propietario desde vehiculo, visita o reserva.
    Silencioso si no hay suscripciones o falta configuración.
    """
    propietario = None
    if registro.vehiculo:
        propietario = registro.vehiculo.propietario
    elif registro.visita:
        propietario = registro.visita.propietario
    elif registro.reserva:
        propietario = registro.reserva.propietario
    if not propietario:
        return 0
    subs = propietario.push_subscriptions.filter(activo=True)
    if not subs.exists():
        return 0
    payload = {
        'type': 'ingreso',
        'title': 'Ingreso registrado',
        'body': f"Se registró acceso ({registro.tipo_acceso}) a las {registro.hora_entrada.strftime('%H:%M')}",
        'codigo': registro.codigo_qr_escaneado,
        'registro_id': registro.id,
    }
    return broadcast_push(subs, payload)

class BaseSecurityView(APIView):
    permission_classes = [IsAuthenticated]

    def _require_guard(self, request):
        guardia = _get_guardia(request.user)
        if not guardia:
            return None, Response({'ok': False, 'detail': 'Usuario no es guardia'}, status=403)
        if not guardia.activo:
            return None, Response({'ok': False, 'detail': 'Guardia inactivo'}, status=403)
        return guardia, None

class ScanPlacaView(BaseSecurityView):
    """Escaneo de placa (imagen o texto directo)."""
    def post(self, request):
        guardia, error = self._require_guard(request)
        if error:
            return error
        placa_text = None
        if 'imagen' in request.FILES:
            res = extract_plate_text(request.FILES['imagen'])
            placa_text = res.get('plate') or res.get('raw')
        else:
            placa_text = request.data.get('placa')
        if not placa_text:
            return Response({'ok': False, 'detail': 'No se obtuvo placa'}, status=400)
        placa_text = placa_text.replace('-', '').upper()

        try:
            vehiculo = Vehiculo.objects.get(placa__iexact=placa_text)
        except Vehiculo.DoesNotExist:
            return Response({'ok': False, 'detail': f'Vehículo {placa_text} no registrado'}, status=404)
        if not vehiculo.activo:
            return Response({'ok': False, 'detail': 'Vehículo inactivo'}, status=403)

        # Throttling: evitar escaneo repetido (<120s) mismo vehículo
        hace_2_min = timezone.now() - timezone.timedelta(seconds=120)
        reciente = RegistroVisita.objects.filter(vehiculo=vehiculo, hora_entrada__gte=hace_2_min).first()
        if reciente:
            return Response({'ok': False, 'detail': 'Escaneo reciente de este vehículo (espera unos segundos)', 'registro': _serialize_registro(reciente)}, status=429)

        with transaction.atomic():
            registro = RegistroVisita.objects.create(
                vehiculo=vehiculo,
                guardia_registro=guardia,
                tipo_acceso='vehiculo',
                codigo_qr_escaneado=f'PLACA:{vehiculo.placa}'
            )
        _notify_propietario_ingreso(registro)
        return Response({'ok': True, 'action': 'entrada', 'tipo': 'vehiculo', 'registro': _serialize_registro(registro)})

class ScanVisitanteView(BaseSecurityView):
    """Escaneo de documento para una Visita ya registrada (pre-autorizada)."""
    def post(self, request):
        guardia, error = self._require_guard(request)
        if error:
            return error

        documento = None
        if 'imagen' in request.FILES:
            res = extract_id_text(request.FILES['imagen'])
            documento = res.get('numero_documento')
        else:
            documento = request.data.get('documento')
        if not documento:
            return Response({'ok': False, 'detail': 'No se detectó documento'}, status=400)

        ahora = timezone.now().date()
        visita = Visita.objects.filter(documento_visitante=documento, activa=True, fecha_visita__gte=ahora - timezone.timedelta(days=1)).order_by('-fecha_visita').first()
        if not visita:
            return Response({'ok': False, 'detail': 'No existe visita activa/pre-autorizada para ese documento'}, status=404)
        if visita.ya_ingreso:
            return Response({'ok': False, 'detail': 'El visitante ya ingresó anteriormente'}, status=409)

        hace_2_min = timezone.now() - timezone.timedelta(seconds=120)
        reciente = RegistroVisita.objects.filter(visita=visita, hora_entrada__gte=hace_2_min).first()
        if reciente:
            return Response({'ok': False, 'detail': 'Escaneo repetido muy rápido', 'registro': _serialize_registro(reciente)}, status=429)
        with transaction.atomic():
            registro = RegistroVisita.objects.create(
                visita=visita,
                guardia_registro=guardia,
                tipo_acceso='visitante',
                codigo_qr_escaneado=visita.qr_code or f'DOC:{documento}'
            )
            visita.ya_ingreso = True
            visita.save(update_fields=['ya_ingreso'])
        _notify_propietario_ingreso(registro)
        return Response({'ok': True, 'action': 'entrada', 'tipo': 'visitante', 'registro': _serialize_registro(registro)})

class ScanQRView(BaseSecurityView):
    """Escanea un QR (vehículo, visita o reserva)."""
    def post(self, request):
        guardia, error = self._require_guard(request)
        if error:
            return error

        raw_code = None
        if 'imagen' in request.FILES:
            res = decode_qr(request.FILES['imagen'])
            raw_code = res.get('data')
        else:
            raw_code = request.data.get('codigo')
        if not raw_code:
            return Response({'ok': False, 'detail': 'No se pudo leer código'}, status=400)

        # Patrón simple: prefijos VIS:, VEH:, RES:
        code_up = raw_code.upper()
        try:
            with transaction.atomic():
                if code_up.startswith('VEH:'):
                    # Buscar vehiculo por su qr_data
                    vehiculo = Vehiculo.objects.filter(qr_data__iexact=raw_code).first()
                    if not vehiculo:
                        return Response({'ok': False, 'detail': 'QR de vehículo no reconocido'}, status=404)
                    hace_2_min = timezone.now() - timezone.timedelta(seconds=120)
                    reciente = RegistroVisita.objects.filter(vehiculo=vehiculo, hora_entrada__gte=hace_2_min).first()
                    if reciente:
                        return Response({'ok': False, 'detail': 'Escaneo reciente de este vehículo', 'registro': _serialize_registro(reciente)}, status=429)
                    registro = RegistroVisita.objects.create(
                        vehiculo=vehiculo,
                        guardia_registro=guardia,
                        tipo_acceso='vehiculo',
                        codigo_qr_escaneado=raw_code
                    )
                    _notify_propietario_ingreso(registro)
                    return Response({'ok': True, 'action': 'entrada', 'tipo': 'vehiculo', 'registro': _serialize_registro(registro)})
                elif code_up.startswith('VIS:'):
                    # Código visita directo
                    visita = Visita.objects.filter(qr_code__iexact=raw_code, activa=True).first()
                    if not visita:
                        return Response({'ok': False, 'detail': 'QR de visita inválido o expirado'}, status=404)
                    if visita.ya_ingreso:
                        return Response({'ok': False, 'detail': 'El visitante ya ingresó'}, status=409)
                    hace_2_min = timezone.now() - timezone.timedelta(seconds=120)
                    reciente = RegistroVisita.objects.filter(visita=visita, hora_entrada__gte=hace_2_min).first()
                    if reciente:
                        return Response({'ok': False, 'detail': 'Escaneo repetido', 'registro': _serialize_registro(reciente)}, status=429)
                    registro = RegistroVisita.objects.create(
                        visita=visita,
                        guardia_registro=guardia,
                        tipo_acceso='visitante',
                        codigo_qr_escaneado=raw_code
                    )
                    visita.ya_ingreso = True
                    visita.save(update_fields=['ya_ingreso'])
                    _notify_propietario_ingreso(registro)
                    return Response({'ok': True, 'action': 'entrada', 'tipo': 'visitante', 'registro': _serialize_registro(registro)})
                elif code_up.startswith('RES:'):
                    # Simple: distinguir HOST vs INV por substring
                    is_host = 'HOST' in code_up
                    reserva = ReservaAreaComun.objects.filter(qr_anfitrion__iexact=raw_code).first()
                    tipo = 'anfitrion_reserva'
                    if not reserva:
                        # intentar invitados
                        reserva = ReservaAreaComun.objects.filter(qr_invitados__icontains=raw_code).first()
                        tipo = 'invitado_reserva'
                    if not reserva:
                        return Response({'ok': False, 'detail': 'QR de reserva no válido'}, status=404)
                    registro = RegistroVisita.objects.create(
                        reserva=reserva,
                        guardia_registro=guardia,
                        tipo_acceso=tipo,
                        codigo_qr_escaneado=raw_code
                    )
                    _notify_propietario_ingreso(registro)
                    return Response({'ok': True, 'action': 'entrada', 'tipo': tipo, 'registro': _serialize_registro(registro)})
                else:
                    return Response({'ok': False, 'detail': 'Formato de código no reconocido'}, status=400)
        except Exception as e:
            return Response({'ok': False, 'detail': f'Error procesando: {e}'}, status=500)

class MarcarSalidaView(BaseSecurityView):
    """Marca hora de salida en un registro."""
    def patch(self, request, pk):
        guardia, error = self._require_guard(request)
        if error:
            return error
        registro = get_object_or_404(RegistroVisita, pk=pk)
        if registro.hora_salida:
            return Response({'ok': False, 'detail': 'Salida ya registrada'}, status=400)
        registro.hora_salida = timezone.now()
        registro.save(update_fields=['hora_salida'])
        return Response({'ok': True, 'action': 'salida', 'registro': _serialize_registro(registro)})

class RecentRegistrosView(BaseSecurityView):
    """Lista últimos N registros (default 30) para vista rápida del guardia."""
    def get(self, request):
        guardia, error = self._require_guard(request)
        if error:
            return error
        limit = int(request.query_params.get('limit', 30))
        limit = max(1, min(limit, 100))
        qs = RegistroVisita.objects.select_related('vehiculo', 'visita', 'reserva').order_by('-hora_entrada')[:limit]
        data = [_serialize_registro(r) for r in qs]
        return Response({'ok': True, 'count': len(data), 'registros': data})
