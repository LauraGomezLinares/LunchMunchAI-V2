"""proveedores locales y Google para comercios y rutas."""

import os
from abc import ABC, abstractmethod
from typing import Any
from uuid import UUID

import httpx
from fastapi import Depends
from sqlmodel import Session, select

from app.models.geo import Store
from app.db.session import get_session
from app.schemas.geo import RouteRead, StoreRead
from app.services.geo import haversine_m, minutos_a_pie


class PlacesProviderError(RuntimeError):
    """error general de consulta de mapas."""


class PlacesProviderConfigError(PlacesProviderError):
    """configuración necesaria para mapas no disponible."""


class MapsQuotaExceededError(PlacesProviderError):
    """cuota de Google Maps excedida o temporalmente no disponible."""


class PlacesProvider(ABC):
    """contrato neutral para búsqueda y rutas."""

    @abstractmethod
    def nearby(
        self, lat: float, lng: float, radio_m: int, limite: int
    ) -> list[StoreRead]:
        """busca comercios cercanos."""

    @abstractmethod
    def route(self, store_id: str, origen_lat: float, origen_lng: float) -> RouteRead:
        """calcula una ruta hasta el comercio."""


class LocalPlacesProvider(PlacesProvider):
    """busca comercios persistidos y genera una línea recta."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def nearby(
        self, lat: float, lng: float, radio_m: int, limite: int
    ) -> list[StoreRead]:
        stores = list(self.session.exec(select(Store)).all())
        resultados: list[StoreRead] = []
        for store in stores:
            distancia = round(haversine_m(lat, lng, store.latitud, store.longitud))
            if distancia <= radio_m:
                resultados.append(
                    StoreRead(
                        id=str(store.id),
                        nombre=store.nombre,
                        tipo=store.tipo,
                        direccion=store.direccion,
                        latitud=store.latitud,
                        longitud=store.longitud,
                        distancia_m=distancia,
                        referencial=store.referencial,
                    )
                )
        return sorted(resultados, key=lambda item: item.distancia_m)[:limite]

    def route(self, store_id: str, origen_lat: float, origen_lng: float) -> RouteRead:
        try:
            store_uuid = UUID(store_id)
        except (ValueError, AttributeError):
            raise KeyError(store_id)
        store = self.session.get(Store, store_uuid)
        if store is None:
            raise KeyError(store_id)
        distancia = round(
            haversine_m(origen_lat, origen_lng, store.latitud, store.longitud)
        )
        return RouteRead(
            store_id=store_id,
            polilinea=[
                {"latitud": origen_lat, "longitud": origen_lng},
                {"latitud": store.latitud, "longitud": store.longitud},
            ],
            distancia_m=distancia,
            minutos_estimados=minutos_a_pie(distancia),
            proveedor="local",
            referencial=store.referencial,
        )


def decode_polyline(encoded: str) -> list[dict[str, float]]:
    """decodifica una polilínea codificada por Google."""

    points: list[dict[str, float]] = []
    index = 0
    lat = 0
    lng = 0
    length = len(encoded)
    while index < length:
        for is_lng in (False, True):
            result = 0
            shift = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if is_lng:
                lng += delta
            else:
                lat += delta
        points.append({"latitud": lat / 1e5, "longitud": lng / 1e5})
    return points


class GooglePlacesProvider(PlacesProvider):
    """consulta Places y Routes API mediante httpx."""

    nearby_url = "https://places.googleapis.com/v1/places:searchNearby"
    route_url = "https://routes.googleapis.com/directions/v2:computeRoutes"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = (
            api_key if api_key is not None else os.getenv("GOOGLE_MAPS_API_KEY", "")
        )
        if not self.api_key:
            raise PlacesProviderConfigError("GOOGLE_MAPS_API_KEY no está configurada.")

    def _raise_response_error(self, response: httpx.Response) -> None:
        try:
            payload: dict[str, Any] = response.json()
        except ValueError:
            payload = {}
        status_name = str(payload.get("status") or "")
        error_status = str(payload.get("error", {}).get("status") or "")
        if (
            response.status_code == 429
            or status_name == "OVER_QUERY_LIMIT"
            or error_status == "RESOURCE_EXHAUSTED"
            or "OVER_QUERY_LIMIT" in str(payload)
            or "RESOURCE_EXHAUSTED" in str(payload)
        ):
            raise MapsQuotaExceededError()
        if response.status_code >= 400:
            raise PlacesProviderError("No se pudo consultar Google Maps.")

    def nearby(
        self, lat: float, lng: float, radio_m: int, limite: int
    ) -> list[StoreRead]:
        payload = {
            "locationRestriction": {
                "circle": {
                    "center": {"latitude": lat, "longitude": lng},
                    "radius": radio_m,
                }
            },
            "maxResultCount": min(limite, 20),
        }
        try:
            with httpx.Client(timeout=5.0) as client:
                response = client.post(
                    self.nearby_url,
                    headers={
                        "X-Goog-Api-Key": self.api_key,
                        "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,places.location",
                    },
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise PlacesProviderError("No se pudo consultar Google Maps.") from exc
        self._raise_response_error(response)
        try:
            places = response.json().get("places", [])
        except ValueError as exc:
            raise PlacesProviderError("Respuesta inválida de Google Maps.") from exc
        resultados: list[StoreRead] = []
        for place in places:
            location = place.get("location", {})
            place_lat = float(location.get("latitude", lat))
            place_lng = float(location.get("longitude", lng))
            distancia = round(haversine_m(lat, lng, place_lat, place_lng))
            if distancia <= radio_m:
                resultados.append(
                    StoreRead(
                        id=str(place.get("id", "")),
                        nombre=str(
                            place.get("displayName", {}).get("text", "Comercio")
                        ),
                        tipo="supermercado",
                        direccion=str(place.get("formattedAddress", "")),
                        latitud=place_lat,
                        longitud=place_lng,
                        distancia_m=distancia,
                        referencial=False,
                    )
                )
        return sorted(resultados, key=lambda item: item.distancia_m)[:limite]

    def route(self, store_id: str, origen_lat: float, origen_lng: float) -> RouteRead:
        payload = {
            "origin": {
                "location": {
                    "latLng": {"latitude": origen_lat, "longitude": origen_lng}
                }
            },
            "destination": {"placeId": store_id},
            "travelMode": "WALK",
        }
        try:
            with httpx.Client(timeout=5.0) as client:
                response = client.post(
                    self.route_url,
                    headers={
                        "X-Goog-Api-Key": self.api_key,
                        "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.polyline",
                    },
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise PlacesProviderError("No se pudo consultar Google Maps.") from exc
        self._raise_response_error(response)
        try:
            payload_response = response.json()
            route = payload_response["routes"][0]
        except (ValueError, KeyError, IndexError) as exc:
            raise PlacesProviderError("Respuesta inválida de Google Maps.") from exc
        encoded = route.get("polyline", {}).get("encodedPolyline", "")
        points = (
            decode_polyline(encoded)
            if encoded
            else [{"latitud": origen_lat, "longitud": origen_lng}]
        )
        distancia = int(route.get("distanceMeters", 0))
        if distancia == 0:
            destino = (
                points[-1]
                if points
                else {"latitud": origen_lat, "longitud": origen_lng}
            )
            distancia = round(
                haversine_m(
                    origen_lat,
                    origen_lng,
                    float(destino["latitud"]),
                    float(destino["longitud"]),
                )
            )
        return RouteRead(
            store_id=store_id,
            polilinea=points,
            distancia_m=distancia,
            minutos_estimados=minutos_a_pie(distancia),
            proveedor="google",
            referencial=False,
        )


def get_places_provider(session: Session = Depends(get_session)) -> PlacesProvider:
    """elige el proveedor de mapas desde PLACES_PROVIDER."""

    provider = os.getenv("PLACES_PROVIDER", "local").strip().lower()
    if provider == "local":
        return LocalPlacesProvider(session)
    if provider == "google":
        return GooglePlacesProvider()
    raise ValueError(f"PLACES_PROVIDER no reconocido: {provider}")
