"""Vistas API para OCR/QR simples.
No modifican los viewsets existentes; se añaden endpoints POST separados.

Endpoints propuestos (todas requieren autenticación JWT):
 - POST /api/ocr/placa/       campo imagen
 - POST /api/ocr/identidad/   campo imagen
 - POST /api/ocr/qr/          campo imagen

Respuestas JSON uniformes:
{
  "ok": bool,
  "type": "placa|identidad|qr",
  "data": { ...resultado... },
  "detail": mensaje auxiliar
}
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from .utils.ocr_utils import extract_plate_text, extract_id_text, decode_qr

class BaseOCRView(APIView):
    permission_classes = [IsAuthenticated]
    ocr_type = None

    def post(self, request, *args, **kwargs):
        if 'imagen' not in request.FILES:
            return Response({
                'ok': False,
                'type': self.ocr_type,
                'detail': 'Debe enviar un archivo en el campo "imagen"'
            }, status=status.HTTP_400_BAD_REQUEST)
        image_file = request.FILES['imagen']
        try:
            data = self.process(image_file)
            return Response({
                'ok': True,
                'type': self.ocr_type,
                'data': data,
                'detail': 'Procesado'
            })
        except Exception as e:
            return Response({
                'ok': False,
                'type': self.ocr_type,
                'detail': f'Error procesando imagen: {e}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def process(self, image_file):  # override in subclasses
        raise NotImplementedError

class OCRPlacaView(BaseOCRView):
    ocr_type = 'placa'
    def process(self, image_file):
        return extract_plate_text(image_file)

class OCRIdentidadView(BaseOCRView):
    ocr_type = 'identidad'
    def process(self, image_file):
        return extract_id_text(image_file)

class OCRQRView(BaseOCRView):
    ocr_type = 'qr'
    def process(self, image_file):
        return decode_qr(image_file)
