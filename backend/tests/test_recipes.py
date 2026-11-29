"""Recipe generation API tests for context, timeouts, and allergen retries."""

import asyncio
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.security import get_current_user
from app.db.session import get_session
from app.main import app
from app.models.pantry import PantryItem
from app.models.user import User
from app.schemas.recipes import Nutricion, RecipeRead
from app.services.ai_client import MockProvider
from app.services.local_recipe_provider import LOCAL_RECIPES
from app.services import context_builder
from app.routers import recipes as recipes_router

test_engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        user = User(
            firebase_uid="recipes-test",
            email="recipes@example.com",
            nombre="Chef",
            alergias=["Maní"],
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        user_id = user.id

    def override_session() -> Generator[Session, None, None]:
        with Session(test_engine) as session:
            yield session

    def override_user() -> User:
        with Session(test_engine) as session:
            return session.get(User, user_id)  # type: ignore[return-value]

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_user
    yield TestClient(app)
    app.dependency_overrides.clear()
    SQLModel.metadata.drop_all(test_engine)


def test_generate_recipe_uses_local_provider_by_default(client: TestClient) -> None:
    """Escenario: generate recipe uses local provider by default [HU-09 CA-01]."""
    response = client.post("/api/v1/recipes/generate")

    assert response.status_code == 200
    recipe = response.json()
    assert recipe["nombre"] == "Bowl de arroz y verduras"
    assert recipe["apto_para_alergias"] is True
    assert set(recipe) == {
        "nombre",
        "tiempo_estimado_minutos",
        "porciones",
        "calorias",
        "nutricion",
        "ingredientes",
        "ingredientes_faltantes",
        "pasos",
        "apto_para_alergias",
    }
    assert recipe["nutricion"]["calorias_kcal"] == recipe["calorias"]
    assert all(
        isinstance(recipe["nutricion"][field], (int, float))
        and recipe["nutricion"][field] >= 0
        for field in (
            "calorias_kcal",
            "proteinas_g",
            "carbohidratos_g",
            "grasas_g",
        )
    )


@pytest.mark.parametrize(
    "field", ["calorias_kcal", "proteinas_g", "carbohidratos_g", "grasas_g"]
)
def test_nutrition_rejects_negative_values(field: str) -> None:
    """Escenario: nutrition rejects negative values [HU-09 CA-01]."""
    with pytest.raises(ValueError):
        Nutricion(**{field: -1})


@pytest.mark.parametrize("local_recipe", LOCAL_RECIPES)
def test_local_recipe_nutrition_matches_legacy_calories_and_macros(
    local_recipe,
) -> None:
    """Escenario: local recipe nutrition matches legacy calories and macros [HU-09 CA-04]."""
    recipe = local_recipe.recipe
    nutrition = recipe.nutricion
    assert nutrition is not None
    assert recipe.calorias == nutrition.calorias_kcal
    macro_calories = (
        4 * nutrition.proteinas_g
        + 4 * nutrition.carbohidratos_g
        + 9 * nutrition.grasas_g
    )
    assert abs(recipe.calorias - macro_calories) / recipe.calorias <= 0.10


def test_local_provider_retrieves_recipe_matching_pantry(client: TestClient) -> None:
    """Escenario: local provider retrieves recipe matching pantry [REGRESSION HU-07]."""
    with Session(test_engine) as session:
        user = session.exec(select(User)).one()
        session.add(
            PantryItem(
                ingrediente="lentejas",
                cantidad=1,
                unidad="kg",
                usuario_id=user.id,
            )
        )
        session.commit()

    response = client.post("/api/v1/recipes/generate")

    assert response.status_code == 200
    assert response.json()["nombre"] == "Lentejas con verduras"
    assert "lentejas" in response.json()["ingredientes"]


def test_local_provider_rejects_unclassified_pantry_items(
    client: TestClient,
) -> None:
    """Escenario: local provider rejects unclassified pantry items [REGRESSION HU-07]."""
    with Session(test_engine) as session:
        user = session.exec(select(User)).one()
        session.add(
            PantryItem(
                ingrediente="fruta inventada",
                cantidad=1,
                unidad="kg",
                usuario_id=user.id,
            )
        )
        session.commit()

    response = client.post("/api/v1/recipes/generate")

    assert response.status_code == 422


def test_unknown_pantry_name_does_not_match_a_partial_recipe_word(
    client: TestClient,
) -> None:
    """Escenario: unknown pantry name does not match a partial recipe word [REGRESSION HU-07]."""
    with Session(test_engine) as session:
        user = session.exec(select(User)).one()
        session.add(
            PantryItem(
                ingrediente="sal",
                cantidad=1,
                unidad="g",
                usuario_id=user.id,
            )
        )
        session.commit()

    response = client.post("/api/v1/recipes/generate")

    assert response.status_code == 422


def test_local_provider_uses_taxonomy_allergen_classification(
    client: TestClient,
) -> None:
    """Escenario: local provider uses taxonomy allergen classification [HU-05 CA-05, REGRESSION HU-14]."""
    with Session(test_engine) as session:
        user = session.exec(select(User)).one()
        user.alergias = ["Gluten"]
        session.add(user)
        session.add(
            PantryItem(
                ingrediente="pasta",
                cantidad=1,
                unidad="paquete",
                usuario_id=user.id,
            )
        )
        session.commit()

    response = client.post("/api/v1/recipes/generate")

    assert response.status_code == 422


def test_excluded_local_recipe_returns_an_alternative(client: TestClient) -> None:
    """Escenario: excluded local recipe returns an alternative [REGRESSION HU-07]."""
    response = client.post(
        "/api/v1/recipes/generate",
        json={"excluir_receta": "Bowl de arroz y verduras"},
    )

    assert response.status_code == 200
    assert response.json()["nombre"] != "Bowl de arroz y verduras"


def test_generate_recipe_timeout_returns_504(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Escenario: generate recipe timeout returns 504 [RNF02]."""

    class SlowProvider:
        async def generate_recipe(self, prompt: str) -> RecipeRead:
            del prompt
            await asyncio.sleep(0.05)
            return await MockProvider().generate_recipe("")

    monkeypatch.setattr(recipes_router, "get_ai_provider", lambda: SlowProvider())
    monkeypatch.setattr(recipes_router, "GENERATION_TIMEOUT_SECONDS", 0.001)

    response = client.post("/api/v1/recipes/generate")

    assert response.status_code == 504
    assert response.json()["detail"] == (
        "El chef está pensando demasiado, intenta nuevamente."
    )


def test_unsafe_recipe_retries_then_returns_safe_recipe(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Escenario: unsafe recipe retries then returns safe recipe [REGRESSION HU-07]."""
    with Session(test_engine) as session:
        user = session.exec(select(User)).one()
        session.add(
            PantryItem(
                ingrediente="Arroz",
                cantidad=1,
                unidad="kg",
                usuario_id=user.id,
            )
        )
        session.commit()

    class RetryProvider:
        def __init__(self) -> None:
            self.prompts: list[str] = []
            self.calls = 0

        async def generate_recipe(self, prompt: str) -> RecipeRead:
            self.prompts.append(prompt)
            self.calls += 1
            ingredients = ["mantequilla de maní"] if self.calls == 1 else ["arroz"]
            return RecipeRead(
                nombre="Receta de prueba",
                tiempo_estimado_minutos=10,
                porciones=1,
                calorias=100,
                ingredientes=ingredients,
                pasos=["Preparar."],
                apto_para_alergias=True,
            )

    provider = RetryProvider()
    monkeypatch.setattr(recipes_router, "get_ai_provider", lambda: provider)

    response = client.post(
        "/api/v1/recipes/generate", json={"excluir_receta": "Sopa anterior"}
    )

    assert response.status_code == 200
    assert provider.calls == 2
    assert all("Excluir la receta [Sopa anterior]" in p for p in provider.prompts)
    assert "Alergias prohibidas: [Maní]" in provider.prompts[0]


def test_three_unsafe_recipes_return_422(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Escenario: three unsafe recipes return 422 [REGRESSION HU-07]."""

    class UnsafeProvider:
        def __init__(self) -> None:
            self.calls = 0

        async def generate_recipe(self, prompt: str) -> RecipeRead:
            del prompt
            self.calls += 1
            return RecipeRead(
                nombre="Insegura",
                tiempo_estimado_minutos=10,
                porciones=1,
                calorias=100,
                ingredientes=["mantequilla de maní"],
                pasos=["Preparar."],
                apto_para_alergias=True,
            )

    provider = UnsafeProvider()
    monkeypatch.setattr(recipes_router, "get_ai_provider", lambda: provider)

    response = client.post("/api/v1/recipes/generate")

    assert response.status_code == 422
    assert provider.calls == 3
    assert response.json()["detail"] == recipes_router.UNSAFE_RECIPE_MESSAGE


def test_context_builder_uses_exact_empty_pantry_fallback(client: TestClient) -> None:
    """Escenario: context builder uses exact empty pantry fallback [HU-05 CA-05, REGRESSION HU-14]."""
    with Session(test_engine) as session:
        user = session.exec(select(User)).one()
        prompt = context_builder.build_recipe_context(session, user.id)

    assert prompt == context_builder.EMPTY_PANTRY_PROMPT


def test_context_builder_includes_pantry_and_allergies(client: TestClient) -> None:
    """Escenario: context builder includes pantry and allergies [HU-05 CA-05, REGRESSION HU-14]."""
    with Session(test_engine) as session:
        user = session.exec(select(User)).one()
        session.add(
            PantryItem(
                ingrediente="Arroz",
                cantidad=1,
                unidad="kg",
                usuario_id=user.id,
            )
        )
        session.commit()
        prompt = context_builder.build_recipe_context(session, user.id)

    assert prompt == (
        "Ingredientes en despensa: [Arroz]. Alergias prohibidas: [Maní]. "
        "Debes crear una receta que use la despensa y JAMÁS incluya las alergias."
    )
