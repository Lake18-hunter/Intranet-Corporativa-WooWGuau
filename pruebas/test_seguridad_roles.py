"""
PRUEBAS DE SEGURIDAD POR ROL

Comprueban que cada rol (administrador, gerente, empleado) solo pueda ver y
hacer lo que le corresponde, que la sesión se valide en cada petición y que
la aplicación rechace peticiones sin token CSRF e intentos de inyección.
"""
from django.test import Client

from inventario.models import Producto
from usuarios.models import UsuarioSistema

from .base import CLAVE, CORREOS, PAGINAS, PANELES, BaseWooWGuau, J


class InicioDeSesionTests(BaseWooWGuau):

    def test_login_muestra_formulario(self):
        r = Client().get("/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'name="correo"')

    def test_cada_rol_entra_a_su_panel(self):
        for rol, panel in PANELES.items():
            with self.subTest(rol=rol):
                r = Client().post("/", {"correo": CORREOS[rol], "contrasena": CLAVE})
                self.assertRedirects(r, panel, fetch_redirect_response=False)

    def test_correo_sin_importar_mayusculas(self):
        r = Client().post("/", {"correo": "GERENTE@Prueba.MX", "contrasena": CLAVE})
        self.assertRedirects(r, PANELES["gerente"], fetch_redirect_response=False)

    def test_contrasena_incorrecta(self):
        c = Client()
        r = c.post("/", {"correo": CORREOS["admin"], "contrasena": "mala"})
        self.assertEqual(r.status_code, 401)
        self.assertContains(r, "incorrectos", status_code=401)
        self.assertRedirects(c.get(PANELES["admin"]), "/", fetch_redirect_response=False)

    def test_correo_inexistente_da_el_mismo_mensaje(self):
        r = Client().post("/", {"correo": "nadie@prueba.mx", "contrasena": CLAVE})
        self.assertEqual(r.status_code, 401)
        self.assertContains(r, "Correo o contraseña incorrectos.", status_code=401)

    def test_campos_vacios(self):
        r = Client().post("/", {"correo": "", "contrasena": ""})
        self.assertEqual(r.status_code, 400)

    def test_cuenta_inactiva_no_puede_entrar(self):
        UsuarioSistema.objects.filter(pk=self.usuarios["empleado"].pk).update(estatus_cuenta=False)
        c = Client()
        r = c.post("/", {"correo": CORREOS["empleado"], "contrasena": CLAVE})
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "inactiva", status_code=403)
        self.assertRedirects(c.get(PANELES["empleado"]), "/", fetch_redirect_response=False)

    def test_cuenta_desactivada_con_sesion_abierta_pierde_acceso(self):
        c = self.entrar("gerente")
        self.assertEqual(c.get(PANELES["gerente"]).status_code, 200)
        UsuarioSistema.objects.filter(pk=self.usuarios["gerente"].pk).update(estatus_cuenta=False)
        self.assertRedirects(c.get(PANELES["gerente"]), "/", fetch_redirect_response=False)
        self.assertRedirects(c.get("/inventario/productos/"), "/", fetch_redirect_response=False)

    def test_cambio_de_rol_se_aplica_sin_volver_a_entrar(self):
        c = self.entrar("gerente")
        UsuarioSistema.objects.filter(pk=self.usuarios["gerente"].pk).update(rol=self.roles["Empleado"])
        self.assertEqual(c.get(PANELES["gerente"]).status_code, 403)
        self.assertEqual(c.get(PANELES["empleado"]).status_code, 200)

    def test_con_sesion_el_login_redirige_a_su_panel(self):
        for rol, panel in PANELES.items():
            with self.subTest(rol=rol):
                c = self.entrar(rol)
                self.assertRedirects(c.get("/"), panel, fetch_redirect_response=False)


class AccesoPorRolTests(BaseWooWGuau):

    def test_cada_rol_ve_sus_paginas(self):
        for rol, paginas in PAGINAS.items():
            c = self.entrar(rol)
            for pagina in paginas:
                with self.subTest(rol=rol, pagina=pagina):
                    r = c.get(pagina)
                    self.assertEqual(r.status_code, 200)
                    self.assertContains(r, "Cerrar sesión")

    def test_ningun_rol_ve_paginas_de_otro_rol(self):
        for rol in PAGINAS:
            c = self.entrar(rol)
            ajenas = [p for otro, ps in PAGINAS.items() if otro != rol for p in ps]
            for pagina in ajenas:
                with self.subTest(rol=rol, pagina=pagina):
                    r = c.get(pagina)
                    self.assertEqual(r.status_code, 403)
                    self.assertContains(r, "Acceso denegado", status_code=403)

    def test_sin_sesion_todo_regresa_al_login(self):
        c = Client()
        todas = [p for ps in PAGINAS.values() for p in ps] + [
            "/inventario/productos/", "/personal/empleados/", "/incidentes/",
            "/reportes/admin/", "/compras/ordenes/",
        ]
        for pagina in todas:
            with self.subTest(pagina=pagina):
                self.assertRedirects(c.get(pagina), "/", fetch_redirect_response=False)

    def test_botones_de_graficas_solo_admin_y_gerente(self):
        self.assertContains(self.entrar("admin").get(PANELES["admin"]), 'href="/graficas/admin/"')
        self.assertContains(self.entrar("gerente").get(PANELES["gerente"]), 'href="/graficas/gerente/"')
        self.assertNotContains(self.entrar("empleado").get(PANELES["empleado"]), "/graficas/")

    def test_cerrar_sesion(self):
        for rol, panel in PANELES.items():
            with self.subTest(rol=rol):
                c = self.entrar(rol)
                r = c.post("/logout/")
                self.assertRedirects(r, "/?salida=1", fetch_redirect_response=False)
                self.assertRedirects(c.get(panel), "/", fetch_redirect_response=False)


class PermisosDeLaApiTests(BaseWooWGuau):
    """Las rutas de datos (las que usa el JavaScript) también revisan el rol."""

    PROHIBIDAS = {
        "empleado": [
            ("post", "/inventario/productos/crear/"),
            ("post", "/inventario/productos/{p}/precios/"),
            ("post", "/inventario/productos/{p}/ajuste/"),
            ("get", "/inventario/cortes/"),
            ("get", "/incidentes/"),
            ("get", "/personal/empleados/"),
            ("get", "/compras/ordenes/"),
            ("post", "/reportes/gerente/crear/"),
            ("get", "/reportes/admin/"),
        ],
        "gerente": [
            ("post", "/inventario/productos/{p}/salida/"),
            ("post", "/incidentes/crear/"),
            ("get", "/reportes/admin/"),
            ("post", "/reportes/1/atender/"),
        ],
        "admin": [
            ("get", "/inventario/productos/"),
            ("post", "/inventario/productos/{p}/salida/"),
            ("post", "/inventario/productos/crear/"),
            ("get", "/personal/empleados/"),
            ("get", "/incidentes/"),
            ("post", "/reportes/gerente/crear/"),
        ],
    }

    def test_rutas_prohibidas_por_rol(self):
        for rol, rutas in self.PROHIBIDAS.items():
            c = self.entrar(rol)
            for metodo, ruta in rutas:
                ruta = ruta.format(p=self.producto.pk)
                with self.subTest(rol=rol, ruta=ruta):
                    self.assertEqual(getattr(c, metodo)(ruta).status_code, 403)

    def test_rutas_permitidas_por_rol(self):
        permitidas = {
            "empleado": ["/inventario/productos/", "/inventario/catalogos/", "/incidentes/mios/"],
            "gerente": ["/inventario/productos/", "/inventario/cortes/", "/personal/empleados/",
                        "/incidentes/", "/compras/ordenes/", "/reportes/gerente/"],
            "admin": ["/reportes/admin/"],
        }
        for rol, rutas in permitidas.items():
            c = self.entrar(rol)
            for ruta in rutas:
                with self.subTest(rol=rol, ruta=ruta):
                    self.assertEqual(c.get(ruta).status_code, 200)

    def test_metodo_equivocado(self):
        c = self.entrar("empleado")
        self.assertEqual(c.get(f"/inventario/productos/{self.producto.pk}/salida/").status_code, 405)


class CsrfTests(BaseWooWGuau):
    """Con enforce_csrf_checks el cliente se comporta como un navegador real."""

    def test_login_sin_token_csrf_es_rechazado(self):
        c = Client(enforce_csrf_checks=True)
        r = c.post("/", {"correo": CORREOS["gerente"], "contrasena": CLAVE})
        self.assertEqual(r.status_code, 403)

    def test_login_con_token_csrf_funciona(self):
        c = Client(enforce_csrf_checks=True)
        c.get("/")  # la página de login entrega la cookie csrftoken
        token = c.cookies["csrftoken"].value
        r = c.post("/", {"correo": CORREOS["gerente"], "contrasena": CLAVE, "csrfmiddlewaretoken": token})
        self.assertRedirects(r, PANELES["gerente"], fetch_redirect_response=False)

    def _gerente_con_csrf(self):
        c = Client(enforce_csrf_checks=True)
        c.get("/")
        token = c.cookies["csrftoken"].value
        c.post("/", {"correo": CORREOS["gerente"], "contrasena": CLAVE, "csrfmiddlewaretoken": token})
        c.get(PANELES["gerente"])
        return c, c.cookies["csrftoken"].value

    def test_api_sin_token_csrf_es_rechazada(self):
        c, _ = self._gerente_con_csrf()
        r = c.post("/reportes/gerente/crear/", {"categoria_reporte": "Sistema", "asunto": "Prueba", "descripcion": "Sin token CSRF"})
        self.assertEqual(r.status_code, 403)

    def test_api_con_token_en_encabezado_funciona(self):
        c, token = self._gerente_con_csrf()
        r = c.post("/reportes/gerente/crear/",
                   {"categoria_reporte": "Sistema", "asunto": "Prueba", "descripcion": "Con token CSRF"},
                   HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code, 201)

    def test_cerrar_sesion_sin_token_no_funciona_por_post(self):
        c, _ = self._gerente_con_csrf()
        self.assertEqual(c.post("/logout/").status_code, 403)


class InyeccionTests(BaseWooWGuau):

    def test_inyeccion_sql_en_login(self):
        for intento in ("' OR '1'='1", "admin@prueba.mx' --", "\" OR 1=1 --"):
            with self.subTest(intento=intento):
                r = Client().post("/", {"correo": intento, "contrasena": intento})
                self.assertEqual(r.status_code, 401)
        self.assertEqual(UsuarioSistema.objects.count(), 3)

    def test_inyeccion_sql_en_busqueda_de_productos(self):
        c = self.entrar("empleado")
        r = c.get("/inventario/productos/", {"q": "'; DROP TABLE inventario_productos; --"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(J(r)["productos"], [])
        self.assertEqual(Producto.objects.count(), 1)

    def test_parametro_ids_solo_acepta_numeros(self):
        c = self.entrar("empleado")
        self.assertEqual(c.get("/inventario/stock/", {"ids": "1) OR (1=1"}).status_code, 400)

    def test_ids_no_numericos_en_la_ruta(self):
        c = self.entrar("gerente")
        self.assertEqual(c.post("/inventario/productos/abc/ajuste/").status_code, 404)

    def test_html_en_el_login_se_escapa(self):
        r = Client().post("/", {"correo": "<script>alert(1)</script>", "contrasena": "x"})
        self.assertNotContains(r, "<script>alert(1)</script>", status_code=401)
        self.assertContains(r, "&lt;script&gt;", status_code=401)

    def test_html_en_nombre_de_producto_es_rechazado(self):
        c = self.entrar("gerente")
        r = c.post("/inventario/productos/crear/", {
            "codigo_sku": "XSS-1", "nombre_producto": "<script>alert(1)</script>",
            "id_especie": self.especie.pk, "id_categoria": self.categoria.pk, "id_marca": self.marca.pk,
            "costo_unitario": "10", "precio_publico": "20",
        })
        self.assertEqual(r.status_code, 400)
        self.assertIn("nombre_producto", J(r)["errores"])

    def test_html_en_motivo_de_ajuste_es_rechazado(self):
        c = self.entrar("gerente")
        r = c.post(f"/inventario/productos/{self.producto.pk}/ajuste/",
                   {"stock_nuevo": "10", "motivo": "<img src=x onerror=alert(1)>"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.stock(), 24)
