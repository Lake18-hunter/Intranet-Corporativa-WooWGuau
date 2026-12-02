import re
from datetime import date, datetime

ESTATUS_VALIDOS = ("Activo", "Inactivo", "Baja Logica")
FECHA_MINIMA = date(1990, 1, 1)

_L = "A-Za-zÁÉÍÓÚÜÑáéíóúüñ"
RE_NOMBRE = re.compile(rf"^[{_L}][{_L} .'-]*$")
RE_PUESTO = re.compile(rf"^[{_L}0-9][{_L}0-9 .,/&()-]*$")
RE_NUMERO = re.compile(r"^[A-Z0-9-]+$")


def limpiar_texto(valor):
    """Sanitiza: quita caracteres de control, recorta y colapsa espacios repetidos."""
    if valor is None:
        return ""
    valor = re.sub(r"[\x00-\x1f\x7f]", " ", str(valor))
    return re.sub(r"\s+", " ", valor).strip()


def _texto_obligatorio(datos, campo, etiqueta, max_len, patron, limpio, errores):
    valor = limpiar_texto(datos.get(campo))
    if not valor:
        errores[campo] = f"{etiqueta} es obligatorio."
    elif len(valor) > max_len:
        errores[campo] = f"{etiqueta} no puede pasar de {max_len} caracteres."
    elif not patron.match(valor):
        errores[campo] = f"{etiqueta} contiene caracteres no permitidos."
    else:
        limpio[campo] = valor


def validar_empleado(datos):
    """Recibe request.POST. Devuelve (datos_limpios, errores)."""
    limpio, errores = {}, {}

    # Número de empleado: se guarda en mayúsculas
    numero = limpiar_texto(datos.get("numero_empleado")).upper()
    if not numero:
        errores["numero_empleado"] = "El número de empleado es obligatorio."
    elif len(numero) > 15 or not RE_NUMERO.match(numero):
        errores["numero_empleado"] = "Usa solo letras, números y guiones (máximo 15)."
    else:
        limpio["numero_empleado"] = numero

    _texto_obligatorio(datos, "nombre_empleado", "El nombre", 50, RE_NOMBRE, limpio, errores)
    _texto_obligatorio(datos, "apellido_paterno", "El apellido paterno", 50, RE_NOMBRE, limpio, errores)
    _texto_obligatorio(datos, "puesto_trabajo", "El puesto", 50, RE_PUESTO, limpio, errores)

    # Apellido materno: opcional
    materno = limpiar_texto(datos.get("apellido_materno"))
    if not materno:
        limpio["apellido_materno"] = None
    elif len(materno) > 50 or not RE_NOMBRE.match(materno):
        errores["apellido_materno"] = "El apellido materno no es válido."
    else:
        limpio["apellido_materno"] = materno

    # Teléfono: opcional; si viene, 10 dígitos (se guarda solo con dígitos)
    tel = limpiar_texto(datos.get("telefono_contacto"))
    if not tel:
        limpio["telefono_contacto"] = None
    elif not re.fullmatch(r"[0-9 ()+-]+", tel) or len(re.sub(r"\D", "", tel)) != 10:
        errores["telefono_contacto"] = "El teléfono debe tener 10 dígitos."
    else:
        limpio["telefono_contacto"] = re.sub(r"\D", "", tel)

    # Fecha de ingreso: AAAA-MM-DD, no futura
    fecha_txt = limpiar_texto(datos.get("fecha_ingreso"))
    if not fecha_txt:
        errores["fecha_ingreso"] = "La fecha de ingreso es obligatoria."
    else:
        try:
            fecha = datetime.strptime(fecha_txt, "%Y-%m-%d").date()
        except ValueError:
            errores["fecha_ingreso"] = "La fecha debe tener el formato AAAA-MM-DD."
        else:
            if fecha > date.today():
                errores["fecha_ingreso"] = "La fecha de ingreso no puede ser futura."
            elif fecha < FECHA_MINIMA:
                errores["fecha_ingreso"] = "La fecha de ingreso no es válida."
            else:
                limpio["fecha_ingreso"] = fecha

    # Estatus: opcional; si no viene, no se toca (en alta queda "Activo")
    estatus = limpiar_texto(datos.get("estatus_laboral"))
    if estatus:
        if estatus not in ESTATUS_VALIDOS:
            errores["estatus_laboral"] = "El estatus no es válido."
        else:
            limpio["estatus_laboral"] = estatus

    return limpio, errores


# -----------------------------------------
# VALIDACIONES DE CUENTAS DE USUARIO
# -----------------------------------------

RE_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RE_USUARIO = re.compile(r"^[A-Za-z0-9._-]{3,50}$")

ROLES_ASIGNABLES = ("gerente", "empleado")

CONTRASENA_MIN = 8
CONTRASENA_MAX = 128


def _validar_contrasena(valor, correo):
    """
    Devuelve un mensaje de error si la contraseña
    no cumple las reglas de seguridad.
    """

    if len(valor) < CONTRASENA_MIN or len(valor) > CONTRASENA_MAX:
        return (
            f"La contraseña debe tener entre "
            f"{CONTRASENA_MIN} y {CONTRASENA_MAX} caracteres."
        )

    if re.search(r"[\x00-\x1f\x7f]", valor):
        return "La contraseña contiene caracteres no permitidos."

    if valor != valor.strip():
        return "La contraseña no puede empezar ni terminar con espacios."

    if (
        not re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", valor)
        or not re.search(r"[0-9]", valor)
    ):
        return "La contraseña debe incluir al menos una letra y un número."

    if correo and valor.lower() in (
        correo.lower(),
        correo.split("@")[0].lower()
    ):
        return "La contraseña no puede ser igual al correo."

    return None


def validar_cuenta(datos, es_alta):
    """
    Recibe request.POST.

    En el alta, el correo y la contraseña son obligatorios.
    En la edición, la contraseña es opcional.
    El nombre de usuario no se modifica durante la edición.

    Devuelve:
        (datos_limpios, errores)
    """

    limpio, errores = {}, {}

    # -------------------------------------
    # CORREO ELECTRÓNICO
    # -------------------------------------

    correo = limpiar_texto(
        datos.get("correo")
    ).lower()

    if not correo:
        errores["correo"] = "El correo es obligatorio."

    elif len(correo) > 100 or not RE_CORREO.match(correo):
        errores["correo"] = (
            "El correo no es válido (máximo 100 caracteres)."
        )

    else:
        limpio["correo"] = correo

    # -------------------------------------
    # NOMBRE DE USUARIO
    # -------------------------------------

    limpio["nombre_usuario"] = None

    usuario = limpiar_texto(
        datos.get("nombre_usuario")
    )

    if es_alta and usuario:

        if not RE_USUARIO.match(usuario):
            errores["nombre_usuario"] = (
                "El usuario debe tener de 3 a 50 caracteres: "
                "letras, números, punto, guion y guion bajo."
            )

        else:
            limpio["nombre_usuario"] = usuario

    # -------------------------------------
    # CONTRASEÑA
    # -------------------------------------

    # No limpiar la contraseña porque se utiliza
    # exactamente como la introduce el usuario.
    contrasena = datos.get("contrasena", "") or ""

    if not contrasena:

        if es_alta:
            errores["contrasena"] = (
                "La contraseña es obligatoria."
            )

        else:
            limpio["contrasena"] = None

    else:

        problema = _validar_contrasena(
            contrasena,
            limpio.get("correo")
        )

        if problema:
            errores["contrasena"] = problema

        else:
            limpio["contrasena"] = contrasena

    # -------------------------------------
    # ROL
    # -------------------------------------

    rol = limpiar_texto(
        datos.get("rol")
    ).lower()

    if rol not in ROLES_ASIGNABLES:

        errores["rol"] = (
            "El rol debe ser Gerente o Empleado."
        )

    else:
        limpio["rol"] = rol

    # -------------------------------------
    # ESTATUS DE CUENTA
    # -------------------------------------

    estatus = limpiar_texto(
        datos.get("estatus_cuenta")
    )

    if not estatus:
        limpio["estatus_cuenta"] = None

    elif estatus not in ("0", "1"):

        errores["estatus_cuenta"] = (
            "El estatus de la cuenta debe ser "
            "1 (activa) o 0 (inactiva)."
        )

    else:
        limpio["estatus_cuenta"] = (
            estatus == "1"
        )

    return limpio, errores
