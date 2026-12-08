"""
PRUEBAS DE INTEGRACIÓN POR FLUJO

Recorren de punta a punta los procesos que involucran a más de un rol o a
más de un módulo: lo que hace uno debe verse reflejado para el otro.
"""
import json

from inventario.models import MarcaComercial, MovimientoInventario, Producto

from .base import BaseWooWGuau, J


class FlujoIncidentesTests(BaseWooWGuau):
    """Empleado reporta un incidente -> gerente lo revisa -> empleado ve la respuesta."""

    def test_flujo_completo(self):
        empleado, gerente = self.entrar("empleado"), self.entrar("gerente")

        r = empleado.post("/incidentes/crear/", {
            "tipo_incidente": "Stock", "id_producto": self.producto.pk,
            "descripcion": "Empaque roto en 2 bolsas de croquetas",
        })
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(J(r)["incidente"]["empleado"], "Luis Soto")

        pendientes = J(gerente.get("/incidentes/"))["incidentes"]
        self.assertEqual(len(pendientes), 1)
        self.assertEqual(pendientes[0]["estatus"], "Pendiente")

        r = gerente.post(f"/incidentes/{pendientes[0]['id']}/revisar/",
                         {"estatus": "Resuelto", "comentario_revision": "Se dieron de baja por merma"})
        self.assertEqual(r.status_code, 200, r.content)

        mios = J(empleado.get("/incidentes/mios/"))["incidentes"]
        self.assertEqual(mios[0]["estatus"], "Resuelto")
        self.assertIn("merma", json.dumps(mios[0], ensure_ascii=False))

    def test_incidente_de_stock_exige_producto(self):
        r = self.entrar("empleado").post("/incidentes/crear/",
                                         {"tipo_incidente": "Stock", "descripcion": "Falta producto en anaquel"})
        self.assertEqual(r.status_code, 400)

    def test_empleado_solo_ve_sus_incidentes(self):
        empleado = self.entrar("empleado")
        self.assertEqual(J(empleado.get("/incidentes/mios/"))["incidentes"], [])


class FlujoReportesTests(BaseWooWGuau):
    """Gerente envía un reporte -> administrador lo atiende -> gerente ve la respuesta."""

    def test_flujo_completo(self):
        gerente, admin = self.entrar("gerente"), self.entrar("admin")

        r = gerente.post("/reportes/gerente/crear/", {
            "categoria_reporte": "Sistema", "asunto": "Alta de usuario",
            "descripcion": "Necesito una cuenta para el nuevo cajero",
        })
        self.assertEqual(r.status_code, 201, r.content)
        id_reporte = J(r)["reporte"]["id"]

        bandeja = J(admin.get("/reportes/admin/"))["reportes"]
        self.assertEqual([x["id"] for x in bandeja], [id_reporte])
        self.assertEqual(bandeja[0]["estatus"], "Pendiente")

        r = admin.post(f"/reportes/{id_reporte}/atender/", {"respuesta_admin": "Cuenta creada"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(J(r)["reporte"]["estatus"], "Atendido")

        mios = J(gerente.get("/reportes/gerente/"))["reportes"]
        self.assertEqual(mios[0]["estatus"], "Atendido")
        self.assertEqual(mios[0]["respuesta"], "Cuenta creada")

    def test_categoria_invalida(self):
        r = self.entrar("gerente").post("/reportes/gerente/crear/",
                                        {"categoria_reporte": "Inventada", "asunto": "x", "descripcion": "y"})
        self.assertEqual(r.status_code, 400)


class FlujoComprasTests(BaseWooWGuau):
    """Producto nuevo del proveedor -> orden borrador -> edición -> enviada -> recibida -> stock."""

    def test_flujo_completo_con_producto_nuevo(self):
        gerente = self.entrar("gerente")

        r = gerente.post("/inventario/productos/crear/", {
            "codigo_sku": "are-010", "nombre_producto": "Arena aglutinante 10 kg",
            "id_especie": self.especie.pk, "id_categoria": self.categoria.pk,
            "nueva_marca": "Michi Clean", "costo_unitario": "80", "precio_publico": "130",
            "stock_minimo": "3",
        })
        self.assertEqual(r.status_code, 201, r.content)
        nuevo = J(r)["producto"]
        self.assertEqual(nuevo["codigo_sku"], "ARE-010")
        self.assertEqual(nuevo["stock_actual"], 0)
        self.assertTrue(MarcaComercial.objects.filter(nombre_marca="Michi Clean").exists())

        renglones = [{"id_producto": nuevo["id_producto"], "cantidad": 6, "costo_unitario": "80"}]
        r = gerente.post("/compras/ordenes/crear/", {
            "id_proveedor": self.proveedor.pk, "observaciones": "Primer pedido",
            "renglones": json.dumps(renglones),
        })
        self.assertEqual(r.status_code, 201, r.content)
        id_orden = J(r)["orden"]["id_orden"]

        renglones.append({"id_producto": self.producto.pk, "cantidad": 10, "costo_unitario": "55"})
        r = gerente.post(f"/compras/ordenes/{id_orden}/editar/", {
            "id_proveedor": self.proveedor.pk, "observaciones": "Se agregaron croquetas",
            "renglones": json.dumps(renglones),
        })
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(J(r)["orden"]["total_orden"], "1030.00")  # 6*80 + 10*55

        self.assertEqual(gerente.post(f"/compras/ordenes/{id_orden}/estatus/", {"estatus": "Enviada"}).status_code, 200)
        self.assertEqual(gerente.post(f"/compras/ordenes/{id_orden}/recibir/").status_code, 200)

        self.assertEqual(Producto.objects.get(pk=nuevo["id_producto"]).stock_actual, 6)
        self.assertEqual(self.stock(), 34)
        self.assertEqual(MovimientoInventario.objects.filter(tipo_movimiento="Compra").count(), 2)

        # El empleado ya ve el producto nuevo con existencias
        productos = J(self.entrar("empleado").get("/inventario/productos/", {"q": "ARE-010"}))["productos"]
        self.assertEqual(productos[0]["stock_actual"], 6)

    def test_alta_de_proveedor(self):
        r = self.entrar("gerente").post("/compras/proveedores/crear/", {
            "nombre_proveedor": "Distribuidora Norte", "rfc": "DNO200101AB2",
            "telefono": "8112345678", "correo": "ventas@dnorte.mx",
        })
        self.assertEqual(r.status_code, 201, r.content)


class FlujoVentaYGraficasTests(BaseWooWGuau):
    """Venta del empleado -> corte del gerente -> gráficas del administrador y del gerente."""

    def test_venta_aparece_en_corte_y_graficas(self):
        empleado = self.entrar("empleado")
        r = empleado.post(f"/inventario/productos/{self.producto.pk}/salida/",
                          {"tipo_movimiento": "Venta", "cantidad": "3"})
        self.assertEqual(r.status_code, 201, r.content)

        corte = J(self.entrar("gerente").get("/inventario/cortes/diario/"))["corte"]
        self.assertEqual(corte["total_piezas_vendidas"], 3)
        self.assertEqual(corte["total_ventas"], "300.00")

        r = self.entrar("admin").get("/graficas/admin/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["total_operaciones"], 1)
        self.assertEqual(float(r.context["total_ingresos"]), 300.0)
        self.assertEqual(r.context["empleado_mas_operaciones"], "empleado")
        self.assertEqual(r.context["especies_labels"], ["Perro"])

    def test_grafica_de_existencias_bajo_minimo(self):
        gerente = self.entrar("gerente")
        r = gerente.get("/graficas/gerente/")
        self.assertEqual(r.context["nombres_stock_bajo"], [])
        self.assertContains(r, "No hay productos que requieran resurtido")

        Producto.objects.filter(pk=self.producto.pk).update(stock_actual=2)
        r = gerente.get("/graficas/gerente/")
        self.assertEqual(len(r.context["nombres_stock_bajo"]), 1)


class FlujoPersonalTests(BaseWooWGuau):
    """Alta de empleado -> horarios con turno -> asistencia -> incidencia laboral."""

    def test_flujo_completo(self):
        g = self.entrar("gerente")

        r = g.post("/personal/empleados/crear/", {
            "nombre_empleado": "Ana", "apellido_paterno": "López", "puesto_trabajo": "Cajera",
            "fecha_ingreso": "2026-11-01", "telefono_contacto": "5511112222",
        })
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(J(r)["empleado"]["numero_empleado"], "EMP-002")
        ana = J(r)["empleado"]["id"]

        # Horarios y turno deducido de las horas
        for dia, entrada, salida in (("Lunes", "08:00", "15:00"), ("Martes", "15:00", "22:00"), ("Miercoles", "09:00", "20:00")):
            r = g.post("/personal/horarios/crear/", {"id_empleado": ana, "dias_semana": [dia],
                                                     "hora_entrada": entrada, "hora_salida": salida})
            self.assertEqual(r.status_code, 201, r.content)
        turnos = {h["dia"]: h["turno"] for h in J(g.get("/personal/horarios/"))["horarios"]}
        self.assertEqual(turnos, {"Lunes": "Matutino", "Martes": "Vespertino", "Miercoles": "Completo"})

        # Volver a guardar el mismo día actualiza, no duplica
        g.post("/personal/horarios/crear/", {"id_empleado": ana, "dias_semana": ["Lunes"],
                                             "hora_entrada": "15:00", "hora_salida": "22:00"})
        horarios = J(g.get("/personal/horarios/"))["horarios"]
        self.assertEqual(len(horarios), 3)
        self.assertEqual(g.post(f"/personal/horarios/{horarios[0]['id']}/eliminar/").status_code, 200)

        # Asistencia
        r = g.post("/personal/asistencias/crear/", {
            "id_empleado": ana, "fecha_asistencia": "2026-12-01", "estatus_asistencia": "Retardo",
            "hora_entrada_real": "09:15", "hora_salida_real": "17:00",
        })
        self.assertEqual(r.status_code, 201, r.content)
        r = g.post("/personal/asistencias/crear/", {
            "id_empleado": ana, "fecha_asistencia": "2026-12-01", "estatus_asistencia": "Asistio",
            "hora_entrada_real": "09:00",
        })
        self.assertEqual(r.status_code, 409)  # una asistencia por día

        # Incidencia laboral
        r = g.post("/personal/incidencias/crear/", {
            "id_empleado": ana, "tipo_incidencia": "Conducta",
            "fecha_incidencia": "2026-12-02", "descripcion": "Llamada de atención",
        })
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(J(r)["incidencia"]["registrada_por"], "gerente")

        # Baja del empleado
        r = g.post(f"/personal/empleados/{ana}/estatus/", {"estatus": "Inactivo"})
        self.assertEqual(J(r)["empleado"]["estatus"], "Inactivo")

    def test_horas_invertidas_rechazadas(self):
        r = self.entrar("gerente").post("/personal/horarios/crear/", {
            "id_empleado": self.empleado.pk, "dias_semana": ["Lunes"],
            "hora_entrada": "18:00", "hora_salida": "10:00",
        })
        self.assertEqual(r.status_code, 400)


class CambiosDelAdministradorTests(BaseWooWGuau):
    """Lo que cambia el administrador se ve en los demás paneles sin volver a iniciar sesión."""

    def test_barra_muestra_nombre_del_expediente(self):
        r = self.entrar("empleado").get("/panel-empleado/")
        self.assertContains(r, "Luis Soto")

    def test_cambio_de_nombre_se_ve_sin_volver_a_entrar(self):
        empleado = self.entrar("empleado")
        self.assertContains(empleado.get("/panel-empleado/"), "Luis Soto")
        self.empleado.nombre_empleado = "Luis Alberto"
        self.empleado.save()
        r = empleado.get("/panel-empleado/")
        self.assertContains(r, "Luis Alberto Soto")
        self.assertNotContains(r, ">Luis Soto<")

    def test_cuenta_sin_expediente_muestra_nombre_de_usuario(self):
        gerente = self.entrar("gerente")
        self.assertContains(gerente.get("/panel-gerente/"), ">gerente<")
        type(self.usuarios["gerente"]).objects.filter(pk=self.usuarios["gerente"].pk).update(nombre_usuario="gerente.norte")
        self.assertContains(gerente.get("/panel-gerente/"), ">gerente.norte<")


class CambiarDiaDeHorarioTests(BaseWooWGuau):

    def crear(self, g, dia, entrada="08:00", salida="15:00"):
        r = g.post("/personal/horarios/crear/", {"id_empleado": self.empleado.pk, "dias_semana": [dia],
                                                 "hora_entrada": entrada, "hora_salida": salida})
        self.assertEqual(r.status_code, 201, r.content)
        return J(r)["horarios"][0]["id"]

    def test_cambiar_el_dia_de_un_horario(self):
        g = self.entrar("gerente")
        hid = self.crear(g, "Lunes")
        r = g.post(f"/personal/horarios/{hid}/editar/", {"dia_semana": "Miercoles", "hora_entrada": "15:00", "hora_salida": "22:00"})
        self.assertEqual(r.status_code, 200, r.content)
        h = J(r)["horario"]
        self.assertEqual((h["dia"], h["turno"]), ("Miercoles", "Vespertino"))
        self.assertEqual([x["dia"] for x in J(g.get("/personal/horarios/"))["horarios"]], ["Miercoles"])

    def test_no_permite_dia_repetido(self):
        g = self.entrar("gerente")
        hid = self.crear(g, "Lunes")
        self.crear(g, "Martes")
        r = g.post(f"/personal/horarios/{hid}/editar/", {"dia_semana": "Martes", "hora_entrada": "08:00", "hora_salida": "15:00"})
        self.assertEqual(r.status_code, 409)
        self.assertIn("ya tiene horario el Martes", J(r)["errores"]["dia_semana"])
        dias = sorted(x["dia"] for x in J(g.get("/personal/horarios/"))["horarios"])
        self.assertEqual(dias, ["Lunes", "Martes"])

    def test_dia_invalido(self):
        g = self.entrar("gerente")
        hid = self.crear(g, "Lunes")
        r = g.post(f"/personal/horarios/{hid}/editar/", {"dia_semana": "Feriado", "hora_entrada": "08:00", "hora_salida": "15:00"})
        self.assertEqual(r.status_code, 400)

    def test_sin_dia_conserva_el_actual(self):
        g = self.entrar("gerente")
        hid = self.crear(g, "Viernes")
        r = g.post(f"/personal/horarios/{hid}/editar/", {"hora_entrada": "09:00", "hora_salida": "14:00"})
        self.assertEqual(J(r)["horario"]["dia"], "Viernes")
