import itertools
import json
import os
from pathlib import Path
from threading import Lock

from locust import HttpUser, between, task

_tokens_path = os.environ.get("MEALMUSE_STRESS_TOKENS")
if not _tokens_path:
    raise RuntimeError("MEALMUSE_STRESS_TOKENS must point to a local token file")
_tokens = json.loads(Path(_tokens_path).read_text(encoding="utf-8"))
if not _tokens:
    raise RuntimeError("The stress token file must contain at least one token")

_indices = itertools.count()
_indices_lock = Lock()


class MealMuseUser(HttpUser):
    wait_time = between(0.1, 0.3)

    def on_start(self) -> None:
        with _indices_lock:
            self.user_index = next(_indices)
        if self.user_index >= len(_tokens):
            raise RuntimeError("The stress token file has fewer users than requested")
        self.client.headers["Authorization"] = f"Bearer {_tokens[self.user_index]}"
        self.favorite_name = f"Locust favorite {self.user_index}"

    @task(8)
    def health(self) -> None:
        self.client.get("/health", name="/health")

    @task(2)
    def pantry(self) -> None:
        self.client.get("/api/v1/pantry/", name="GET /api/v1/pantry/")

    @task(2)
    def expiring_summary(self) -> None:
        self.client.get(
            "/api/v1/pantry/expiring-summary",
            name="GET /api/v1/pantry/expiring-summary",
        )

    @task(1)
    def generate_recipe(self) -> None:
        self.client.post("/api/v1/recipes/generate", json={}, name="POST /generate")

    @task(2)
    def nearby_stores(self) -> None:
        self.client.get(
            "/api/v1/stores/nearby",
            params={"lat": -12.1219, "lng": -77.0297},
            name="GET /api/v1/stores/nearby",
        )

    @task(1)
    def list_favorites(self) -> None:
        self.client.get(
            "/api/v1/recipes/favorites",
            name="GET /api/v1/recipes/favorites",
        )

    @task(1)
    def favorite_cycle(self) -> None:
        recipe = {
            "nombre": self.favorite_name,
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
        with self.client.post(
            "/api/v1/recipes/favorites",
            json=recipe,
            name="POST /api/v1/recipes/favorites",
            catch_response=True,
        ) as response:
            if response.status_code not in (200, 201):
                response.failure(f"Expected 200 or 201, got {response.status_code}")
                return
            favorite_id = response.json()["id"]

        with self.client.delete(
            f"/api/v1/recipes/favorites/{favorite_id}",
            name="DELETE /api/v1/recipes/favorites/{favorite_id}",
            catch_response=True,
        ) as response:
            if response.status_code != 204:
                response.failure(f"Expected 204, got {response.status_code}")
