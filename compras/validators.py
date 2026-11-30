import json
import re
from decimal import Decimal, InvalidOperation

MAX_TOTAL = Decimal("99999999.99")
RE_RFC = re.compile(r"^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$")
RE_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RE_TEL = re.compile(r"^\d{10,15}$")
RE_HTML = re.compile(r"[<>]")


def _limpiar_texto(valor):
    return (valor or "").strip()


def validar_proveedor(post_data, es_edicion=False):
    datos = {}
    errores = {}

    if not es_edicion or "nombre_proveedor" in post_data:
        nombre = _limpiar_texto(post_data.get("nombre_proveedor"))
        if not nombre:
            errores["nombre_proveedor"] = "El nombre del proveedor es obligatorio."
        elif len(nombre) > 100 or RE_HTML.search(nombre):
            errores["nombre_proveedor"] = "Nombre de proveedor inválido."
        else:
            datos["nombre_proveedor"] = nombre

    if not es_edicion or "rfc" in post_data:
        rfc = _limpiar_texto(post_data.get("rfc")).upper()
        if not RE_RFC.match(rfc):
            errores["rfc"] = "El RFC debe tener formato válido de 12 o 13 caracteres."
        else:
            datos["rfc"] = rfc

    if not es_edicion or "nombre_contacto" in post_data:
        contacto = _limpiar_texto(post_data.get("nombre_contacto"))
        if len(contacto) > 100 or RE_HTML.search(contacto):
            errores["nombre_contacto"] = "Nombre de contacto inválido."
        else:
            datos["nombre_contacto"] = contacto or None

    if not es_edicion or "telefono" in post_data:
        tel_raw = _limpiar_texto(post_data.get("telefono"))
        if tel_raw:
            tel_digitos = re.sub(r"[\s\-()]", "", tel_raw)
            if not RE_TEL.match(tel_digitos):
                errores["telefono"] = "El teléfono debe tener entre 10 y 15 dígitos."
            else:
                datos["telefono"] = tel_digitos
        else:
            datos["telefono"] = None

    if not es_edicion or "correo" in post_data:
        correo = _limpiar_texto(post_data.get("correo")).lower()
        if correo:
            if len(correo) > 100 or not RE_CORREO.match(correo):
                errores["correo"] = "El correo electrónico no es válido."
            else:
                datos["correo"] = correo
        else:
            datos["correo"] = None

    if not es_edicion or "direccion" in post_data:
        direccion = _limpiar_texto(post_data.get("direccion"))
        if len(direccion) > 200 or RE_HTML.search(direccion):
            errores["direccion"] = "La dirección es inválida o excede 200 caracteres."
        else:
            datos["direccion"] = direccion or None

    if "estatus_proveedor" in post_data:
        est = _limpiar_texto(post_data.get("estatus_proveedor"))
        if est not in ("0", "1"):
            errores["estatus_proveedor"] = "El estatus debe ser 0 o 1."
        else:
            datos["estatus_proveedor"] = int(est)
    elif not es_edicion:
        datos["estatus_proveedor"] = 1

    return datos, errores


def validar_orden(post_data):
    datos = {}
    renglones_limpios = []
    errores = {}

    prov_raw = _limpiar_texto(post_data.get("id_proveedor"))
    if not prov_raw.isdigit() or int(prov_raw) <= 0:
        errores["id_proveedor"] = "Debes seleccionar un proveedor válido."
    else:
        datos["id_proveedor"] = int(prov_raw)

    obs = _limpiar_texto(post_data.get("observaciones"))
    if RE_HTML.search(obs):
        errores["observaciones"] = "Las observaciones contienen caracteres no permitidos."
    else:
        datos["observaciones"] = obs

    renglones_raw = post_data.get("renglones")
    if not renglones_raw:
        errores["renglones"] = "Debes agregar al menos un renglón."
        return datos, renglones_limpios, errores

    try:
        items = json.loads(renglones_raw) if isinstance(renglones_raw, str) else renglones_raw
    except (ValueError, TypeError):
        errores["renglones"] = "El formato JSON de renglones es inválido."
        return datos, renglones_limpios, errores

    if not isinstance(items, list) or len(items) == 0:
        errores["renglones"] = "Debes incluir al menos un producto en los renglones."
        return datos, renglones_limpios, errores

    vistos = set()
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            errores["renglones"] = f"Renglón {idx} con formato inválido."
            break

        try:
            id_prod = int(item.get("id_producto"))
            if id_prod <= 0:
                raise ValueError
        except (ValueError, TypeError):
            errores["renglones"] = f"Producto inválido en el renglón {idx}."
            break

        if id_prod in vistos:
            errores["renglones"] = f"El producto {id_prod} está repetido en los renglones."
            break
        vistos.add(id_prod)

        try:
            cantidad = int(item.get("cantidad"))
            if cantidad <= 0:
                raise ValueError
        except (ValueError, TypeError):
            errores["renglones"] = f"La cantidad en el renglón {idx} debe ser un entero mayor a 0."
            break

        try:
            costo = Decimal(str(item.get("costo_unitario")))
            if not costo.is_finite() or costo <= Decimal("0"):
                raise InvalidOperation
            costo = costo.quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError, TypeError):
            errores["renglones"] = f"El costo unitario en el renglón {idx} debe ser mayor a 0."
            break

        renglones_limpios.append({
            "id_producto": id_prod,
            "cantidad": cantidad,
            "costo_unitario": costo,
        })

    return datos, renglones_limpios, errores


def validar_cambio_estatus(post_data, estatus_actual):
    nuevo = _limpiar_texto(post_data.get("estatus"))
    transiciones_validas = {
        "Borrador": {"Enviada", "Cancelada"},
        "Enviada": {"Cancelada"},
    }
    permitidos = transiciones_validas.get(estatus_actual, set())
    if nuevo not in permitidos:
        return None, {
            "estatus": f"Transición inválida de '{estatus_actual}' a '{nuevo or '(vacío)'}'."
        }
    return nuevo, {}