"""Utilidades simples de OCR y decodificación QR.

Diseñadas para integrarse sin modificar lógica existente.
Se intenta usar librerías si están instaladas (pytesseract, pyzbar) pero
no son obligatorias. Si faltan, se devuelve un resultado básico / placeholder.

Funciones expuestas:
 - extract_plate_text(image_file) -> {raw, plate}
 - extract_id_text(image_file) -> {raw, numero_documento}
 - decode_qr(image_file) -> {raw, data}

Aceptan un InMemoryUploadedFile (request.FILES['imagen']).
"""
from __future__ import annotations
import re
from typing import Dict, Optional
from io import BytesIO

try:
    from PIL import Image
except ImportError:  # pillow ya está en requirements
    Image = None  # type: ignore

# OCR opcional
try:
    import pytesseract  # type: ignore
except Exception:  # no instalado o error de carga
    pytesseract = None  # type: ignore

# QR opcional
try:
    from pyzbar.pyzbar import decode as zbar_decode  # type: ignore
except Exception:
    zbar_decode = None  # type: ignore

PLATE_REGEX = re.compile(r"[A-Z]{3}[- ]?[0-9]{3,4}")
ID_REGEX = re.compile(r"[0-9]{6,12}")


def _open_image(uploaded):
    if Image is None:
        return None
    try:
        return Image.open(uploaded)
    except Exception:
        try:
            # Si es InMemoryUploadedFile necesitamos bytes
            uploaded.seek(0)
            return Image.open(BytesIO(uploaded.read()))
        except Exception:
            return None


def extract_plate_text(image_file) -> Dict[str, Optional[str]]:
    """Extrae texto de placa vehicular de forma sencilla.
    Devuelve dict con raw (texto completo) y plate (patrón detectado).
    Si OCR no disponible, intenta regex sobre nombre de archivo como fallback.
    """
    raw_text = None
    if pytesseract:
        img = _open_image(image_file)
        if img:
            try:
                raw_text = pytesseract.image_to_string(img, lang='eng')
            except Exception:
                raw_text = None
    if not raw_text:
        # Fallback: usar nombre de archivo como pista
        raw_text = getattr(image_file, 'name', '')
    match = PLATE_REGEX.search(raw_text.upper()) if raw_text else None
    return {
        'raw': raw_text.strip() if raw_text else None,
        'plate': match.group(0).replace(' ', '').upper() if match else None
    }


def extract_id_text(image_file) -> Dict[str, Optional[str]]:
    """Extrae posible número de documento (carnet) numérico sencillo.
    Usa OCR si existe, si no intenta con nombre archivo.
    """
    raw_text = None
    if pytesseract:
        img = _open_image(image_file)
        if img:
            try:
                # Intentar español y dígitos
                raw_text = pytesseract.image_to_string(img, lang='spa')
            except Exception:
                raw_text = None
    if not raw_text:
        raw_text = getattr(image_file, 'name', '')
    # Seleccionar el grupo de dígitos más largo dentro del rango
    numeros = ID_REGEX.findall(raw_text)
    numero_documento = max(numeros, key=len) if numeros else None
    return {
        'raw': raw_text.strip() if raw_text else None,
        'numero_documento': numero_documento
    }


def decode_qr(image_file) -> Dict[str, Optional[str]]:
    """Decodifica un QR desde una imagen. Si pyzbar no está disponible,
    devuelve placeholder.
    """
    if zbar_decode and Image:
        img = _open_image(image_file)
        if img:
            try:
                results = zbar_decode(img)
                if results:
                    data = results[0].data.decode('utf-8', errors='ignore')
                    return {'raw': data, 'data': data}
            except Exception:
                pass
    # Fallback: no se pudo
    return {'raw': None, 'data': None}

__all__ = ['extract_plate_text', 'extract_id_text', 'decode_qr']
