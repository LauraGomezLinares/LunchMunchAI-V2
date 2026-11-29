"""modelos persistidos de distritos y comercios."""

from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel


class District(SQLModel, table=True):
    """distrito limeño con su centroide geográfico."""

    __tablename__ = "district"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    nombre: str = Field(max_length=80, unique=True, index=True)
    provincia: str = Field(max_length=80)
    latitud: float
    longitud: float


class Store(SQLModel, table=True):
    """comercio local candidato para rutas y búsqueda."""

    __tablename__ = "store"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    nombre: str = Field(max_length=120)
    tipo: str = Field(max_length=20)
    direccion: str = Field(max_length=255)
    latitud: float
    longitud: float
    district_id: UUID | None = Field(
        default=None, foreign_key="district.id", nullable=True, index=True
    )
    referencial: bool = Field(default=True)
