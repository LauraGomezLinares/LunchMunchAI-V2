"""pruebas unitarias y de API para geolocalización y proveedores."""

from collections.abc import Generator
from math import cos, radians
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.security import get_current_user
from app.db.session import get_session
from app.main import app
from app.models.geo import Store
from app.models.user import User
from app.services.geo import haversine_m, minutos_a_pie
from app.services.places_provider import (
    GooglePlacesProvider,
    MapsQuotaExceededError,
    PlacesProvider,
    PlacesProviderConfigError,
    decode_polyline,
    get_places_provider,
)

test_engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)
authenticated_user_id: UUID
ORIGIN_LAT = -12.1219
ORIGIN_LNG = -77.0297


def _longitude_offset(distance_m: int) -> float:
    return distance_m / (111_320 * cos(radians(ORIGIN_LAT)))


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    global authenticated_user_id
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        user = User(firebase_uid="store-user", email="store@example.com")
        session.add(user)
        session.commit()
        session.refresh(user)
        authenticated_user_id = user.id
        session.add_all(
            [
                Store(
                    nombre="Cerca",
                    tipo="bodega",
                    direccion="Dirección cerca",
                    latitud=ORIGIN_LAT,
                    longitud=ORIGIN_LNG + _longitude_offset(1000),
                    referencial=True,
                ),
                Store(
                    nombre="Lejos",
                    tipo="mercado",
                    direccion="Dirección lejos",
                    latitud=ORIGIN_LAT,
                    longitud=ORIGIN_LNG + _longitude_offset(1600),
                    referencial=True,
                ),
            ]
        )
        session.commit()

    def override_session() -> Generator[Session, None, None]:
        with Session(test_engine) as session:
            yield session

    def override_user() -> User:
        with Session(test_engine) as session:
            return session.get(User, authenticated_user_id)  # type: ignore[return-value]

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_user
    yield TestClient(app)
    app.dependency_overrides.clear()
    SQLModel.metadata.drop_all(test_engine)


def test_haversine_known_distance() -> None:
    assert haversine_m(0, 0, 0, 1) == pytest.approx(111_194.9, abs=1)


def test_minutes_a_pie() -> None:
    assert minutos_a_pie(1) == 1
    assert minutos_a_pie(80) == 1
    assert minutos_a_pie(81) == 2


def test_nearby_uses_default_radius_and_orders_results(client: TestClient) -> None:
    response = client.get(
        "/api/v1/stores/nearby", params={"lat": ORIGIN_LAT, "lng": ORIGIN_LNG}
    )
    assert response.status_code == 200
    stores = response.json()
    assert [store["nombre"] for store in stores] == ["Cerca"]
    assert stores[0]["distancia_m"] <= 1500


def test_nearby_is_sorted_and_limited_to_twenty(client: TestClient) -> None:
    with Session(test_engine) as session:
        session.add_all(
            [
                Store(
                    nombre=f"Demo {index:02}",
                    tipo="bodega",
                    direccion=f"Demo {index}",
                    latitud=ORIGIN_LAT,
                    longitud=ORIGIN_LNG + _longitude_offset(50 + index * 30),
                )
                for index in range(25)
            ]
        )
        session.commit()

    response = client.get(
        "/api/v1/stores/nearby",
        params={"lat": ORIGIN_LAT, "lng": ORIGIN_LNG, "radio_m": 5000},
    )
    assert response.status_code == 200
    distances = [store["distancia_m"] for store in response.json()]
    assert len(distances) == 20
    assert distances == sorted(distances)


@pytest.mark.parametrize(
    "query",
    [
        {"lat": ORIGIN_LAT, "lng": ORIGIN_LNG, "radio_m": 5001},
        {"lat": 90.01, "lng": ORIGIN_LNG},
        {"lat": ORIGIN_LAT, "lng": -180.01},
        {"lat": -90.01, "lng": ORIGIN_LNG},
        {"lat": ORIGIN_LAT, "lng": 180.01},
    ],
)
def test_nearby_rejects_out_of_range_parameters(
    client: TestClient, query: dict[str, float | int]
) -> None:
    assert client.get("/api/v1/stores/nearby", params=query).status_code == 422


def test_nearby_returns_empty_list_without_stores(client: TestClient) -> None:
    with Session(test_engine) as session:
        for store in session.exec(select(Store)).all():
            session.delete(store)
        session.commit()
    response = client.get(
        "/api/v1/stores/nearby", params={"lat": ORIGIN_LAT, "lng": ORIGIN_LNG}
    )
    assert response.status_code == 200
    assert response.json() == []


def test_local_route_returns_distance_time_and_polyline(client: TestClient) -> None:
    with Session(test_engine) as session:
        store = session.exec(select(Store).where(Store.nombre == "Cerca")).one()
        store_id = str(store.id)
        store_lat, store_lng = store.latitud, store.longitud

    response = client.get(
        f"/api/v1/stores/{store_id}/route",
        params={"lat": ORIGIN_LAT, "lng": ORIGIN_LNG},
    )
    assert response.status_code == 200
    route = response.json()
    expected_distance = round(haversine_m(ORIGIN_LAT, ORIGIN_LNG, store_lat, store_lng))
    assert route["distancia_m"] == expected_distance
    assert route["minutos_estimados"] == minutos_a_pie(expected_distance)
    assert route["polilinea"] == [
        {"latitud": ORIGIN_LAT, "longitud": ORIGIN_LNG},
        {"latitud": store_lat, "longitud": store_lng},
    ]


def test_route_returns_404_for_unknown_store(client: TestClient) -> None:
    response = client.get(
        f"/api/v1/stores/{uuid4()}/route",
        params={"lat": ORIGIN_LAT, "lng": ORIGIN_LNG},
    )
    assert response.status_code == 404


def test_stores_require_authentication(client: TestClient) -> None:
    app.dependency_overrides.pop(get_current_user)
    assert (
        client.get(
            "/api/v1/stores/nearby", params={"lat": ORIGIN_LAT, "lng": ORIGIN_LNG}
        ).status_code
        == 401
    )
    assert (
        client.get(
            f"/api/v1/stores/{uuid4()}/route",
            params={"lat": ORIGIN_LAT, "lng": ORIGIN_LNG},
        ).status_code
        == 401
    )


def test_maps_quota_error_returns_503_code(client: TestClient) -> None:
    class QuotaProvider(PlacesProvider):
        def nearby(self, lat: float, lng: float, radio_m: int, limite: int):
            raise MapsQuotaExceededError()

        def route(self, store_id: str, origen_lat: float, origen_lng: float):
            raise MapsQuotaExceededError()

    app.dependency_overrides[get_places_provider] = QuotaProvider
    response = client.get(
        "/api/v1/stores/nearby", params={"lat": ORIGIN_LAT, "lng": ORIGIN_LNG}
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "MAPS_QUOTA_EXCEEDED"


def test_google_requires_key_before_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)

    class FailOnClient:
        def __init__(self, *args, **kwargs):
            pytest.fail("No se debe abrir un cliente HTTP sin clave.")

    monkeypatch.setattr("app.services.places_provider.httpx.Client", FailOnClient)
    with pytest.raises(PlacesProviderConfigError):
        GooglePlacesProvider()


@pytest.mark.parametrize(
    ("http_status", "body"),
    [
        (429, {}),
        (200, {"status": "OVER_QUERY_LIMIT"}),
        (200, {"error": {"status": "RESOURCE_EXHAUSTED"}}),
    ],
)
def test_google_maps_quota_responses_are_mapped(
    monkeypatch: pytest.MonkeyPatch, http_status: int, body: dict[str, object]
) -> None:
    class FakeResponse:
        status_code = http_status

        def json(self) -> dict[str, object]:
            return body

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def post(self, *args, **kwargs):
            return FakeResponse()

    monkeypatch.setattr("app.services.places_provider.httpx.Client", FakeClient)
    provider = GooglePlacesProvider(api_key="test-key")
    with pytest.raises(MapsQuotaExceededError):
        provider.nearby(ORIGIN_LAT, ORIGIN_LNG, 1000, 20)


def test_decode_polyline() -> None:
    assert decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@") == [
        {"latitud": 38.5, "longitud": -120.2},
        {"latitud": 40.7, "longitud": -120.95},
        {"latitud": 43.252, "longitud": -126.453},
    ]
