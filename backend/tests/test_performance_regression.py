"""pruebas diferenciales y regresiones de rendimiento del sprint."""

import time
from collections.abc import Generator, Sequence

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.config import Settings
from app.core.security import get_current_user
from app.db.session import get_session
from app.main import app
from app.models.pantry import PantryItem
from app.models.user import User
from app.routers import recipes as recipes_router
from app.schemas.recipes import IngredienteFaltante, RecipeRead
from app.services.shopping_list import (
    _VERIFY_QUANTITY_NOTE,
    _canonical_unit,
    _parse_ingredient,
    _same_ingredient,
    _to_base,
    _UNIT_FACTORS,
    calcular_faltantes,
)

test_engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)


class TrackedSession(Session):
    """sesión de prueba que registra el cierre explícito del endpoint."""

    closed_by_handler = False

    def close(self) -> None:
        self.closed_by_handler = True
        super().close()


def _pantry_item(name: str, quantity: float, unit: str) -> PantryItem:
    return PantryItem(
        ingrediente=name,
        cantidad=quantity,
        unidad=unit,
        usuario_id=User(firebase_uid="performance-user", email="perf@example.com").id,
    )


def _calcular_faltantes_anterior(
    ingredientes_receta: Sequence[str], items_despensa: Sequence[PantryItem]
) -> list[IngredienteFaltante]:
    """copia de referencia del algoritmo previo basado en recorrido por receta."""

    faltantes: list[IngredienteFaltante] = []
    for recipe_text in ingredientes_receta:
        nombre, cantidad, unidad = _parse_ingredient(recipe_text)
        matching_items = [
            item
            for item in items_despensa
            if _same_ingredient(nombre, item.ingrediente)
        ]
        if not matching_items:
            faltantes.append(
                IngredienteFaltante(nombre=nombre, cantidad=cantidad, unidad=unidad)
            )
            continue
        if cantidad is None:
            continue
        recipe_base = _to_base(cantidad, unidad)
        pantry_total = 0.0
        comparable = False
        incomparable = False
        if recipe_base is None:
            faltantes.append(
                IngredienteFaltante(
                    nombre=nombre,
                    cantidad=cantidad,
                    unidad=unidad,
                    nota=_VERIFY_QUANTITY_NOTE,
                )
            )
            continue
        recipe_dimension, _ = recipe_base
        for item in matching_items:
            pantry_base = _to_base(item.cantidad, item.unidad)
            if pantry_base is None or pantry_base[0] != recipe_dimension:
                incomparable = True
                continue
            comparable = True
            pantry_total += pantry_base[1]
        if not comparable:
            faltantes.append(
                IngredienteFaltante(
                    nombre=nombre,
                    cantidad=cantidad,
                    unidad=unidad,
                    nota=_VERIFY_QUANTITY_NOTE,
                )
            )
            continue
        missing_base = recipe_base[1] - pantry_total
        if missing_base > 0:
            factor = _UNIT_FACTORS.get(_canonical_unit(unidad) or "", ("", 1.0))[1]
            faltantes.append(
                IngredienteFaltante(
                    nombre=nombre,
                    cantidad=round(missing_base / factor, 6),
                    unidad=unidad,
                    nota=_VERIFY_QUANTITY_NOTE if incomparable else None,
                )
            )
    return faltantes


@pytest.mark.parametrize(
    ("recipe", "pantry"),
    [
        (["500 g arroz"], [_pantry_item("arroz", 200, "g")]),
        (["300 g chicken"], [_pantry_item("pollo", 0.2, "kg")]),
        (
            ["1 l leche"],
            [_pantry_item("milk", 300, "ml"), _pantry_item("leche", 0.2, "l")],
        ),
        (["500 g arroz"], [_pantry_item("arroz", 2, "unidad")]),
        (["2 unidades huevo"], [_pantry_item("huevos", 1, "unidad")]),
        (["arroz", "unknown ingredient"], [_pantry_item("rice", 100, "g")]),
        (["500 g tomate"], []),
        (
            ["1 kg papa"],
            [
                _pantry_item("potato", 300, "g"),
                _pantry_item("papa", 0.2, "kg"),
                _pantry_item("patata", 100, "g"),
            ],
        ),
    ],
)
def test_missing_ingredients_matches_previous_implementation(
    recipe: list[str], pantry: list[PantryItem]
) -> None:
    assert calcular_faltantes(recipe, pantry) == _calcular_faltantes_anterior(
        recipe, pantry
    )


def test_30_ingredients_against_200_pantry_rows_p95_under_one_second() -> None:
    recipe = [f"{100 + index} g arroz" for index in range(30)]
    pantry = [
        _pantry_item(
            ("rice" if index % 3 == 0 else "arroz") if index % 4 else "tomate",
            20 + index,
            "g",
        )
        for index in range(200)
    ]
    durations_ms = []
    for _ in range(20):
        started = time.perf_counter()
        calcular_faltantes(recipe, pantry)
        durations_ms.append((time.perf_counter() - started) * 1000)
    p95 = sorted(durations_ms)[18]
    assert p95 <= 1000


def test_db_pool_settings_read_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DB_POOL_SIZE", "24")
    monkeypatch.setenv("DB_MAX_OVERFLOW", "18")
    monkeypatch.setenv("DB_POOL_TIMEOUT", "12")
    settings = Settings(_env_file=None)
    assert settings.db_pool_size == 24
    assert settings.db_max_overflow == 18
    assert settings.db_pool_timeout == 12


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        user = User(firebase_uid="recipe-pool-user", email="pool@example.com")
        session.add(user)
        session.commit()
        session.refresh(user)
        user_id = user.id

    def override_session() -> Generator[TrackedSession, None, None]:
        with TrackedSession(test_engine) as session:
            yield session

    def override_user() -> User:
        with Session(test_engine) as session:
            return session.get(User, user_id)  # type: ignore[return-value]

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_user
    yield TestClient(app)
    app.dependency_overrides.clear()
    SQLModel.metadata.drop_all(test_engine)


def test_recipe_session_is_closed_before_provider_call(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    tracked_sessions: list[TrackedSession] = []

    def provide_session() -> Generator[TrackedSession, None, None]:
        with TrackedSession(test_engine) as session:
            tracked_sessions.append(session)
            yield session

    class VerifyingProvider:
        async def generate_recipe(self, prompt: str) -> RecipeRead:
            del prompt
            assert tracked_sessions[-1].closed_by_handler
            return RecipeRead(
                nombre="Arroz simple",
                tiempo_estimado_minutos=10,
                porciones=1,
                calorias=100,
                ingredientes=["arroz"],
                pasos=["Cocinar."],
                apto_para_alergias=True,
            )

    app.dependency_overrides[get_session] = provide_session
    monkeypatch.setattr(recipes_router, "get_ai_provider", VerifyingProvider)
    response = client.post("/api/v1/recipes/generate")
    assert response.status_code == 200
    assert tracked_sessions[0].closed_by_handler
