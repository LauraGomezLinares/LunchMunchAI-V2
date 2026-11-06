# Informe de pruebas del backend - Sprint 3

## 9.3.8.1 Organización y alcance

La suite se ejecuta en `backend/tests` con pytest. Los marcadores `unit` e `integration` están registrados en las configuraciones raíz y de backend; `backend/tests/conftest.py` clasifica cada prueba según use la fixture HTTP `client`. Las pruebas de integración usan `TestClient` y SQLite aislado; las llamadas a proveedores externos se simulan o se rechazan antes de acceder a la red.

El alcance de esta entrega es el backend de Sprint 3: vencimientos y despensa (HU-05), nutrición y proveedores (HU-09), ingredientes faltantes y unidades (HU-10), y favoritos (HU-12), además de regresiones de autenticación y alérgenos. No se modificó ni se probó el frontend.

| Grupo | Cantidad | Ejecución | Propósito |
|---|---:|---|---|
| Unitarias | 62 | `python -m pytest -m unit` | Lógica, schemas, parsing, normalización, conversión y configuración aislados |
| Integración | 44 | `python -m pytest -m integration` | Rutas FastAPI, persistencia SQLite, autenticación, aislamiento y flujos entre endpoints |
| Total | **106** | `python -m pytest` | Suite completa; 106 aprobadas, 0 fallidas, 0 errores |

El inventario detallado, sus IDs, aserciones, entradas y salidas esperadas se encuentra en el [anexo de matriz completa](./ANEXO_MATRIZ_COMPLETA.md).

| Archivo de pruebas | Tipo | Casos |
|---|---|---:|
| `test_auth.py` | Integración | 8 |
| `test_expiry.py` | Integración | 6 |
| `test_favorites.py` | Integración | 9 |
| `test_pantry.py` | Integración | 4 |
| `test_profile.py` | Integración | 4 |
| `test_recipes.py` | Integración | 11 |
| `test_shopping_list.py` | Integración | 2 |
| `test_allergen_filter.py` | Unitaria | 14 |
| `test_expiry.py` | Unitaria | 9 |
| `test_favorites.py` | Unitaria | 1 |
| `test_ingredient_catalog.py` | Unitaria | 4 |
| `test_recipe_providers.py` | Unitaria | 13 |
| `test_recipes.py` | Unitaria | 11 |
| `test_shopping_list.py` | Unitaria | 10 |

## 9.3.8.2 Casos representativos y resultados

Los siguientes casos son una muestra de la matriz; no sustituyen el inventario completo del anexo. Todas las filas listadas terminaron aprobadas.

### Pruebas unitarias

| ID | Escenario | Entrada / preparación | Resultado esperado |
|---|---|---|---|
| PU-22 | Umbral de aviso configurable (HU-05 CA-02) | Fechas a 7 y 8 días, con fecha actual controlada | Clasifica a 7 días como `por_vencer` y a 8 como `vigente` |
| PU-23 | Exclusión de vencidos y orden estable (HU-05 CA-01/02) | Elementos con fechas próximas, iguales y ya vencidas | Excluye vencidos y mantiene orden determinista |
| PU-24 | Rechazo de nombre favorito vacío | Nombre vacío o compuesto por espacios | La validación rechaza ambos; los espacios exteriores se normalizan |
| PU-29 | Mapeo de Spoonacular (HU-09 CA-01) | Respuesta remota simulada, despensa y alergias | Mapea la receta y envía los filtros requeridos |
| PU-31–PU-32 | Mapeo de TheMealDB (HU-09 CA-03) | Respuesta remota simulada y receta excluida | Mapea ingredientes/medidas y omite la receta excluida |
| PU-33–PU-41 | Selección y configuración del proveedor | Variantes de `AI_PROVIDER`, credenciales ausentes y proveedor desconocido | Selecciona la configuración válida o entrega error explícito antes de usar la red |
| PU-42–PU-45 | Valores nutricionales negativos (HU-09 CA-01) | Valor negativo para cada campo nutricional | El schema rechaza el dato |
| PU-46–PU-52 | Equivalencia de nutrición local (HU-09 CA-04) | Siete recetas del catálogo | Calorías y macros mantienen compatibilidad con los datos anteriores |
| PU-56 | Diferencia de cantidades (HU-10 CA-02) | Cantidad requerida mayor a la disponible | Devuelve solo la cantidad faltante |
| PU-58–PU-61 | Conversión y suma de unidades (HU-10 CA-02) | Unidades de volumen y masa; filas de despensa repetidas | Convierte unidades compatibles y suma cantidades normalizadas |
| PU-62 | Unidades incompatibles (HU-10 CA-03) | Unidades que no se pueden comparar | Incluye una nota para verificación manual en vez de inventar una conversión |

### Pruebas de integración

| ID | Escenario | Entrada / preparación | Resultado esperado |
|---|---|---|---|
| PI-09 | Orden de despensa tras actualizar (HU-05 CA-01) | `PUT` de un elemento y nuevo `GET` | La respuesta refleja el vencimiento y el orden actualizado |
| PI-10–PI-11 | Resumen al borrar y conteo por estado (HU-05 CA-03/04) | Elementos próximos y vencidos; eliminación de uno | El resumen distingue los estados y se actualiza inmediatamente |
| PI-12 | Aislamiento de despensa y resumen (HU-05 CA-03/04) | Dos usuarios autenticados con inventarios separados | Cada usuario ve únicamente su despensa y su resumen |
| PI-13–PI-14 | Prioridad por vencimiento sin saltarse alérgenos (HU-05 CA-05) | Inventario con fechas y alergias simuladas | Prioriza ingredientes compatibles y nunca devuelve una receta insegura |
| PI-15–PI-16 | Creación y duplicado de favorito (HU-12 CA-02) | `POST` repetido para la misma receta/usuario | Crea el favorito y maneja el duplicado sin crear otra fila |
| PI-17, PI-22 | Mismo nombre entre usuarios y protección entre cuentas (HU-12 CA-02/05) | Usuarios separados intentando leer o borrar favoritos | Aísla por usuario; el mismo nombre de receta no produce colisión |
| PI-18–PI-19 | Orden y persistencia de favoritos (HU-12 CA-03) | Creaciones sucesivas y nuevo cliente autenticado | Lista más recientes primero y conserva los datos persistidos |
| PI-20 | Lectura de favorito sin llamar al proveedor (HU-12 CA-04) | `GET` de favorito guardado con proveedor observado | Responde desde persistencia sin regenerar ni invocar el proveedor |
| PI-21 | Borrado de favorito (HU-12 CA-05) | `DELETE` seguido de listado | El favorito desaparece del listado |
| PI-32–PI-42 | Generación local, timeout, seguridad y contexto (HU-09) | Proveedor local, respuestas inseguras simuladas y timeout sintético | Mantiene esquema, devuelve alternativa segura, responde 504 ante timeout e incorpora contexto esperado |
| PI-43 | Recalcular faltantes por solicitud (HU-10 CA-05) | Dos solicitudes con inventario diferente | No reutiliza faltantes obsoletos entre solicitudes |
| PI-44 | Flujo E2E despensa-vencimiento-receta-favorito | Datos semilla locales y usuario autenticado | Completa el recorrido integrado y conserva la prioridad por vencimiento |

### Fragmentos de implementación y aserciones

Clasificación de fecha con umbral configurable en [expiry.py](../../backend/app/services/expiry.py):

```python
if dias_para_vencer < 0:
    return "vencido", dias_para_vencer
if dias_para_vencer <= EXPIRY_WARNING_DAYS:
    return "por_vencer", dias_para_vencer
return "vigente", dias_para_vencer
```

La entrada de favoritos elimina espacios periféricos y rechaza el nombre vacío en [favorites.py](../../backend/app/schemas/favorites.py):

```python
normalized = value.strip()
if not normalized:
    raise ValueError("El nombre de la receta no puede estar vacío.")
return normalized
```

La prueba de cantidades verifica que solo se solicite la diferencia en [test_shopping_list.py](../../backend/tests/test_shopping_list.py):

```python
missing = calcular_faltantes(["500 g arroz"], [_pantry_item("arroz", 200, "g")])
assert [(item.cantidad, item.unidad) for item in missing] == [(300, "g")]
```

## 9.3.8.3 Migraciones, restricciones y documentación de API

Se validó en una base SQLite temporal, sin tocar una base de datos configurada por el usuario:

| Validación | Resultado |
|---|---|
| `alembic upgrade head` | Aprobada |
| `alembic downgrade -1` y nuevo `upgrade head` | Aprobadas |
| Integridad con datos preexistentes y restricción de unicidad | Aprobada |
| Claves foráneas e índice esperado | Aprobados |
| Rutas y schemas publicados en OpenAPI | Aprobados; `docs` y `openapi.json` responden en el entorno de prueba |

La evidencia reproducible de comandos y configuración de Alembic está en [commands.txt](./evidencia/commands.txt) y [alembic_config.txt](./evidencia/alembic_config.txt). Azure SQL no se configuró ni se probó; estas comprobaciones no certifican compatibilidad con ese servicio.

## 9.3.8.4 Cobertura, regresiones y comparación

La ejecución completa registrada junto con la cobertura produjo **106 passed** en **6,05 s**. La verificación final de regresión, sin instrumentación de cobertura, también produjo **106 passed** en **3,04 s**. Ambas mostraron **47 warnings** de obsolescencia (AnyIO, `datetime.utcnow()` y `python-jose`); no bloquearon las pruebas. Cobertura de los módulos priorizados:

| Módulo | Sentencias cubiertas | Cobertura | Líneas no cubiertas |
|---|---:|---:|---|
| `services/expiry.py` | 17/17 | 100,0 % | — |
| `services/shopping_list.py` | 68/73 | 93,2 % | 63, 71, 83, 114, 122 |
| `services/context_builder.py` | 18/18 | 100,0 % | — |
| `services/local_recipe_provider.py` | 42/44 | 95,5 % | 229–230 |
| `schemas/recipes.py` | 24/24 | 100,0 % | — |
| `schemas/favorites.py` | 19/19 | 100,0 % | — |
| `routers/recipes.py` | 74/83 | 89,2 % | 70–72, 78–81, 173–174 |
| **Total** | **262/278** | **94,2 %** | **16 sentencias** |

El detalle generado por coverage, incluidos los totales y las líneas sin cubrir, está en [coverage_summary.txt](./evidencia/coverage_summary.txt), [coverage.json](./evidencia/coverage.json) y [coverage.xml](./evidencia/coverage.xml).

Como referencia cuantitativa, la suite inicial ejecutada sobre la base de `sprint-3` registró **93 passed en 4,44 s**. Esta entrega suma **13 casos (+14,0 %)** y eleva el total a 106. Los dos fallos históricos de unidades descritos en el requerimiento no se reprodujeron. No había una medición de cobertura Sprint 2 ni un benchmark anterior comparable; por tanto, no se afirma una mejora porcentual de cobertura o rendimiento frente a ese sprint.

## 9.3.8.5 Rendimiento y carga

### Benchmarks funcionales

Se usaron 10 iteraciones de calentamiento y 100 mediciones por operación, con `perf_counter`. Las solicitudes se ejecutaron contra el backend local y SQLite temporal; la generación usó el proveedor local, sin servicios externos. La tabla informa milisegundos. Para los casos distintos de RNF02 no se fijó un umbral de aceptación antes de ejecutar la medición: se informa el dato, pero no se asigna retroactivamente un “cumple/no cumple”. Los umbrales propuestos son para una ejecución futura.

| Operación e input | Media | p50 | p95 | Máximo | Umbral | Cumple |
|---|---:|---:|---:|---:|---|---|
| Clasificar/ordenar 1.000 ingredientes | 0,376 | 0,366 | 0,417 | 0,522 | Próxima corrida: p95 ≤ 1 ms | No evaluado |
| `GET pantry`, 200 filas | 11,98 | 10,92 | 12,97 | 54,92 | Próxima corrida: p95 ≤ 100 ms | No evaluado |
| `GET expiring-summary`, 200 filas | 9,88 | 9,20 | 11,30 | 58,04 | Próxima corrida: p95 ≤ 50 ms | No evaluado |
| Calcular faltantes, 30 contra 200 filas | 2.291,57 | 2.279,56 | 2.367,93 | 2.464,56 | Próxima corrida: p95 ≤ 1.000 ms | No evaluado |
| Generar receta local (RNF02) | 3.178,37 | 3.166,10 | 3.316,29 | 3.369,47 | ≤ 15.000 ms | **Cumple** |
| `GET favorites`, 200 elementos | 28,50 | 21,46 | 64,39 | 80,14 | Próxima corrida: p95 ≤ 100 ms | No evaluado |
| `GET favorites`, 500 elementos | 28,60 | 22,49 | 63,55 | 69,08 | Próxima corrida: p95 ≤ 100 ms | No evaluado |

El cálculo de faltantes con listas de tamaños diferentes es el principal tiempo observado y debe optimizarse o caracterizarse con datos y umbrales aprobados antes de la siguiente ejecución. RNF02 se evaluó contra el umbral proporcionado de 15 segundos.

### Prueba de carga Locust

Cada etapa fue una ejecución local independiente con una rampa de usuarios y 30 segundos de carga sostenida después del spawn. Los percentiles de respuesta están en milisegundos. El CSV de estadísticas solo cuenta solicitudes completadas; las fallidas se muestran aparte. El porcentaje de fallos se calcula como `fallidas / (completadas + fallidas)`.

| Usuarios | Solicitudes completadas | Fallidas | Fallos / total | RPS agregado | p50 | p95 | Resultado |
|---:|---:|---:|---:|---:|---:|---:|---|
| 50 | 1.937 | 0 | 0 % | 49,76 | 580 | 1.700 | Sin fallos |
| 100 | 1.191 | 0 | 0 % | 45,38 | 810 | 2.900 | Sin fallos |
| 200 | 818 | 26 | 3,08 % | 16,40 | 980 | 30.000 | Saturación |

En 200 usuarios el pool de SQLAlchemy (5 conexiones, 10 conexiones de overflow y espera de 30 s) se agotó; el log de Uvicorn registra 40 errores de timeout del pool y Locust 26 fallos de solicitud. El máximo de respuesta observado fue 32,46 s. No se observó `database is locked`. El resultado revela un límite de concurrencia pendiente de resolver; la etapa de 200 usuarios no se considera aprobada.

Los archivos de ejecución —CSV/HTML de Locust, errores y log de Uvicorn— están en [evidencia](./evidencia/). La corrida usa SQLite local y un único host de prueba; no predice capacidad de Azure SQL ni despliegues multiinstancia.

## 9.3.8.6 Trazabilidad y conclusión

| Historia / criterio | Casos representativos | Estado backend |
|---|---|---|
| HU-05 CA-01: orden por vencimiento | PU-21, PU-23, PI-09 | Cubierto |
| HU-05 CA-02: umbral configurable y clasificación | PU-15–PU-22, PI-11 | Cubierto |
| HU-05 CA-03: aislamiento y resumen | PI-10, PI-12 | Cubierto |
| HU-05 CA-04: recálculo del resumen | PI-10–PI-12, PI-44 | Cubierto |
| HU-05 CA-05: priorización segura | PI-13–PI-14, PI-44 | Cubierto |
| HU-09 CA-01: respuesta y generación de receta | PU-29, PU-42–PU-45, PI-32–PI-40 | Cubierto |
| HU-09 CA-02: presentación en interfaz | — | Pendiente; frontend fuera de alcance |
| HU-09 CA-03: mapeo de TheMealDB | PU-31–PU-32 | Cubierto |
| HU-09 CA-04: nutrición local compatible | PU-46–PU-52 | Cubierto |
| HU-09 CA-05: presentación de nutrición en interfaz | — | Pendiente; frontend fuera de alcance |
| HU-10 CA-01: nombres, sinónimos y normalización | PU-25, PU-27, PU-59 | Cubierto |
| HU-10 CA-02: faltantes, cantidades y unidades | PU-53–PU-61, PI-43–PI-44 | Cubierto |
| HU-10 CA-03: unidades no comparables | PU-62 | Cubierto |
| HU-10 CA-04 | — | No evaluado; batería limitada a backend, revisar criterio de interfaz si aplica |
| HU-10 CA-05: faltantes actualizados por solicitud | PI-43–PI-44 | Cubierto |
| HU-12 CA-01: acceso/presentación en interfaz | — | Pendiente; frontend fuera de alcance |
| HU-12 CA-02: guardar y evitar duplicados | PI-15–PI-17 | Cubierto |
| HU-12 CA-03: lista y persistencia | PI-18–PI-19, PI-44 | Cubierto |
| HU-12 CA-04: recuperar sin regenerar | PI-20 | Cubierto |
| HU-12 CA-05: borrar y proteger favoritos de otra cuenta | PI-21–PI-22 | Cubierto |

**Conclusión.** La suite de backend está automatizada, trazada y reproducible; alcanzó 106/106 aprobadas, con 94,2 % de cobertura en los módulos priorizados. El hallazgo operativo más importante es el agotamiento del pool SQLAlchemy a 200 usuarios. Se recomienda ajustar y volver a medir el pool/concurrencia, fijar umbrales de QA antes de cada benchmark y repetir la carga contra la base y configuración objetivo. Quedan pendientes la validación en Azure SQL y las mediciones manuales en dispositivos móviles; no forman parte de los resultados aprobados de esta entrega.

## Evidencias

- [Matriz completa de pruebas](./ANEXO_MATRIZ_COMPLETA.md)
- [Resumen de cobertura](./evidencia/coverage_summary.txt)
- [Resultados JUnit](./evidencia/junit.xml)
- [Comandos reproducibles](./evidencia/commands.txt)
- [Métricas de rendimiento](./evidencia/rendimiento.csv)
