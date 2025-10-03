# urls.py
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views
from .ocr_views import OCRPlacaView, OCRIdentidadView, OCRQRView
from .security_views import ScanPlacaView, ScanVisitanteView, ScanQRView, MarcarSalidaView, RecentRegistrosView

router = DefaultRouter()
router.register(r'propietarios', views.PropietarioViewSet)
router.register(r'inquilinos', views.InquilinoViewSet)
router.register(r'unidades', views.UnidadHabitacionalViewSet)
router.register(r'vehiculos', views.VehiculoViewSet)
router.register(r'mascotas', views.MascotaViewSet)
router.register(r'areas', views.AreaComunViewSet)
router.register(r'reservas', views.ReservaAreaComunViewSet)
router.register(r'expensas', views.ExpensaViewSet)
router.register(r'ingresos', views.IngresoViewSet)
router.register(r'pagos', views.PagoViewSet)
router.register(r'visitas', views.VisitaViewSet)
router.register(r'guardias', views.GuardiaViewSet)
router.register(r'registros', views.RegistroVisitaViewSet)
router.register(r'reportes', views.ReporteViewSet)
router.register(r'comunicados', views.ComunicadoViewSet)
router.register(r'push-subscriptions', views.PushSubscriptionViewSet)

urlpatterns = [
    path('', include(router.urls)),
    # Dashboard con IA y Machine Learning
    path('', include('core.dashboard_urls')),
    # OCR simple endpoints
    path('ocr/placa/', OCRPlacaView.as_view()),
    path('ocr/identidad/', OCRIdentidadView.as_view()),
    path('ocr/qr/', OCRQRView.as_view()),
    # Seguridad (guardia)
    path('seguridad/scan/placa/', ScanPlacaView.as_view()),
    path('seguridad/scan/visitante/', ScanVisitanteView.as_view()),
    path('seguridad/scan/qr/', ScanQRView.as_view()),
    path('seguridad/salida/<int:pk>/', MarcarSalidaView.as_view()),
    path('seguridad/registros/recientes/', RecentRegistrosView.as_view()),


]
