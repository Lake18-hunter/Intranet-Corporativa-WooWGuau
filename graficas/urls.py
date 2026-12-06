from django.urls import path
from . import views

urlpatterns = [
    path(
        "admin/",
        views.dashboard_admin,
        name="dashboard_admin"
    ),
    path(
        "gerente/",
        views.dashboard_gerente,
        name="dashboard_gerente"
    ),
]