from django.urls import path
from . import views

urlpatterns = [
    # PROVEEDORES
    path("proveedores/", views.proveedores_lista, name="proveedores_lista"),

    path("proveedores/crear/", views.proveedor_crear, name="proveedor_crear"),

    path(
        "proveedores/<int:id_proveedor>/",
        views.proveedor_detalle,
        name="proveedor_detalle"
    ),

    path(
        "proveedores/<int:id_proveedor>/editar/",
        views.proveedor_editar,
        name="proveedor_editar"
    ),

    # ÓRDENES DE COMPRA
    path("ordenes/", views.ordenes_lista, name="ordenes_lista"),

    path("ordenes/crear/", views.orden_crear, name="orden_crear"),

    path(
        "ordenes/<int:id_orden>/",
        views.orden_detalle,
        name="orden_detalle"
    ),

    path(
        "ordenes/<int:id_orden>/estatus/",
        views.orden_cambiar_estatus,
        name="orden_cambiar_estatus"
    ),

    path(
        "ordenes/<int:id_orden>/editar/",
        views.orden_editar,
        name="orden_editar"
    ),
    path(
        "ordenes/<int:id_orden>/recibir/",
        views.orden_recibir,
        name="orden_recibir"
    ),
]