from django.urls import path

from . import views

# Rutas del panel del gerente · Personal (todas responden JSON)
urlpatterns = [
    path("empleados/", views.empleados_lista, name="personal_empleados"),
    path("empleados/crear/", views.empleado_crear, name="personal_empleado_crear"),
    path("empleados/<int:id_empleado>/estatus/", views.empleado_estatus, name="personal_empleado_estatus"),

    path("horarios/", views.horarios_lista, name="personal_horarios"),
    path("horarios/crear/", views.horario_crear, name="personal_horario_crear"),
    path("horarios/<int:id_horario>/editar/", views.horario_editar, name="personal_horario_editar"),
    path("horarios/<int:id_horario>/eliminar/", views.horario_eliminar, name="personal_horario_eliminar"),

    path("asistencias/", views.asistencias_lista, name="personal_asistencias"),
    path("asistencias/crear/", views.asistencia_crear, name="personal_asistencia_crear"),
    path("asistencias/<int:id_asistencia>/editar/", views.asistencia_editar, name="personal_asistencia_editar"),
    path("asistencias/<int:id_asistencia>/eliminar/", views.asistencia_eliminar, name="personal_asistencia_eliminar"),

    path("incidencias/", views.incidencias_lista, name="personal_incidencias"),
    path("incidencias/crear/", views.incidencia_crear, name="personal_incidencia_crear"),
    path("incidencias/<int:id_incidencia>/editar/", views.incidencia_editar, name="personal_incidencia_editar"),
    path("incidencias/<int:id_incidencia>/eliminar/", views.incidencia_eliminar, name="personal_incidencia_eliminar"),
]
