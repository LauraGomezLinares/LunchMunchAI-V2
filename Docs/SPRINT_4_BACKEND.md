# Sprint 4 - Backend MealMuse

## Alcance

Este sprint añade ubicación manual, distritos, comercios cercanos, rutas locales o Google Maps y estabilidad del backend.
La caché local se considera responsabilidad del frontend y no se implementó.

## Archivos nuevos

- `backend/app/models/geo.py`: modelos `District` y `Store`.
- `backend/app/schemas/geo.py`: contratos de distrito, ubicación, comercio y ruta.
- `backend/app/routers/geo.py`: distritos, ubicación y comercios.
- `backend/app/services/geo.py`: haversine, filtro, ordenamiento y tiempo a pie.
- `backend/app/services/places_provider.py`: proveedores local y Google.
- `backend/scripts/seed_geo.py`: semilla idempotente de distritos y comercios demo.
- `backend/alembic/versions/b41c9e2d7a10_create_district_store_user_location.py`: migración del Sprint 4.
- `backend/tests/test_geo.py`, `backend/tests/test_stores.py`: pruebas de ubicación y mapas.
- `backend/tests/test_performance_regression.py`: pruebas diferenciales, de rendimiento, configuración de pool y liberación de sesión.

## Archivos modificados

- `backend/app/models/user.py`: ubicación manual persistida.
- `backend/app/models/__init__.py` y `backend/alembic/env.py`: registro de modelos.
- `backend/app/main.py`: registro del router de geografía.
- `backend/app/core/config.py` y `backend/app/db/session.py`: pool configurable.
- `backend/app/routers/recipes.py`: lectura previa y liberación de la sesión.
- `backend/app/services/ingredient_catalog.py`: normalización y clasificación cacheadas.
- `backend/app/services/shopping_list.py`: índices por canónico y nombre normalizado.
- `backend/tests/performance/locustfile.py`: tarea de comercios cercanos.
- `backend/.env.example`: variables nuevas de mapas y pool.
- 26 archivos Python preexistentes del backend fueron formateados con Black para que pase la comprobación integral; no se cambiaron contratos ni lógica.

## Contratos HTTP

### Listar distritos

`GET /api/v1/geo/districts`

```json
[
  {
    "id": "uuid",
    "nombre": "Miraflores",
    "provincia": "Lima",
    "latitud": -12.1219,
    "longitud": -77.0297
  }
]
```

### Actualizar ubicación

`PUT /api/v1/users/location`

```json
{
  "district_id": "uuid",
  "direccion_referencia": "Av. Larco 123"
}
```

Respuesta `200`:

```json
{
  "district_id": "uuid",
  "distrito_nombre": "Miraflores",
  "direccion_referencia": "Av. Larco 123",
  "latitud": -12.1219,
  "longitud": -77.0297
}
```

Un distrito inexistente responde `422` con un mensaje claro.

### Consultar ubicación

`GET /api/v1/users/location`

Devuelve los campos nulos si el usuario todavía no ha elegido distrito.

### Comercios cercanos

`GET /api/v1/stores/nearby?lat=-12.1219&lng=-77.0297&radio_m=1500`

```json
[
  {
    "id": "uuid",
    "nombre": "Bodega Demo Miraflores 1",
    "tipo": "bodega",
    "direccion": "Referencial 1, Miraflores",
    "latitud": -12.1219,
    "longitud": -77.0297,
    "distancia_m": 100,
    "referencial": true
  }
]
```

Sin comercios responde una lista vacía.

### Ruta

`GET /api/v1/stores/{store_id}/route?lat=-12.1219&lng=-77.0297`

```json
{
  "store_id": "uuid",
  "polilinea": [
    {"latitud": -12.1219, "longitud": -77.0297},
    {"latitud": -12.1228, "longitud": -77.0306}
  ],
  "distancia_m": 100,
  "minutos_estimados": 2,
  "proveedor": "local",
  "referencial": true
}
```

### Errores de mapas

Cuota excedida (`503`):

```json
{
  "code": "MAPS_QUOTA_EXCEEDED",
  "message": "El mapa no está disponible temporalmente. Inténtalo más tarde."
}
```

Proveedor no configurado (`503`):

```json
{
  "code": "MAPS_NOT_CONFIGURED",
  "message": "El proveedor de mapas no está configurado."
}
```

## Variables de entorno

- `PLACES_PROVIDER=local`
- `GOOGLE_MAPS_API_KEY=` (solo con el proveedor Google)
- `DB_POOL_SIZE=20`
- `DB_MAX_OVERFLOW=30`
- `DB_POOL_TIMEOUT=30`

Los valores de pool son adecuados para el objetivo de 200 usuarios del entorno de validación.
Las coordenadas GPS no se persisten ni se registran: solamente llegan como query params y se usan para calcular la respuesta.

## Migraciones y seed

Desde `backend/`:

```powershell
alembic upgrade head
alembic downgrade -1
alembic upgrade head
python scripts/seed_geo.py
python scripts/seed_geo.py
```

El seed usa `District.nombre` y la combinación nombre/distrito para evitar duplicados. En una base SQLite limpia, la primera ejecución produjo 20 distritos y 32 comercios; la segunda produjo igualmente 20 distritos y 32 comercios.

La migración `b41c9e2d7a10` crea `ix_pantryitem_usuario_id_fecha_caducidad` sobre `(usuario_id, fecha_caducidad)`. La comprobación de downgrade confirmó que el índice se elimina, y una actualización posterior lo recrea.

## Validación

- `pytest -q`: 141 pruebas verdes.
- `ruff check app tests scripts`: aprobado.
- `black --check .`: aprobado en todo `backend/`.
- Migración SQLite limpia: upgrade → downgrade → upgrade completados; índice compuesto verificado antes y después del downgrade.
- Seed idempotente: 20 distritos y 32 comercios después de cada una de las dos ejecuciones.
- La prueba de rendimiento verificó el p95 de 30 ingredientes contra 200 filas bajo el umbral de 1.000 ms.
- Las pruebas añadidas cubren la equivalencia del cálculo de faltantes (incluidas unidades incompatibles), variables del pool, cierre de sesión previo al proveedor, aislamiento y no persistencia de coordenadas GPS, autenticación, radio/coordenadas, límite de resultados, ruta 404 y errores de cuota.

## Decisiones y supuestos

- El proveedor local usa SQLModel y calcula una ruta de línea recta.
- Google Places clasifica los resultados sin marcas ni datos persistidos; el proveedor local conserva `referencial=true`.
- Google Routes usa el `place_id` como identificador de ruta y decodifica su polilínea internamente.
