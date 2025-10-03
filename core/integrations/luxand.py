# core/integrations/luxand.py
import os
import requests
from django.conf import settings

API_TOKEN = settings.LUXAND_TOKEN
BASE_URL = "https://api.luxand.cloud"

class LuxandError(Exception):
    pass

def _build_parts(field_name: str, image):
    """
    Devuelve (files, data):
      - image file-like (InMemoryUploadedFile/TemporaryUploadedFile/BytesIO): files con tupla (name, file, content_type)
      - image str URL (http/https): data con campo de texto (Luxand acepta URL en campo)
      - image str ruta local: files con tupla leyendo el archivo
    """
    # Caso file-like de Django
    if hasattr(image, "read"):
        filename = getattr(image, "name", "upload.jpg")
        content_type = getattr(image, "content_type", "application/octet-stream")
        files = {field_name: (os.path.basename(filename), image, content_type)}
        return files, {}
    # Caso string
    if isinstance(image, str):
        if image.startswith("http://") or image.startswith("https://"):
            # Enviar como campo de texto (multipart) en data
            return None, {field_name: image}
        # Ruta local
        f = open(image, "rb")
        files = {field_name: (os.path.basename(image), f, "application/octet-stream")}
        return files, {}
    raise TypeError("Tipo de imagen no soportado. Use file-like, URL o ruta local.")

def _post(url: str, field_name: str, image, extra_data: dict):
    files, data = _build_parts(field_name, image)
    # Mezcla data extra
    if extra_data:
        if data:
            data.update(extra_data)
        else:
            data = extra_data
    resp = requests.post(url, headers={"token": API_TOKEN}, files=files, data=data)
    # Cierra file abierto por ruta local (si existiera)
    if files and hasattr(files[field_name][1], "close") and isinstance(image, str) and not image.startswith("http"):
        try:
            files[field_name][1].close()
        except Exception:
            pass
    if resp.status_code == 200:
        return resp.json()
    raise LuxandError(resp.text)

def add_person(name, image, collections=""):
    """Crea persona; image: file-like, URL o ruta."""
    data = {"name": name, "store": "1", "collections": collections or ""}
    return _post(f"{BASE_URL}/v2/person", "photos", image, data)

def add_face(person_uuid: str, image):
    """Agrega rostro; image: file-like, URL o ruta."""
    data = {"store": "1"}
    return _post(f"{BASE_URL}/v2/person/{person_uuid}", "photo", image, data)

def recognize_face(image):
    """Reconoce contra toda la base; image: file-like, URL o ruta."""
    return _post(f"{BASE_URL}/photo/search/v2", "photo", image, {})
