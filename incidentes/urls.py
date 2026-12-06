from django.urls import path

from . import views

urlpatterns = [
    # Empleado
    path("mios/", views.mis_incidentes, name="incidentes_mios"),
    path("crear/", views.incidente_crear, name="incidente_crear"),
    # Gerente
    path("", views.incidentes_lista, name="incidentes_lista"),
    path("<int:id_incidente>/revisar/", views.incidente_revisar, name="incidente_revisar"),
]
