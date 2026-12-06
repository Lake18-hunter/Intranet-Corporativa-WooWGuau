"""
Los modelos del proyecto son managed=False (las tablas las crea BD/script_ddl en Azure),
así que Django no las crea en la base de pruebas. Este runner las crea en SQLite
a partir de los modelos antes de correr las pruebas.
"""
from django.apps import apps
from django.db import connections
from django.test.runner import DiscoverRunner

APPS_DEL_PROYECTO = ("usuarios", "inventario", "compras", "personal", "incidentes")


class RunnerWooWGuau(DiscoverRunner):
    def setup_databases(self, **kwargs):
        config = super().setup_databases(**kwargs)
        with connections["default"].schema_editor() as editor:
            for app in APPS_DEL_PROYECTO:
                for modelo in apps.get_app_config(app).get_models():
                    if not modelo._meta.managed:
                        editor.create_model(modelo)
        return config
