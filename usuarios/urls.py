
from django.urls import path
from . import views, views_empleados, views_reportes


urlpatterns = [

    # -------------------------------------
    # AUTENTICACIÓN Y PANELES
    # -------------------------------------

    path("", views.login_view, name="login"),

    path(
        "logout/",
        views.logout_view,
        name="logout"
    ),

    path(
        "panel-admin/",
        views.panel_admin,
        name="panel_admin"
    ),

    path(
        "panel-empleado/",
        views.panel_empleado,
        name="panel_empleado"
    ),

    path(
        "panel-gerente/",
        views.panel_gerente,
        name="panel_gerente"
    ),

    path("inicio/", views.inicio, name="inicio"),

    # Subpáginas de cada rol
    path("panel-admin/reportes/", views.admin_reportes, name="admin_reportes"),
    path("panel-gerente/compras/", views.gerente_compras, name="gerente_compras"),
    path("panel-gerente/reporte/", views.gerente_reporte, name="gerente_reporte"),
    path("panel-empleado/incidentes/", views.empleado_incidentes, name="empleado_incidentes"),

    # Reportes del gerente al administrador (JSON)
    path("reportes/gerente/", views_reportes.mis_reportes, name="reportes_gerente"),
    path("reportes/gerente/crear/", views_reportes.reporte_crear, name="reporte_crear"),
    path("reportes/admin/", views_reportes.reportes_admin, name="reportes_admin"),
    path("reportes/<int:id_reporte>/atender/", views_reportes.reporte_atender, name="reporte_atender"),

    # -------------------------------------
    # EMPLEADOS
    # -------------------------------------

    path(
        "empleados/",
        views_empleados.empleados_lista,
        name="empleados_lista"
    ),

    path(
        "empleados/crear/",
        views_empleados.empleado_crear,
        name="empleado_crear"
    ),

    path(
        "empleados/roles/",
        views_empleados.roles_asignables,
        name="roles_asignables"
    ),

    # -------------------------------------
    # CUENTAS DE ACCESO
    # -------------------------------------

    path(
        "empleados/<int:id_empleado>/cuenta/crear/",
        views_empleados.cuenta_crear,
        name="cuenta_crear"
    ),

    path(
        "empleados/<int:id_empleado>/cuenta/editar/",
        views_empleados.cuenta_editar,
        name="cuenta_editar"
    ),

    # -------------------------------------
    # DETALLE Y ADMINISTRACIÓN DE EMPLEADOS
    # -------------------------------------

    path(
        "empleados/<int:id_empleado>/editar/",
        views_empleados.empleado_editar,
        name="empleado_editar"
    ),

    path(
        "empleados/<int:id_empleado>/baja/",
        views_empleados.empleado_baja,
        name="empleado_baja"
    ),

    path(
        "empleados/<int:id_empleado>/eliminar/",
        views_empleados.empleado_eliminar,
        name="empleado_eliminar"
    ),

    path(
        "empleados/<int:id_empleado>/",
        views_empleados.empleado_detalle,
        name="empleado_detalle"
    ),

]
