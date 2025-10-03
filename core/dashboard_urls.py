# dashboard_urls.py
"""
URLs específicas para el dashboard con IA y machine learning
"""

from django.urls import path
from . import dashboard

urlpatterns = [
    # Dashboard principal con resumen general
    path('dashboard/resumen/', dashboard.dashboard_resumen_general, name='dashboard-resumen'),
    
    # Análisis financiero detallado
    path('dashboard/finanzas/', dashboard.dashboard_analisis_financiero, name='dashboard-finanzas'),
    
    # Análisis de riesgos y scoring
    path('dashboard/riesgos/', dashboard.dashboard_analisis_riesgos, name='dashboard-riesgos'),
    
    # Uso de áreas comunes
    path('dashboard/areas-comunes/', dashboard.dashboard_uso_areas_comunes, name='dashboard-areas'),
    
    # Indicadores operacionales
    path('dashboard/operacional/', dashboard.dashboard_indicadores_operacionales, name='dashboard-operacional'),
    
    # Predicciones con IA
    path('dashboard/predicciones/', dashboard.dashboard_predicciones_ia, name='dashboard-predicciones'),
]