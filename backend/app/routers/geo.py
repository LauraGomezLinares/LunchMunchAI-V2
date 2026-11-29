"""rutas de ubicacion manual y comercios cercanos."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from app.core.security import get_current_user
from app.db.session import get_session
from app.models.geo import District
from app.models.user import User
from app.schemas.geo import (
    DistrictRead,
    LocationRead,
    LocationUpdate,
    RouteRead,
    StoreRead,
)
from app.services.places_provider import (
    MapsQuotaExceededError,
    PlacesProvider,
    PlacesProviderConfigError,
    PlacesProviderError,
    get_places_provider,
)

router = APIRouter(tags=["geo"])


def _location_read(user: User, session: Session) -> LocationRead:
    district = session.get(District, user.district_id) if user.district_id else None
    return LocationRead(
        district_id=user.district_id,
        distrito_nombre=district.nombre if district else None,
        direccion_referencia=user.direccion_referencia,
        latitud=district.latitud if district else None,
        longitud=district.longitud if district else None,
    )


@router.get("/api/v1/geo/districts", response_model=list[DistrictRead])
def list_districts(session: Session = Depends(get_session)) -> list[District]:
    """lista distritos demo disponibles."""

    return list(
        session.exec(
            select(District).order_by(District.provincia, District.nombre)
        ).all()
    )


@router.put("/api/v1/users/location", response_model=LocationRead)
def update_location(
    payload: LocationUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> LocationRead:
    """guarda ubicación manual sin persistir coordenadas GPS."""

    district = session.get(District, payload.district_id)
    if district is None:
        raise HTTPException(
            status_code=422, detail="El distrito seleccionado no existe."
        )
    current_user.district_id = district.id
    current_user.direccion_referencia = payload.direccion_referencia
    current_user.updated_at = datetime.now(timezone.utc)
    session.add(current_user)
    session.commit()
    session.refresh(current_user)
    return _location_read(current_user, session)


@router.get("/api/v1/users/location", response_model=LocationRead)
def get_location(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> LocationRead:
    """devuelve la ubicación manual persistida del usuario."""

    return _location_read(current_user, session)


def _maps_error(exc: Exception) -> HTTPException:
    if isinstance(exc, MapsQuotaExceededError):
        return HTTPException(
            status_code=503,
            detail={
                "code": "MAPS_QUOTA_EXCEEDED",
                "message": "El mapa no está disponible temporalmente. Inténtalo más tarde.",
            },
        )
    if isinstance(exc, PlacesProviderConfigError):
        return HTTPException(
            status_code=503,
            detail={
                "code": "MAPS_NOT_CONFIGURED",
                "message": "El proveedor de mapas no está configurado.",
            },
        )
    if isinstance(exc, PlacesProviderError):
        return HTTPException(status_code=502, detail="No se pudo consultar el mapa.")
    raise exc


@router.get("/api/v1/stores/nearby", response_model=list[StoreRead])
def nearby_stores(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    radio_m: int = Query(1500, ge=0, le=5000),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    provider: PlacesProvider = Depends(get_places_provider),
) -> list[StoreRead]:
    """lista comercios cercanos sin guardar las coordenadas recibidas."""

    del session, current_user
    try:
        return provider.nearby(lat, lng, radio_m, 20)
    except Exception as exc:
        raise _maps_error(exc)


@router.get("/api/v1/stores/{store_id}/route", response_model=RouteRead)
def store_route(
    store_id: str,
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    provider: PlacesProvider = Depends(get_places_provider),
) -> RouteRead:
    """calcula una ruta desde las coordenadas GPS temporales."""

    del session, current_user
    try:
        return provider.route(store_id, lat, lng)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="El comercio no existe.") from exc
    except Exception as exc:
        raise _maps_error(exc)
