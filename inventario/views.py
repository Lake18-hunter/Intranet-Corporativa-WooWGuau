import logging
import hashlib
import json
import re

from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from datetime import date
from decimal import Decimal
from usuarios.decorators import rol_requerido
from .validators import validar_operacion, validar_salida

from .models import (
    CategoriaProducto,
    CorteCaja,
    MarcaComercial,
    MovimientoInventario,
    Producto,
    TipoEspecie,
)


logger = logging.getLogger(__name__)


def _a_dict(p):
    return {
        "id_producto": p.pk,
        "codigo_sku": p.codigo_sku,
        "nombre_producto": p.nombre_producto,
        "descripcion_producto": p.descripcion_producto or "",
        "precio_publico": str(p.precio_publico),
        "stock_actual": p.stock_actual,
        "stock_minimo": p.stock_minimo,
        "especie": p.especie.nombre_especie,
        "categoria": p.categoria.nombre_categoria,
        "marca": p.marca.nombre_marca,
    }

def _productos():
    return Producto.objects.select_related("especie", "categoria", "marca")


@rol_requerido("empleado")
@require_GET
def productos_lista(request):
    """Lista productos activos. Filtros opcionales: ?especie=, ?categoria=, ?q="""
    qs = _productos().filter(estatus_producto=True)
    especie = request.GET.get("especie", "").strip()[:50]
    categoria = request.GET.get("categoria", "").strip()[:50]
    q = request.GET.get("q", "").strip()[:100]
    if especie:
        qs = qs.filter(especie__nombre_especie__iexact=especie)
    if categoria:
        qs = qs.filter(categoria__nombre_categoria__iexact=categoria)
    if q:
        qs = qs.filter(Q(nombre_producto__icontains=q) | Q(codigo_sku__icontains=q)
                       | Q(marca__nombre_marca__icontains=q))
    qs = qs.order_by("categoria__nombre_categoria", "nombre_producto")
    return JsonResponse({"productos": [_a_dict(p) for p in qs]})


@rol_requerido("empleado")
@require_GET
def catalogos(request):
    """Especies, categorías y marcas, para construir los filtros del panel."""
    return JsonResponse({
        "especies": [{"id": e.pk, "nombre": e.nombre_especie}
                     for e in TipoEspecie.objects.order_by("nombre_especie")],
        "categorias": [{"id": c.pk, "nombre": c.nombre_categoria}
                       for c in CategoriaProducto.objects.order_by("nombre_categoria")],
        "marcas": [{"id": m.pk, "nombre": m.nombre_marca}
                   for m in MarcaComercial.objects.order_by("nombre_marca")],
    })


@rol_requerido("empleado")
@require_POST
def producto_stock(request, id_producto):
    """
    Resta stock manualmente.
    La suma manual ya no está disponible:
    las existencias aumentan mediante órdenes de compra recibidas.
    """

    datos, errores = validar_operacion(request.POST)

    if errores:
        return JsonResponse(
            {"errores": errores},
            status=400
        )

    cantidad = datos["cantidad"]

    activos = Producto.objects.filter(
        pk=id_producto,
        estatus_producto=True
    )

    try:
        # UPDATE atómico: solamente resta si hay existencias suficientes.
        filas = (
            activos
            .filter(stock_actual__gte=cantidad)
            .update(stock_actual=F("stock_actual") - cantidad)
        )

    except IntegrityError:
        return JsonResponse(
            {
                "error": (
                    "La base de datos rechazó la operación "
                    "(stock no válido)."
                )
            },
            status=409
        )

    if filas == 0:
        try:
            producto = Producto.objects.get(pk=id_producto)

        except Producto.DoesNotExist:
            return JsonResponse(
                {"error": "Producto no encontrado."},
                status=404
            )

        if not producto.estatus_producto:
            return JsonResponse(
                {"error": "El producto está descontinuado."},
                status=409
            )

        return JsonResponse(
            {
                "error": (
                    f"Stock insuficiente. "
                    f"Disponible: {producto.stock_actual}."
                )
            },
            status=409
        )

    producto = _productos().get(pk=id_producto)

    logger.info(
        "Stock restar: producto=%s cantidad=%s usuario=%s nuevo_stock=%s",
        id_producto,
        cantidad,
        request.session.get("usuario_id"),
        producto.stock_actual
    )

    return JsonResponse({
        "mensaje": "Stock actualizado.",
        "producto": _a_dict(producto)
    })

@rol_requerido("empleado", "gerente")
@require_GET
def stock_resumen(request):
    """
    Consulta ligera del stock de productos activos.

    ?version=<hash>: devuelve solamente sin_cambios
    cuando el inventario no ha cambiado.

    ?ids=1,2,3: limita la consulta a determinados productos.
    """

    qs = Producto.objects.filter(estatus_producto=True)

    ids_txt = request.GET.get("ids", "").strip()

    if ids_txt:
        if not re.fullmatch(r"[0-9]+(,[0-9]+){0,199}", ids_txt):
            return JsonResponse(
                {
                    "error": (
                        "El parámetro ids debe ser una lista "
                        "de números separados por comas."
                    )
                },
                status=400
            )

        qs = qs.filter(
            pk__in=[int(i) for i in ids_txt.split(",")]
        )

    filas = list(
        qs.order_by("pk").values_list(
            "pk",
            "stock_actual",
            "stock_minimo"
        )
    )

    version = hashlib.sha256(
        json.dumps(filas).encode()
    ).hexdigest()[:16]

    if request.GET.get("version") == version:
        respuesta = JsonResponse({
            "sin_cambios": True,
            "version": version
        })

    else:
        respuesta = JsonResponse({
            "version": version,
            "productos": [
                {
                    "id_producto": i,
                    "stock_actual": s,
                    "stock_minimo": m
                }
                for i, s, m in filas
            ]
        })

    respuesta["Cache-Control"] = "no-store"

    return respuesta

@rol_requerido("empleado")
@require_POST
def producto_salida(request, id_producto):
    """
    Registra una salida de mercancía.

    Descuenta el stock y registra el movimiento
    dentro de una misma transacción.
    """

    datos, errores = validar_salida(request.POST)

    if errores:
        return JsonResponse(
            {"errores": errores},
            status=400
        )

    cantidad = datos["cantidad"]
    tipo = datos["tipo_movimiento"]

    usuario_id = request.session.get("usuario_id")

    try:
        with transaction.atomic():

            # Bloquear el producto para evitar modificaciones
            # simultáneas que produzcan stock negativo.
            producto = (
                Producto.objects
                .select_for_update()
                .filter(pk=id_producto)
                .first()
            )

            if producto is None:
                return JsonResponse(
                    {"error": "Producto no encontrado."},
                    status=404
                )

            if not producto.estatus_producto:
                return JsonResponse(
                    {"error": "El producto está descontinuado."},
                    status=409
                )

            # Comprobar existencias.
            if producto.stock_actual < cantidad:
                return JsonResponse(
                    {
                        "error": (
                            f"Stock insuficiente. "
                            f"Disponible: {producto.stock_actual}."
                        )
                    },
                    status=409
                )
            fecha_operacion = timezone.localdate()
            corte_dia, _ = CorteCaja.objects.get_or_create(
            fecha_corte=fecha_operacion
                )
            corte_dia = (
    CorteCaja.objects
    .select_for_update()
    .get(pk=corte_dia.pk)
)
            if corte_dia.estatus_corte == CorteCaja.REVISADO:
                return JsonResponse(

        {
            "error": (
                "El corte de caja de hoy ya fue revisado. "
                "No se pueden registrar más salidas."
            )
        },
        status=409
    )

            # Descuento atómico de existencias.
            filas = (
                Producto.objects
                .filter(
                    pk=id_producto,
                    estatus_producto=True,
                    stock_actual__gte=cantidad
                )
                .update(
                    stock_actual=F("stock_actual") - cantidad
                )
            )

            if filas != 1:
                raise IntegrityError(
                    "No se pudo actualizar el stock."
                )

            # Las ventas utilizan el precio público vigente.
            # Merma y uso interno no representan una venta.
            precio = (
                producto.precio_publico
                if tipo == MovimientoInventario.VENTA
                else None
            )

            # Registrar el movimiento.
            movimiento = MovimientoInventario.objects.create(
                producto_id=id_producto,
                tipo_movimiento=tipo,
                cantidad=cantidad,
                precio_unitario=precio,
                usuario_id=usuario_id,
                observaciones=datos["observaciones"],
                fecha_alta=timezone.now(),
                fecha_modificacion=timezone.now()
            )

    except IntegrityError:
        return JsonResponse(
            {
                "error": (
                    "No se pudo registrar la salida. "
                    "La operación fue cancelada."
                )
            },
            status=409
        )

    # Consultar el stock actualizado.
    producto = _productos().get(pk=id_producto)

    logger.info(
        "Salida inventario: producto=%s tipo=%s cantidad=%s "
        "usuario=%s nuevo_stock=%s movimiento=%s",
        id_producto,
        tipo,
        cantidad,
        usuario_id,
        producto.stock_actual,
        movimiento.pk
    )

    return JsonResponse(
        {
            "mensaje": "Salida registrada correctamente.",
            "movimiento": {
                "id_movimiento": movimiento.pk,
                "tipo_movimiento": movimiento.tipo_movimiento,
                "cantidad": movimiento.cantidad,
                "precio_unitario": (
                    str(movimiento.precio_unitario)
                    if movimiento.precio_unitario is not None
                    else None
                ),
                "observaciones": movimiento.observaciones or ""
            },
            "producto": _a_dict(producto)
        },
        status=201
    )
# -----------------------------------------
# CONSULTAR CORTE DIARIO
# -----------------------------------------

@rol_requerido("empleado", "gerente")
@require_GET
def corte_diario(request):
    """
    Consulta el resumen de movimientos de una fecha.

    Si no se proporciona fecha, utiliza el día actual.
    Los cortes pendientes actualizan sus totales.
    Los cortes revisados conservan sus valores.
    """

    fecha_txt = request.GET.get("fecha", "").strip()

    if not fecha_txt:
        fecha_corte = timezone.localdate()
    else:
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha_txt):
                raise ValueError

            fecha_corte = date.fromisoformat(fecha_txt)

        except ValueError:
            return JsonResponse(
                {
                    "error": "La fecha debe tener el formato AAAA-MM-DD."
                },
                status=400
            )

    # Obtener los movimientos de salida de la fecha.
    movimientos = (
        MovimientoInventario.objects
        .filter(
            fecha_alta__date=fecha_corte,
            tipo_movimiento__in=[
                MovimientoInventario.VENTA,
                MovimientoInventario.MERMA,
                MovimientoInventario.USO_INTERNO
            ]
        )
        .order_by("producto__nombre_producto")
        .values(
            "producto_id",
            "producto__nombre_producto",
            "producto__codigo_sku",
            "tipo_movimiento",
            "cantidad",
            "precio_unitario"
        )
    )

    total_ventas = Decimal("0.00")
    piezas_vendidas = 0
    piezas_merma = 0
    piezas_uso_interno = 0

    productos = {}

    for movimiento in movimientos:

        producto_id = movimiento["producto_id"]
        tipo = movimiento["tipo_movimiento"]
        cantidad = movimiento["cantidad"]

        # Crear el registro de resumen del producto si no existe.
        if producto_id not in productos:
            productos[producto_id] = {
                "id_producto": producto_id,
                "codigo_sku": movimiento["producto__codigo_sku"],
                "nombre_producto": movimiento["producto__nombre_producto"],
                "piezas_vendidas": 0,
                "piezas_merma": 0,
                "piezas_uso_interno": 0,
                "total_ventas": Decimal("0.00")
            }

        resumen = productos[producto_id]

        if tipo == MovimientoInventario.VENTA:

            piezas_vendidas += cantidad
            resumen["piezas_vendidas"] += cantidad

            precio = (
                movimiento["precio_unitario"]
                or Decimal("0.00")
            )

            importe = precio * cantidad

            total_ventas += importe
            resumen["total_ventas"] += importe

        elif tipo == MovimientoInventario.MERMA:

            piezas_merma += cantidad
            resumen["piezas_merma"] += cantidad

        elif tipo == MovimientoInventario.USO_INTERNO:

            piezas_uso_interno += cantidad
            resumen["piezas_uso_interno"] += cantidad

    # Crear o actualizar el corte pendiente.
    with transaction.atomic():

        corte, creado = CorteCaja.objects.get_or_create(
            fecha_corte=fecha_corte,
            defaults={
                "total_ventas": total_ventas,
                "total_piezas_vendidas": piezas_vendidas,
                "total_piezas_merma": piezas_merma,
                "total_piezas_uso_interno": piezas_uso_interno,
                "estatus_corte": CorteCaja.PENDIENTE
            }
        )

        corte = (
            CorteCaja.objects
            .select_for_update()
            .get(pk=corte.pk)
        )

        # Un corte revisado no debe modificarse automáticamente.
        if corte.estatus_corte == CorteCaja.PENDIENTE:

            corte.total_ventas = total_ventas
            corte.total_piezas_vendidas = piezas_vendidas
            corte.total_piezas_merma = piezas_merma
            corte.total_piezas_uso_interno = piezas_uso_interno

            corte.save(
                update_fields=[
                    "total_ventas",
                    "total_piezas_vendidas",
                    "total_piezas_merma",
                    "total_piezas_uso_interno",
                    "estatus_corte",
                    "usuario_revisa",
                    "fecha_revision",
                    "observaciones"
                ]
            )

    return JsonResponse({
        "corte": {
            "id_corte": corte.pk,
            "fecha_corte": corte.fecha_corte.isoformat(),
            "total_ventas": str(corte.total_ventas),
            "total_piezas_vendidas": corte.total_piezas_vendidas,
            "total_piezas_merma": corte.total_piezas_merma,
            "total_piezas_uso_interno": corte.total_piezas_uso_interno,
            "estatus_corte": corte.estatus_corte,
            "id_usuario_revisa": corte.usuario_revisa_id,
            "fecha_revision": (
                corte.fecha_revision.isoformat()
                if corte.fecha_revision else None
            ),
            "observaciones": corte.observaciones or ""
        },
        "productos": [
            {
                **p,
                "total_ventas": str(p["total_ventas"])
            }
            for p in productos.values()
        ]
    })


# -----------------------------------------
# MARCAR CORTE COMO REVISADO
# -----------------------------------------

@rol_requerido("gerente")
@require_POST
def corte_revisar(request, id_corte):
    """
    Permite al gerente marcar un corte como revisado.
    Registra quién lo revisó y la fecha de revisión.
    """

    observaciones = str(
        request.POST.get("observaciones", "")
    ).strip()

    if len(observaciones) > 5000:
        return JsonResponse(
            {
                "errores": {
                    "observaciones": (
                        "Las observaciones no pueden superar "
                        "5000 caracteres."
                    )
                }
            },
            status=400
        )

    with transaction.atomic():

        corte = (
            CorteCaja.objects
            .select_for_update()
            .filter(pk=id_corte)
            .first()
        )

        if corte is None:
            return JsonResponse(
                {"error": "Corte de caja no encontrado."},
                status=404
            )

        if corte.estatus_corte == CorteCaja.REVISADO:
            return JsonResponse(
                {"error": "El corte ya fue revisado."},
                status=409
            )

        # Recalcular los totales antes de cerrar el corte.
        movimientos = MovimientoInventario.objects.filter(
            fecha_alta__date=corte.fecha_corte,
            tipo_movimiento__in=[
                MovimientoInventario.VENTA,
                MovimientoInventario.MERMA,
                MovimientoInventario.USO_INTERNO
            ]
        ).values_list(
            "tipo_movimiento",
            "cantidad",
            "precio_unitario"
        )

        total_ventas = Decimal("0.00")
        piezas_vendidas = 0
        piezas_merma = 0
        piezas_uso_interno = 0

        for tipo, cantidad, precio in movimientos:

            if tipo == MovimientoInventario.VENTA:
                piezas_vendidas += cantidad
                total_ventas += (
                    precio or Decimal("0.00")
                ) * cantidad

            elif tipo == MovimientoInventario.MERMA:
                piezas_merma += cantidad

            elif tipo == MovimientoInventario.USO_INTERNO:
                piezas_uso_interno += cantidad

        corte.total_ventas = total_ventas
        corte.total_piezas_vendidas = piezas_vendidas
        corte.total_piezas_merma = piezas_merma
        corte.total_piezas_uso_interno = piezas_uso_interno

        corte.estatus_corte = CorteCaja.REVISADO
        corte.usuario_revisa_id = request.session.get("usuario_id")
        corte.fecha_revision = timezone.now()

        if observaciones:
            corte.observaciones = observaciones

        corte.save(
            update_fields=[
                "total_ventas",
                "total_piezas_vendidas",
                "total_piezas_merma",
                "total_piezas_uso_interno",
                "estatus_corte",
                "usuario_revisa",
                "fecha_revision",
                "observaciones"
            ]
        )

    return JsonResponse({
        "mensaje": "Corte marcado como revisado.",
        "corte": {
            "id_corte": corte.pk,
            "fecha_corte": corte.fecha_corte.isoformat(),
            "estatus_corte": corte.estatus_corte,
            "id_usuario_revisa": corte.usuario_revisa_id,
            "fecha_revision": corte.fecha_revision.isoformat(),
            "observaciones": corte.observaciones or ""
        }
    })
