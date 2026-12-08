"""Validaciones de horarios, asistencias e incidencias laborales.

Cada función recibe request.POST y devuelve (datos_limpios, errores).
Los valores aceptados son exactamente los ENUM de BD/script_ddl.
"""
import re
from datetime import date, datetime, timedelta

from usuarios.validators import limpiar_texto

from .models import Asistencia, HorarioEmpleado, IncidenciaLaboral

FECHA_MINIMA = date(2020, 1, 1)


def _entero_positivo(valor):
    texto = limpiar_texto(valor)
    if not re.fullmatch(r"[0-9]{1,9}", texto):
        return None
    numero = int(texto)
    return numero if numero > 0 else None


def _hora(valor):
    texto = limpiar_texto(valor)
    if not texto:
        return None
    for formato in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(texto, formato).time()
        except ValueError:
            pass
    raise ValueError


def _fecha(datos, campo, etiqueta, limpio, errores, permitir_futuro_dias=0):
    texto = limpiar_texto(datos.get(campo))
    if not texto:
        errores[campo] = f"{etiqueta} es obligatoria."
        return
    try:
        fecha = datetime.strptime(texto, "%Y-%m-%d").date()
    except ValueError:
        errores[campo] = "La fecha debe tener el formato AAAA-MM-DD."
        return
    if fecha < FECHA_MINIMA:
        errores[campo] = f"{etiqueta} no es válida."
    elif fecha > date.today() + timedelta(days=permitir_futuro_dias):
        errores[campo] = f"{etiqueta} no puede ser futura."
    else:
        limpio[campo] = fecha


def _texto(datos, campo, etiqueta, max_len, limpio, errores, obligatorio):
    valor = limpiar_texto(datos.get(campo))
    if not valor:
        if obligatorio:
            errores[campo] = f"{etiqueta} es obligatoria."
        else:
            limpio[campo] = None
    elif len(valor) > max_len:
        errores[campo] = f"{etiqueta} no puede pasar de {max_len} caracteres."
    elif "<" in valor or ">" in valor:
        errores[campo] = f"{etiqueta} no puede contener < ni >."
    else:
        limpio[campo] = valor


def _opcion(datos, campo, etiqueta, opciones, limpio, errores):
    valor = limpiar_texto(datos.get(campo))
    if valor not in opciones:
        errores[campo] = f"{etiqueta} debe ser: {', '.join(opciones)}."
    else:
        limpio[campo] = valor


# -----------------------------------------
# HORARIOS
# -----------------------------------------

def validar_horario(datos, es_alta):
    """Alta: id_empleado y uno o más dias_semana. Edición: horas y, opcionalmente, dia_semana."""
    limpio, errores = {}, {}

    if not es_alta:
        dia = limpiar_texto(datos.get("dia_semana"))
        if dia:
            if dia in HorarioEmpleado.DIAS:
                limpio["dia_semana"] = dia
            else:
                errores["dia_semana"] = "El día no es válido."

    if es_alta:
        id_empleado = _entero_positivo(datos.get("id_empleado"))
        if id_empleado is None:
            errores["id_empleado"] = "Selecciona un empleado."
        else:
            limpio["id_empleado"] = id_empleado

        dias = [limpiar_texto(d) for d in datos.getlist("dias_semana")]
        dias = [d for d in HorarioEmpleado.DIAS if d in dias]   # sin repetidos y en orden
        if not dias:
            errores["dias_semana"] = "Selecciona al menos un día."
        elif len(dias) != len({limpiar_texto(d) for d in datos.getlist("dias_semana")}):
            errores["dias_semana"] = "Hay días no válidos."
        else:
            limpio["dias_semana"] = dias

    try:
        entrada = _hora(datos.get("hora_entrada"))
        salida = _hora(datos.get("hora_salida"))
    except ValueError:
        errores["hora_entrada"] = "Las horas deben tener el formato HH:MM."
        return limpio, errores

    if entrada is None or salida is None:
        errores["hora_entrada"] = "La hora de entrada y la de salida son obligatorias."
    elif entrada >= salida:
        errores["hora_salida"] = "La hora de salida debe ser posterior a la de entrada."
    else:
        limpio["hora_entrada"] = entrada
        limpio["hora_salida"] = salida

    return limpio, errores


# -----------------------------------------
# ASISTENCIAS
# -----------------------------------------

def validar_asistencia(datos, es_alta):
    limpio, errores = {}, {}

    if es_alta:
        id_empleado = _entero_positivo(datos.get("id_empleado"))
        if id_empleado is None:
            errores["id_empleado"] = "Selecciona un empleado."
        else:
            limpio["id_empleado"] = id_empleado

    _fecha(datos, "fecha_asistencia", "La fecha", limpio, errores)
    _opcion(datos, "estatus_asistencia", "El estatus", Asistencia.ESTATUS, limpio, errores)
    _texto(datos, "observaciones", "La observación", 255, limpio, errores, obligatorio=False)

    try:
        entrada = _hora(datos.get("hora_entrada_real"))
        salida = _hora(datos.get("hora_salida_real"))
    except ValueError:
        errores["hora_entrada_real"] = "Las horas deben tener el formato HH:MM."
        return limpio, errores

    if entrada and salida and entrada >= salida:
        errores["hora_salida_real"] = "La hora de salida debe ser posterior a la de entrada."
    estatus = limpio.get("estatus_asistencia")
    if estatus in ("Asistio", "Retardo") and entrada is None:
        errores["hora_entrada_real"] = "Indica la hora de entrada."
    if estatus in ("Falta", "Permiso"):
        entrada = salida = None          # sin horas si no asistió
    limpio["hora_entrada_real"] = entrada
    limpio["hora_salida_real"] = salida

    return limpio, errores


# -----------------------------------------
# INCIDENCIAS LABORALES
# -----------------------------------------

def validar_incidencia(datos, es_alta):
    limpio, errores = {}, {}

    if es_alta:
        id_empleado = _entero_positivo(datos.get("id_empleado"))
        if id_empleado is None:
            errores["id_empleado"] = "Selecciona un empleado."
        else:
            limpio["id_empleado"] = id_empleado

    _opcion(datos, "tipo_incidencia", "El tipo", IncidenciaLaboral.TIPOS, limpio, errores)
    _fecha(datos, "fecha_incidencia", "La fecha", limpio, errores)
    _texto(datos, "descripcion", "La descripción", 2000, limpio, errores, obligatorio=True)

    if es_alta:
        limpio["estatus_incidencia"] = "Abierta"
    else:
        _opcion(datos, "estatus_incidencia", "El estatus", IncidenciaLaboral.ESTATUS, limpio, errores)

    return limpio, errores
