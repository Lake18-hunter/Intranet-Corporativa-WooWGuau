import json
from decimal import Decimal

from django.test import SimpleTestCase

from .validators import (
    MAX_CANTIDAD,
    MAX_COSTO,
    MAX_RENGLONES,
    validar_cambio_estatus,
    validar_orden,
    validar_proveedor,
)


class ValidarProveedorTests(SimpleTestCase):
    def test_proveedor_valido_normaliza_datos(self):
        post_data = {
            "nombre_proveedor": "Distribuidora Mascotas SA",
            "rfc": "abc123456xyz",
            "nombre_contacto": "Ana López",
            "telefono": "55 1234-5678",
            "correo": "VENTAS@EJEMPLO.COM",
            "direccion": "Av. Central 123",
            "estatus_proveedor": "1",
        }

        datos, errores = validar_proveedor(post_data)

        self.assertEqual(errores, {})
        self.assertEqual(datos["rfc"], "ABC123456XYZ")
        self.assertEqual(datos["telefono"], "5512345678")
        self.assertEqual(datos["correo"], "ventas@ejemplo.com")
        self.assertEqual(datos["estatus_proveedor"], 1)

    def test_proveedor_rechaza_rfc_invalido(self):
        post_data = {
            "nombre_proveedor": "Distribuidora Mascotas SA",
            "rfc": "RFC-INCORRECTO",
        }

        datos, errores = validar_proveedor(post_data)

        self.assertIn("rfc", errores)
        self.assertNotIn("rfc", datos)

    def test_proveedor_asigna_estatus_activo_por_defecto(self):
        post_data = {
            "nombre_proveedor": "Distribuidora Mascotas SA",
            "rfc": "ABC123456XYZ",
        }

        datos, errores = validar_proveedor(post_data)

        self.assertEqual(errores, {})
        self.assertEqual(datos["estatus_proveedor"], 1)


class ValidarOrdenTests(SimpleTestCase):
    def test_orden_devuelve_tres_valores_y_permite_costo_opcional(self):
        post_data = {
            "id_proveedor": "1",
            "observaciones": "Pedido mensual",
            "renglones": json.dumps([
                {"id_producto": 1, "cantidad": 2, "costo_unitario": None}
            ]),
        }

        datos, renglones, errores = validar_orden(post_data)

        self.assertEqual(errores, {})
        self.assertEqual(datos["id_proveedor"], 1)
        self.assertEqual(datos["observaciones"], "Pedido mensual")
        self.assertEqual(len(renglones), 1)
        self.assertEqual(renglones[0]["id_producto"], 1)
        self.assertEqual(renglones[0]["cantidad"], 2)
        self.assertIsNone(renglones[0]["costo_unitario"])

    def test_orden_convierte_costo_a_decimal(self):
        post_data = {
            "id_proveedor": "1",
            "renglones": json.dumps([
                {"id_producto": 1, "cantidad": 2, "costo_unitario": "60.50"}
            ]),
        }

        datos, renglones, errores = validar_orden(post_data)

        self.assertEqual(errores, {})
        self.assertEqual(renglones[0]["costo_unitario"], Decimal("60.50"))

    def test_orden_rechaza_producto_repetido(self):
        post_data = {
            "id_proveedor": "1",
            "renglones": json.dumps([
                {"id_producto": 1, "cantidad": 1},
                {"id_producto": 1, "cantidad": 2},
            ]),
        }

        datos, renglones, errores = validar_orden(post_data)

        self.assertIn("renglones", errores)

    def test_orden_rechaza_cantidad_superior_al_limite(self):
        post_data = {
            "id_proveedor": "1",
            "renglones": json.dumps([
                {
                    "id_producto": 1,
                    "cantidad": MAX_CANTIDAD + 1,
                }
            ]),
        }

        datos, renglones, errores = validar_orden(post_data)

        self.assertIn("renglones", errores)

    def test_orden_rechaza_mas_de_50_renglones(self):
        post_data = {
            "id_proveedor": "1",
            "renglones": json.dumps([
                {"id_producto": numero, "cantidad": 1}
                for numero in range(1, MAX_RENGLONES + 2)
            ]),
        }

        datos, renglones, errores = validar_orden(post_data)

        self.assertIn("renglones", errores)

    def test_orden_rechaza_costo_superior_al_limite(self):
        post_data = {
            "id_proveedor": "1",
            "renglones": json.dumps([
                {
                    "id_producto": 1,
                    "cantidad": 1,
                    "costo_unitario": str(MAX_COSTO + Decimal("0.01")),
                }
            ]),
        }

        datos, renglones, errores = validar_orden(post_data)

        self.assertIn("renglones", errores)


class ValidarCambioEstatusTests(SimpleTestCase):
    def test_borrador_puede_cambiar_a_enviada(self):
        nuevo, errores = validar_cambio_estatus(
            {"estatus": "Enviada"}, "Borrador"
        )

        self.assertEqual(nuevo, "Enviada")
        self.assertEqual(errores, {})

    def test_enviada_no_puede_cambiar_a_recibida_por_este_validador(self):
        nuevo, errores = validar_cambio_estatus(
            {"estatus": "Recibida"}, "Enviada"
        )

        self.assertIsNone(nuevo)
        self.assertIn("estatus", errores)

    def test_recibida_no_puede_cambiar_de_estatus(self):
        nuevo, errores = validar_cambio_estatus(
            {"estatus": "Cancelada"}, "Recibida"
        )

        self.assertIsNone(nuevo)
        self.assertIn("estatus", errores)
