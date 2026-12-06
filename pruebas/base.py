"""Datos de prueba comunes: roles, usuarios, catálogo, un producto y un proveedor."""
import datetime
import json
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.test import Client, TestCase

from compras.models import Proveedor
from inventario.models import CategoriaProducto, MarcaComercial, Producto, TipoEspecie
from usuarios.models import Empleado, Rol, UsuarioSistema

CLAVE = "Clave1234*"
CORREOS = {
    "admin": "admin@prueba.mx",
    "gerente": "gerente@prueba.mx",
    "empleado": "empleado@prueba.mx",
}
PANELES = {
    "admin": "/panel-admin/",
    "gerente": "/panel-gerente/",
    "empleado": "/panel-empleado/",
}
# Páginas de cada rol (su panel y sus secciones)
PAGINAS = {
    "admin": ["/panel-admin/", "/panel-admin/reportes/", "/graficas/admin/"],
    "gerente": ["/panel-gerente/", "/panel-gerente/compras/", "/panel-gerente/reporte/", "/graficas/gerente/"],
    "empleado": ["/panel-empleado/", "/panel-empleado/incidentes/"],
}


def J(respuesta):
    """Cuerpo JSON de una respuesta."""
    return json.loads(respuesta.content or b"{}")


class BaseWooWGuau(TestCase):
    @classmethod
    def setUpTestData(cls):
        roles = {n: Rol.objects.create(nombre_rol=n) for n in ("Administrador", "Gerente", "Empleado")}
        cls.usuarios = {}
        for rol, nombre_rol in (("admin", "Administrador"), ("gerente", "Gerente"), ("empleado", "Empleado")):
            cls.usuarios[rol] = UsuarioSistema.objects.create(
                nombre_usuario=rol,
                correo=CORREOS[rol],
                hash_contrasena=make_password(CLAVE),
                rol=roles[nombre_rol],
            )
        cls.roles = roles
        cls.empleado = Empleado.objects.create(
            usuario=cls.usuarios["empleado"], numero_empleado="EMP-001",
            nombre_empleado="Luis", apellido_paterno="Soto",
            puesto_trabajo="Cajero", fecha_ingreso=datetime.date(2025, 1, 1),
        )
        cls.especie = TipoEspecie.objects.create(nombre_especie="Perro")
        cls.categoria = CategoriaProducto.objects.create(nombre_categoria="Alimento")
        cls.marca = MarcaComercial.objects.create(nombre_marca="ProPlan")
        cls.producto = Producto.objects.create(
            codigo_sku="ALI-001", nombre_producto="Croquetas adulto 10 kg",
            precio_publico=Decimal("100.00"), costo_unitario=Decimal("60.00"),
            stock_actual=24, stock_minimo=5,
            especie=cls.especie, categoria=cls.categoria, marca=cls.marca,
        )
        cls.proveedor = Proveedor.objects.create(
            nombre_proveedor="Pet MX", rfc="PMX200101AB1", estatus_proveedor=1,
        )

    def entrar(self, rol, cliente=None):
        """Inicia sesión con el rol indicado y devuelve el cliente."""
        cliente = cliente or Client()
        r = cliente.post("/", {"correo": CORREOS[rol], "contrasena": CLAVE})
        self.assertEqual(r.status_code, 302, f"No se pudo iniciar sesión como {rol}")
        return cliente

    def stock(self, producto=None):
        return Producto.objects.get(pk=(producto or self.producto).pk).stock_actual
