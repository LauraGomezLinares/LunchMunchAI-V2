"""pruebas unitarias de geolocalización y proveedores."""

import httpx
import pytest

from app.services.geo import haversine_m, minutos_a_pie
from app.services.places_provider import (
    GooglePlacesProvider,
    PlacesProviderConfigError,
)
from app.services.places_provider import decode_polyline


def test_haversine_known_case() -> None:
    distance = haversine_m(-12.1219, -77.0297, -12.1219, -77.0297)
    assert distance == 0


def test_minutes_a_pie() -> None:
    assert minutos_a_pie(1) == 1
    assert minutos_a_pie(80) == 1
    assert minutos_a_pie(81) == 2


def test_google_requires_key_before_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *args, **kwargs: pytest.fail("No se debe abrir una conexión"),
    )
    with pytest.raises(PlacesProviderConfigError):
        GooglePlacesProvider()


def test_decode_polyline() -> None:
    assert decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@") == [
        {"latitud": 38.5, "longitud": -120.2},
        {"latitud": 40.7, "longitud": -120.95},
        {"latitud": 43.252, "longitud": -126.453},
    ]
