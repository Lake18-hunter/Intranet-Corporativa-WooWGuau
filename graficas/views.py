from django.shortcuts import render
from datetime import datetime, time, timedelta

from django.db.models import F, Sum
from django.db.models import Count, ExpressionWrapper, DecimalField
from django.db.models import Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from inventario.models import MovimientoInventario, Producto

from usuarios.decorators import rol_requerido


@rol_requerido("admin")
def dashboard_admin(request):
    hoy = timezone.localdate()
    fecha_inicio = hoy - timedelta(days=29)

    desde = timezone.make_aware(
        datetime.combine(fecha_inicio, time.min)
    )

    hasta = timezone.make_aware(
        datetime.combine(hoy + timedelta(days=1), time.min)
    )

    # Ventas de los últimos 30 días
    ventas = MovimientoInventario.objects.filter(
        tipo_movimiento=MovimientoInventario.VENTA,
        fecha_alta__gte=desde,
        fecha_alta__lt=hasta
    )
    # Ingresos de las últimas 4 semanas
            # Ingresos de las últimas 4 semanas
    fecha_inicio_grafica = hoy - timedelta(days=27)

    semanas_labels = []
    semanas_data = []

    for numero in range(4):
        inicio_semana = fecha_inicio_grafica + timedelta(days=numero * 7)
        fin_semana = inicio_semana + timedelta(days=7)

        desde_semana = timezone.make_aware(
            datetime.combine(inicio_semana, time.min)
        )

        hasta_semana = timezone.make_aware(
            datetime.combine(fin_semana, time.min)
        )

        ingresos_semana = ventas.filter(
            fecha_alta__gte=desde_semana,
            fecha_alta__lt=hasta_semana,
            precio_unitario__isnull=False
        ).aggregate(
            total=Sum(
                ExpressionWrapper(
                    F("cantidad") * F("precio_unitario"),
                    output_field=DecimalField(
                        max_digits=12,
                        decimal_places=2
                    )
                )
            )
        )["total"] or 0

        semanas_labels.append(f"Semana {numero + 1}")
        semanas_data.append(float(ingresos_semana))

    # Ingresos acumulados
    ventas_con_precio = ventas.filter(
        precio_unitario__isnull=False
    )

    total_ingresos = ventas_con_precio.aggregate(
        total=Sum(
            ExpressionWrapper(
                F("cantidad") * F("precio_unitario"),
                output_field=DecimalField(
                    max_digits=12,
                    decimal_places=2
                )
            )
        )
    )["total"] or 0

    # Demanda por especie
    ventas_especie = (
        ventas.values("producto__especie__nombre_especie")
        .annotate(total=Sum("cantidad"))
        .order_by("-total")
    )

    especies_labels = [
        item["producto__especie__nombre_especie"]
        for item in ventas_especie
    ]

    especies_data = [
        item["total"] for item in ventas_especie
    ]

    total_piezas = sum(especies_data)

    especie_mayor_demanda = (
        especies_labels[0] if especies_labels else "Sin registros"
    )

    porcentaje_especie = (
        round(especies_data[0] * 100 / total_piezas)
        if total_piezas else 0
    )

    # Total de operaciones
    total_operaciones = ventas.count()

    # Operaciones realizadas por empleado
    operaciones_empleado = (
        ventas.filter(usuario__rol__nombre_rol__iexact="Empleado")
        .values("usuario__nombre_usuario")
        .annotate(total=Count("id_movimiento"))
        .order_by("-total")
    )
    empleado_mas_operaciones = (
    operaciones_empleado[0]["usuario__nombre_usuario"]
    if operaciones_empleado else "Sin registros"
    )

    cantidad_operaciones_empleado = (
    operaciones_empleado[0]["total"]
    if operaciones_empleado else 0
)

    empleados_labels = [
        item["usuario__nombre_usuario"]
        for item in operaciones_empleado
    ]

    empleados_data = [
        item["total"] for item in operaciones_empleado
    ]

    # Últimas 10 ventas
    ultimas_ventas = (
        ventas.select_related(
            "producto",
            "producto__especie",
            "usuario"
        )
        .annotate(
            total_venta=ExpressionWrapper(
                F("cantidad") * F("precio_unitario"),
                output_field=DecimalField(
                    max_digits=12,
                    decimal_places=2
                )
            )
        )
        .order_by("-fecha_alta")[:10]
    )

    return render(
        request,
        "graficas/dashboard_graficas_admin.html",
        {
            "nombre": request.session.get("nombre_usuario"),
            "total_ingresos": total_ingresos,
            "semanas_labels": semanas_labels,
            "semanas_data": semanas_data,
            "especie_mayor_demanda": especie_mayor_demanda,
            "porcentaje_especie": porcentaje_especie,
            "total_operaciones": total_operaciones,
            "especies_labels": especies_labels,
            "especies_data": especies_data,
            "empleados_labels": empleados_labels,
            "empleados_data": empleados_data,
            "empleado_mas_operaciones": empleado_mas_operaciones,
            "cantidad_operaciones_empleado": cantidad_operaciones_empleado,
            "ultimas_ventas": ultimas_ventas,
        }
    )


@rol_requerido("gerente")
def dashboard_gerente(request):
    hoy = timezone.localdate()
    fecha_inicio = hoy - timedelta(days=29)
    desde = timezone.make_aware(
    datetime.combine(fecha_inicio, time.min)
    )

    hasta = timezone.make_aware(
    datetime.combine(hoy + timedelta(days=1), time.min)
    )

    # Productos activos con existencias y fecha de caducidad
    productos = Producto.objects.filter(
        estatus_producto=True,
        stock_actual__gt=0,
        fecha_caducidad__isnull=False
    ).order_by("fecha_caducidad")

    productos_optimos = 0
    productos_por_vencer = 0
    productos_riesgo = 0
    productos_caducidad = []

    for producto in productos:
        dias_restantes = (producto.fecha_caducidad - hoy).days

        if dias_restantes > 60:
            estado = "Óptimo"
            productos_optimos += 1
        elif dias_restantes >= 15:
            estado = "Por vencer"
            productos_por_vencer += 1
        else:
            estado = "Riesgo"
            productos_riesgo += 1

        productos_caducidad.append({
            "nombre": producto.nombre_producto,
            "sku": producto.codigo_sku,
            "stock": producto.stock_actual,
            "fecha_caducidad": producto.fecha_caducidad,
            "dias_restantes": dias_restantes,
            "estado": estado,
            "especie": producto.especie.nombre_especie,
        })

            # Productos que alcanzaron o bajaron su stock mínimo
    productos_stock_bajo = list(
        Producto.objects.filter(
            estatus_producto=True,
            stock_actual__lte=F("stock_minimo")
        )
        .order_by("stock_actual")
        .values("nombre_producto", "stock_actual")
    )

    alertas_stock = len(productos_stock_bajo)

    nombres_stock_bajo = [
        producto["nombre_producto"] for producto in productos_stock_bajo
    ]

    cantidades_stock_bajo = [
        producto["stock_actual"] for producto in productos_stock_bajo
    ]

    # Productos que requieren prioridad por su fecha de caducidad
    productos_prioritarios = [
        producto for producto in productos_caducidad
        if producto["estado"] != "Óptimo"
    ]

    # Cinco productos más vendidos durante los últimos 30 días
    ventas = (
    MovimientoInventario.objects.filter(
        tipo_movimiento=MovimientoInventario.VENTA,
        fecha_alta__gte=desde,
        fecha_alta__lt=hasta
    )
        .values("producto__nombre_producto")
        .annotate(total_vendido=Sum("cantidad"))
        .order_by("-total_vendido")[:5]
    )

    top_productos_labels = [
        venta["producto__nombre_producto"] for venta in ventas
    ]

    top_productos_data = [
        venta["total_vendido"] for venta in ventas
    ]

    return render(
        request,
        "graficas/dashboard_graficas_gerente.html",
        {
            "nombre": request.session.get("nombre_usuario"),
            "productos_optimos": productos_optimos,
            "productos_por_vencer": productos_por_vencer,
            "productos_riesgo": productos_riesgo,
            "alertas_stock": alertas_stock,
            "productos_caducidad": productos_caducidad,
            "top_productos_labels": top_productos_labels,
            "top_productos_data": top_productos_data,
            "nombres_stock_bajo": nombres_stock_bajo,
            "cantidades_stock_bajo": cantidades_stock_bajo,
            "productos_prioritarios": productos_prioritarios,
        }
    )