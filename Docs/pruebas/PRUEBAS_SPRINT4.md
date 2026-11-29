# Informe de pruebas del backend - Sprint 4

## 9.3.8.1 Organización y alcance

La suite se ejecuta en `backend/tests` con pytest. Los marcadores `unit` e `integration` se asignan en `backend/tests/conftest.py`: las pruebas que usan el cliente HTTP se clasifican como integración; las demás, como unitarias. Las integraciones usan `TestClient` y SQLite aislado. Las llamadas a proveedores externos se simulan o se detienen antes de acceder a la red.

El alcance cubre ubicación manual y distritos, comercios cercanos y rutas, proveedores de mapas, estabilidad del pool, cierre de sesiones y regresiones de despensa, vencimientos, recetas, favoritos y listas de compras.

| Grupo | Cantidad | Ejecución | Propósito |
|---|---:|---|---|
| Unitarias | 80 | `python -m pytest -q -m unit` | Servicios, schemas, clasificación, proveedores y rendimiento aislados |
| Integración | 61 | `python -m pytest -q -m integration` | Rutas FastAPI, autenticación, persistencia SQLite y flujos entre endpoints |
| Total | **141** | `python -m pytest -q` | Suite completa: 141 aprobadas, 0 fallidas |

El inventario exacto de IDs pytest y sus parametrizaciones está en [unit_matrix.txt](./evidencia/sprint4/unit_matrix.txt) y [integration_matrix.txt](./evidencia/sprint4/integration_matrix.txt).

### Matriz de pruebas unitarias

| Archivo | Casos | Escenarios cubiertos |
|---|---:|---|
| `test_allergen_filter.py` | 14 | Coincidencia exacta/parcial, normalización, excepciones y ausencia de alérgenos |
| `test_expiry.py` | 9 | Estados y umbral de vencimiento, fecha ausente, orden estable |
| `test_favorites.py` | 1 | Rechazo de nombres vacíos o en blanco |
| `test_ingredient_catalog.py` | 4 | Alias, clasificación de alérgenos y elementos desconocidos |
| `test_performance_regression.py` | 10 | Equivalencia de faltantes, umbral p95 y configuración del pool |
| `test_recipe_providers.py` | 13 | Mapeo de proveedores, selección por entorno y configuración inválida |
| `test_recipes.py` | 11 | Validación nutricional y compatibilidad de recetas locales |
| `test_shopping_list.py` | 11 | Unidades, cantidades, sinónimos y casos límite de faltantes |
| `test_stores.py` | 7 | Haversine, tiempo a pie, polyline, cuota y configuración de Google |
| **Total** | **80** | |

### Matriz de pruebas de integración

| Archivo | Casos | Escenarios cubiertos |
|---|---:|---|
| `test_auth.py` | 8 | Registro, credenciales, duplicados, token y autenticación |
| `test_expiry.py` | 6 | Respuesta de despensa, resumen, aislamiento y prioridad por vencimiento |
| `test_favorites.py` | 9 | Crear, duplicar, listar, persistir, aislar y borrar favoritos |
| `test_geo.py` | 4 | Persistencia de distrito/ubicación, validación y privacidad |
| `test_pantry.py` | 4 | Crear, listar, actualizar y borrar elementos |
| `test_performance_regression.py` | 1 | Cierre de sesión de base de datos antes de llamar al proveedor |
| `test_profile.py` | 4 | Lectura, actualización y validación del perfil |
| `test_recipes.py` | 11 | Proveedor local, alergias, timeout, seguridad y contexto |
| `test_shopping_list.py` | 2 | Recalcular faltantes por solicitud y recorrido despensa-receta-favorito |
| `test_stores.py` | 12 | Comercios cercanos, límites, ruta, autenticación y errores de mapas |
| **Total** | **61** | |

## 9.3.8.2 Resultado de la ejecución y regresiones

| Validación | Resultado |
|---|---|
| `pytest -q` | **141 passed**, 0 fallidas, 508 warnings, 20,95 s |
| `pytest -q -m unit` | **80 passed**, 61 no seleccionadas, 432 warnings, 4,30 s |
| `pytest -q -m integration` | **61 passed**, 80 no seleccionadas, 87 warnings, 12,15 s |
| `ruff check app tests scripts` | Aprobada |
| `black --check .` | Aprobada; 61 archivos sin cambios |

JUnit y salidas reproducibles: [junit.xml](./evidencia/sprint4/junit.xml), [pytest.log](./evidencia/sprint4/pytest.log), [unit.log](./evidencia/sprint4/unit.log), [integration.log](./evidencia/sprint4/integration.log), [ruff.log](./evidencia/sprint4/ruff.log) y [black.log](./evidencia/sprint4/black.log).

Pytest informó warnings deprecados relacionados con `datetime.utcnow()`, AnyIO y `python-jose`; no afectaron el resultado. No se suprimieron ni se contaron como aprobaciones adicionales.

## 9.3.8.3 Migraciones y SQLite

Las migraciones se ejecutaron contra una base SQLite temporal recién creada, fuera de las bases de datos del proyecto:

| Validación | Resultado |
|---|---|
| `alembic upgrade head` | Aprobada |
| `alembic downgrade -1` | Aprobada |
| `alembic upgrade head` posterior | Aprobada |

La base temporal se eliminó al terminar. La salida completa está en [alembic_migrations.log](./evidencia/sprint4/alembic_migrations.log). Esta validación no certifica compatibilidad con motores de base de datos distintos de SQLite.

## 9.3.8.4 Rendimiento funcional

Se ejecutaron 10 iteraciones de calentamiento y 100 mediciones por operación con SQLite en memoria y el proveedor local. Los tiempos se expresan en milisegundos; son mediciones de esta máquina, no garantías de producción.

| Operación e input | Media | p50 | p95 | Máximo |
|---|---:|---:|---:|---:|
| Clasificar/ordenar 1.000 ingredientes | 0,9997 | 0,8107 | 2,1495 | 3,0726 |
| `GET pantry`, 200 filas | 18,6455 | 16,0125 | 26,5879 | 81,2290 |
| `GET expiring-summary`, 200 filas | 13,9500 | 13,1547 | 16,8550 | 56,7924 |
| Calcular faltantes, 30 contra 200 filas | 1,2329 | 1,0137 | 2,5548 | 4,4443 |
| Generar receta local | 48,2531 | 41,8891 | 86,5843 | 147,4991 |
| `GET favorites`, 200 elementos | 45,7771 | 36,5795 | 88,6494 | 105,0584 |
| `GET favorites`, 500 elementos | 53,1953 | 40,0864 | 98,5549 | 200,6482 |

Los valores detallados están en [rendimiento.csv](./evidencia/sprint4/rendimiento.csv). No se fijó un umbral de aceptación de benchmark para esta corrida; por tanto, se reportan mediciones sin inferir un cumplimiento no especificado.

## 9.3.8.5 Prueba de carga Locust

Se ejecutó `run_stress.py` con rampa de 5 usuarios/segundo y 30 segundos sostenidos por etapa, contra una instancia local de un worker, SQLite temporal y proveedor local.

| Usuarios | Solicitudes completadas | Fallidas | Fallos / total | RPS agregado | p50 | p95 | Máximo | Resultado |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 50 | 6.715 | 0 | 0 % | 171,22 | 37 ms | 210 ms | 921 ms | Sin fallos |
| 100 | 7.752 | 0 | 0 % | 160,63 | 230 ms | 890 ms | 2.845 ms | Sin fallos |
| 200 | 7.042 | 0 | 0 % | 164,47 | 390 ms | 1.100 ms | 1.746 ms | Sin fallos |

No se registraron solicitudes fallidas ni excepciones en los CSV de las tres etapas; el runner terminó con código 0 y no encontró errores `ERROR:` en Uvicorn. En Windows, la ejecución final usó `PYTHONUTF8=1`; un intento previo llegó a completar Locust pero falló al leer `uvicorn.log` por una incompatibilidad de codificación UTF-8. Se repitió la prueba completa y solo se reportan las métricas de la repetición exitosa. Es una prueba local reproducible, no una certificación de capacidad de producción. Se conservaron CSV de estadísticas, historial, fallos y excepciones en `evidencia/sprint4/`; los comandos están en [commands.txt](./evidencia/sprint4/commands.txt).
