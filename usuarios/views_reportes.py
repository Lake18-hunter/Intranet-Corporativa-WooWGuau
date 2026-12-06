"""Reportes del gerente al administrador (tabla reportes_gerente)."""
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .decorators import rol_requerido
from .models import Empleado, ReporteGerente
from .validators import limpiar_texto


def _local(dt):
    if dt is None:
        return ""
    if timezone.is_aware(dt):
        dt = timezone.localtime(dt)
    return dt.strftime("%Y-%m-%d %H:%M")


def _nombre_usuario(u):
    if u is None:
        return ""
    e = Empleado.objects.filter(usuario=u).only("nombre_empleado", "apellido_paterno").first()
    return f"{e.nombre_empleado} {e.apellido_paterno}" if e else u.nombre_usuario


def _dict(r):
    return {
        "id": r.pk,
        "fecha": _local(r.fecha_alta),
        "gerente": _nombre_usuario(r.usuario_gerente),
        "categoria": r.categoria_reporte,
        "asunto": r.asunto,
        "descripcion": r.descripcion,
        "estatus": r.estatus_reporte,
        "admin": _nombre_usuario(r.usuario_admin) or "—",
        "respuesta": r.respuesta_admin or "—",
        "fecha_atencion": _local(r.fecha_atencion) or "—",
    }


def _qs():
    return ReporteGerente.objects.select_related("usuario_gerente", "usuario_admin").order_by("-id_reporte")


# -----------------------------------------
# GERENTE
# -----------------------------------------

@rol_requerido("gerente")
@require_GET
def mis_reportes(request):
    qs = _qs().filter(usuario_gerente_id=request.session["usuario_id"])[:200]
    return JsonResponse({"reportes": [_dict(r) for r in qs]})


@rol_requerido("gerente")
@require_POST
def reporte_crear(request):
    errores = {}
    categoria = limpiar_texto(request.POST.get("categoria_reporte"))
    if categoria not in ReporteGerente.CATEGORIAS:
        errores["categoria_reporte"] = "Selecciona una categoría válida."

    asunto = limpiar_texto(request.POST.get("asunto"))
    if not asunto:
        errores["asunto"] = "El asunto es obligatorio."
    elif len(asunto) > 120 or "<" in asunto or ">" in asunto:
        errores["asunto"] = "El asunto no es válido (máximo 120 caracteres, sin < ni >)."

    descripcion = str(request.POST.get("descripcion", "")).strip()
    if not descripcion:
        errores["descripcion"] = "La descripción es obligatoria."
    elif len(descripcion) > 2000:
        errores["descripcion"] = "La descripción no puede pasar de 2000 caracteres."

    if errores:
        return JsonResponse({"errores": errores}, status=400)

    reporte = ReporteGerente.objects.create(
        usuario_gerente_id=request.session["usuario_id"],
        categoria_reporte=categoria,
        asunto=asunto,
        descripcion=descripcion,
        estatus_reporte=ReporteGerente.PENDIENTE,
        fecha_alta=timezone.now(),
    )
    return JsonResponse({"reporte": _dict(_qs().get(pk=reporte.pk))}, status=201)


# -----------------------------------------
# ADMINISTRADOR
# -----------------------------------------

@rol_requerido("admin")
@require_GET
def reportes_admin(request):
    return JsonResponse({"reportes": [_dict(r) for r in _qs()[:500]]})


@rol_requerido("admin")
@require_POST
def reporte_atender(request, id_reporte):
    respuesta = str(request.POST.get("respuesta_admin", "")).strip()
    if len(respuesta) > 2000:
        return JsonResponse({"errores": {"respuesta_admin": "Máximo 2000 caracteres."}}, status=400)

    with transaction.atomic():
        reporte = ReporteGerente.objects.select_for_update().filter(pk=id_reporte).first()
        if reporte is None:
            return JsonResponse({"error": "Reporte no encontrado."}, status=404)
        if reporte.estatus_reporte == ReporteGerente.ATENDIDO:
            return JsonResponse({"error": "El reporte ya estaba atendido."}, status=409)
        reporte.estatus_reporte = ReporteGerente.ATENDIDO
        reporte.respuesta_admin = respuesta or None
        reporte.usuario_admin_id = request.session["usuario_id"]
        reporte.fecha_atencion = timezone.now()
        reporte.save(update_fields=["estatus_reporte", "respuesta_admin", "usuario_admin", "fecha_atencion"])
    return JsonResponse({"reporte": _dict(_qs().get(pk=id_reporte))})
