import json
import re
from decimal import Decimal, InvalidOperation

# Se conserva el límite de negocio de la versión ours.
# Es más estricto que el máximo físico de DECIMAL(12,2) en MySQL.
MAX_TOTAL = Decimal("99999999.99")
MAX_RENGLONES = 50
MAX_CANTIDAD = 10000
MAX_COSTO = Decimal("1000000")

_L = "A-Za-zÁÉÍÓÚÜÑáéíóúüñ"
RE_NOMBRE_PROV = re.compile(rf"^[{_L}0-9][{_L}0-9 .,&'()/-]*$")
RE_PERSONA = re.compile(rf"^[{_L}][{_L} .'-]*$")
RE_RFC = re.compile(r"^[A-ZÑ&]{3,4}[0-9]{6}[A-Z0-9]{3}$")
RE_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RE_DIRECCION = re.compile(rf"^[{_L}0-9][{_L}0-9 .,#/°ºª()-]*$")
RE_TELEFONO = re.compile(r"[0-9 ()+-]+")


def _limpiar_texto(valor):
    """Convierte el valor recibido a texto y elimina espacios exteriores."""
    if valor is None:
        return ""
    return str(valor).strip()


def _validar_opcional(post_data, campo, etiqueta, max_len, patron,
                      datos, errores, es_edicion=False):
    """Valida un campo opcional; en edición parcial omite campos ausentes."""
    if es_edicion and campo not in post_data:
        return

    valor = _limpiar_texto(post_data.get(campo))
    if not valor:
        datos[campo] = None
    elif len(valor) > max_len or not patron.fullmatch(valor):
        errores[campo] = (
            f"{etiqueta} no es válido (máximo {max_len} caracteres)."
        )
    else:
        datos[campo] = valor


def validar_proveedor(post_data, es_edicion=False):
    """Recibe request.POST y devuelve (datos_limpios, errores)."""
    datos, errores = {}, {}

    if not es_edicion or "nombre_proveedor" in post_data:
        nombre = _limpiar_texto(post_data.get("nombre_proveedor"))
        if not nombre:
            errores["nombre_proveedor"] = "El nombre del proveedor es obligatorio."
        elif len(nombre) > 100 or not RE_NOMBRE_PROV.fullmatch(nombre):
            errores["nombre_proveedor"] = (
                "El nombre contiene caracteres no permitidos o es muy largo "
                "(máximo 100)."
            )
        else:
            datos["nombre_proveedor"] = nombre

    if not es_edicion or "rfc" in post_data:
        rfc = _limpiar_texto(post_data.get("rfc")).upper().replace(" ", "")
        if not rfc:
            errores["rfc"] = "El RFC es obligatorio."
        elif not RE_RFC.fullmatch(rfc):
            errores["rfc"] = (
                "El RFC debe tener 12 o 13 caracteres con el formato oficial."
            )
        else:
            datos["rfc"] = rfc

    _validar_opcional(
        post_data, "nombre_contacto", "El nombre de contacto", 100,
        RE_PERSONA, datos, errores, es_edicion,
    )
    _validar_opcional(
        post_data, "direccion", "La dirección", 200,
        RE_DIRECCION, datos, errores, es_edicion,
    )

    if not es_edicion or "correo" in post_data:
        correo = _limpiar_texto(post_data.get("correo")).lower()
        if not correo:
            datos["correo"] = None
        elif len(correo) > 100 or not RE_CORREO.fullmatch(correo):
            errores["correo"] = "El correo no es válido."
        else:
            datos["correo"] = correo

    if not es_edicion or "telefono" in post_data:
        telefono = _limpiar_texto(post_data.get("telefono"))
        if not telefono:
            datos["telefono"] = None
        else:
            digitos = re.sub(r"\D", "", telefono)
            if (not RE_TELEFONO.fullmatch(telefono)
                    or not 10 <= len(digitos) <= 15):
                errores["telefono"] = (
                    "El teléfono debe tener entre 10 y 15 dígitos."
                )
            else:
                datos["telefono"] = digitos

    if "estatus_proveedor" in post_data:
        estatus = _limpiar_texto(post_data.get("estatus_proveedor"))
        if estatus not in ("0", "1"):
            errores["estatus_proveedor"] = (
                "El estatus debe ser 1 (activo) o 0 (inactivo)."
            )
        else:
            datos["estatus_proveedor"] = int(estatus)
    elif not es_edicion:
        datos["estatus_proveedor"] = 1

    return datos, errores


def _entero_positivo(valor):
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        numero = valor
    elif isinstance(valor, str) and re.fullmatch(r"[0-9]{1,9}", valor.strip()):
        numero = int(valor.strip())
    else:
        return None
    return numero if numero > 0 else None


def _costo(valor):
    if isinstance(valor, bool):
        return None
    try:
        importe = Decimal(str(valor).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None

    if (not importe.is_finite()
            or importe.as_tuple().exponent < -2
            or importe <= 0
            or importe > MAX_COSTO):
        return None

    try:
        return importe.quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def validar_orden(post_data):
    """Devuelve (datos, renglones_limpios, errores).

    El costo unitario de cada renglón es opcional. Si falta, la vista puede
    tomar el costo actual del producto.
    """
    datos, errores = {}, {}
    renglones_limpios = []

    proveedor = _entero_positivo(post_data.get("id_proveedor"))
    if proveedor is None:
        errores["id_proveedor"] = "Selecciona un proveedor."
    else:
        datos["id_proveedor"] = proveedor

    observaciones = _limpiar_texto(post_data.get("observaciones"))
    if (len(observaciones) > 500
            or "<" in observaciones
            or ">" in observaciones):
        errores["observaciones"] = (
            "Las observaciones no son válidas "
            "(máximo 500 caracteres, sin < ni >)."
        )
    else:
        datos["observaciones"] = observaciones or None

    renglones_raw = post_data.get("renglones")
    try:
        items = (json.loads(renglones_raw)
                 if isinstance(renglones_raw, str)
                 else renglones_raw)
    except (TypeError, ValueError):
        errores["renglones"] = (
            "Los renglones deben enviarse como una lista en formato JSON."
        )
        return datos, renglones_limpios, errores

    if not isinstance(items, list) or not items:
        errores["renglones"] = "La orden debe tener al menos un renglón."
        return datos, renglones_limpios, errores

    if len(items) > MAX_RENGLONES:
        errores["renglones"] = (
            f"Una orden admite hasta {MAX_RENGLONES} renglones."
        )
        return datos, renglones_limpios, errores

    problemas = []
    productos_vistos = set()

    for numero, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            problemas.append(f"Renglón {numero}: formato no válido.")
            continue

        id_producto = _entero_positivo(item.get("id_producto"))
        cantidad = _entero_positivo(item.get("cantidad"))
        costo_raw = item.get("costo_unitario")
        costo = None

        producto_repetido = False
        if id_producto is None:
            problemas.append(f"Renglón {numero}: producto no válido.")
        elif id_producto in productos_vistos:
            problemas.append(f"Renglón {numero}: el producto está repetido.")
            producto_repetido = True
        else:
            productos_vistos.add(id_producto)

        if cantidad is None or cantidad > MAX_CANTIDAD:
            problemas.append(
                f"Renglón {numero}: la cantidad debe ser un entero "
                f"entre 1 y {MAX_CANTIDAD}."
            )

        if costo_raw not in (None, ""):
            costo = _costo(costo_raw)
            if costo is None:
                problemas.append(
                    f"Renglón {numero}: el costo debe ser mayor a cero, "
                    "con máximo 2 decimales y no exceder 1,000,000."
                )

        if (id_producto is not None
                and not producto_repetido
                and cantidad is not None
                and cantidad <= MAX_CANTIDAD
                and (costo_raw in (None, "") or costo is not None)):
            renglones_limpios.append({
                "id_producto": id_producto,
                "cantidad": cantidad,
                "costo_unitario": costo,
            })

    if problemas:
        errores["renglones"] = " ".join(problemas[:5])

    return datos, renglones_limpios, errores


def validar_cambio_estatus(post_data, estatus_actual):
    """Devuelve (nuevo_estatus, errores) según las transiciones permitidas."""
    nuevo = _limpiar_texto(post_data.get("estatus"))
    transiciones_validas = {
        "Borrador": {"Enviada", "Cancelada"},
        "Enviada": {"Cancelada"},
    }

    permitidos = transiciones_validas.get(estatus_actual, set())
    if nuevo not in permitidos:
        return None, {
            "estatus": (
                f"Transición inválida de '{estatus_actual}' a "
                f"'{nuevo or '(vacío)'}'."
            )
        }

    return nuevo, {}
