"""
URL configuration for intranet_woowguau project.

The `urlpatterns` list routes URLs to views.
"""

from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("usuarios.urls")),
    path("inventario/", include("inventario.urls")),
    path("compras/", include("compras.urls")),
    path("graficas/", include("graficas.urls")),
    path("personal/", include("personal.urls")),
    path("incidentes/", include("incidentes.urls")),
]