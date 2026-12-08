"""
ELIMINACIÓN PERMANENTE DE EMPLEADOS (panel del administrador)

Un expediente dado de baja se puede borrar de la base de datos para que su
número (EMP-###) quede libre. El historial de operaciones nunca se pierde:
si la cuenta registró ventas, órdenes, cortes, incidentes o reportes, se
conserva desactivada.
"""
import datetime

from django.contrib.auth.hashers import make_password
from django.test import Client

from inventario.models import MovimientoInventario
from personal.models import Asistencia, HorarioEmpleado, IncidenciaLaboral
from usuarios.models import Empleado, UsuarioSistema

from .base import CLAVE, BaseWooWGuau, J


class EliminarEmpleadoTests(BaseWooWGuau):

    def nuevo_empleado(self, numero="EMP-007", con_cuenta=False, baja=True):
        usuario = None
        if con_cuenta:
            usuario = UsuarioSistema.objects.create(
                nombre_usuario=numero.lower(), correo=f"{numero.lower()}@prueba.mx",
                hash_contrasena=make_password(CLAVE), rol=self.roles["Empleado"],
                estatus_cuenta=not baja,
            )
        return Empleado.objects.create(
            usuario=usuario, numero_empleado=numero, nombre_empleado="Rosa",
            apellido_paterno="Vega", puesto_trabajo="Cajera",
            fecha_ingreso=datetime.date(2025, 5, 1),
            estatus_laboral="Baja Logica" if baja else "Activo",
        )

    def eliminar(self, empleado, rol="admin"):
        return self.entrar(rol).post(f"/empleados/{empleado.pk}/eliminar/")

    def test_solo_el_administrador_puede_eliminar(self):
        e = self.nuevo_empleado()
        for rol in ("gerente", "empleado"):
            with self.subTest(rol=rol):
                self.assertEqual(self.eliminar(e, rol).status_code, 403)
        self.assertTrue(Empleado.objects.filter(pk=e.pk).exists())

    def test_empleado_activo_no_se_puede_eliminar(self):
        e = self.nuevo_empleado(baja=False)
        r = self.eliminar(e)
        self.assertEqual(r.status_code, 409)
        self.assertIn("Primero da de baja", J(r)["error"])
        self.assertTrue(Empleado.objects.filter(pk=e.pk).exists())

    def test_empleado_inexistente(self):
        self.assertEqual(self.entrar("admin").post("/empleados/9999/eliminar/").status_code, 404)

    def test_borra_expediente_y_sus_registros_de_personal(self):
        e = self.nuevo_empleado()
        HorarioEmpleado.objects.create(empleado=e, dia_semana="Lunes",
                                       hora_entrada=datetime.time(8), hora_salida=datetime.time(15))
        Asistencia.objects.create(empleado=e, fecha_asistencia=datetime.date(2026, 12, 1),
                                  estatus_asistencia="Asistio")
        IncidenciaLaboral.objects.create(empleado=e, usuario_registra=self.usuarios["gerente"],
                                         tipo_incidencia="Conducta", fecha_incidencia=datetime.date(2026, 12, 2),
                                         descripcion="Llamada de atención")
        r = self.eliminar(e)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(J(r)["eliminado"], {"id_empleado": e.pk, "numero_empleado": "EMP-007", "cuenta": "sin_cuenta"})
        self.assertFalse(Empleado.objects.filter(pk=e.pk).exists())
        self.assertFalse(HorarioEmpleado.objects.filter(empleado_id=e.pk).exists())
        self.assertFalse(Asistencia.objects.filter(empleado_id=e.pk).exists())
        self.assertFalse(IncidenciaLaboral.objects.filter(empleado_id=e.pk).exists())

    def test_el_numero_se_puede_volver_a_usar(self):
        e = self.nuevo_empleado("EMP-007")
        self.eliminar(e)
        r = self.entrar("admin").post("/empleados/crear/", {
            "numero_empleado": "EMP-007", "nombre_empleado": "Mario", "apellido_paterno": "Ruiz",
            "puesto_trabajo": "Cajero", "fecha_ingreso": "2026-12-01",
        })
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(J(r)["empleado"]["numero_empleado"], "EMP-007")

    def test_numero_automatico_del_gerente_reutiliza_el_libre(self):
        e2 = self.nuevo_empleado("EMP-002")
        self.nuevo_empleado("EMP-003", baja=False)
        self.eliminar(e2)
        r = self.entrar("gerente").post("/personal/empleados/crear/", {
            "nombre_empleado": "Ana", "apellido_paterno": "López", "puesto_trabajo": "Cajera",
            "fecha_ingreso": "2026-11-01", "telefono_contacto": "5511112222",
        })
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(J(r)["empleado"]["numero_empleado"], "EMP-002")

    def test_cuenta_sin_historial_tambien_se_elimina(self):
        e = self.nuevo_empleado(con_cuenta=True)
        id_usuario = e.usuario_id
        r = self.eliminar(e)
        self.assertEqual(J(r)["eliminado"]["cuenta"], "eliminada")
        self.assertFalse(UsuarioSistema.objects.filter(pk=id_usuario).exists())

    def test_cuenta_con_historial_se_conserva_desactivada(self):
        e = self.nuevo_empleado(con_cuenta=True, baja=False)
        c = Client()
        c.post("/", {"correo": "emp-007@prueba.mx", "contrasena": CLAVE})
        r = c.post(f"/inventario/productos/{self.producto.pk}/salida/", {"tipo_movimiento": "Venta", "cantidad": "2"})
        self.assertEqual(r.status_code, 201, r.content)
        self.entrar("admin").post(f"/empleados/{e.pk}/baja/")

        id_usuario = e.usuario_id
        r = self.eliminar(e)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(J(r)["eliminado"]["cuenta"], "conservada")
        self.assertFalse(Empleado.objects.filter(pk=e.pk).exists())

        cuenta = UsuarioSistema.objects.get(pk=id_usuario)
        self.assertFalse(cuenta.estatus_cuenta)
        self.assertEqual(cuenta.nombre_usuario, f"emp-007-baja-{id_usuario}")  # libera el nombre
        self.assertEqual(MovimientoInventario.objects.filter(usuario_id=id_usuario).count(), 1)
        self.assertEqual(self.stock(), 22)

    def test_no_puede_eliminar_su_propio_expediente(self):
        propio = Empleado.objects.create(
            usuario=self.usuarios["admin"], numero_empleado="EMP-009", nombre_empleado="Admin",
            apellido_paterno="Uno", puesto_trabajo="Administrador",
            fecha_ingreso=datetime.date(2025, 1, 1), estatus_laboral="Baja Logica",
        )
        r = self.eliminar(propio)
        self.assertEqual(r.status_code, 409)
        self.assertTrue(Empleado.objects.filter(pk=propio.pk).exists())

    def test_cuenta_eliminada_ya_no_entra(self):
        e = self.nuevo_empleado(con_cuenta=True)
        self.eliminar(e)
        r = Client().post("/", {"correo": "emp-007@prueba.mx", "contrasena": CLAVE})
        self.assertEqual(r.status_code, 401)
