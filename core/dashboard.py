# dashboard.py
"""
Dashboard con Machine Learning e Inteligencia Artificial para el Sistema de Condominio

Este módulo proporciona endpoints especializados para el dashboard del frontend,
incluyendo análisis predictivo, estadísticas avanzadas y recomendaciones basadas en ML.
"""

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from django.db.models import Count, Sum, Avg, Q, F
from django.utils import timezone
from datetime import datetime, timedelta, date
from decimal import Decimal
import json
import math
from collections import defaultdict, Counter

from .models import (
    Propietario, UnidadHabitacional, Vehiculo, Mascota, AreaComun, 
    ReservaAreaComun, Expensa, Pago, Visita, Reporte, Comunicado,
    RegistroVisita, 
)


# ========================= FUNCIONES DE MACHINE LEARNING =========================

def calcular_tendencia_lineal(valores, periodos):
    """
    Calcula la tendencia lineal usando regresión simple
    Retorna: pendiente, intercepto, coeficiente_determinacion
    """
    if len(valores) < 2:
        return 0, 0, 0
    
    n = len(valores)
    sum_x = sum(range(n))
    sum_y = sum(valores)
    sum_xy = sum(i * valores[i] for i in range(n))
    sum_x2 = sum(i * i for i in range(n))
    
    # Evitar división por cero
    denominador = n * sum_x2 - sum_x * sum_x
    if denominador == 0:
        return 0, sum_y / n, 0
    
    pendiente = (n * sum_xy - sum_x * sum_y) / denominador
    intercepto = (sum_y - pendiente * sum_x) / n
    
    # Calcular R²
    y_mean = sum_y / n
    ss_tot = sum((y - y_mean) ** 2 for y in valores)
    ss_res = sum((valores[i] - (pendiente * i + intercepto)) ** 2 for i in range(n))
    
    r_squared = 1 - (ss_res / ss_tot) if ss_tot != 0 else 0
    
    return pendiente, intercepto, r_squared


def predecir_siguiente_valor(valores, num_predicciones=3):
    """
    Predice los siguientes valores usando tendencia lineal
    """
    if len(valores) < 2:
        return [valores[-1] if valores else 0] * num_predicciones
    
    pendiente, intercepto, _ = calcular_tendencia_lineal(valores, len(valores))
    n = len(valores)
    
    predicciones = []
    for i in range(num_predicciones):
        prediccion = pendiente * (n + i) + intercepto
        predicciones.append(max(0, prediccion))  # No valores negativos
    
    return predicciones


def calcular_estacionalidad(valores_mensuales):
    """
    Detecta patrones estacionales en datos mensuales
    """
    if len(valores_mensuales) < 12:
        return {"patron_detectado": False, "factor_estacional": 1.0}
    
    # Agrupar por mes
    por_mes = defaultdict(list)
    for i, valor in enumerate(valores_mensuales):
        mes = i % 12
        por_mes[mes].append(valor)
    
    # Calcular promedio por mes
    promedios_mes = {}
    for mes, valores in por_mes.items():
        promedios_mes[mes] = sum(valores) / len(valores)
    
    promedio_general = sum(promedios_mes.values()) / len(promedios_mes)
    
    # Calcular variabilidad
    variabilidad = sum(abs(p - promedio_general) for p in promedios_mes.values()) / len(promedios_mes)
    
    # Si la variabilidad es significativa, hay estacionalidad
    patron_detectado = variabilidad > (promedio_general * 0.1)  # 10% de variación
    
    return {
        "patron_detectado": patron_detectado,
        "promedios_por_mes": promedios_mes,
        "mes_pico": max(promedios_mes, key=promedios_mes.get),
        "mes_valle": min(promedios_mes, key=promedios_mes.get),
        "factor_estacional": variabilidad / promedio_general if promedio_general > 0 else 0
    }


def detectar_anomalias(valores, umbral_desviacion=2):
    """
    Detecta valores anómalos usando desviación estándar
    """
    if len(valores) < 3:
        return []
    
    media = sum(valores) / len(valores)
    varianza = sum((x - media) ** 2 for x in valores) / len(valores)
    desviacion = math.sqrt(varianza)
    
    anomalias = []
    for i, valor in enumerate(valores):
        if abs(valor - media) > umbral_desviacion * desviacion:
            anomalias.append({
                "indice": i,
                "valor": valor,
                "desviacion_estandar": abs(valor - media) / desviacion if desviacion > 0 else 0,
                "tipo": "alto" if valor > media else "bajo"
            })
    
    return anomalias


def calcular_score_riesgo_morosidad(propietario):
    """
    Calcula un score de riesgo de morosidad usando factores múltiples
    Score: 0-100 (0 = bajo riesgo, 100 = alto riesgo)
    """
    score = 0
    factores = []
    
    # Factor 1: Historial de mora actual
    if propietario.restringido_por_mora:
        score += 40
        factores.append(f"Actualmente en mora ({propietario.meses_mora} meses)")
    
    # Factor 2: Historial de pagos tardíos
    expensas_vencidas = propietario.expensas.filter(
        fecha_vencimiento__lt=timezone.now().date(),
        pagado=False
    ).count()
    
    if expensas_vencidas > 0:
        score += min(expensas_vencidas * 10, 30)
        factores.append(f"{expensas_vencidas} expensas vencidas")
    
    # Factor 3: Tiempo promedio de pago
    pagos_recientes = Pago.objects.filter(
        expensa__propietario=propietario,
        verificado=True,
        fecha_pago__gte=timezone.now().date() - timedelta(days=365)
    ).select_related('expensa')
    
    retrasos = []
    for pago in pagos_recientes:
        if pago.fecha_pago > pago.expensa.fecha_vencimiento:
            retraso_dias = (pago.fecha_pago - pago.expensa.fecha_vencimiento).days
            retrasos.append(retraso_dias)
    
    if retrasos:
        promedio_retraso = sum(retrasos) / len(retrasos)
        if promedio_retraso > 30:
            score += 20
            factores.append(f"Retraso promedio: {promedio_retraso:.0f} días")
    
    # Factor 4: Cantidad de unidades (más unidades = más estabilidad)
    num_unidades = propietario.unidades.count()
    if num_unidades == 1:
        score += 10
    elif num_unidades > 3:
        score -= 10
    
    factores.append(f"{num_unidades} unidad(es)")
    
    # Factor 5: Actividad en el condominio (reportes, reservas)
    actividad_score = 0
    reportes_mes = propietario.reportes.filter(
        created_at__gte=timezone.now() - timedelta(days=30)
    ).count()
    
    reservas_mes = propietario.reservas.filter(
        created_at__gte=timezone.now() - timedelta(days=30)
    ).count()
    
    if reportes_mes + reservas_mes > 0:
        actividad_score = -5  # Actividad reduce riesgo
        factores.append("Usuario activo en el sistema")
    
    score += actividad_score
    
    # Normalizar score entre 0-100
    score = max(0, min(100, score))
    
    return {
        "score": score,
        "nivel": "ALTO" if score >= 70 else "MEDIO" if score >= 40 else "BAJO",
        "factores": factores
    }


# ========================= ENDPOINTS DEL DASHBOARD =========================

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard_resumen_general(request):
    """
    Resumen general del condominio con métricas clave y KPIs
    """
    hoy = timezone.now().date()
    hace_30_dias = hoy - timedelta(days=30)
    hace_1_año = hoy - timedelta(days=365)
    
    # Métricas básicas
    total_propietarios = Propietario.objects.count()
    total_unidades = UnidadHabitacional.objects.count()
    total_vehiculos = Vehiculo.objects.filter(activo=True).count()
    total_mascotas = Mascota.objects.count()
    
    # Finanzas
    ingresos_mes = Pago.objects.filter(
        fecha_pago__gte=hace_30_dias,
        verificado=True
    ).aggregate(total=Sum('monto'))['total'] or 0
    
    expensas_pendientes = Expensa.objects.filter(
        pagado=False,
        fecha_vencimiento__lte=hoy
    ).aggregate(total=Sum(F('cuota_basica') + F('reservas') + F('multas')))['total'] or 0
    
    # Morosidad
    propietarios_mora = Propietario.objects.filter(restringido_por_mora=True).count()
    tasa_morosidad = (propietarios_mora / total_propietarios * 100) if total_propietarios > 0 else 0
    
    # Actividad reciente
    reservas_mes = ReservaAreaComun.objects.filter(
        created_at__gte=hace_30_dias
    ).count()
    
    visitas_mes = Visita.objects.filter(
        fecha_visita__gte=hace_30_dias
    ).count()
    
    reportes_mes = Reporte.objects.filter(
        created_at__gte=hace_30_dias
    ).count()
    
    # Tendencias (últimos 12 meses)
    ingresos_mensuales = []
    reservas_mensuales = []
    
    for i in range(12):
        fecha_inicio = hoy.replace(day=1) - timedelta(days=30*i)
        fecha_fin = (fecha_inicio + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        
        ingresos = Pago.objects.filter(
            fecha_pago__gte=fecha_inicio,
            fecha_pago__lte=fecha_fin,
            verificado=True
        ).aggregate(total=Sum('monto'))['total'] or 0
        
        reservas = ReservaAreaComun.objects.filter(
            fecha_reserva__gte=fecha_inicio,
            fecha_reserva__lte=fecha_fin
        ).count()
        
        ingresos_mensuales.append(float(ingresos))
        reservas_mensuales.append(reservas)
    
    # Invertir para orden cronológico
    ingresos_mensuales.reverse()
    reservas_mensuales.reverse()
    
    # Predicciones
    prediccion_ingresos = predecir_siguiente_valor(ingresos_mensuales, 3)
    prediccion_reservas = predecir_siguiente_valor(reservas_mensuales, 3)
    
    # Análisis de estacionalidad
    estacionalidad_reservas = calcular_estacionalidad(reservas_mensuales)
    
    return Response({
        "metricas_generales": {
            "total_propietarios": total_propietarios,
            "total_unidades": total_unidades,
            "total_vehiculos": total_vehiculos,
            "total_mascotas": total_mascotas,
            "ocupacion_porcentaje": round((total_propietarios / total_unidades * 100), 1) if total_unidades > 0 else 0
        },
        "finanzas": {
            "ingresos_mes_actual": float(ingresos_mes),
            "expensas_pendientes": float(expensas_pendientes),
            "tasa_morosidad": round(tasa_morosidad, 1),
            "propietarios_en_mora": propietarios_mora
        },
        "actividad_reciente": {
            "reservas_mes": reservas_mes,
            "visitas_mes": visitas_mes,
            "reportes_mes": reportes_mes
        },
        "tendencias": {
            "ingresos_mensuales": ingresos_mensuales,
            "reservas_mensuales": reservas_mensuales,
            "prediccion_ingresos": prediccion_ingresos,
            "prediccion_reservas": prediccion_reservas
        },
        "analisis_estacional": estacionalidad_reservas,
        "generado_en": timezone.now().isoformat()
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard_analisis_financiero(request):
    """
    Análisis financiero detallado con machine learning
    """
    hoy = timezone.now().date()
    
    # Análisis de ingresos por mes (últimos 12 meses)
    ingresos_por_mes = []
    meses_labels = []
    
    for i in range(12):
        fecha = hoy.replace(day=1) - timedelta(days=30*i)
        mes_str = fecha.strftime('%Y-%m')
        meses_labels.append(mes_str)
        
        ingresos = Pago.objects.filter(
            fecha_pago__year=fecha.year,
            fecha_pago__month=fecha.month,
            verificado=True
        ).aggregate(total=Sum('monto'))['total'] or 0
        
        ingresos_por_mes.append(float(ingresos))
    
    # Invertir para orden cronológico
    ingresos_por_mes.reverse()
    meses_labels.reverse()
    
    # Análisis de tendencia
    pendiente, intercepto, r_squared = calcular_tendencia_lineal(ingresos_por_mes, len(ingresos_por_mes))
    
    # Detectar anomalías en ingresos
    anomalias_ingresos = detectar_anomalias(ingresos_por_mes)
    
    # Análisis por método de pago
    metodos_pago = Pago.objects.filter(
        fecha_pago__gte=hoy - timedelta(days=365),
        verificado=True
    ).values('metodo_pago').annotate(
        total=Sum('monto'),
        cantidad=Count('id')
    ).order_by('-total')
    
    # Análisis de morosidad
    morosidad_por_mes = []
    for i in range(6):  # Últimos 6 meses
        fecha = hoy.replace(day=1) - timedelta(days=30*i)
        
        propietarios_mora = Propietario.objects.filter(
            expensas__fecha_vencimiento__year=fecha.year,
            expensas__fecha_vencimiento__month=fecha.month,
            expensas__pagado=False
        ).distinct().count()
        
        morosidad_por_mes.append(propietarios_mora)
    
    morosidad_por_mes.reverse()
    
    # Predicciones
    prediccion_ingresos = predecir_siguiente_valor(ingresos_por_mes, 6)
    prediccion_morosidad = predecir_siguiente_valor(morosidad_por_mes, 3)
    
    # Top propietarios por ingresos
    top_pagadores = Propietario.objects.annotate(
        total_pagado=Sum('expensas__pagos__monto', filter=Q(expensas__pagos__verificado=True))
    ).filter(total_pagado__isnull=False).order_by('-total_pagado')[:10]
    
    top_pagadores_data = []
    for prop in top_pagadores:
        top_pagadores_data.append({
            "nombre": prop.user.get_full_name(),
            "total_pagado": float(prop.total_pagado or 0),
            "unidades": prop.unidades.count()
        })
    
    return Response({
        "ingresos_mensuales": {
            "valores": ingresos_por_mes,
            "meses": meses_labels,
            "tendencia": {
                "pendiente": pendiente,
                "r_squared": r_squared,
                "direccion": "creciente" if pendiente > 0 else "decreciente" if pendiente < 0 else "estable"
            },
            "predicciones": prediccion_ingresos,
            "anomalias": anomalias_ingresos
        },
        "metodos_pago": list(metodos_pago),
        "morosidad": {
            "historico": morosidad_por_mes,
            "prediccion": prediccion_morosidad
        },
        "top_pagadores": top_pagadores_data,
        "metricas_calculadas": {
            "promedio_mensual": sum(ingresos_por_mes) / len(ingresos_por_mes) if ingresos_por_mes else 0,
            "mes_mayor_ingreso": max(ingresos_por_mes) if ingresos_por_mes else 0,
            "mes_menor_ingreso": min(ingresos_por_mes) if ingresos_por_mes else 0,
            "coeficiente_variacion": (sum(ingresos_por_mes) / len(ingresos_por_mes)) / max(ingresos_por_mes) if ingresos_por_mes and max(ingresos_por_mes) > 0 else 0
        }
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard_analisis_riesgos(request):
    """
    Análisis de riesgos y scoring de propietarios usando ML
    """
    propietarios = Propietario.objects.all()
    
    scores_riesgo = []
    distribución_riesgo = {"BAJO": 0, "MEDIO": 0, "ALTO": 0}
    
    for propietario in propietarios:
        score_data = calcular_score_riesgo_morosidad(propietario)
        
        scores_riesgo.append({
            "propietario_id": propietario.id,
            "nombre": propietario.user.get_full_name(),
            "documento": propietario.documento_identidad,
            "score": score_data["score"],
            "nivel": score_data["nivel"],
            "factores": score_data["factores"],
            "unidades": propietario.unidades.count(),
            "meses_mora": propietario.meses_mora
        })
        
        distribución_riesgo[score_data["nivel"]] += 1
    
    # Ordenar por score descendente (mayor riesgo primero)
    scores_riesgo.sort(key=lambda x: x["score"], reverse=True)
    
    # Análisis de correlaciones
    # Correlación entre número de unidades y score de riesgo
    unidades_vs_riesgo = []
    for score in scores_riesgo:
        unidades_vs_riesgo.append({
            "unidades": score["unidades"],
            "score": score["score"]
        })
    
    # Propietarios que requieren atención inmediata
    atencion_inmediata = [s for s in scores_riesgo if s["score"] >= 70]
    
    # Predicción de morosidad futura
    scores_valores = [s["score"] for s in scores_riesgo]
    prediccion_riesgo = {
        "promedio_actual": sum(scores_valores) / len(scores_valores) if scores_valores else 0,
        "propietarios_riesgo_alto": len([s for s in scores_valores if s >= 70]),
        "tendencia": "estable"  # Se podría calcular tendencia histórica
    }
    
    return Response({
        "resumen_riesgos": {
            "total_propietarios": len(scores_riesgo),
            "distribucion": distribución_riesgo,
            "score_promedio": sum(s["score"] for s in scores_riesgo) / len(scores_riesgo) if scores_riesgo else 0,
            "atencion_inmediata": len(atencion_inmediata)
        },
        "scores_detallados": scores_riesgo[:20],  # Top 20 de mayor riesgo
        "atencion_inmediata": atencion_inmediata,
        "analisis_correlacion": {
            "unidades_vs_riesgo": unidades_vs_riesgo
        },
        "prediccion": prediccion_riesgo,
        "recomendaciones": [
            "Contactar propietarios con score > 70 para plan de pagos",
            "Revisar historial de propietarios con tendencia creciente",
            "Implementar alertas tempranas para scores > 50"
        ]
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard_uso_areas_comunes(request):
    """
    Análisis inteligente del uso de áreas comunes con ML
    """
    hoy = timezone.now().date()
    hace_3_meses = hoy - timedelta(days=90)
    
    # Análisis por área
    areas = AreaComun.objects.filter(activa=True)
    analisis_areas = []
    
    for area in areas:
        reservas_area = ReservaAreaComun.objects.filter(
            area=area,
            fecha_reserva__gte=hace_3_meses,
            estado__in=['confirmada', 'pendiente']
        )
        
        # Métricas básicas
        total_reservas = reservas_area.count()
        reservas_confirmadas = reservas_area.filter(estado='confirmada').count()
        ingresos_generados = reservas_area.aggregate(
            total=Sum('costo_total')
        )['total'] or 0
        
        # Análisis de ocupación por días de la semana
        ocupacion_semana = {i: 0 for i in range(7)}  # 0=Lunes, 6=Domingo
        for reserva in reservas_area:
            dia_semana = reserva.fecha_reserva.weekday()
            ocupacion_semana[dia_semana] += 1
        
        # Análisis de horarios más populares
        horarios_populares = defaultdict(int)
        for reserva in reservas_area:
            hora = reserva.hora_inicio.hour
            horarios_populares[hora] += 1
        
        # Calcular tasa de ocupación
        dias_disponibles = (hoy - hace_3_meses).days
        tasa_ocupacion = (total_reservas / dias_disponibles * 100) if dias_disponibles > 0 else 0
        
        # Predicción de demanda futura
        reservas_mensuales = []
        for i in range(3):
            mes_inicio = hace_3_meses + timedelta(days=30*i)
            mes_fin = mes_inicio + timedelta(days=30)
            reservas_mes = reservas_area.filter(
                fecha_reserva__gte=mes_inicio,
                fecha_reserva__lt=mes_fin
            ).count()
            reservas_mensuales.append(reservas_mes)
        
        prediccion_demanda = predecir_siguiente_valor(reservas_mensuales, 2)
        
        analisis_areas.append({
            "area_id": area.id,
            "nombre": area.nombre,
            "capacidad": area.capacidad,
            "tarifa_hora": float(area.tarifa_hora),
            "metricas": {
                "total_reservas": total_reservas,
                "reservas_confirmadas": reservas_confirmadas,
                "tasa_confirmacion": (reservas_confirmadas / total_reservas * 100) if total_reservas > 0 else 0,
                "ingresos_generados": float(ingresos_generados),
                "tasa_ocupacion": round(tasa_ocupacion, 1)
            },
            "patrones_uso": {
                "ocupacion_por_dia": [ocupacion_semana[i] for i in range(7)],
                "horarios_populares": dict(sorted(horarios_populares.items(), key=lambda x: x[1], reverse=True)[:5]),
                "dia_mas_popular": max(ocupacion_semana, key=ocupacion_semana.get),
                "hora_mas_popular": max(horarios_populares, key=horarios_populares.get) if horarios_populares else None
            },
            "prediccion_demanda": prediccion_demanda,
            "recomendaciones": []
        })
    
    # Generar recomendaciones automáticas
    for area_data in analisis_areas:
        recomendaciones = []
        
        if area_data["metricas"]["tasa_ocupacion"] < 10:
            recomendaciones.append("Considerar promociones o reducir tarifa")
        elif area_data["metricas"]["tasa_ocupacion"] > 80:
            recomendaciones.append("Alta demanda - considerar aumentar tarifa o ampliar horarios")
        
        if area_data["metricas"]["tasa_confirmacion"] < 60:
            recomendaciones.append("Revisar proceso de confirmación - muchas reservas pendientes")
        
        area_data["recomendaciones"] = recomendaciones
    
    # Análisis global
    area_mas_popular = max(analisis_areas, key=lambda x: x["metricas"]["total_reservas"]) if analisis_areas else None
    area_mas_rentable = max(analisis_areas, key=lambda x: x["metricas"]["ingresos_generados"]) if analisis_areas else None
    
    # Análisis de usuarios frecuentes
    usuarios_frecuentes = Propietario.objects.annotate(
        total_reservas=Count('reservas', filter=Q(reservas__fecha_reserva__gte=hace_3_meses))
    ).filter(total_reservas__gt=0).order_by('-total_reservas')[:10]
    
    usuarios_data = []
    for usuario in usuarios_frecuentes:
        usuarios_data.append({
            "nombre": usuario.user.get_full_name(),
            "total_reservas": usuario.total_reservas,
            "areas_favoritas": list(usuario.reservas.filter(
                fecha_reserva__gte=hace_3_meses
            ).values('area__nombre').annotate(
                count=Count('area')
            ).order_by('-count')[:3])
        })
    
    return Response({
        "resumen_global": {
            "total_areas": len(analisis_areas),
            "total_reservas_periodo": sum(a["metricas"]["total_reservas"] for a in analisis_areas),
            "ingresos_totales": sum(a["metricas"]["ingresos_generados"] for a in analisis_areas),
            "ocupacion_promedio": sum(a["metricas"]["tasa_ocupacion"] for a in analisis_areas) / len(analisis_areas) if analisis_areas else 0
        },
        "analisis_por_area": analisis_areas,
        "areas_destacadas": {
            "mas_popular": area_mas_popular,
            "mas_rentable": area_mas_rentable
        },
        "usuarios_frecuentes": usuarios_data,
        "dias_semana_labels": ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"],
        "periodo_analisis": {
            "desde": hace_3_meses.isoformat(),
            "hasta": hoy.isoformat()
        }
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard_indicadores_operacionales(request):
    """
    Indicadores operacionales del condominio con análisis predictivo
    """
    hoy = timezone.now().date()
    hace_30_dias = hoy - timedelta(days=30)
    hace_90_dias = hoy - timedelta(days=90)
    
    # Análisis de reportes y mantenimiento
    reportes_por_tipo = Reporte.objects.filter(
        created_at__gte=timezone.now() - timedelta(days=90)
    ).values('tipo').annotate(
        cantidad=Count('id'),
        pendientes=Count('id', filter=Q(estado='pendiente')),
        resueltos=Count('id', filter=Q(estado='resuelto'))
    ).order_by('-cantidad')
    
    # Tendencia de reportes por mes
    reportes_mensuales = []
    for i in range(6):
        fecha_inicio = hoy.replace(day=1) - timedelta(days=30*i)
        fecha_fin = (fecha_inicio + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        
        count = Reporte.objects.filter(
            created_at__date__gte=fecha_inicio,
            created_at__date__lte=fecha_fin
        ).count()
        
        reportes_mensuales.append(count)
    
    reportes_mensuales.reverse()
    
    # Análisis de visitas y seguridad
    visitas_mensuales = []
    registros_mensuales = []
    
    for i in range(6):
        fecha_inicio = hoy.replace(day=1) - timedelta(days=30*i)
        fecha_fin = (fecha_inicio + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        
        visitas = Visita.objects.filter(
            fecha_visita__gte=fecha_inicio,
            fecha_visita__lte=fecha_fin
        ).count()
        
        registros = RegistroVisita.objects.filter(
            hora_entrada__date__gte=fecha_inicio,
            hora_entrada__date__lte=fecha_fin
        ).count()
        
        visitas_mensuales.append(visitas)
        registros_mensuales.append(registros)
    
    visitas_mensuales.reverse()
    registros_mensuales.reverse()
    
    # Análisis de comunicaciones de guardia
    
    # Predicciones
    prediccion_reportes = predecir_siguiente_valor(reportes_mensuales, 3)
    prediccion_visitas = predecir_siguiente_valor(visitas_mensuales, 3)
    
    # Detección de anomalías
    anomalias_reportes = detectar_anomalias(reportes_mensuales)
    anomalias_visitas = detectar_anomalias(visitas_mensuales)
    
    # Análisis de eficiencia operacional
    tiempo_resolucion_reportes = []
    reportes_resueltos = Reporte.objects.filter(
        estado='resuelto',
        updated_at__gte=timezone.now() - timedelta(days=90)
    )
    
    for reporte in reportes_resueltos:
        dias_resolucion = (reporte.updated_at.date() - reporte.created_at.date()).days
        tiempo_resolucion_reportes.append(dias_resolucion)
    
    # Métricas de eficiencia
    tiempo_promedio_resolucion = sum(tiempo_resolucion_reportes) / len(tiempo_resolucion_reportes) if tiempo_resolucion_reportes else 0
    
    # Score de eficiencia operacional (0-100)
    score_eficiencia = 100
    
    # Penalizar por reportes pendientes
    reportes_pendientes = Reporte.objects.filter(estado='pendiente').count()
    if reportes_pendientes > 10:
        score_eficiencia -= 20
    elif reportes_pendientes > 5:
        score_eficiencia -= 10
    
    # Penalizar por tiempo de resolución alto
    if tiempo_promedio_resolucion > 7:
        score_eficiencia -= 15
    elif tiempo_promedio_resolucion > 3:
        score_eficiencia -= 10
    
    # Penalizar por comunicaciones urgentes no atendidas
    if comunicaciones_pendientes > 0:
        score_eficiencia -= 20
    
    score_eficiencia = max(0, score_eficiencia)
    
    # Recomendaciones automáticas
    recomendaciones = []
    
    if reportes_pendientes > 5:
        recomendaciones.append(f"Atender {reportes_pendientes} reportes pendientes urgentemente")
    
    if tiempo_promedio_resolucion > 5:
        recomendaciones.append(f"Reducir tiempo de resolución promedio ({tiempo_promedio_resolucion:.1f} días)")
    
    if comunicaciones_urgentes > comunicaciones_pendientes:
        recomendaciones.append("Implementar sistema de notificaciones para comunicaciones urgentes")
    
    if not recomendaciones:
        recomendaciones.append("Operaciones funcionando eficientemente")
    
    return Response({
        "score_eficiencia_operacional": {
            "score": score_eficiencia,
            "nivel": "EXCELENTE" if score_eficiencia >= 80 else "BUENO" if score_eficiencia >= 60 else "REGULAR" if score_eficiencia >= 40 else "DEFICIENTE",
            "factores_evaluados": [
                "Reportes pendientes",
                "Tiempo de resolución",
                "Comunicaciones urgentes",
                "Actividad de guardia"
            ]
        },
        "reportes_mantenimiento": {
            "por_tipo": list(reportes_por_tipo),
            "tendencia_mensual": reportes_mensuales,
            "prediccion": prediccion_reportes,
            "anomalias": anomalias_reportes,
            "tiempo_promedio_resolucion": round(tiempo_promedio_resolucion, 1),
            "pendientes_totales": reportes_pendientes
        },
        "seguridad_accesos": {
            "visitas_mensuales": visitas_mensuales,
            "registros_mensuales": registros_mensuales,
            "prediccion_visitas": prediccion_visitas,
            "anomalias_visitas": anomalias_visitas,
            "comunicaciones_urgentes_mes": comunicaciones_urgentes,
            "comunicaciones_pendientes": comunicaciones_pendientes
        },
        "metricas_operacionales": {
            "eficiencia_resolucion": 100 - min(tiempo_promedio_resolucion * 10, 50),
            "tasa_reportes_resueltos": len([r for r in reportes_resueltos]) / len(tiempo_resolucion_reportes) * 100 if tiempo_resolucion_reportes else 0,
            "actividad_seguridad": sum(registros_mensuales[-3:]) / 3  # Promedio últimos 3 meses
        },
        "recomendaciones": recomendaciones,
        "alertas": {
            "reportes_criticos": reportes_pendientes > 10,
            "comunicaciones_urgentes": comunicaciones_pendientes > 0,
            "baja_eficiencia": score_eficiencia < 60
        }
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard_predicciones_ia(request):
    """
    Predicciones avanzadas usando machine learning
    """
    hoy = timezone.now().date()
    
    # Obtener datos históricos para entrenar modelos
    
    # 1. Predicción de ingresos
    ingresos_historicos = []
    for i in range(12):
        fecha = hoy.replace(day=1) - timedelta(days=30*i)
        ingresos = Pago.objects.filter(
            fecha_pago__year=fecha.year,
            fecha_pago__month=fecha.month,
            verificado=True
        ).aggregate(total=Sum('monto'))['total'] or 0
        ingresos_historicos.append(float(ingresos))
    
    ingresos_historicos.reverse()
    
    # 2. Predicción de reservas
    reservas_historicas = []
    for i in range(12):
        fecha = hoy.replace(day=1) - timedelta(days=30*i)
        reservas = ReservaAreaComun.objects.filter(
            fecha_reserva__year=fecha.year,
            fecha_reserva__month=fecha.month
        ).count()
        reservas_historicas.append(reservas)
    
    reservas_historicas.reverse()
    
    # 3. Predicción de morosidad
    morosidad_historica = []
    for i in range(6):
        fecha = hoy.replace(day=1) - timedelta(days=30*i)
        morosos = Propietario.objects.filter(
            expensas__fecha_vencimiento__year=fecha.year,
            expensas__fecha_vencimiento__month=fecha.month,
            expensas__pagado=False
        ).distinct().count()
        morosidad_historica.append(morosos)
    
    morosidad_historica.reverse()
    
    # Calcular predicciones
    predicciones_ingresos = predecir_siguiente_valor(ingresos_historicos, 6)
    predicciones_reservas = predecir_siguiente_valor(reservas_historicas, 6)
    predicciones_morosidad = predecir_siguiente_valor(morosidad_historica, 3)
    
    # Análisis de confianza de las predicciones
    _, _, r2_ingresos = calcular_tendencia_lineal(ingresos_historicos, len(ingresos_historicos))
    _, _, r2_reservas = calcular_tendencia_lineal(reservas_historicas, len(reservas_historicas))
    _, _, r2_morosidad = calcular_tendencia_lineal(morosidad_historica, len(morosidad_historica))
    
    # Calcular intervalos de confianza básicos
    def calcular_intervalo_confianza(valores, predicciones):
        if len(valores) < 3:
            return [(p, p) for p in predicciones]
        
        media = sum(valores) / len(valores)
        varianza = sum((x - media) ** 2 for x in valores) / len(valores)
        desviacion = math.sqrt(varianza)
        
        intervalos = []
        for pred in predicciones:
            margen = 1.96 * desviacion  # 95% confianza
            intervalos.append((max(0, pred - margen), pred + margen))
        
        return intervalos
    
    intervalos_ingresos = calcular_intervalo_confianza(ingresos_historicos, predicciones_ingresos)
    intervalos_reservas = calcular_intervalo_confianza(reservas_historicas, predicciones_reservas)
    
    # Análisis estacional avanzado
    estacionalidad_ingresos = calcular_estacionalidad(ingresos_historicos)
    estacionalidad_reservas = calcular_estacionalidad(reservas_historicas)
    
    # Predicciones de eventos especiales
    proximos_meses = []
    for i in range(6):
        fecha_futura = hoy.replace(day=1) + timedelta(days=30*i)
        proximos_meses.append({
            "mes": fecha_futura.strftime('%Y-%m'),
            "estacion": "Verano" if fecha_futura.month in [12, 1, 2] else
                       "Otoño" if fecha_futura.month in [3, 4, 5] else
                       "Invierno" if fecha_futura.month in [6, 7, 8] else "Primavera"
        })
    
    # Generar insights automáticos
    insights = []
    
    if r2_ingresos > 0.7:
        tendencia = "creciente" if predicciones_ingresos[-1] > ingresos_historicos[-1] else "decreciente"
        insights.append(f"Tendencia de ingresos {tendencia} con alta confianza (R²={r2_ingresos:.2f})")
    
    if estacionalidad_reservas["patron_detectado"]:
        mes_names = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
        mes_pico = mes_names[estacionalidad_reservas["mes_pico"]]
        insights.append(f"Patrón estacional detectado: pico en {mes_pico}")
    
    if predicciones_morosidad[-1] > morosidad_historica[-1] * 1.2:
        insights.append("⚠️ Alerta: Predicción de aumento significativo en morosidad")
    
    # Recomendaciones basadas en IA
    recomendaciones_ia = []
    
    if predicciones_ingresos[0] < ingresos_historicos[-1] * 0.9:
        recomendaciones_ia.append("Implementar estrategias para incrementar ingresos el próximo mes")
    
    if estacionalidad_reservas["patron_detectado"]:
        recomendaciones_ia.append(f"Preparar promociones especiales para {mes_names[estacionalidad_reservas['mes_valle']]}")
    
    if max(predicciones_morosidad) > max(morosidad_historica):
        recomendaciones_ia.append("Reforzar estrategias de cobranza preventiva")
    
    return Response({
        "predicciones_financieras": {
            "ingresos": {
                "historico": ingresos_historicos,
                "predicciones": predicciones_ingresos,
                "intervalos_confianza": intervalos_ingresos,
                "confianza": r2_ingresos,
                "estacionalidad": estacionalidad_ingresos
            },
            "morosidad": {
                "historico": morosidad_historica,
                "predicciones": predicciones_morosidad,
                "confianza": r2_morosidad
            }
        },
        "predicciones_operacionales": {
            "reservas": {
                "historico": reservas_historicas,
                "predicciones": predicciones_reservas,
                "intervalos_confianza": intervalos_reservas,
                "confianza": r2_reservas,
                "estacionalidad": estacionalidad_reservas
            }
        },
        "analisis_temporal": {
            "proximos_meses": proximos_meses,
            "factores_estacionales": {
                "verano": "Mayor actividad en áreas recreativas",
                "invierno": "Menor uso de espacios exteriores",
                "fines_año": "Posible aumento en gastos y morosidad"
            }
        },
        "insights_automaticos": insights,
        "recomendaciones_ia": recomendaciones_ia,
        "calidad_predicciones": {
            "ingresos": "Alta" if r2_ingresos > 0.7 else "Media" if r2_ingresos > 0.4 else "Baja",
            "reservas": "Alta" if r2_reservas > 0.7 else "Media" if r2_reservas > 0.4 else "Baja",
            "morosidad": "Alta" if r2_morosidad > 0.7 else "Media" if r2_morosidad > 0.4 else "Baja"
        },
        "algoritmos_utilizados": [
            "Regresión Lineal Simple",
            "Análisis de Estacionalidad",
            "Detección de Anomalías",
            "Intervalos de Confianza Estadísticos"
        ],
        "generado_en": timezone.now().isoformat()
    })