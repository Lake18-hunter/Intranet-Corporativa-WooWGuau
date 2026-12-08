from functools import wraps

from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.cache import never_cache

from .models import Empleado, UsuarioSistema


def nombre_para_mostrar(usuario):
    """
    Nombre que se muestra en la barra de los paneles: el del expediente
    (nombre y apellido) si la cuenta tiene uno; si no, el nombre de usuario.
    Se consulta en cada petición, así un cambio del administrador se ve al instante.
    """
    expediente = (
        Empleado.objects
        .filter(usuario_id=usuario.pk)
        .values("nombre_empleado", "apellido_paterno")
        .first()
    )
    if expediente:
        return f"{expediente['nombre_empleado']} {expediente['apellido_paterno']}".strip()
    return usuario.nombre_usuario


def _normalizar_rol(nombre_rol):
    """Convierte los nombres de rol a los identificadores usados por las vistas."""
    rol = (nombre_rol or "").strip().lower()

    equivalencias = {
        "administrador": "admin",
        "admin": "admin",
        "gerente": "gerente",
        "empleado": "empleado",
    }

    return equivalencias.get(rol, rol)


def rol_requerido(*roles_permitidos):
    """
    Protege una vista:
    - Exige una sesión iniciada.
    - Comprueba que la cuenta todavía exista y esté activa.
    - Actualiza el rol de la sesión con el registrado en la base de datos.
    - Comprueba que el rol tenga permiso para acceder.
    """

    def decorador(vista):

        @wraps(vista)
        @never_cache
        def envoltura(request, *args, **kwargs):

            # 1. Comprobar que exista una sesión iniciada.
            usuario_id = request.session.get("usuario_id")

            if not usuario_id:
                return redirect("login")

            # 2. Consultar la cuenta y comprobar que siga activa.
            usuario = (
                UsuarioSistema.objects
                .select_related("rol")
                .filter(
                    pk=usuario_id,
                    estatus_cuenta=True
                )
                .first()
            )

            # Si la cuenta fue desactivada o ya no existe,
            # se invalida completamente la sesión.
            if usuario is None:
                request.session.flush()
                return redirect("login")

            # 3. Obtener el rol actual desde la base de datos.
            rol_actual = _normalizar_rol(usuario.rol.nombre_rol)

            # 4. Actualizar el rol y el nombre guardados en la sesión,
            #    para que los cambios del administrador se vean sin volver a entrar.
            request.session["rol"] = rol_actual
            nombre = nombre_para_mostrar(usuario)
            if request.session.get("nombre_usuario") != nombre:
                request.session["nombre_usuario"] = nombre

            # 5. Comprobar los permisos para la vista solicitada.
            if rol_actual not in roles_permitidos:
                return HttpResponseForbidden(
                    "<h1>Acceso denegado</h1>"
                    "<p>No tienes permiso para ver esta página.</p>"
                    f"<a href='{reverse('inicio')}'>Ir a mi panel</a>"
                )

            return vista(request, *args, **kwargs)

        return envoltura

    return decorador