from django.db import models


class IncidenteTienda(models.Model):

    TIPOS = ["Stock", "Situacion en Tienda"]
    ESTATUS = ["Pendiente", "Revisado", "Resuelto"]

    id_incidente_tienda = models.AutoField(primary_key=True)
    usuario_reporta = models.ForeignKey(
        "usuarios.UsuarioSistema",
        on_delete=models.PROTECT,
        db_column="id_usuario_reporta",
        related_name="incidentes_reportados",
    )
    tipo_incidente = models.CharField(max_length=19, choices=[(t, t) for t in TIPOS])
    producto = models.ForeignKey(
        "inventario.Producto",
        on_delete=models.SET_NULL,
        db_column="id_producto",
        null=True,
        blank=True,
        related_name="incidentes",
    )
    descripcion = models.TextField()
    estatus_incidente = models.CharField(
        max_length=9, choices=[(e, e) for e in ESTATUS], default="Pendiente"
    )
    usuario_revisa = models.ForeignKey(
        "usuarios.UsuarioSistema",
        on_delete=models.PROTECT,
        db_column="id_usuario_revisa",
        null=True,
        blank=True,
        related_name="incidentes_revisados",
    )
    comentario_revision = models.TextField(null=True, blank=True)
    fecha_revision = models.DateTimeField(null=True, blank=True)
    fecha_alta = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        managed = False            # tabla creada por BD/script_ddl
        db_table = "incidentes_tienda"
