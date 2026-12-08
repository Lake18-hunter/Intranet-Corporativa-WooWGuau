
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, RestrictedError
from django.http import JsonResponse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_POST

from .decorators import rol_requerido
from .models import Empleado, Rol, UsuarioSistema
from .validators import (
    ROLES_ASIGNABLES,
    validar_cuenta,
    validar_empleado,
)


# -----------------------------------------
# UTILIDADES
# -----------------------------------------

def _cuenta_dict(u):
    """Devuelve información de la cuenta sin exponer el hash."""

    if u is None:
        return None

    return {
        "id_usuario": u.pk,
        "nombre_usuario": u.nombre_usuario,
        "correo": u.correo,
        "rol": u.rol.nombre_rol,
        "estatus_cuenta": bool(u.estatus_cuenta),
    }


def _a_dict(e):
    """Convierte un empleado en un diccionario JSON."""

    return {
        "id_empleado": e.pk,
        "numero_empleado": e.numero_empleado,
        "nombre_empleado": e.nombre_empleado,
        "apellido_paterno": e.apellido_paterno,
        "apellido_materno": e.apellido_materno or "",
        "telefono_contacto": e.telefono_contacto or "",
        "puesto_trabajo": e.puesto_trabajo,
        "fecha_ingreso": e.fecha_ingreso.isoformat(),
        "estatus_laboral": e.estatus_laboral,
        "cuenta": _cuenta_dict(e.usuario),
    }


def _buscar(id_empleado):
    """Busca un empleado incluyendo su cuenta y rol."""

    try:
        return (
            Empleado.objects
            .select_related("usuario__rol")
            .get(pk=id_empleado)
        )

    except Empleado.DoesNotExist:
        return None


def _no_encontrado():
    return JsonResponse(
        {"error": "Empleado no encontrado."},
        status=404
    )


# -----------------------------------------
# LISTAR EMPLEADOS
# -----------------------------------------

@rol_requerido("admin")
@require_GET
def empleados_lista(request):
    """
    Lista empleados.
    Por defecto oculta las bajas.
    Con ?bajas=1 también las incluye.
    """

    qs = (
        Empleado.objects
        .select_related("usuario__rol")
        .order_by("apellido_paterno", "nombre_empleado")
    )

    if request.GET.get("bajas") != "1":
        qs = qs.exclude(
            estatus_laboral="Baja Logica"
        )

    return JsonResponse({
        "empleados": [
            _a_dict(e) for e in qs
        ]
    })


# -----------------------------------------
# DETALLE DE EMPLEADO
# -----------------------------------------

@rol_requerido("admin")
@require_GET
def empleado_detalle(request, id_empleado):

    empleado = _buscar(id_empleado)

    if empleado is None:
        return _no_encontrado()

    return JsonResponse({
        "empleado": _a_dict(empleado)
    })


# -----------------------------------------
# CREAR EMPLEADO
# -----------------------------------------

@rol_requerido("admin")
@require_POST
def empleado_crear(request):

    datos, errores = validar_empleado(
        request.POST
    )

    if errores:
        return JsonResponse(
            {"errores": errores},
            status=400
        )

    if Empleado.objects.filter(
        numero_empleado=datos["numero_empleado"]
    ).exists():

        return JsonResponse(
            {
                "errores": {
                    "numero_empleado": (
                        "Ya existe un empleado con ese número."
                    )
                }
            },
            status=409
        )

    try:
        empleado = Empleado.objects.create(**datos)

    except IntegrityError:
        return JsonResponse(
            {"error": "No se pudo guardar el empleado."},
            status=409
        )

    return JsonResponse(
        {"empleado": _a_dict(empleado)},
        status=201
    )


# -----------------------------------------
# EDITAR EMPLEADO
# -----------------------------------------

@rol_requerido("admin")
@require_POST
def empleado_editar(request, id_empleado):

    empleado = _buscar(id_empleado)

    if empleado is None:
        return _no_encontrado()

    datos, errores = validar_empleado(
        request.POST
    )

    if errores:
        return JsonResponse(
            {"errores": errores},
            status=400
        )

    existe = (
        Empleado.objects
        .filter(numero_empleado=datos["numero_empleado"])
        .exclude(pk=empleado.pk)
        .exists()
    )

    if existe:
        return JsonResponse(
            {
                "errores": {
                    "numero_empleado": (
                        "Ya existe un empleado con ese número."
                    )
                }
            },
            status=409
        )

    for campo, valor in datos.items():
        setattr(empleado, campo, valor)

    try:
        with transaction.atomic():

            empleado.save()

            # Si el empleado queda dado de baja,
            # también se desactiva su cuenta vinculada.
            if (
                empleado.estatus_laboral == "Baja Logica"
                and empleado.usuario_id is not None
            ):
                UsuarioSistema.objects.filter(
                    pk=empleado.usuario_id
                ).update(
                    estatus_cuenta=False
                )

    except IntegrityError:
        return JsonResponse(
            {"error": "No se pudo actualizar el empleado."},
            status=409
        )

    # Esta consulta se ejecuta si el guardado fue correcto.
    empleado = _buscar(id_empleado)

    return JsonResponse({
        "empleado": _a_dict(empleado)
    })

# -----------------------------------------
# BAJA LÓGICA DEL EMPLEADO
# -----------------------------------------

@rol_requerido("admin")
@require_POST
def empleado_baja(request, id_empleado):
    """
    Da de baja al empleado y desactiva su cuenta
    de acceso si tiene una vinculada.
    """

    try:
        with transaction.atomic():

            empleado = (
                Empleado.objects
                .select_for_update()
                .filter(pk=id_empleado)
                .first()
            )

            if empleado is None:
                return _no_encontrado()

            empleado.estatus_laboral = "Baja Logica"

            empleado.save(
                update_fields=["estatus_laboral"]
            )

            # Desactivar también la cuenta vinculada
            if empleado.usuario_id is not None:

                UsuarioSistema.objects.filter(
                    pk=empleado.usuario_id
                ).update(
                    estatus_cuenta=False
                )

    except IntegrityError:
        return JsonResponse(
            {"error": "No se pudo registrar la baja del empleado."},
            status=409
        )

    # Volver a consultar para devolver la cuenta desactivada
    empleado = _buscar(id_empleado)

    return JsonResponse({
        "empleado": _a_dict(empleado)
    })


# -----------------------------------------
# ELIMINACIÓN PERMANENTE DEL EMPLEADO
# -----------------------------------------

@rol_requerido("admin")
@require_POST
def empleado_eliminar(request, id_empleado):
    """
    Borra definitivamente el expediente de un empleado que ya está
    dado de baja, para que su número (EMP-###) se pueda volver a usar.

    - Con el expediente se borran sus horarios, asistencias e
      incidencias laborales (ON DELETE CASCADE en la BD).
    - Su cuenta de acceso se borra solo si no tiene historial.
      Si registró ventas, órdenes, cortes, incidentes o reportes,
      la base de datos la protege (ON DELETE RESTRICT): se conserva
      desactivada y sin expediente para no perder ese historial.
    """

    try:
        with transaction.atomic():

            empleado = (
                Empleado.objects
                .select_for_update()
                .select_related("usuario")
                .filter(pk=id_empleado)
                .first()
            )

            if empleado is None:
                return _no_encontrado()

            if empleado.estatus_laboral != "Baja Logica":
                return JsonResponse(
                    {
                        "error": (
                            "Primero da de baja al empleado; "
                            "solo se pueden eliminar expedientes dados de baja."
                        )
                    },
                    status=409
                )

            if (
                empleado.usuario_id is not None
                and empleado.usuario_id == request.session.get("usuario_id")
            ):
                return JsonResponse(
                    {"error": "No puedes eliminar tu propio expediente."},
                    status=409
                )

            numero = empleado.numero_empleado
            usuario = empleado.usuario

            empleado.delete()

            cuenta = "sin_cuenta"

            if usuario is not None:
                try:
                    # Punto de guardado: si la cuenta tiene historial,
                    # solo se revierte este paso, no el borrado del expediente.
                    with transaction.atomic():
                        usuario.delete()
                    cuenta = "eliminada"

                except (ProtectedError, RestrictedError, IntegrityError):
                    cuenta = "conservada"
                    campos = {"estatus_cuenta": False}

                    # Libera el nombre de usuario si era el número de empleado,
                    # para que la nueva cuenta de ese número no choque con él.
                    if usuario.nombre_usuario.lower() == numero.lower():
                        campos["nombre_usuario"] = (
                            f"{usuario.nombre_usuario}-baja-{usuario.pk}"
                        )[:50]

                    UsuarioSistema.objects.filter(
                        pk=usuario.pk
                    ).update(**campos)

    except (ProtectedError, RestrictedError, IntegrityError):
        return JsonResponse(
            {"error": "No se pudo eliminar el expediente del empleado."},
            status=409
        )

    return JsonResponse({
        "eliminado": {
            "id_empleado": id_empleado,
            "numero_empleado": numero,
            "cuenta": cuenta,
        }
    })


# -----------------------------------------
# ROLES ASIGNABLES
# -----------------------------------------

@rol_requerido("admin")
@require_GET
def roles_asignables(request):
    """
    Devuelve únicamente los roles que puede asignar
    el administrador desde el panel.
    """

    roles = [
        r
        for r in Rol.objects.order_by("nombre_rol")
        if r.nombre_rol.strip().lower() in ROLES_ASIGNABLES
    ]

    return JsonResponse({
        "roles": [
            {
                "id_rol": r.pk,
                "nombre_rol": r.nombre_rol
            }
            for r in roles
        ]
    })


# -----------------------------------------
# CREAR CUENTA DE ACCESO
# -----------------------------------------

@rol_requerido("admin")
@sensitive_post_parameters("contrasena")
@require_POST
def cuenta_crear(request, id_empleado):
    """
    Crea una cuenta de acceso y la vincula
    con el expediente del empleado.
    """

    datos, errores = validar_cuenta(
        request.POST,
        es_alta=True
    )

    if errores:
        return JsonResponse(
            {"errores": errores},
            status=400
        )

    rol = Rol.objects.filter(
        nombre_rol__iexact=datos["rol"]
    ).first()

    if rol is None:
        return JsonResponse(
            {
                "errores": {
                    "rol": "Ese rol no existe en la base de datos."
                }
            },
            status=400
        )

    try:
        with transaction.atomic():

            empleado = (
                Empleado.objects
                .select_for_update()
                .filter(pk=id_empleado)
                .first()
            )

            if empleado is None:
                return _no_encontrado()

            if empleado.usuario_id is not None:
                return JsonResponse(
                    {"error": "El empleado ya tiene una cuenta."},
                    status=409
                )

            if empleado.estatus_laboral == "Baja Logica":
                return JsonResponse(
                    {
                        "error": (
                            "No se puede crear una cuenta a un empleado "
                            "dado de baja."
                        )
                    },
                    status=409
                )

            # Si no se especifica usuario, usar número de empleado
            nombre = (
                datos["nombre_usuario"]
                or empleado.numero_empleado.lower()
            )

            if UsuarioSistema.objects.filter(
                correo__iexact=datos["correo"]
            ).exists():

                return JsonResponse(
                    {
                        "errores": {
                            "correo": (
                                "Ya existe una cuenta con ese correo."
                            )
                        }
                    },
                    status=409
                )

            if UsuarioSistema.objects.filter(
                nombre_usuario__iexact=nombre
            ).exists():

                return JsonResponse(
                    {
                        "errores": {
                            "nombre_usuario": (
                                "Ya existe una cuenta con ese usuario."
                            )
                        }
                    },
                    status=409
                )

            # Crear usuario con contraseña protegida
            usuario = UsuarioSistema.objects.create(
                nombre_usuario=nombre,
                correo=datos["correo"],
                hash_contrasena=make_password(
                    datos["contrasena"]
                ),
                rol=rol,
                estatus_cuenta=True
            )

            # Relacionar cuenta y empleado
            empleado.usuario = usuario

            empleado.save(
                update_fields=["usuario"]
            )

    except IntegrityError:
        return JsonResponse(
            {
                "error": (
                    "No se pudo crear la cuenta "
                    "(correo o usuario repetido)."
                )
            },
            status=409
        )

    empleado = _buscar(id_empleado)

    return JsonResponse(
        {"empleado": _a_dict(empleado)},
        status=201
    )


# -----------------------------------------
# EDITAR CUENTA DE ACCESO
# -----------------------------------------

@rol_requerido("admin")
@sensitive_post_parameters("contrasena")
@require_POST
def cuenta_editar(request, id_empleado):
    """
    Permite editar correo, rol y estado de la cuenta.
    La contraseña solamente cambia si se envía una nueva.
    """

    datos, errores = validar_cuenta(
        request.POST,
        es_alta=False
    )

    if errores:
        return JsonResponse(
            {"errores": errores},
            status=400
        )

    rol = Rol.objects.filter(
        nombre_rol__iexact=datos["rol"]
    ).first()

    if rol is None:
        return JsonResponse(
            {
                "errores": {
                    "rol": "Ese rol no existe en la base de datos."
                }
            },
            status=400
        )

    try:
        with transaction.atomic():

            empleado = (
                Empleado.objects
                .select_for_update()
                .filter(pk=id_empleado)
                .first()
            )

            if empleado is None:
                return _no_encontrado()

            if empleado.usuario_id is None:
                return JsonResponse(
                    {
                        "error": (
                            "El empleado no tiene cuenta. Créala primero."
                        )
                    },
                    status=409
                )

            usuario = (
                UsuarioSistema.objects
                .select_for_update()
                .get(pk=empleado.usuario_id)
            )

            rol_actual = Rol.objects.get(
                pk=usuario.rol_id
            )

            # Las cuentas de administrador no se editan aquí
            if rol_actual.nombre_rol.strip().lower() not in ROLES_ASIGNABLES:
                return JsonResponse(
                    {
                        "error": (
                            "Las cuentas de administrador "
                            "no se editan desde este panel."
                        )
                    },
                    status=409
                )

            # Evitar que el administrador se modifique a sí mismo
            if usuario.pk == request.session.get("usuario_id"):

                cambio_rol = rol.pk != usuario.rol_id

                desactivar_propia = (
                    datos["estatus_cuenta"] is False
                )

                if cambio_rol or desactivar_propia:
                    return JsonResponse(
                        {
                            "error": (
                                "No puedes cambiar tu propio rol "
                                "ni desactivar tu propia cuenta."
                            )
                        },
                        status=409
                    )

            # No permitir reactivar cuentas de empleados dados de baja
            if (
                datos["estatus_cuenta"] is True
                and empleado.estatus_laboral == "Baja Logica"
            ):
                return JsonResponse(
                    {
                        "error": (
                            "El empleado está dado de baja: "
                            "no se puede reactivar su cuenta."
                        )
                    },
                    status=409
                )

            # Evitar correos duplicados
            correo_existe = (
                UsuarioSistema.objects
                .filter(correo__iexact=datos["correo"])
                .exclude(pk=usuario.pk)
                .exists()
            )

            if correo_existe:
                return JsonResponse(
                    {
                        "errores": {
                            "correo": (
                                "Ya existe una cuenta con ese correo."
                            )
                        }
                    },
                    status=409
                )

            usuario.correo = datos["correo"]
            usuario.rol = rol

            if datos["estatus_cuenta"] is not None:
                usuario.estatus_cuenta = datos["estatus_cuenta"]

            if datos["contrasena"]:
                usuario.hash_contrasena = make_password(
                    datos["contrasena"]
                )

            usuario.save(
                update_fields=[
                    "correo",
                    "rol",
                    "estatus_cuenta",
                    "hash_contrasena"
                ]
            )

    except IntegrityError:
        return JsonResponse(
            {"error": "No se pudo actualizar la cuenta."},
            status=409
        )

    empleado = _buscar(id_empleado)

    return JsonResponse({
        "empleado": _a_dict(empleado)
    })
