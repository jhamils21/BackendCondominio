"""Utilidades para envío de notificaciones Web Push.

En producción convendría manejar colas (Celery) y retries. Aquí se implementa
una función síncrona simple y una helper para broadcast a un queryset.
"""
from __future__ import annotations
from typing import Iterable, Dict, Any
from django.conf import settings
from django.utils import timezone
from ..models import PushSubscription

try:
    from pywebpush import webpush, WebPushException  # type: ignore
    _PUSH_AVAILABLE = True
except Exception:  # pragma: no cover - si falta dependencia
    webpush = None  # type: ignore
    WebPushException = Exception  # type: ignore
    _PUSH_AVAILABLE = False

VAPID_PRIVATE_KEY = getattr(settings, 'VAPID_PRIVATE_KEY', None)
VAPID_PUBLIC_KEY = getattr(settings, 'VAPID_PUBLIC_KEY', None)
VAPID_CLAIMS = getattr(settings, 'VAPID_CLAIMS', {})


def send_push_to_subscription(subscription: PushSubscription, payload: Dict[str, Any]) -> bool:
    """Envía una notificación push a una suscripción.

    payload: dict serializable a JSON. Se serializa internamente.
    Retorna True si se envió, False si hubo fallo (y marca inactiva la suscripción si 404/410).
    """
    if not _PUSH_AVAILABLE:
        return False

    if not VAPID_PRIVATE_KEY or not VAPID_PUBLIC_KEY:
        # Llav es faltantes => no intentamos
        return False

    import json
    try:
        response = webpush(
            subscription_info={
                "endpoint": subscription.endpoint,
                "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
            },
            data=json.dumps(payload),
            vapid_private_key=VAPID_PRIVATE_KEY,
            vapid_claims=VAPID_CLAIMS,
            timeout=10,
        )
        # Algunos navegadores devuelven 201/202
        if response.status_code not in (200, 201, 202):
            if response.status_code in (404, 410):
                subscription.activo = False
                subscription.last_failure = timezone.now()
                subscription.save(update_fields=["activo", "last_failure"])
            return False
        return True
    except WebPushException as exc:  # pragma: no cover
        # Invalidación en Gone/Not Found
        status = getattr(exc.response, 'status_code', None)
        if status in (404, 410):
            subscription.activo = False
            subscription.last_failure = timezone.now()
            subscription.save(update_fields=["activo", "last_failure"])
        else:
            subscription.last_failure = timezone.now()
            subscription.save(update_fields=["last_failure"])
        return False
    except Exception:
        subscription.last_failure = timezone.now()
        subscription.save(update_fields=["last_failure"])
        return False


def broadcast_push(subscriptions: Iterable[PushSubscription], payload: Dict[str, Any]) -> int:
    """Envía un payload a múltiples suscripciones.
    Devuelve número de envíos exitosos.
    """
    sent = 0
    for sub in subscriptions:
        if not sub.activo:
            continue
        if send_push_to_subscription(sub, payload):
            sent += 1
    return sent
