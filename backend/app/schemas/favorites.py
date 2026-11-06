"""Esquemas de entrada y salida para recetas favoritas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.recipes import RecipeRead


class FavoriteCreate(RecipeRead):
    """El cliente envía el contrato completo de receta como cuerpo."""

    nombre: str = Field(min_length=1, max_length=200)

    @field_validator("nombre")
    @classmethod
    def reject_blank_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("El nombre de la receta no puede estar vacío.")
        return normalized


class FavoriteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nombre: str
    receta: RecipeRead
    fecha_guardado: datetime
