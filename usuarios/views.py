from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from .decorators import nombre_para_mostrar, rol_requerido
from django.views.decorators.csrf import ensure_csrf_cookie

from .models import UsuarioSistema

# Los nombres de rol se comparan en minúsculas.
ROLES_ADMIN = {"administrador", "admin"}
ROLES_EMPLEADO = {"empleado"}
ROLES_GERENTE = {"gerente"}
DESTINOS = {
    "admin": "panel_admin",
    "gerente": "panel_gerente",
    "empleado": "panel_empleado",
}


def _tipo_de_rol(nombre_rol):
    nombre = nombre_rol.strip().lower()
    if nombre in ROLES_ADMIN:
        return "admin"
    if nombre in ROLES_EMPLEADO:
        return "empleado"
    if nombre in ROLES_GERENTE:
        return "gerente"
    return None


def _destino_de_sesion(request):
    """Devuelve el nombre de la URL del panel del usuario en sesión, o None."""
    if not request.session.get("usuario_id"):
        return None
    return DESTINOS.get(request.session.get("rol"))


@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.method == "GET":
        # Si ya hay sesión, se envía directo al panel de su rol
        # (el decorador del panel vuelve a validar la cuenta en la BD).
        destino = _destino_de_sesion(request)
        if destino:
            return redirect(destino)
        aviso = "Cerraste sesión correctamente." if request.GET.get("salida") else None
        return render(request, "usuarios/index.html", {"aviso": aviso})

    correo = request.POST.get("correo", "").strip()
    contrasena = request.POST.get("contrasena", "")

    if not correo or not contrasena:
        return render(
            request,
            "usuarios/index.html",
            {"error": "Escribe tu correo y tu contraseña.", "correo": correo},
            status=400,
        )

    try:
        user = UsuarioSistema.objects.select_related("rol").get(correo__iexact=correo)
    except UsuarioSistema.DoesNotExist:
        user = None

    if user is None or not user.verificar_contrasena(contrasena):
        return render(
            request,
            "usuarios/index.html",
            {"error": "Correo o contraseña incorrectos.", "correo": correo},
            status=401,
        )

    if not user.estatus_cuenta:
        return render(
            request,
            "usuarios/index.html",
            {"error": "Tu cuenta está inactiva. Contacta al administrador.", "correo": correo},
            status=403,
        )

    tipo = _tipo_de_rol(user.rol.nombre_rol)
    if tipo is None:
        return render(
            request,
            "usuarios/index.html",
            {"error": "Tu cuenta no tiene un rol válido. Contacta al administrador.", "correo": correo},
            status=403,
        )

    UsuarioSistema.objects.filter(pk=user.pk).update(
        fecha_ultimo_acceso=timezone.now()
    )

    request.session.cycle_key()
    request.session["usuario_id"] = user.pk
    request.session["nombre_usuario"] = nombre_para_mostrar(user)
    request.session["rol"] = tipo  # "admin", "empleado" o "gerente"

    # "Recordarme" sin marcar: la sesión termina al cerrar el navegador.
    if not request.POST.get("recordarme"):
        request.session.set_expiry(0)

    return redirect(DESTINOS[tipo])


@require_http_methods(["GET", "POST"])
def logout_view(request):
    request.session.flush()
    return redirect(f"{reverse('login')}?salida=1")


def inicio(request):
    """Envía a cada usuario al panel de su rol (o al login si no hay sesión)."""
    return redirect(_destino_de_sesion(request) or "login")


def _pagina(request, plantilla):
    return render(
        request,
        f"usuarios/{plantilla}",
        {"nombre": request.session.get("nombre_usuario")},
    )


# -------------------------------------
# ADMINISTRADOR
# -------------------------------------

@ensure_csrf_cookie
@rol_requerido("admin")
def panel_admin(request):
    return _pagina(request, "panel_admin.html")


@ensure_csrf_cookie
@rol_requerido("admin")
def admin_reportes(request):
    return _pagina(request, "admin_reportes.html")


# -------------------------------------
# GERENTE
# -------------------------------------

@ensure_csrf_cookie
@rol_requerido("gerente")
def panel_gerente(request):
    return _pagina(request, "panel_gerente.html")


@ensure_csrf_cookie
@rol_requerido("gerente")
def gerente_compras(request):
    return _pagina(request, "gerente_compras.html")


@ensure_csrf_cookie
@rol_requerido("gerente")
def gerente_reporte(request):
    return _pagina(request, "gerente_reporte.html")


# -------------------------------------
# EMPLEADO
# -------------------------------------

@ensure_csrf_cookie
@rol_requerido("empleado")
def panel_empleado(request):
    return _pagina(request, "panel_empleado.html")


@ensure_csrf_cookie
@rol_requerido("empleado")
def empleado_incidentes(request):
    return _pagina(request, "empleado_incidentes.html")
