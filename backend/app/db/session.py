"""Motor sqlmodel y sesiones de bd de solicitud."""

from collections.abc import Generator

from sqlmodel import Session, SQLModel, create_engine

from app.core.config import settings

is_sqlite = settings.database_url.startswith("sqlite")
is_memory_sqlite = is_sqlite and (
    ":memory:" in settings.database_url or settings.database_url.endswith("mode=memory")
)
connect_args = {"check_same_thread": False} if is_sqlite else {}
engine_kwargs: dict[str, object] = {
    "echo": False,
    "connect_args": connect_args,
}
if not is_memory_sqlite:
    engine_kwargs.update(
        {
            "pool_size": settings.db_pool_size,
            "max_overflow": settings.db_max_overflow,
            "pool_timeout": settings.db_pool_timeout,
        }
    )
engine = create_engine(settings.database_url, **engine_kwargs)


def init_db() -> None:
    """Crea tablas para dev local cuando las migraciones aun no se aplican"""
    from app.models.user import User  # noqa: F401

    SQLModel.metadata.create_all(engine)


def get_session() -> Generator[Session, None, None]:
    """devuelve una sesion de bd por solicitud"""
    with Session(engine) as session:
        yield session
