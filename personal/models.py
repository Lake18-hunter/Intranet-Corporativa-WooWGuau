from django.db import models


class HorarioEmpleado(models.Model):
    """Un renglón por empleado y día (uq_empleado_dia)."""

    DIAS = ["Lunes", "Martes", "Miercoles", "Jueves", "Viernes", "Sabado", "Domingo"]

    id_horario = models.AutoField(primary_key=True)
    empleado = models.ForeignKey(
        "usuarios.Empleado",
        on_delete=models.CASCADE,
        db_column="id_empleado",
        related_name="horarios",
    )
    dia_semana = models.CharField(max_length=9, choices=[(d, d) for d in DIAS])
    hora_entrada = models.TimeField()
    hora_salida = models.TimeField()

    class Meta:
        managed = False            # tabla creada por BD/script_ddl
        db_table = "horarios_empleado"


class Asistencia(models.Model):

    ESTATUS = ["Asistio", "Retardo", "Falta", "Permiso"]

    id_asistencia = models.AutoField(primary_key=True)
    empleado = models.ForeignKey(
        "usuarios.Empleado",
        on_delete=models.CASCADE,
        db_column="id_empleado",
        related_name="asistencias",
    )
    fecha_asistencia = models.DateField()
    hora_entrada_real = models.TimeField(null=True, blank=True)
    hora_salida_real = models.TimeField(null=True, blank=True)
    estatus_asistencia = models.CharField(
        max_length=8, choices=[(e, e) for e in ESTATUS], default="Falta"
    )
    observaciones = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        managed = False
        db_table = "asistencias"


class IncidenciaLaboral(models.Model):

    TIPOS = ["Incapacidad", "Desaprobacion", "Accidente", "Conducta", "Otro"]
    ESTATUS = ["Abierta", "En Revision", "Cerrada"]

    id_incidencia = models.AutoField(primary_key=True)
    empleado = models.ForeignKey(
        "usuarios.Empleado",
        on_delete=models.CASCADE,
        db_column="id_empleado",
        related_name="incidencias",
    )
    usuario_registra = models.ForeignKey(
        "usuarios.UsuarioSistema",
        on_delete=models.PROTECT,
        db_column="id_usuario_registra",
        related_name="incidencias_registradas",
    )
    tipo_incidencia = models.CharField(max_length=13, choices=[(t, t) for t in TIPOS])
    fecha_incidencia = models.DateField()
    descripcion = models.TextField()
    estatus_incidencia = models.CharField(
        max_length=11, choices=[(e, e) for e in ESTATUS], default="Abierta"
    )

    class Meta:
        managed = False
        db_table = "incidencias_laborales"
