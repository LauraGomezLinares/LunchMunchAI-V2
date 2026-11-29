"""pruebas de ubicación manual y distritos."""

from collections.abc import Generator
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.security import get_current_user
from app.db.session import get_session
from app.main import app
from app.models.geo import District
from app.models.user import User

test_engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)
authenticated_user_id: UUID
user_ids: dict[str, UUID]


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    global authenticated_user_id, user_ids
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        district = District(
            nombre="Miraflores",
            provincia="Lima",
            latitud=-12.1219,
            longitud=-77.0297,
        )
        user = User(firebase_uid="geo-user", email="geo@example.com")
        other = User(firebase_uid="geo-other", email="other@example.com")
        session.add_all([district, user, other])
        session.commit()
        session.refresh(district)
        session.refresh(user)
        session.refresh(other)
        authenticated_user_id = user.id
        user_ids = {"first": user.id, "second": other.id}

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


def test_districts_and_location_persist(client: TestClient) -> None:
    districts = client.get("/api/v1/geo/districts")
    assert districts.status_code == 200
    district_id = districts.json()[0]["id"]

    update = client.put(
        "/api/v1/users/location",
        json={
            "district_id": district_id,
            "direccion_referencia": "  Av. Demo 123  ",
            "latitud": -9.0,
            "longitud": 13.0,
        },
    )
    assert update.status_code == 200
    assert update.json()["direccion_referencia"] == "Av. Demo 123"
    assert update.json()["latitud"] == -12.1219
    assert update.json()["longitud"] == -77.0297
    assert (
        client.get("/api/v1/users/location").json()["distrito_nombre"] == "Miraflores"
    )
    with Session(test_engine) as session:
        stored_user = session.get(User, authenticated_user_id)
        assert stored_user is not None
        assert not hasattr(stored_user, "latitud")
        assert not hasattr(stored_user, "longitud")


def test_location_reference_validation_and_missing_district(client: TestClient) -> None:
    districts = client.get("/api/v1/geo/districts").json()
    district_id = districts[0]["id"]
    assert (
        client.put(
            "/api/v1/users/location",
            json={"district_id": district_id, "direccion_referencia": "x" * 256},
        ).status_code
        == 422
    )
    assert (
        client.put(
            "/api/v1/users/location",
            json={"district_id": "00000000-0000-0000-0000-000000000000"},
        ).status_code
        == 422
    )


def test_location_is_private_to_authenticated_user(client: TestClient) -> None:
    global authenticated_user_id
    district_id = client.get("/api/v1/geo/districts").json()[0]["id"]
    first_user_id = authenticated_user_id
    assert (
        client.put(
            "/api/v1/users/location",
            json={"district_id": district_id, "direccion_referencia": "Privada"},
        ).status_code
        == 200
    )

    authenticated_user_id = user_ids["second"]
    try:
        assert client.get("/api/v1/users/location").json()["district_id"] is None
        assert (
            client.put(
                "/api/v1/users/location",
                json={"district_id": district_id},
            ).status_code
            == 200
        )
        assert (
            client.get("/api/v1/users/location").json()["direccion_referencia"] is None
        )
    finally:
        authenticated_user_id = first_user_id

    assert (
        client.get("/api/v1/users/location").json()["direccion_referencia"] == "Privada"
    )


def test_location_endpoints_require_authentication(client: TestClient) -> None:
    app.dependency_overrides.pop(get_current_user)
    assert client.get("/api/v1/users/location").status_code == 401
    district_id = client.get("/api/v1/geo/districts").json()[0]["id"]
    assert (
        client.put(
            "/api/v1/users/location", json={"district_id": district_id}
        ).status_code
        == 401
    )
