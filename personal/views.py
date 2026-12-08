"""Panel del gerente · Personal.

Expedientes (alta y estatus), horarios, asistencias e incidencias laborales.
Todas las rutas son del rol gerente y responden JSON.
"""
import re

from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from usuarios.decorators import rol_requerido
from usuarios.models import Empleado
from usuarios.validators import validar_empleado

from .models import Asistencia, HorarioEmpleado, IncidenciaLaboral
from .validators import validar_asistencia, validar_horario, validar_incidencia

BAJA = "Baja Logica"
DIAS_TEXTO = {"Miercoles": "Miércoles", "Sabado": "Sábado"}


def _errores(errores, status=400):
    return JsonResponse({"errores": errores}, status=status)


def _error(texto, status=409):
    return JsonResponse({"error": texto}, status=status)


def _nombre(e):
    return " ".join(p for p in (e.nombre_empleado, e.apellido_paterno, e.apellido_materno) if p)


def _empleado_activo(id_empleado):
    """Empleado al que se le pueden registrar horarios, asistencias o incidencias."""
    return Empleado.objects.exclude(estatus_laboral=BAJA).filter(pk=id_empleado).first()


# -----------------------------------------
# EXPEDIENTES
# -----------------------------------------

def _empleado_dict(e):
    u = e.usuario
    if u is None:
        acceso = "Sin cuenta"
    else:
        acceso = "Activo" if u.estatus_cuenta else "Inactivo"
    return {
        "id": e.pk,
        "numero_empleado": e.numero_empleado,
        "nombre": _nombre(e),
        "nombre_empleado": e.nombre_empleado,
        "apellido_paterno": e.apellido_paterno,
        "apellido_materno": e.apellido_materno or "",
        "telefono": e.telefono_contacto or "",
        "puesto": e.puesto_trabajo,
        "fecha_ingreso": e.fecha_ingreso.isoformat(),
        "estatus": e.estatus_laboral,
        "correo": u.correo if u else "",
        "acceso": acceso,
    }


def _siguiente_numero():
    """Primer EMP-### libre: reutiliza los números de expedientes eliminados."""
    usados = set()
    for numero in Empleado.objects.filter(numero_empleado__startswith="EMP-").values_list(
        "numero_empleado", flat=True
    ):
        m = re.fullmatch(r"EMP-(\d+)", numero)
        if m:
            usados.add(int(m.group(1)))
    n = 1
    while n in usados:
        n += 1
    return f"EMP-{n:03d}"


@rol_requerido("gerente")
@require_GET
def empleados_lista(request):
    """Expedientes sin bajas lógicas (esas solo las gestiona el administrador)."""
    qs = (
        Empleado.objects.select_related("usuario")
        .exclude(estatus_laboral=BAJA)
        .order_by("nombre_empleado", "apellido_paterno")
    )
    return JsonResponse({"empleados": [_empleado_dict(e) for e in qs]})


@rol_requerido("gerente")
@require_POST
def empleado_crear(request):
    """Alta de expediente. La cuenta de acceso la crea el administrador."""
    datos = request.POST.copy()
    if not datos.get("numero_empleado"):
        datos["numero_empleado"] = _siguiente_numero()
    datos["estatus_laboral"] = "Activo"

    limpio, errores = validar_empleado(datos)
    if errores:
        return _errores(errores)

    for _ in range(3):
        try:
            with transaction.atomic():
                empleado = Empleado.objects.create(**limpio)
            break
        except IntegrityError:
            if request.POST.get("numero_empleado"):
                return _errores({"numero_empleado": "Ya existe un empleado con ese número."}, 409)
            limpio["numero_empleado"] = _siguiente_numero()
    else:
        return _error("No se pudo guardar el empleado. Inténtalo de nuevo.")

    empleado = Empleado.objects.select_related("usuario").get(pk=empleado.pk)
    return JsonResponse({"empleado": _empleado_dict(empleado)}, status=201)


@rol_requerido("gerente")
@require_POST
def empleado_estatus(request, id_empleado):
    """El gerente solo alterna Activo/Inactivo; la baja lógica es del administrador."""
    estatus = request.POST.get("estatus", "").strip()
    if estatus not in ("Activo", "Inactivo"):
        return _errores({"estatus": "El estatus debe ser Activo o Inactivo."})
    filas = Empleado.objects.filter(pk=id_empleado).exclude(estatus_laboral=BAJA).update(
        estatus_laboral=estatus
    )
    if not filas:
        return _error("Empleado no encontrado.", 404)
    empleado = Empleado.objects.select_related("usuario").get(pk=id_empleado)
    return JsonResponse({"empleado": _empleado_dict(empleado)})


# -----------------------------------------
# HORARIOS
# -----------------------------------------

def _hhmm(t):
    return t.strftime("%H:%M") if t else ""


# Turnos de la tienda. La tabla horarios_empleado no guarda el turno:
# se deduce de las horas. Si cambian los horarios de la tienda, ajusta
# también TURNOS en static/usuarios/gerente-personal.js.
TURNOS = {
    "Matutino": ("08:00", "15:00"),
    "Vespertino": ("15:00", "22:00"),
}


def turno_de(entrada, salida):
    """Matutino si entra antes de las 12:00 y sale a más tardar 16:00;
    Vespertino si entra a las 12:00 o después; Completo si cubre ambos."""
    if entrada is None:
        return ""
    if entrada.hour >= 12:
        return "Vespertino"
    if salida and (salida.hour, salida.minute) > (16, 0):
        return "Completo"
    return "Matutino"


def _horario_dict(h):
    return {
        "id": h.pk,
        "id_empleado": h.empleado_id,
        "empleado": _nombre(h.empleado),
        "dia": h.dia_semana,
        "entrada": _hhmm(h.hora_entrada),
        "salida": _hhmm(h.hora_salida),
        "turno": turno_de(h.hora_entrada, h.hora_salida),
    }


@rol_requerido("gerente")
@require_GET
def horarios_lista(request):
    orden = {d: i for i, d in enumerate(HorarioEmpleado.DIAS)}
    qs = HorarioEmpleado.objects.select_related("empleado").exclude(empleado__estatus_laboral=BAJA)
    filas = sorted(qs, key=lambda h: (_nombre(h.empleado), orden.get(h.dia_semana, 9)))
    return JsonResponse({"horarios": [_horario_dict(h) for h in filas]})


@rol_requerido("gerente")
@require_POST
def horario_crear(request):
    """Crea o actualiza un renglón por cada día seleccionado."""
    datos, errores = validar_horario(request.POST, es_alta=True)
    if errores:
        return _errores(errores)
    empleado = _empleado_activo(datos["id_empleado"])
    if empleado is None:
        return _errores({"id_empleado": "El empleado no existe o está dado de baja."})

    guardados = []
    with transaction.atomic():
        for dia in datos["dias_semana"]:
            horario, _ = HorarioEmpleado.objects.update_or_create(
                empleado=empleado,
                dia_semana=dia,
                defaults={"hora_entrada": datos["hora_entrada"], "hora_salida": datos["hora_salida"]},
            )
            guardados.append(horario.pk)
    qs = HorarioEmpleado.objects.select_related("empleado").filter(pk__in=guardados)
    return JsonResponse({"horarios": [_horario_dict(h) for h in qs]}, status=201)


@rol_requerido("gerente")
@require_POST
def horario_editar(request, id_horario):
    datos, errores = validar_horario(request.POST, es_alta=False)
    if errores:
        return _errores(errores)
    horario = HorarioEmpleado.objects.filter(pk=id_horario).first()
    if horario is None:
        return _error("Horario no encontrado.", 404)

    dia = datos.get("dia_semana", horario.dia_semana)
    if dia != horario.dia_semana and HorarioEmpleado.objects.filter(
        empleado_id=horario.empleado_id, dia_semana=dia
    ).exists():
        return _errores({"dia_semana": f"Este empleado ya tiene horario el {DIAS_TEXTO.get(dia, dia)}. "
                                       "Edita o elimina ese horario primero."}, 409)

    horario.dia_semana = dia
    horario.hora_entrada = datos["hora_entrada"]
    horario.hora_salida = datos["hora_salida"]
    try:
        with transaction.atomic():
            horario.save()
    except IntegrityError:
        return _errores({"dia_semana": "Este empleado ya tiene horario ese día."}, 409)
    return JsonResponse({"horario": _horario_dict(HorarioEmpleado.objects.select_related("empleado").get(pk=id_horario))})


@rol_requerido("gerente")
@require_POST
def horario_eliminar(request, id_horario):
    borrados, _ = HorarioEmpleado.objects.filter(pk=id_horario).delete()
    if not borrados:
        return _error("Horario no encontrado.", 404)
    return JsonResponse({"ok": True})


# -----------------------------------------
# ASISTENCIAS
# -----------------------------------------

def _asistencia_dict(a):
    return {
        "id": a.pk,
        "id_empleado": a.empleado_id,
        "empleado": _nombre(a.empleado),
        "fecha": a.fecha_asistencia.isoformat(),
        "entrada": _hhmm(a.hora_entrada_real),
        "salida": _hhmm(a.hora_salida_real),
        "estatus": a.estatus_asistencia,
        "observaciones": a.observaciones or "",
    }


@rol_requerido("gerente")
@require_GET
def asistencias_lista(request):
    """Las 200 más recientes. Filtro opcional: ?fecha=AAAA-MM-DD"""
    qs = Asistencia.objects.select_related("empleado").order_by("-fecha_asistencia", "empleado__nombre_empleado")
    fecha = request.GET.get("fecha", "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
        qs = qs.filter(fecha_asistencia=fecha)
    return JsonResponse({"asistencias": [_asistencia_dict(a) for a in qs[:200]]})


def _guardar_asistencia(asistencia, datos):
    for campo in ("fecha_asistencia", "hora_entrada_real", "hora_salida_real", "estatus_asistencia", "observaciones"):
        setattr(asistencia, campo, datos[campo])
    try:
        with transaction.atomic():
            asistencia.save()
    except IntegrityError:
        return _errores({"fecha_asistencia": "Ese empleado ya tiene asistencia registrada en esa fecha."}, 409)
    a = Asistencia.objects.select_related("empleado").get(pk=asistencia.pk)
    return JsonResponse({"asistencia": _asistencia_dict(a)}, status=200)


@rol_requerido("gerente")
@require_POST
def asistencia_crear(request):
    datos, errores = validar_asistencia(request.POST, es_alta=True)
    if errores:
        return _errores(errores)
    empleado = _empleado_activo(datos["id_empleado"])
    if empleado is None:
        return _errores({"id_empleado": "El empleado no existe o está dado de baja."})
    if Asistencia.objects.filter(empleado=empleado, fecha_asistencia=datos["fecha_asistencia"]).exists():
        return _errores({"fecha_asistencia": "Ese empleado ya tiene asistencia registrada en esa fecha."}, 409)
    respuesta = _guardar_asistencia(Asistencia(empleado=empleado), datos)
    if respuesta.status_code == 200:
        respuesta.status_code = 201
    return respuesta


@rol_requerido("gerente")
@require_POST
def asistencia_editar(request, id_asistencia):
    asistencia = Asistencia.objects.filter(pk=id_asistencia).first()
    if asistencia is None:
        return _error("Registro de asistencia no encontrado.", 404)
    datos, errores = validar_asistencia(request.POST, es_alta=False)
    if errores:
        return _errores(errores)
    return _guardar_asistencia(asistencia, datos)


@rol_requerido("gerente")
@require_POST
def asistencia_eliminar(request, id_asistencia):
    borrados, _ = Asistencia.objects.filter(pk=id_asistencia).delete()
    if not borrados:
        return _error("Registro de asistencia no encontrado.", 404)
    return JsonResponse({"ok": True})


# -----------------------------------------
# INCIDENCIAS LABORALES
# -----------------------------------------

def _incidencia_dict(i):
    return {
        "id": i.pk,
        "id_empleado": i.empleado_id,
        "empleado": _nombre(i.empleado),
        "tipo": i.tipo_incidencia,
        "fecha": i.fecha_incidencia.isoformat(),
        "descripcion": i.descripcion,
        "estatus": i.estatus_incidencia,
        "registrada_por": i.usuario_registra.nombre_usuario,
    }


def _incidencias():
    return IncidenciaLaboral.objects.select_related("empleado", "usuario_registra")


@rol_requerido("gerente")
@require_GET
def incidencias_lista(request):
    qs = _incidencias().order_by("-fecha_incidencia", "-id_incidencia")[:200]
    return JsonResponse({"incidencias": [_incidencia_dict(i) for i in qs]})


@rol_requerido("gerente")
@require_POST
def incidencia_crear(request):
    datos, errores = validar_incidencia(request.POST, es_alta=True)
    if errores:
        return _errores(errores)
    empleado = _empleado_activo(datos.pop("id_empleado"))
    if empleado is None:
        return _errores({"id_empleado": "El empleado no existe o está dado de baja."})
    incidencia = IncidenciaLaboral.objects.create(
        empleado=empleado, usuario_registra_id=request.session["usuario_id"], **datos
    )
    return JsonResponse({"incidencia": _incidencia_dict(_incidencias().get(pk=incidencia.pk))}, status=201)


@rol_requerido("gerente")
@require_POST
def incidencia_editar(request, id_incidencia):
    datos, errores = validar_incidencia(request.POST, es_alta=False)
    if errores:
        return _errores(errores)
    filas = IncidenciaLaboral.objects.filter(pk=id_incidencia).update(**datos)
    if not filas:
        return _error("Incidencia no encontrada.", 404)
    return JsonResponse({"incidencia": _incidencia_dict(_incidencias().get(pk=id_incidencia))})


@rol_requerido("gerente")
@require_POST
def incidencia_eliminar(request, id_incidencia):
    borrados, _ = IncidenciaLaboral.objects.filter(pk=id_incidencia).delete()
    if not borrados:
        return _error("Incidencia no encontrada.", 404)
    return JsonResponse({"ok": True})
