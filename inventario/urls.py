from django.urls import path
from . import views


urlpatterns = [
    path(
        "productos/",
        views.productos_lista,
        name="productos_lista"
    ),
    path(
        "productos/<int:id_producto>/stock/",
        views.producto_stock,
        name="producto_stock"
    ),
    path(
        "productos/<int:id_producto>/salida/",
        views.producto_salida,
        name="producto_salida"
    ),
    path(
        "catalogos/",
        views.catalogos,
        name="catalogos"
    ),
    path(
        "stock/",
        views.stock_resumen,
        name="stock_resumen"
    ),
    path(
        "cortes/diario/",
        views.corte_diario,
        name="corte_diario"
    ),
    # Gerente
    path("productos/crear/", views.producto_crear, name="producto_crear"),
    path("productos/<int:id_producto>/precios/", views.producto_precios, name="producto_precios"),
    path("productos/<int:id_producto>/ajuste/", views.producto_ajuste, name="producto_ajuste"),
    path("cortes/", views.cortes_lista, name="cortes_lista"),
    path(
        "cortes/<int:id_corte>/revisar/",
        views.corte_revisar,
        name="corte_revisar"
    ),
]