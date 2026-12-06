from decimal import Decimal

from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from inventario.models import MovimientoInventario, Producto
from usuarios.decorators import rol_requerido

from .models import DetalleOrdenCompra, OrdenCompra, Proveedor
from .validators import (
    MAX_TOTAL,
    validar_cambio_estatus,
    validar_orden,
    validar_proveedor,
)

# Estados de las órdenes
BORRADOR = "Borrador"
ENVIADA = "Enviada"
RECIBIDA = "Recibida"
CANCELADA = "Cancelada"

ESTATUS_VALIDOS = (
    BORRADOR,
    ENVIADA,
    RECIBIDA,
    CANCELADA,
)

# Transiciones permitidas
TRANSICIONES = {
    BORRADOR: {ENVIADA, CANCELADA},
    ENVIADA: {CANCELADA},
}


# -----------------------------------------
# UTILIDADES
# -----------------------------------------

def _prov_dict(p):
    return {
        "id_proveedor": p.pk,
        "nombre_proveedor": p.nombre_proveedor,
        "rfc": p.rfc,
        "nombre_contacto": p.nombre_contacto or "",
        "telefono": p.telefono or "",
        "correo": p.correo or "",
        "direccion": p.direccion or "",
        "estatus_proveedor": p.estatus_proveedor,
    }


def _orden_dict(o, con_detalle=False):
    datos = {
        "id_orden": o.pk,
        "folio_orden": o.folio_orden,
        "proveedor": {
            "id_proveedor": o.proveedor_id,
            "nombre_proveedor": o.proveedor.nombre_proveedor,
        },
        "estatus_orden": o.estatus_orden,
        "total_orden": str(o.total_orden),
        "observaciones": o.observaciones or "",
        "fecha_recepcion": (
            o.fecha_recepcion.isoformat()
            if o.fecha_recepcion else None
        ),
        "creada_por": o.usuario_crea.nombre_usuario,
        "fecha_alta": (
            timezone.localtime(o.fecha_alta).date().isoformat()
            if o.fecha_alta and timezone.is_aware(o.fecha_alta)
            else (o.fecha_alta.date().isoformat() if o.fecha_alta else None)
        ),
    }

    if con_detalle:
        datos["renglones"] = [
            {
                "id_detalle": r.pk,
                "id_producto": r.producto_id,
                "codigo_sku": r.producto.codigo_sku,
                "nombre_producto": r.producto.nombre_producto,
                "cantidad_solicitada": r.cantidad_solicitada,
                "costo_unitario": str(r.costo_unitario),
                "subtotal": str(r.costo_unitario * r.cantidad_solicitada),
            }
            for r in o.detalles.select_related("producto")
        ]

    return datos


def _ordenes():
    return OrdenCompra.objects.select_related("proveedor", "usuario_crea")


def _folio():
    prefijo = f"OC-{timezone.localdate():%Y%m%d}-"
    numero = OrdenCompra.objects.filter(folio_orden__startswith=prefijo).count() + 1
    return f"{prefijo}{numero:04d}"


def _no_encontrado(texto):
    return JsonResponse({"error": texto}, status=404)


# -----------------------------------------
# PROVEEDORES
# -----------------------------------------

@rol_requerido("gerente")
@require_GET
def proveedores_lista(request):
    """Activos por defecto; con ?inactivos=1 también los inactivos."""
    qs = Proveedor.objects.order_by("nombre_proveedor")
    if request.GET.get("inactivos") != "1":
        qs = qs.filter(estatus_proveedor=1)
    return JsonResponse({"proveedores": [_prov_dict(p) for p in qs]})


@rol_requerido("gerente")
@require_GET
def proveedor_detalle(request, id_proveedor):
    try:
        proveedor = Proveedor.objects.get(pk=id_proveedor)
        return JsonResponse({"proveedor": _prov_dict(proveedor)})
    except Proveedor.DoesNotExist:
        return _no_encontrado("Proveedor no encontrado.")


@rol_requerido("gerente")
@require_POST
def proveedor_crear(request):
    datos, errores = validar_proveedor(request.POST)
    if errores:
        return JsonResponse({"errores": errores}, status=400)
    if Proveedor.objects.filter(rfc=datos["rfc"]).exists():
        return JsonResponse(
            {"errores": {"rfc": "Ya existe un proveedor con ese RFC."}},
            status=409,
        )
    try:
        proveedor = Proveedor.objects.create(**datos)
    except IntegrityError:
        return JsonResponse({"error": "No se pudo guardar el proveedor."}, status=409)
    return JsonResponse({"proveedor": _prov_dict(proveedor)}, status=201)


@rol_requerido("gerente")
@require_POST
def proveedor_editar(request, id_proveedor):
    """Valida igual que el alta: hay que enviar todos los campos obligatorios.
    Para desactivar un proveedor se envía estatus_proveedor=0."""
    try:
        proveedor = Proveedor.objects.get(pk=id_proveedor)
    except Proveedor.DoesNotExist:
        return _no_encontrado("Proveedor no encontrado.")

    datos, errores = validar_proveedor(request.POST)
    if errores:
        return JsonResponse({"errores": errores}, status=400)

    if Proveedor.objects.filter(rfc=datos["rfc"]).exclude(pk=proveedor.pk).exists():
        return JsonResponse(
            {"errores": {"rfc": "Ya existe un proveedor con ese RFC."}},
            status=409,
        )

    for campo, valor in datos.items():
        setattr(proveedor, campo, valor)

    try:
        proveedor.save()
    except IntegrityError:
        return JsonResponse({"error": "No se pudo actualizar el proveedor."}, status=409)

    return JsonResponse({"proveedor": _prov_dict(proveedor)})


# -----------------------------------------
# ÓRDENES DE COMPRA
# -----------------------------------------

@rol_requerido("gerente")
@require_GET
def ordenes_lista(request):
    """Más recientes primero. Filtro opcional: ?estatus=Enviada"""
    qs = _ordenes().order_by("-id_orden")
    estatus = request.GET.get("estatus", "").strip().capitalize()
    if estatus in ESTATUS_VALIDOS:
        qs = qs.filter(estatus_orden=estatus)
    return JsonResponse({"ordenes": [_orden_dict(o) for o in qs[:200]]})


@rol_requerido("gerente")
@require_GET
def orden_detalle(request, id_orden):
    try:
        orden = _ordenes().get(pk=id_orden)
    except OrdenCompra.DoesNotExist:
        return _no_encontrado("Orden no encontrada.")
    return JsonResponse({"orden": _orden_dict(orden, con_detalle=True)})


@rol_requerido("gerente")
@require_POST
def orden_crear(request):
    # El validador devuelve tres valores.
    datos, renglones, errores = validar_orden(request.POST)

    if errores:
        return JsonResponse({"errores": errores}, status=400)

    proveedor = Proveedor.objects.filter(
        pk=datos["id_proveedor"],
        estatus_proveedor=1,
    ).first()

    if proveedor is None:
        return JsonResponse(
            {
                "errores": {
                    "id_proveedor": "El proveedor no existe o está inactivo."
                }
            },
            status=400,
        )

    ids_producto = [r["id_producto"] for r in renglones]

    productos = {
        producto.pk: producto
        for producto in Producto.objects.filter(
            pk__in=ids_producto,
            estatus_producto=True,
        )
    }

    productos_faltantes = [
        str(id_producto)
        for id_producto in ids_producto
        if id_producto not in productos
    ]

    if productos_faltantes:
        return JsonResponse(
            {
                "errores": {
                    "renglones": (
                        "Productos inexistentes o descontinuados: "
                        + ", ".join(productos_faltantes)
                    )
                }
            },
            status=400,
        )

    renglones_finales = []
    total = Decimal("0.00")

    for renglon in renglones:
        producto = productos[renglon["id_producto"]]
        costo = renglon["costo_unitario"]

        # Si no se proporciona costo, utilizar el costo del inventario.
        if costo is None:
            costo = producto.costo_unitario

        if costo is None or costo <= 0:
            return JsonResponse(
                {
                    "errores": {
                        "renglones": (
                            f"El producto {producto.pk} "
                            "no tiene un costo válido."
                        )
                    }
                },
                status=400,
            )

        cantidad = renglon["cantidad"]
        renglones_finales.append((producto, cantidad, costo))
        total += costo * cantidad

    if total > MAX_TOTAL:
        return JsonResponse(
            {
                "errores": {
                    "renglones": "El total de la orden es demasiado grande."
                }
            },
            status=400,
        )

    usuario_id = request.session.get("usuario_id")

    if not usuario_id:
        return JsonResponse(
            {"error": "No se encontró un usuario en la sesión."},
            status=401,
        )

    # Reintenta si el folio generado coincide con uno existente.
    for intento in range(5):
        try:
            with transaction.atomic():
                orden = OrdenCompra.objects.create(
                    folio_orden=_folio(),
                    proveedor=proveedor,
                    usuario_crea_id=usuario_id,
                    estatus_orden=BORRADOR,
                    total_orden=total,
                    observaciones=datos["observaciones"],
                )

                DetalleOrdenCompra.objects.bulk_create([
                    DetalleOrdenCompra(
                        orden=orden,
                        producto=producto,
                        cantidad_solicitada=cantidad,
                        costo_unitario=costo,
                    )
                    for producto, cantidad, costo in renglones_finales
                ])

            break

        except IntegrityError:
            if intento == 4:
                return JsonResponse(
                    {
                        "error": (
                            "No se pudo guardar la orden. "
                            "Verifica los datos e inténtalo nuevamente."
                        )
                    },
                    status=409,
                )

    orden = _ordenes().get(pk=orden.pk)

    return JsonResponse(
        {"orden": _orden_dict(orden, con_detalle=True)},
        status=201,
    )


@rol_requerido("gerente")
@require_POST
def orden_cambiar_estatus(request, id_orden):
    try:
        orden = OrdenCompra.objects.get(pk=id_orden)
    except OrdenCompra.DoesNotExist:
        return _no_encontrado("Orden no encontrada.")

    actual = orden.estatus_orden

    if actual in (RECIBIDA, CANCELADA):
        return JsonResponse(
            {
                "error": (
                    f"Una orden {actual} ya no se puede modificar."
                )
            },
            status=409,
        )

    # El validador necesita conocer el estado actual.
    nuevo, errores = validar_cambio_estatus(
        request.POST,
        actual,
    )

    if errores:
        return JsonResponse({"errores": errores}, status=409)

    if nuevo not in TRANSICIONES.get(actual, set()):
        return JsonResponse(
            {
                "error": (
                    f"No se puede cambiar una orden {actual} a {nuevo}."
                )
            },
            status=409,
        )

    # UPDATE condicionado para evitar cambios simultáneos.
    filas_actualizadas = OrdenCompra.objects.filter(
        pk=id_orden,
        estatus_orden=actual,
    ).update(estatus_orden=nuevo)

    if filas_actualizadas == 0:
        return JsonResponse(
            {
                "error": (
                    "La orden cambió mientras la editabas. "
                    "Recarga e inténtalo de nuevo."
                )
            },
            status=409,
        )

    orden = _ordenes().get(pk=id_orden)

    return JsonResponse(
        {"orden": _orden_dict(orden, con_detalle=True)},
        status=200,
    )


@rol_requerido("gerente")
@require_POST
def orden_recibir(request, id_orden):
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return JsonResponse(
            {"error": "No se encontró un usuario en la sesión."},
            status=401,
        )

    try:
        with transaction.atomic():
            try:
                orden = (
                    OrdenCompra.objects
                    .select_for_update()
                    .get(pk=id_orden)
                )
            except OrdenCompra.DoesNotExist:
                return _no_encontrado("Orden no encontrada.")

            if orden.estatus_orden == RECIBIDA:
                return JsonResponse(
                    {"error": "La orden ya fue recibida."},
                    status=409,
                )

            if orden.estatus_orden != ENVIADA:
                return JsonResponse(
                    {"error": "Solo se puede recibir una orden Enviada."},
                    status=409,
                )

            detalles = list(
                DetalleOrdenCompra.objects
                .filter(orden_id=id_orden)
                .order_by("id_detalle")
            )
            if not detalles:
                return JsonResponse(
                    {"error": "La orden no tiene productos registrados."},
                    status=409,
                )

            ids_producto = [detalle.producto_id for detalle in detalles]
            productos = {
                producto.pk: producto
                for producto in (
                    Producto.objects
                    .select_for_update()
                    .filter(pk__in=ids_producto)
                    .order_by("pk")
                )
            }

            faltantes = [
                str(id_producto)
                for id_producto in ids_producto
                if id_producto not in productos
            ]
            if faltantes:
                return JsonResponse(
                    {"error": f"No se encontraron los productos: {', '.join(faltantes)}"},
                    status=409,
                )

            movimientos = []
            ahora = timezone.now()

            for detalle in detalles:
                producto = productos[detalle.producto_id]
                producto.stock_actual += detalle.cantidad_solicitada
                producto.costo_unitario = detalle.costo_unitario
                producto.save(update_fields=["stock_actual", "costo_unitario"])

                movimientos.append(
                    MovimientoInventario(
                        producto=producto,
                        tipo_movimiento=MovimientoInventario.COMPRA,
                        cantidad=detalle.cantidad_solicitada,
                        precio_unitario=detalle.costo_unitario,
                        usuario_id=usuario_id,
                        orden_id=orden.id_orden,
                        observaciones=f"Recepción de orden {orden.folio_orden}",
                        fecha_alta=ahora,
                        fecha_modificacion=ahora,
                    )
                )

            MovimientoInventario.objects.bulk_create(movimientos)

            orden.estatus_orden = RECIBIDA
            orden.fecha_recepcion = ahora
            orden.save(update_fields=["estatus_orden", "fecha_recepcion"])

    except IntegrityError:
        return JsonResponse(
            {"error": "No se pudo completar la recepción. Se revirtieron los cambios."},
            status=409,
        )

    orden = _ordenes().get(pk=id_orden)
    return JsonResponse({"orden": _orden_dict(orden, con_detalle=True)}, status=200)


@rol_requerido("gerente")
@require_POST
def orden_editar(request, id_orden):
    """
    Reemplaza proveedor, observaciones y renglones de una orden en Borrador.
    Recibe los mismos campos que orden_crear.
    """
    datos, renglones, errores = validar_orden(request.POST)
    if errores:
        return JsonResponse({"errores": errores}, status=400)

    proveedor = Proveedor.objects.filter(pk=datos["id_proveedor"], estatus_proveedor=1).first()
    if proveedor is None:
        return JsonResponse({"errores": {"id_proveedor": "El proveedor no existe o está inactivo."}}, status=400)

    ids_producto = [r["id_producto"] for r in renglones]
    productos = {p.pk: p for p in Producto.objects.filter(pk__in=ids_producto, estatus_producto=True)}
    faltantes = [str(i) for i in ids_producto if i not in productos]
    if faltantes:
        return JsonResponse(
            {"errores": {"renglones": "Productos inexistentes o descontinuados: " + ", ".join(faltantes)}},
            status=400,
        )

    finales, total = [], Decimal("0.00")
    for renglon in renglones:
        producto = productos[renglon["id_producto"]]
        costo = renglon["costo_unitario"] if renglon["costo_unitario"] is not None else producto.costo_unitario
        if costo is None or costo <= 0:
            return JsonResponse(
                {"errores": {"renglones": f"El producto {producto.pk} no tiene un costo válido."}}, status=400
            )
        finales.append((producto, renglon["cantidad"], costo))
        total += costo * renglon["cantidad"]
    if total > MAX_TOTAL:
        return JsonResponse({"errores": {"renglones": "El total de la orden es demasiado grande."}}, status=400)

    with transaction.atomic():
        orden = OrdenCompra.objects.select_for_update().filter(pk=id_orden).first()
        if orden is None:
            return _no_encontrado("Orden no encontrada.")
        if orden.estatus_orden != BORRADOR:
            return JsonResponse({"error": "Solo se puede editar una orden en Borrador."}, status=409)
        orden.proveedor = proveedor
        orden.observaciones = datos["observaciones"]
        orden.total_orden = total
        orden.save(update_fields=["proveedor", "observaciones", "total_orden"])
        orden.detalles.all().delete()
        DetalleOrdenCompra.objects.bulk_create([
            DetalleOrdenCompra(orden=orden, producto=p, cantidad_solicitada=cant, costo_unitario=costo)
            for p, cant, costo in finales
        ])

    return JsonResponse({"orden": _orden_dict(_ordenes().get(pk=id_orden), con_detalle=True)})
