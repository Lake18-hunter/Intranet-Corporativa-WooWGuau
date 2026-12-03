import re

OPERACIONES = ("restar",)
CANTIDAD_MAX = 1000


def validar_operacion(datos):
    """Recibe request.POST. Devuelve (datos_limpios, errores)."""
    limpio, errores = {}, {}

    operacion = str(datos.get("operacion", "")).strip().lower()

    if operacion == "sumar":
        errores["operacion"] = (
            "La suma manual ya no está disponible: el stock sube con las "
            "órdenes de compra recibidas y los ajustes los hace el gerente."
        )

    elif operacion not in OPERACIONES:
        errores["operacion"] = "La operación debe ser 'restar'."

    else:
        limpio["operacion"] = operacion

    cantidad_txt = str(datos.get("cantidad", "")).strip() or "1"

    if not re.fullmatch(r"[0-9]{1,4}", cantidad_txt):
        errores["cantidad"] = (
            "La cantidad debe ser un número entero positivo."
        )

    else:
        cantidad = int(cantidad_txt)

        if cantidad < 1 or cantidad > CANTIDAD_MAX:
            errores["cantidad"] = (
                f"La cantidad debe estar entre 1 y {CANTIDAD_MAX}."
            )
        else:
            limpio["cantidad"] = cantidad

    return limpio, errores

TIPOS_SALIDA = {
    "venta": "Venta",
    "merma": "Merma",
    "uso interno": "Uso Interno",
    "uso_interno": "Uso Interno",
}

def validar_salida(datos):
    """
    Valida los datos de una salida de mercancía.

    Recibe request.POST.
    Devuelve (datos_limpios, errores).
    """

    limpio, errores = {}, {}

    # Tipo de movimiento
    tipo = str(datos.get("tipo_movimiento", "")).strip().lower()

    if tipo not in TIPOS_SALIDA:
        errores["tipo_movimiento"] = (
            "El tipo debe ser Venta, Merma o Uso Interno."
        )
    else:
        limpio["tipo_movimiento"] = TIPOS_SALIDA[tipo]

    # Cantidad
    cantidad_txt = str(datos.get("cantidad", "")).strip()

    if not re.fullmatch(r"[0-9]{1,4}", cantidad_txt):
        errores["cantidad"] = (
            "La cantidad debe ser un número entero positivo."
        )
    else:
        cantidad = int(cantidad_txt)

        if cantidad < 1 or cantidad > CANTIDAD_MAX:
            errores["cantidad"] = (
                f"La cantidad debe estar entre 1 y {CANTIDAD_MAX}."
            )
        else:
            limpio["cantidad"] = cantidad

    # Observaciones opcionales
    observaciones = str(datos.get("observaciones") or "").strip()

    if len(observaciones) > 255:
        errores["observaciones"] = (
            "Las observaciones no pueden superar 255 caracteres."
        )
    elif re.search(r"[\x00-\x1f\x7f]", observaciones):
        errores["observaciones"] = (
            "Las observaciones contienen caracteres no permitidos."
        )
    else:
        limpio["observaciones"] = observaciones or None

    return limpio, errores
