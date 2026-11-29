"""Windows-safe runner for the local, JWT-authenticated Locust load test."""

import argparse
import json
import math
import os
import secrets
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterator


ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / "backend"
LOCUSTFILE = Path(__file__).with_name("locustfile.py")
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


def _seed_database(database_url: str, jwt_secret: str, count: int) -> list[str]:
    os.environ["DATABASE_URL"] = database_url
    os.environ["JWT_SECRET"] = jwt_secret
    os.environ["AI_PROVIDER"] = "local"
    sys.path.insert(0, str(BACKEND))

    from jose import jwt
    from sqlmodel import Session, SQLModel, create_engine

    from app.main import app  # noqa: F401
    from app.models.pantry import PantryItem
    from app.models.user import User

    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    tokens: list[str] = []
    today = date.today()
    with Session(engine) as session:
        for user_index in range(count):
            uid = f"locust-user-{user_index}"
            user = User(firebase_uid=uid, email=f"{uid}@example.test", alergias=[])
            session.add(user)
            session.flush()
            for item_index, ingredient in enumerate(INGREDIENTS):
                offset = (-1, 0, 1, 2, 4)[item_index % 5]
                session.add(
                    PantryItem(
                        ingrediente=ingredient,
                        cantidad=1,
                        unidad="kg" if ingredient not in {"leche", "limon"} else "l",
                        fecha_caducidad=today + timedelta(days=offset),
                        usuario_id=user.id,
                    )
                )
            tokens.append(
                jwt.encode(
                    {
                        "sub": uid,
                        "iat": int(time.time()),
                        "exp": int(time.time()) + 3600,
                    },
                    jwt_secret,
                    algorithm="HS256",
                )
            )
        session.commit()
    engine.dispose()
    return tokens


def _wait_for_health(url: str, process: subprocess.Popen[Any], timeout: float) -> None:
    deadline = time.monotonic() + timeout
    last_error: str | None = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Uvicorn exited early with code {process.returncode}")
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = str(exc)
        time.sleep(0.25)
    raise TimeoutError(f"/health did not respond within {timeout}s: {last_error}")


def _stop_server(process: subprocess.Popen[Any]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


@contextmanager
def _temporary_directory() -> Iterator[Path]:
    directory = tempfile.TemporaryDirectory(prefix="mealmuse-stress-")
    try:
        yield Path(directory.name)
    finally:
        for attempt in range(5):
            try:
                directory.cleanup()
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.2 * (attempt + 1))


def run(args: argparse.Namespace) -> None:
    evidence = args.evidence_dir.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    port = args.port
    host = f"http://127.0.0.1:{port}"
    max_users = max(args.users)
    jwt_secret = secrets.token_urlsafe(32)
    with _temporary_directory() as temp:
        database = temp / "stress.db"
        database_url = f"sqlite:///{database.as_posix()}"
        tokens = _seed_database(database_url, jwt_secret, max_users)
        token_path = temp / "tokens.json"
        token_path.write_text(json.dumps(tokens), encoding="utf-8")

        env = os.environ.copy()
        env.update(
            {
                "DATABASE_URL": database_url,
                "JWT_SECRET": jwt_secret,
                "AI_PROVIDER": "local",
                "MEALMUSE_STRESS_TOKENS": str(token_path),
            }
        )
        server_log = (evidence / "uvicorn.log").open("w", encoding="utf-8")
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--app-dir",
                str(BACKEND),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--workers",
                "1",
            ],
            cwd=ROOT,
            env=env,
            stdout=server_log,
            stderr=subprocess.STDOUT,
        )
        try:
            _wait_for_health(f"{host}/health", server, args.startup_timeout)
            stage_results: list[tuple[int, int]] = []
            with (evidence / "commands.txt").open("w", encoding="utf-8") as commands:
                runner_command = [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--users",
                    *[str(users) for users in args.users],
                    "--spawn-rate",
                    str(args.spawn_rate),
                    "--duration",
                    str(args.duration),
                ]
                commands.write(
                    "runner: " + subprocess.list2cmdline(runner_command) + "\n"
                )
                for users in args.users:
                    prefix = evidence / f"locust_{users}"
                    html = evidence / f"locust_{users}.html"
                    command = [
                        sys.executable,
                        "-m",
                        "locust",
                        "-f",
                        str(LOCUSTFILE),
                        "--headless",
                        "--host",
                        host,
                        "--users",
                        str(users),
                        "--spawn-rate",
                        str(args.spawn_rate),
                        "--run-time",
                        f"{args.duration + math.ceil(users / args.spawn_rate)}s",
                        "--csv",
                        str(prefix),
                        "--html",
                        str(html),
                    ]
                    commands.write(subprocess.list2cmdline(command) + "\n")
                    commands.flush()
                    with (evidence / f"locust_{users}.log").open(
                        "w", encoding="utf-8"
                    ) as stage_log:
                        result = subprocess.run(
                            command,
                            cwd=ROOT,
                            env=env,
                            check=False,
                            timeout=(
                                args.duration
                                + math.ceil(users / args.spawn_rate)
                                + args.shutdown_timeout
                            ),
                            stdout=stage_log,
                            stderr=subprocess.STDOUT,
                        )
                    stage_results.append((users, result.returncode))
                    commands.write(
                        f"exit code for {users} users: {result.returncode}\n"
                    )
                    commands.flush()
            failed_stages = [
                f"{users} users (exit {code})" for users, code in stage_results if code
            ]
            if failed_stages:
                raise RuntimeError(
                    "Locust reported failed requests in: " + ", ".join(failed_stages)
                )
            server_log.flush()
            error_lines = [
                line
                for line in (evidence / "uvicorn.log")
                .read_text(encoding="utf-8")
                .splitlines()
                if line.startswith("ERROR:")
            ]
            if error_lines:
                raise RuntimeError(
                    f"Uvicorn logged {len(error_lines)} errors; inspect uvicorn.log"
                )
        finally:
            try:
                _stop_server(server)
            finally:
                server_log.close()
                from app.db.session import engine as application_engine

                application_engine.dispose()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--users", nargs="+", type=int, default=[50, 100, 200])
    parser.add_argument("--spawn-rate", type=float, default=5)
    parser.add_argument("--duration", type=int, default=30)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--startup-timeout", type=float, default=30)
    parser.add_argument("--shutdown-timeout", type=int, default=60)
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=ROOT / "docs" / "pruebas" / "evidencia",
    )
    args = parser.parse_args()
    if any(users < 1 for users in args.users):
        parser.error("user counts must be positive")
    if args.duration < 1 or args.spawn_rate <= 0:
        parser.error("duration and spawn rate must be positive")
    return args


if __name__ == "__main__":
    run(parse_args())
