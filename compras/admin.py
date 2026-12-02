from django.contrib import admin
from .models import Proveedor


@admin.register(Proveedor)
class ProveedorAdmin(admin.ModelAdmin):

    list_display = (
        "id_proveedor",
        "nombre_proveedor",
        "rfc",
        "nombre_contacto",
        "telefono",
        "correo",
        "estatus_proveedor",
    )

    list_filter = (
        "estatus_proveedor",
    )

    search_fields = (
        "nombre_proveedor",
        "rfc",
        "nombre_contacto",
        "correo",
    )