"""Reproducible, in-process API and service timings for Sprint 3."""

import argparse
import csv
import math
import os
import statistics
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Callable


BACKEND = Path(__file__).resolve().parents[2]
ROOT = BACKEND.parent
INGREDIENTS = (
    "arroz",
    "tomate",
    "espinaca",
    "cebolla",
    "zanahoria",
    "ajo",
    "pepino",
    "papa",
    "pimiento",
    "limon",
    "lentejas",
    "garbanzos",
    "frijoles",
    "avena",
    "banana",
    "canela",
    "maiz",
    "quinoa",
    "huevo",
    "leche",
)


def _percentile(samples: list[float], percentile: int) -> float:
    ordered = sorted(samples)
    return ordered[max(0, math.ceil(percentile * len(ordered) / 100) - 1)]


def _measure(
    operation: Callable[[], object], warmup: int, repetitions: int
) -> dict[str, float]:
    for _ in range(warmup):
        operation()
    samples = []
    for _ in range(repetitions):
        started = time.perf_counter()
        operation()
        samples.append((time.perf_counter() - started) * 1000)
    return {
        "media_ms": statistics.mean(samples),
        "p50_ms": _percentile(samples, 50),
        "p95_ms": _percentile(samples, 95),
        "max_ms": max(samples),
    }


def run(evidence_dir: Path, warmup: int, repetitions: int) -> Path:
    os.environ["AI_PROVIDER"] = "local"
    sys.path.insert(0, str(BACKEND))

    from fastapi.testclient import TestClient
    from sqlalchemy.pool import StaticPool
    from sqlmodel import Session, SQLModel, create_engine, select

    from app.core.security import get_current_user
    from app.db.session import get_session
    from app.main import app
    from app.models.favorite_recipe import FavoriteRecipe
    from app.models.pantry import PantryItem
    from app.models.user import User
    from app.services.expiry import ordenar_por_vencimiento
    from app.services.shopping_list import calcular_faltantes

    evidence_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    today = date.today()
    with Session(engine) as session:
        user = User(
            firebase_uid="benchmark-user",
            email="benchmark@example.test",
            alergias=[],
        )
        session.add(user)
        session.flush()
        pantry_items = [
            PantryItem(
                ingrediente=INGREDIENTS[index % len(INGREDIENTS)],
                cantidad=1,
                unidad="kg" if index % 2 else "l",
                fecha_caducidad=today + timedelta(days=index % 5 - 1),
                usuario_id=user.id,
            )
            for index in range(200)
        ]
        session.add_all(pantry_items)
        favorite_recipe = {
            "nombre": "Benchmark recipe",
            "tiempo_estimado_minutos": 10,
            "porciones": 1,
            "calorias": 200,
            "nutricion": {
                "calorias_kcal": 200,
                "proteinas_g": 5,
                "carbohidratos_g": 25,
                "grasas_g": 8,
            },
            "ingredientes": ["arroz"],
            "ingredientes_faltantes": [],
            "pasos": ["Preparar."],
            "apto_para_alergias": True,
        }
        session.add_all(
            [
                FavoriteRecipe(
                    usuario_id=user.id,
                    nombre=f"Favorite {index}",
                    receta=favorite_recipe,
                )
                for index in range(200)
            ]
        )
        session.commit()
        user_id = user.id

    def override_session():
        with Session(engine) as session:
            yield session

    def override_user() -> User:
        with Session(engine) as session:
            user = session.exec(select(User).where(User.id == user_id)).one()
            return user

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_user
    client = TestClient(app)
    try:
        with Session(engine) as session:
            items = session.exec(
                select(PantryItem).where(PantryItem.usuario_id == user_id)
            ).all()

        recipe_ingredients = [
            f"100 g {INGREDIENTS[index % len(INGREDIENTS)]}" for index in range(30)
        ]
        operations: list[tuple[str, Callable[[], object]]] = [
            ("clasificar_ordenar_1000", lambda: ordenar_por_vencimiento(items * 5)),
            (
                "GET_pantry_200",
                lambda: _assert_status(client.get("/api/v1/pantry/"), 200),
            ),
            (
                "GET_expiring_summary_200",
                lambda: _assert_status(
                    client.get("/api/v1/pantry/expiring-summary"), 200
                ),
            ),
            (
                "calcular_faltantes_30_vs_200",
                lambda: calcular_faltantes(recipe_ingredients, items),
            ),
            (
                "POST_generate_local",
                lambda: _assert_status(client.post("/api/v1/recipes/generate"), 200),
            ),
            (
                "GET_favorites_200",
                lambda: _assert_status(client.get("/api/v1/recipes/favorites"), 200),
            ),
        ]
        with Session(engine) as session:
            session.add_all(
                [
                    FavoriteRecipe(
                        usuario_id=user_id,
                        nombre=f"Additional favorite {index}",
                        receta=favorite_recipe,
                    )
                    for index in range(300)
                ]
            )
            session.commit()
        operations.append(
            (
                "GET_favorites_500",
                lambda: _assert_status(client.get("/api/v1/recipes/favorites"), 200),
            )
        )
        results = [
            (name, _measure(operation, warmup, repetitions))
            for name, operation in operations
        ]
    finally:
        app.dependency_overrides.clear()
        SQLModel.metadata.drop_all(engine)
        engine.dispose()

    output = evidence_dir / "rendimiento.csv"
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ["id", "warmup", "repeticiones", "media_ms", "p50_ms", "p95_ms", "max_ms"]
        )
        for name, values in results:
            writer.writerow(
                [
                    name,
                    warmup,
                    repetitions,
                    f"{values['media_ms']:.4f}",
                    f"{values['p50_ms']:.4f}",
                    f"{values['p95_ms']:.4f}",
                    f"{values['max_ms']:.4f}",
                ]
            )
    return output


def _assert_status(response: object, expected: int) -> None:
    status_code = getattr(response, "status_code", None)
    if status_code != expected:
        raise RuntimeError(f"Expected HTTP {expected}, got {status_code}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--repetitions", type=int, default=100)
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=ROOT / "docs" / "pruebas" / "evidencia",
    )
    args = parser.parse_args()
    if args.warmup < 0 or args.repetitions < 100:
        parser.error("Use non-negative warmup and at least 100 repetitions")
    print(run(args.evidence_dir, args.warmup, args.repetitions))


if __name__ == "__main__":
    main()
