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
        "costo_unitario": str(p.costo_unitario),
        "especie": p.especie.nombre_especie,
        "categoria": p.categoria.nombre_categoria,
        "marca": p.marca.nombre_marca,
    }

def _productos():
    return Producto.objects.select_related("especie", "categoria", "marca")


@rol_requerido("empleado", "gerente")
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


@rol_requerido("empleado", "gerente")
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



# -----------------------------------------
# GERENTE: PRECIOS, MÍNIMO Y AJUSTE DE STOCK
# -----------------------------------------

def _decimal(valor, maximo=Decimal("99999999.99")):
    texto = str(valor or "").strip()
    if not re.fullmatch(r"[0-9]{1,8}(\.[0-9]{1,2})?", texto):
        return None
    numero = Decimal(texto)
    return numero if numero <= maximo else None


@rol_requerido("gerente")
@require_POST
def producto_precios(request, id_producto):
    """Actualiza costo unitario, precio público y stock mínimo."""
    errores = {}
    costo = _decimal(request.POST.get("costo_unitario"))
    precio = _decimal(request.POST.get("precio_publico"))
    minimo_txt = str(request.POST.get("stock_minimo", "")).strip()

    if costo is None:
        errores["costo_unitario"] = "El costo debe ser un número con hasta 2 decimales."
    if precio is None or precio <= 0:
        errores["precio_publico"] = "El precio público debe ser mayor que 0 (hasta 2 decimales)."
    if not re.fullmatch(r"[0-9]{1,5}", minimo_txt):
        errores["stock_minimo"] = "El stock mínimo debe ser un entero entre 0 y 99999."
    if not errores and precio < costo:
        errores["precio_publico"] = "El precio público no puede ser menor que el costo."
    if errores:
        return JsonResponse({"errores": errores}, status=400)

    filas = Producto.objects.filter(pk=id_producto, estatus_producto=True).update(
        costo_unitario=costo, precio_publico=precio, stock_minimo=int(minimo_txt)
    )
    if not filas:
        return JsonResponse({"error": "Producto no encontrado o descontinuado."}, status=404)
    return JsonResponse({"producto": _a_dict(_productos().get(pk=id_producto))})


@rol_requerido("gerente")
@require_POST
def producto_ajuste(request, id_producto):
    """
    Ajusta el stock al conteo físico y deja el movimiento en el historial:
    - Si baja: movimiento Merma.
    - Si sube: movimiento Compra sin orden (al costo actual).
    La tabla movimientos_inventario no tiene un tipo "Ajuste", por eso se usa
    la observación "Ajuste por conteo físico: <motivo>".
    """
    nuevo_txt = str(request.POST.get("stock_nuevo", "")).strip()
    motivo = re.sub(r"\s+", " ", str(request.POST.get("motivo", ""))).strip()
    errores = {}
    if not re.fullmatch(r"[0-9]{1,6}", nuevo_txt):
        errores["stock_nuevo"] = "El stock debe ser un entero mayor o igual a 0."
    if len(motivo) < 5:
        errores["motivo"] = "Explica el motivo del ajuste (mínimo 5 caracteres)."
    elif len(motivo) > 200 or "<" in motivo or ">" in motivo:
        errores["motivo"] = "El motivo no es válido (máximo 200 caracteres, sin < ni >)."
    if errores:
        return JsonResponse({"errores": errores}, status=400)

    nuevo = int(nuevo_txt)
    with transaction.atomic():
        producto = Producto.objects.select_for_update().filter(pk=id_producto, estatus_producto=True).first()
        if producto is None:
            return JsonResponse({"error": "Producto no encontrado o descontinuado."}, status=404)
        diferencia = nuevo - producto.stock_actual
        if diferencia == 0:
            return JsonResponse({"error": "El stock nuevo es igual al actual."}, status=409)

        ahora = timezone.now()
        MovimientoInventario.objects.create(
            producto=producto,
            tipo_movimiento=(MovimientoInventario.COMPRA if diferencia > 0 else MovimientoInventario.MERMA),
            cantidad=abs(diferencia),
            precio_unitario=producto.costo_unitario,
            usuario_id=request.session["usuario_id"],
            observaciones=f"Ajuste por conteo físico: {motivo}"[:255],
            fecha_alta=ahora,
            fecha_modificacion=ahora,
        )
        producto.stock_actual = nuevo
        producto.save(update_fields=["stock_actual"])

    return JsonResponse({"producto": _a_dict(_productos().get(pk=id_producto))})


@rol_requerido("gerente")
@require_GET
def cortes_lista(request):
    """Últimos 30 cortes de caja."""
    qs = CorteCaja.objects.select_related("usuario_revisa").order_by("-fecha_corte")[:30]
    return JsonResponse({
        "cortes": [
            {
                "id_corte": c.pk,
                "fecha_corte": c.fecha_corte.isoformat(),
                "total_ventas": str(c.total_ventas),
                "total_piezas_vendidas": c.total_piezas_vendidas,
                "estatus_corte": c.estatus_corte,
                "revisado_por": c.usuario_revisa.nombre_usuario if c.usuario_revisa else "",
                "observaciones": c.observaciones or "",
            }
            for c in qs
        ]
    })



# -----------------------------------------
# GERENTE: ALTA DE PRODUCTOS
# -----------------------------------------

@rol_requerido("gerente")
@require_POST
def producto_crear(request):
    """
    Da de alta un producto nuevo (por ejemplo, uno que ofrece un proveedor).
    Empieza con stock 0: las existencias entran al recibir una orden de compra.
    La marca puede elegirse (id_marca) o escribirse (nueva_marca) y se crea si no existe.
    """
    d = request.POST
    errores = {}

    sku = re.sub(r"\s+", "", str(d.get("codigo_sku", ""))).upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{1,29}", sku):
        errores["codigo_sku"] = "El SKU debe tener de 2 a 30 caracteres: letras, números y guiones (ej. ALI-010)."
    elif Producto.objects.filter(codigo_sku=sku).exists():
        errores["codigo_sku"] = "Ya existe un producto con ese SKU."

    nombre = re.sub(r"\s+", " ", str(d.get("nombre_producto", ""))).strip()
    if len(nombre) < 2 or len(nombre) > 100 or "<" in nombre or ">" in nombre:
        errores["nombre_producto"] = "El nombre debe tener de 2 a 100 caracteres (sin < ni >)."

    descripcion = str(d.get("descripcion_producto", "")).strip()
    if len(descripcion) > 1000:
        errores["descripcion_producto"] = "La descripción no puede pasar de 1000 caracteres."

    costo = _decimal(d.get("costo_unitario") or "0")
    precio = _decimal(d.get("precio_publico"))
    if costo is None:
        errores["costo_unitario"] = "El costo debe ser un número con hasta 2 decimales."
    if precio is None or precio <= 0:
        errores["precio_publico"] = "El precio público debe ser mayor que 0 (hasta 2 decimales)."
    if costo is not None and precio is not None and precio < costo:
        errores["precio_publico"] = "El precio público no puede ser menor que el costo."

    minimo_txt = str(d.get("stock_minimo", "5")).strip() or "5"
    if not re.fullmatch(r"[0-9]{1,5}", minimo_txt):
        errores["stock_minimo"] = "El stock mínimo debe ser un entero entre 0 y 99999."

    caducidad = None
    caducidad_txt = str(d.get("fecha_caducidad", "")).strip()
    if caducidad_txt:
        try:
            caducidad = date.fromisoformat(caducidad_txt)
            if caducidad < timezone.localdate():
                errores["fecha_caducidad"] = "La fecha de caducidad no puede estar en el pasado."
        except ValueError:
            errores["fecha_caducidad"] = "La fecha debe tener el formato AAAA-MM-DD."

    def _catalogo(campo, modelo, etiqueta):
        texto = str(d.get(campo, "")).strip()
        if not re.fullmatch(r"[0-9]{1,9}", texto):
            errores[campo] = f"Selecciona {etiqueta}."
            return None
        obj = modelo.objects.filter(pk=int(texto)).first()
        if obj is None:
            errores[campo] = f"{etiqueta.capitalize()} no existe."
        return obj

    especie = _catalogo("id_especie", TipoEspecie, "la especie")
    categoria = _catalogo("id_categoria", CategoriaProducto, "la categoría")

    marca = None
    nueva_marca = re.sub(r"\s+", " ", str(d.get("nueva_marca", ""))).strip()
    if nueva_marca:
        if len(nueva_marca) > 50 or "<" in nueva_marca or ">" in nueva_marca:
            errores["nueva_marca"] = "La marca no puede pasar de 50 caracteres (sin < ni >)."
    else:
        marca = _catalogo("id_marca", MarcaComercial, "la marca")

    if errores:
        return JsonResponse({"errores": errores}, status=400)

    try:
        with transaction.atomic():
            if nueva_marca:
                marca = (
                    MarcaComercial.objects.filter(nombre_marca__iexact=nueva_marca).first()
                    or MarcaComercial.objects.create(nombre_marca=nueva_marca)
                )
            producto = Producto.objects.create(
                codigo_sku=sku,
                nombre_producto=nombre,
                descripcion_producto=descripcion or None,
                precio_publico=precio,
                costo_unitario=costo,
                stock_actual=0,
                stock_minimo=int(minimo_txt),
                fecha_caducidad=caducidad,
                especie=especie,
                categoria=categoria,
                marca=marca,
                estatus_producto=True,
            )
    except IntegrityError:
        return JsonResponse({"errores": {"codigo_sku": "Ya existe un producto con ese SKU."}}, status=409)

    logger.info("Alta de producto: id=%s sku=%s usuario=%s", producto.pk, sku, request.session.get("usuario_id"))
    return JsonResponse({"producto": _a_dict(_productos().get(pk=producto.pk))}, status=201)
