"""
Ajustes SOLO para pruebas: usan SQLite en memoria en lugar de Azure MySQL.

    python manage.py test --settings=pruebas.ajustes

No necesitan túnel, .env ni credenciales; si existe .env se ignora su base de datos.
"""
import os

# Valores de relleno por si quien corre las pruebas no tiene .env
for _clave, _valor in {
    "SECRET_KEY": "solo-para-pruebas",
    "DB_NAME": "pruebas",
    "DB_USER": "pruebas",
    "DB_PASSWORD": "pruebas",
    "DB_HOST": "localhost",
}.items():
    os.environ.setdefault(_clave, _valor)

from intranet_woowguau.settings import *  # noqa: E402,F401,F403

DEBUG = False
DATABASES = {
    "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
}
# Hash rápido: las pruebas crean muchas contraseñas
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
TEST_RUNNER = "pruebas.runner.RunnerWooWGuau"
LOGGING = {"version": 1, "disable_existing_loggers": True}
