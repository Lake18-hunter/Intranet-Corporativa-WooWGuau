"""Incidentes de tienda: el empleado los reporta y el gerente los revisa."""
import re

from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from inventario.models import Producto
from usuarios.decorators import rol_requerido
from usuarios.validators import limpiar_texto

from .models import IncidenteTienda


def _dict(i):
    reporta = i.usuario_reporta
    empleado = getattr(reporta, "empleado", None)
    nombre = (
        " ".join(p for p in (empleado.nombre_empleado, empleado.apellido_paterno) if p)
        if empleado else reporta.nombre_usuario
    )
    fecha = timezone.localtime(i.fecha_alta) if i.fecha_alta and timezone.is_aware(i.fecha_alta) else i.fecha_alta
    revision = (
        timezone.localtime(i.fecha_revision)
        if i.fecha_revision and timezone.is_aware(i.fecha_revision) else i.fecha_revision
    )
    return {
        "id": i.pk,
        "fecha": fecha.strftime("%Y-%m-%d %H:%M") if fecha else "",
        "empleado": nombre,
        "tipo": i.tipo_incidente,
        "id_producto": i.producto_id,
        "producto": i.producto.nombre_producto if i.producto else "",
        "descripcion": i.descripcion,
        "estatus": i.estatus_incidente,
        "revisado_por": i.usuario_revisa.nombre_usuario if i.usuario_revisa else "",
        "comentario": i.comentario_revision or "",
        "fecha_revision": revision.strftime("%Y-%m-%d %H:%M") if revision else "",
    }


def _qs():
    return IncidenteTienda.objects.select_related(
        "usuario_reporta__empleado", "producto", "usuario_revisa"
    ).order_by("-id_incidente_tienda")


# -----------------------------------------
# EMPLEADO
# -----------------------------------------

@rol_requerido("empleado")
@require_GET
def mis_incidentes(request):
    qs = _qs().filter(usuario_reporta_id=request.session["usuario_id"])[:100]
    return JsonResponse({"incidentes": [_dict(i) for i in qs]})


@rol_requerido("empleado")
@require_POST
def incidente_crear(request):
    errores = {}
    tipo = limpiar_texto(request.POST.get("tipo_incidente"))
    if tipo not in IncidenteTienda.TIPOS:
        errores["tipo_incidente"] = "El tipo debe ser Stock o Situacion en Tienda."

    descripcion = str(request.POST.get("descripcion", "")).strip()
    if len(descripcion) < 10:
        errores["descripcion"] = "Describe el incidente (mínimo 10 caracteres)."
    elif len(descripcion) > 2000:
        errores["descripcion"] = "La descripción no puede pasar de 2000 caracteres."

    producto = None
    id_producto = limpiar_texto(request.POST.get("id_producto"))
    if id_producto:
        if not re.fullmatch(r"[0-9]{1,9}", id_producto):
            errores["id_producto"] = "Producto no válido."
        else:
            producto = Producto.objects.filter(pk=int(id_producto)).first()
            if producto is None:
                errores["id_producto"] = "El producto no existe."
    if tipo == "Stock" and producto is None and "id_producto" not in errores:
        errores["id_producto"] = "Selecciona el producto afectado."

    if errores:
        return JsonResponse({"errores": errores}, status=400)

    incidente = IncidenteTienda.objects.create(
        usuario_reporta_id=request.session["usuario_id"],
        tipo_incidente=tipo,
        producto=producto,
        descripcion=descripcion,
        estatus_incidente="Pendiente",
        fecha_alta=timezone.now(),
    )
    return JsonResponse({"incidente": _dict(_qs().get(pk=incidente.pk))}, status=201)


# -----------------------------------------
# GERENTE
# -----------------------------------------

@rol_requerido("gerente")
@require_GET
def incidentes_lista(request):
    qs = _qs()
    estatus = limpiar_texto(request.GET.get("estatus"))
    if estatus in IncidenteTienda.ESTATUS:
        qs = qs.filter(estatus_incidente=estatus)
    return JsonResponse({"incidentes": [_dict(i) for i in qs[:200]]})


@rol_requerido("gerente")
@require_POST
def incidente_revisar(request, id_incidente):
    estatus = limpiar_texto(request.POST.get("estatus"))
    if estatus not in ("Revisado", "Resuelto"):
        return JsonResponse({"errores": {"estatus": "El estatus debe ser Revisado o Resuelto."}}, status=400)
    comentario = str(request.POST.get("comentario_revision", "")).strip()
    if len(comentario) > 2000:
        return JsonResponse({"errores": {"comentario_revision": "Máximo 2000 caracteres."}}, status=400)

    with transaction.atomic():
        incidente = IncidenteTienda.objects.select_for_update().filter(pk=id_incidente).first()
        if incidente is None:
            return JsonResponse({"error": "Incidente no encontrado."}, status=404)
        if incidente.estatus_incidente == "Resuelto":
            return JsonResponse({"error": "El incidente ya está resuelto."}, status=409)
        incidente.estatus_incidente = estatus
        incidente.comentario_revision = comentario or incidente.comentario_revision
        incidente.usuario_revisa_id = request.session["usuario_id"]
        incidente.fecha_revision = timezone.now()
        incidente.save(update_fields=[
            "estatus_incidente", "comentario_revision", "usuario_revisa", "fecha_revision"
        ])
    return JsonResponse({"incidente": _dict(_qs().get(pk=id_incidente))})
