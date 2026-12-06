from django.db import models
from django.utils import timezone

class TipoEspecie(models.Model):
    id_especie = models.AutoField(primary_key=True)
    nombre_especie = models.CharField(max_length=50, unique=True)

    class Meta:
        managed = False            # tablas creadas por BD; Django solo las consulta
        db_table = "tipos_especie"


class CategoriaProducto(models.Model):
    id_categoria = models.AutoField(primary_key=True)
    nombre_categoria = models.CharField(max_length=50, unique=True)

    class Meta:
        managed = False
        db_table = "categorias_producto"


class MarcaComercial(models.Model):
    id_marca = models.AutoField(primary_key=True)
    nombre_marca = models.CharField(max_length=50, unique=True)

    class Meta:
        managed = False
        db_table = "marcas_comerciales"


class Producto(models.Model):
    id_producto = models.AutoField(primary_key=True)
    codigo_sku = models.CharField(max_length=30, unique=True)
    nombre_producto = models.CharField(max_length=100)
    descripcion_producto = models.TextField(null=True, blank=True)
    precio_publico = models.DecimalField(max_digits=10, decimal_places=2)
    stock_actual = models.IntegerField(default=0)
    especie = models.ForeignKey(TipoEspecie, on_delete=models.PROTECT, db_column="id_especie")
    categoria = models.ForeignKey(CategoriaProducto, on_delete=models.PROTECT, db_column="id_categoria")
    marca = models.ForeignKey(MarcaComercial, on_delete=models.PROTECT, db_column="id_marca")
    estatus_producto = models.BooleanField(default=True)   # 1 activo, 0 descontinuado
    costo_unitario = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    stock_minimo = models.IntegerField(default=5)
    fecha_caducidad = models.DateField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "inventario_productos"


class MovimientoInventario(models.Model):

    COMPRA = "Compra"
    VENTA = "Venta"
    MERMA = "Merma"
    USO_INTERNO = "Uso Interno"

    TIPOS = [
        (COMPRA, "Compra"),
        (VENTA, "Venta"),
        (MERMA, "Merma"),
        (USO_INTERNO, "Uso Interno"),
    ]

    id_movimiento = models.AutoField(primary_key=True)

    producto = models.ForeignKey(
        "inventario.Producto",
        on_delete=models.PROTECT,
        db_column="id_producto",
        related_name="movimientos"
    )

    tipo_movimiento = models.CharField(
        max_length=11,
        choices=TIPOS
    )

    cantidad = models.IntegerField()

    precio_unitario = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )

    usuario = models.ForeignKey(
        "usuarios.UsuarioSistema",
        on_delete=models.PROTECT,
        db_column="id_usuario",
        related_name="movimientos_inventario"
    )

    orden = models.ForeignKey(
        "compras.OrdenCompra",
        on_delete=models.SET_NULL,
        db_column="id_orden",
        null=True,
        blank=True,
        related_name="movimientos_inventario"
    )

    observaciones = models.CharField(
        max_length=255,
        null=True,
        blank=True
    )

    fecha_alta = models.DateTimeField(
        null=True,
        blank=True
    )

    fecha_modificacion = models.DateTimeField(
        null=True,
        blank=True
    )

    class Meta:
        managed = False
        db_table = "movimientos_inventario"

    def __str__(self):
        return f"{self.tipo_movimiento} - {self.producto}"


class CorteCaja(models.Model):

    PENDIENTE = "Pendiente"
    REVISADO = "Revisado"

    ESTATUS = [
        (PENDIENTE, "Pendiente"),
        (REVISADO, "Revisado"),
    ]

    id_corte = models.AutoField(primary_key=True)

    fecha_corte = models.DateField(unique=True)

    total_ventas = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0.00
    )

    total_piezas_vendidas = models.IntegerField(default=0)

    total_piezas_merma = models.IntegerField(default=0)

    total_piezas_uso_interno = models.IntegerField(default=0)

    estatus_corte = models.CharField(
        max_length=9,
        choices=ESTATUS,
        default=PENDIENTE
    )

    usuario_revisa = models.ForeignKey(
        "usuarios.UsuarioSistema",
        on_delete=models.PROTECT,
        db_column="id_usuario_revisa",
        null=True,
        blank=True,
        related_name="cortes_revisados"
    )

    observaciones = models.TextField(
        null=True,
        blank=True
    )

    fecha_revision = models.DateTimeField(
        null=True,
        blank=True
    )

    fecha_alta = models.DateTimeField(
        null=True,
        blank=True,
        default=timezone.now
    )

    fecha_modificacion = models.DateTimeField(
        null=True,
        blank=True,
        default=timezone.now
    )

    class Meta:
        managed = False
        db_table = "cortes_caja"

    def __str__(self):
        return f"Corte del {self.fecha_corte}"
