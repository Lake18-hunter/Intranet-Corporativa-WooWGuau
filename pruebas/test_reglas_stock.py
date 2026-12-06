"""
PRUEBAS DE REGLAS DE STOCK

Comprueban que las existencias solo cambien por los caminos permitidos y que
cada cambio deje su movimiento en el historial:
- Suben: al recibir una orden de compra o con un ajuste del gerente.
- Bajan: con ventas, merma o uso interno del empleado, o con un ajuste del gerente.
- Nunca quedan negativas ni se registran salidas con el corte del día cerrado.
"""
import json
from decimal import Decimal

from django.utils import timezone

from inventario.models import CorteCaja, MovimientoInventario, Producto

from .base import BaseWooWGuau, J


class SalidasDelEmpleadoTests(BaseWooWGuau):

    def salida(self, tipo="Venta", cantidad="1", producto=None):
        pk = (producto or self.producto).pk
        return self.entrar("empleado").post(f"/inventario/productos/{pk}/salida/",
                                            {"tipo_movimiento": tipo, "cantidad": cantidad})

    def test_venta_merma_y_uso_interno_restan(self):
        self.assertEqual(self.salida("Venta", "2").status_code, 201)
        self.assertEqual(self.salida("Merma", "2").status_code, 201)
        self.assertEqual(self.salida("Uso Interno", "1").status_code, 201)
        self.assertEqual(self.stock(), 19)  # 24 - 5
        self.assertEqual(MovimientoInventario.objects.count(), 3)

    def test_venta_guarda_precio_publico_y_merma_no(self):
        self.salida("Venta", "1")
        self.salida("Merma", "1")
        venta, merma = MovimientoInventario.objects.order_by("pk")
        self.assertEqual(venta.precio_unitario, Decimal("100.00"))
        self.assertIsNone(merma.precio_unitario)

    def test_salida_mayor_al_stock_es_rechazada(self):
        r = self.salida("Venta", "25")
        self.assertEqual(r.status_code, 409)
        self.assertIn("Disponible: 24", J(r)["error"])
        self.assertEqual(self.stock(), 24)
        self.assertEqual(MovimientoInventario.objects.count(), 0)

    def test_se_puede_vender_exactamente_todo_el_stock(self):
        self.assertEqual(self.salida("Venta", "24").status_code, 201)
        self.assertEqual(self.stock(), 0)

    def test_producto_agotado_no_permite_salidas(self):
        Producto.objects.filter(pk=self.producto.pk).update(stock_actual=0)
        for tipo in ("Venta", "Merma", "Uso Interno"):
            with self.subTest(tipo=tipo):
                self.assertEqual(self.salida(tipo, "1").status_code, 409)
        self.assertEqual(self.stock(), 0)
        self.assertEqual(MovimientoInventario.objects.count(), 0)

    def test_producto_descontinuado_no_permite_salidas(self):
        Producto.objects.filter(pk=self.producto.pk).update(estatus_producto=False)
        self.assertEqual(self.salida("Venta", "1").status_code, 409)
        self.assertEqual(self.stock(), 24)

    def test_producto_inexistente(self):
        r = self.entrar("empleado").post("/inventario/productos/9999/salida/",
                                         {"tipo_movimiento": "Venta", "cantidad": "1"})
        self.assertEqual(r.status_code, 404)

    def test_cantidades_invalidas(self):
        for cantidad in ("0", "-3", "abc", "", "1.5", "99999"):
            with self.subTest(cantidad=cantidad):
                self.assertEqual(self.salida("Venta", cantidad).status_code, 400)
        self.assertEqual(self.stock(), 24)

    def test_tipo_de_salida_invalido(self):
        self.assertEqual(self.salida("Regalo", "1").status_code, 400)
        self.assertEqual(self.salida("Compra", "1").status_code, 400)  # entradas solo por orden
        self.assertEqual(self.stock(), 24)

    def test_corte_revisado_bloquea_salidas_del_dia(self):
        self.assertEqual(self.salida("Venta", "2").status_code, 201)
        gerente = self.entrar("gerente")
        corte = J(gerente.get("/inventario/cortes/diario/"))["corte"]
        self.assertEqual(gerente.post(f"/inventario/cortes/{corte['id_corte']}/revisar/").status_code, 200)

        r = self.salida("Venta", "1")
        self.assertEqual(r.status_code, 409)
        self.assertIn("ya fue revisado", J(r)["error"])
        self.assertEqual(self.stock(), 22)

    def test_corte_revisado_no_cambia(self):
        gerente = self.entrar("gerente")
        self.salida("Venta", "2")
        corte = J(gerente.get("/inventario/cortes/diario/"))["corte"]
        gerente.post(f"/inventario/cortes/{corte['id_corte']}/revisar/")
        self.assertEqual(gerente.post(f"/inventario/cortes/{corte['id_corte']}/revisar/").status_code, 409)
        revisado = CorteCaja.objects.get(pk=corte["id_corte"])
        self.assertEqual(revisado.total_ventas, Decimal("200.00"))
        self.assertEqual(revisado.estatus_corte, CorteCaja.REVISADO)
        self.assertEqual(revisado.fecha_corte, timezone.localdate())

    def test_suma_manual_ya_no_existe(self):
        r = self.entrar("empleado").post(f"/inventario/productos/{self.producto.pk}/stock/",
                                         {"operacion": "sumar", "cantidad": "5"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.stock(), 24)

    def test_resta_rapida_no_deja_stock_negativo(self):
        r = self.entrar("empleado").post(f"/inventario/productos/{self.producto.pk}/stock/",
                                         {"operacion": "restar", "cantidad": "30"})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.stock(), 24)


class AjustesDelGerenteTests(BaseWooWGuau):

    def ajuste(self, stock_nuevo, motivo="Conteo físico semanal"):
        return self.entrar("gerente").post(f"/inventario/productos/{self.producto.pk}/ajuste/",
                                           {"stock_nuevo": stock_nuevo, "motivo": motivo})

    def test_ajuste_a_la_baja_registra_merma(self):
        self.assertEqual(self.ajuste("20").status_code, 200)
        self.assertEqual(self.stock(), 20)
        mov = MovimientoInventario.objects.get()
        self.assertEqual((mov.tipo_movimiento, mov.cantidad), ("Merma", 4))
        self.assertTrue(mov.observaciones.startswith("Ajuste por conteo físico"))

    def test_ajuste_al_alza_registra_compra(self):
        self.assertEqual(self.ajuste("30").status_code, 200)
        mov = MovimientoInventario.objects.get()
        self.assertEqual((mov.tipo_movimiento, mov.cantidad), ("Compra", 6))

    def test_ajuste_sin_cambio(self):
        self.assertEqual(self.ajuste("24").status_code, 409)

    def test_ajuste_invalido(self):
        for valor in ("-1", "abc", ""):
            with self.subTest(valor=valor):
                self.assertEqual(self.ajuste(valor).status_code, 400)
        self.assertEqual(self.ajuste("10", motivo="x").status_code, 400)  # motivo muy corto
        self.assertEqual(self.stock(), 24)

    def test_ajuste_a_cero_deja_producto_agotado(self):
        self.ajuste("0")
        r = self.entrar("empleado").post(f"/inventario/productos/{self.producto.pk}/salida/",
                                         {"tipo_movimiento": "Venta", "cantidad": "1"})
        self.assertEqual(r.status_code, 409)


class PreciosYProductosTests(BaseWooWGuau):

    def test_precio_menor_al_costo_rechazado(self):
        r = self.entrar("gerente").post(f"/inventario/productos/{self.producto.pk}/precios/",
                                        {"costo_unitario": "130", "precio_publico": "120", "stock_minimo": "5"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Producto.objects.get(pk=self.producto.pk).precio_publico, Decimal("100.00"))

    def test_cambio_de_precio_no_toca_el_stock(self):
        r = self.entrar("gerente").post(f"/inventario/productos/{self.producto.pk}/precios/",
                                        {"costo_unitario": "65", "precio_publico": "120", "stock_minimo": "8"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.stock(), 24)

    def test_producto_nuevo_empieza_en_cero(self):
        r = self.entrar("gerente").post("/inventario/productos/crear/", {
            "codigo_sku": "ALI-777", "nombre_producto": "Croquetas cachorro 2 kg",
            "id_especie": self.especie.pk, "id_categoria": self.categoria.pk, "id_marca": self.marca.pk,
            "costo_unitario": "50", "precio_publico": "80", "stock_actual": "500",  # se ignora
        })
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(J(r)["producto"]["stock_actual"], 0)

    def test_sku_duplicado_rechazado(self):
        r = self.entrar("gerente").post("/inventario/productos/crear/", {
            "codigo_sku": "ali-001", "nombre_producto": "Otro", "id_especie": self.especie.pk,
            "id_categoria": self.categoria.pk, "id_marca": self.marca.pk,
            "costo_unitario": "10", "precio_publico": "20",
        })
        self.assertEqual(r.status_code, 400)

    def test_caducidad_pasada_rechazada(self):
        r = self.entrar("gerente").post("/inventario/productos/crear/", {
            "codigo_sku": "ALI-778", "nombre_producto": "Lata vieja", "id_especie": self.especie.pk,
            "id_categoria": self.categoria.pk, "id_marca": self.marca.pk,
            "costo_unitario": "10", "precio_publico": "20", "fecha_caducidad": "2020-01-01",
        })
        self.assertEqual(r.status_code, 400)


class OrdenesDeCompraTests(BaseWooWGuau):

    def crear_orden(self, cantidad=10):
        r = self.gerente.post("/compras/ordenes/crear/", {
            "id_proveedor": self.proveedor.pk,
            "renglones": json.dumps([{"id_producto": self.producto.pk, "cantidad": cantidad, "costo_unitario": "60"}]),
        })
        self.assertEqual(r.status_code, 201, r.content)
        return J(r)["orden"]["id_orden"]

    def setUp(self):
        self.gerente = self.entrar("gerente")

    def test_orden_borrador_no_suma_stock(self):
        self.crear_orden()
        self.assertEqual(self.stock(), 24)

    def test_borrador_no_se_puede_recibir(self):
        oid = self.crear_orden()
        self.assertEqual(self.gerente.post(f"/compras/ordenes/{oid}/recibir/").status_code, 409)
        self.assertEqual(self.stock(), 24)

    def test_recibir_orden_suma_stock(self):
        oid = self.crear_orden(10)
        self.gerente.post(f"/compras/ordenes/{oid}/estatus/", {"estatus": "Enviada"})
        self.assertEqual(self.gerente.post(f"/compras/ordenes/{oid}/recibir/").status_code, 200)
        self.assertEqual(self.stock(), 34)

    def test_orden_no_se_recibe_dos_veces(self):
        oid = self.crear_orden(10)
        self.gerente.post(f"/compras/ordenes/{oid}/estatus/", {"estatus": "Enviada"})
        self.gerente.post(f"/compras/ordenes/{oid}/recibir/")
        self.assertEqual(self.gerente.post(f"/compras/ordenes/{oid}/recibir/").status_code, 409)
        self.assertEqual(self.stock(), 34)

    def test_orden_enviada_no_se_edita(self):
        oid = self.crear_orden()
        self.gerente.post(f"/compras/ordenes/{oid}/estatus/", {"estatus": "Enviada"})
        r = self.gerente.post(f"/compras/ordenes/{oid}/editar/", {
            "id_proveedor": self.proveedor.pk,
            "renglones": json.dumps([{"id_producto": self.producto.pk, "cantidad": 1}]),
        })
        self.assertEqual(r.status_code, 409)
