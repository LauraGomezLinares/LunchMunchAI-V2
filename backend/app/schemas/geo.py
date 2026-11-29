"""esquemas de distritos, ubicacion y comercios."""

from uuid import UUID

from pydantic import BaseModel, field_validator


class DistrictRead(BaseModel):
    id: UUID
    nombre: str
    provincia: str
    latitud: float
    longitud: float


class LocationUpdate(BaseModel):
    district_id: UUID
    direccion_referencia: str | None = None

    @field_validator("direccion_referencia")
    @classmethod
    def strip_reference(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if len(value) > 255:
            raise ValueError(
                "direccion_referencia debe tener como máximo 255 caracteres"
            )
        return value


class LocationRead(BaseModel):
    district_id: UUID | None
    distrito_nombre: str | None
    direccion_referencia: str | None
    latitud: float | None
    longitud: float | None


class StoreRead(BaseModel):
    id: str
    nombre: str
    tipo: str
    direccion: str
    latitud: float
    longitud: float
    distancia_m: int
    referencial: bool


class PolylinePoint(BaseModel):
    latitud: float
    longitud: float


class RouteRead(BaseModel):
    store_id: str
    polilinea: list[PolylinePoint]
    distancia_m: int
    minutos_estimados: int
    proveedor: str
    referencial: bool
