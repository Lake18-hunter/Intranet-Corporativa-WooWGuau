# Intranet-Corporativa-WooWGuau
Repositorio creado exclusivamente para la creación de la "Intranet Corporativa" para la tienda de mascotas WooWGuau

## Cómo correr el proyecto en Windows con la BD de Azure

El servidor `srv-woowguau-mysql` es **privado** (solo responde dentro de `vnet-woowguau`).
Desde tu PC se llega con un túnel SSH a través de `VM-CLIENTE-PYTHON`:

```
PC Windows --SSH 22--> VM-CLIENTE-PYTHON (snet-app) --TLS 3306--> srv-woowguau-mysql
```

**Una vez por sesión de trabajo** (quien tenga Azure CLI, en Git Bash/WSL/Cloud Shell, dentro de `Azure/`):

```bash
./09_acceso_desarrollo.sh --abrir <TU_IP_PUBLICA> ~/.ssh/id_ed25519.pub
```

Da a la VM una IP pública y permite SSH **solo desde tu IP**. Al terminar: `./09_acceso_desarrollo.sh --cerrar`.

**En tu PC (PowerShell, carpeta del proyecto):**

1. Si no tienes llave SSH: `ssh-keygen -t ed25519` (Enter a todo).
2. Abre el túnel (la primera vez como administrador, para el archivo hosts) y deja la ventana abierta:
   `powershell -ExecutionPolicy Bypass -File Azure\tunel_bd_windows.ps1 -IpVm <IP_DE_LA_VM>`
3. En otra ventana:
   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env      (y llena SECRET_KEY, DB_USER, DB_PASSWORD)
   python manage.py check --database default
   python manage.py runserver
   ```
4. Abre http://127.0.0.1:8000/

Las tablas ya existen en `woowguau_db` (las crea `Azure/07_migrar_bd.sh`). Django no necesita
`migrate`: las sesiones se guardan en cookies firmadas.

## Rutas por rol

| Rol | Al iniciar sesión | Otras páginas |
|---|---|---|
| Administrador | `/panel-admin/` | `/panel-admin/reportes/`, `/graficas/admin/` |
| Gerente | `/panel-gerente/` | `/panel-gerente/compras/`, `/panel-gerente/reporte/`, `/graficas/gerente/` |
| Empleado | `/panel-empleado/` | `/panel-empleado/incidentes/` |

`/` muestra el login (o manda al panel si ya hay sesión) y `/logout/` cierra la sesión.
Las plantillas están en `usuarios/templates/usuarios/` y sus CSS/JS en `usuarios/static/usuarios/`;
la carpeta `Front-end/` queda como maqueta de referencia.

## Pruebas automáticas

Corren con una base SQLite temporal en memoria: **no tocan Azure** y no necesitan el túnel ni el `.env`.
Con el entorno virtual activado, desde la carpeta del proyecto:

```
python manage.py test --settings=pruebas.ajustes
```

Para correr solo un grupo:

| Tarea | Comando |
|---|---|
| Seguridad por rol | `python manage.py test pruebas.test_seguridad_roles --settings=pruebas.ajustes` |
| Integración por flujo | `python manage.py test pruebas.test_flujos_integracion --settings=pruebas.ajustes` |
| Reglas de stock | `python manage.py test pruebas.test_reglas_stock --settings=pruebas.ajustes` |

Agrega `-v 2` para ver el nombre de cada prueba. Al final debe decir `OK`; si algo falla, muestra qué prueba y por qué.
Importante: no corras `python manage.py test` sin `--settings=pruebas.ajustes`, porque intentaría crear una base de pruebas en Azure.
