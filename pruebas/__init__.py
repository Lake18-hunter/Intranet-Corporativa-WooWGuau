"""
Pruebas automáticas de la intranet WooWGuau.

Se corren con una base SQLite temporal en memoria (no tocan Azure):

    python manage.py test --settings=pruebas.ajustes

- test_seguridad_roles.py     -> Pruebas de seguridad por rol
- test_flujos_integracion.py  -> Pruebas de integración por flujo
- test_reglas_stock.py        -> Pruebas de reglas de stock
"""
