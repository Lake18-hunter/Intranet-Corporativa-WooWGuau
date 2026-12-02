from decimal import Decimal
from django.db import models
from django.db.models.functions import Now


class Proveedor(models.Model):
    id_proveedor = models.AutoField(primary_key=True)
    nombre_proveedor = models.CharField(max_length=120)
    rfc = models.CharField(max_length=13, unique=True)
    nombre_contacto = models.CharField(max_length=100, null=True, blank=True)
    telefono = models.CharField(max_length=20, null=True, blank=True)
    correo = models.CharField(max_length=100, null=True, blank=True)
    direccion = models.CharField(max_length=255, null=True, blank=True)
    estatus_proveedor = models.IntegerField(default=1, db_default=1)
    fecha_alta = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        db_default=Now(),
    )
    fecha_modificacion = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        db_default=Now(),
    )

    class Meta:
        managed = False
        db_table = "proveedores"

    def __str__(self):
        return self.nombre_proveedor


class OrdenCompra(models.Model):
    class Estado(models.TextChoices):
        BORRADOR = "Borrador", "Borrador"
        ENVIADA = "Enviada", "Enviada"
        RECIBIDA = "Recibida", "Recibida"
        CANCELADA = "Cancelada", "Cancelada"

    id_orden = models.AutoField(primary_key=True)
    folio_orden = models.CharField(max_length=30, unique=True)
    proveedor = models.ForeignKey(
        "compras.Proveedor",
        on_delete=models.RESTRICT,
        db_column="id_proveedor",
        related_name="ordenes",
    )
    usuario_crea = models.ForeignKey(
        "usuarios.UsuarioSistema",
        on_delete=models.RESTRICT,
        db_column="id_usuario_crea",
        related_name="ordenes_creadas",
    )
    estatus_orden = models.CharField(
        max_length=10,
        choices=Estado.choices,
        default=Estado.BORRADOR,
        db_default=Estado.BORRADOR,
    )
    total_orden = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        db_default=Decimal("0.00"),
    )
    observaciones = models.TextField(null=True, blank=True)
    fecha_recepcion = models.DateTimeField(null=True, blank=True)
    fecha_alta = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        db_default=Now(),
    )
    fecha_modificacion = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        db_default=Now(),
    )

    class Meta:
        managed = False
        db_table = "ordenes_compra"
        ordering = ["-id_orden"]

    def __str__(self):
        return self.folio_orden


class DetalleOrdenCompra(models.Model):
    id_detalle = models.AutoField(primary_key=True)
    orden = models.ForeignKey(
        OrdenCompra,
        on_delete=models.CASCADE,
        db_column="id_orden",
        related_name="detalles",
    )
    producto = models.ForeignKey(
        "inventario.Producto",
        on_delete=models.RESTRICT,
        db_column="id_producto",
        related_name="detalles_orden",
    )
    cantidad_solicitada = models.IntegerField()
    costo_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    fecha_alta = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        db_default=Now(),
    )
    fecha_modificacion = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        db_default=Now(),
    )

    class Meta:
        managed = False
        db_table = "detalle_orden_compra"
        ordering = ["id_detalle"]
        constraints = [
            models.UniqueConstraint(
                fields=("orden", "producto"),
                name="uq_orden_producto",
            ),
        ]

    def __str__(self):
        return f"{self.cantidad_solicitada} x {self.producto}"
