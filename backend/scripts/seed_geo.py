"""siembra idempotente de distritos y comercios demostrativos."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlmodel import Session, select

from app.db.session import engine
from app.models.geo import District, Store

DISTRITOS = (
    ("Miraflores", "Lima", -12.1219, -77.0297),
    ("San Isidro", "Lima", -12.0978, -77.0365),
    ("Santiago de Surco", "Lima", -12.1450, -77.0090),
    ("San Borja", "Lima", -12.1088, -76.9968),
    ("La Molina", "Lima", -12.0799, -76.9181),
    ("Barranco", "Lima", -12.1439, -77.0228),
    ("Surquillo", "Lima", -12.1167, -77.0093),
    ("Jesús María", "Lima", -12.0748, -77.0478),
    ("Lince", "Lima", -12.0833, -77.0342),
    ("Magdalena del Mar", "Lima", -12.0950, -77.0700),
    ("Pueblo Libre", "Lima", -12.0768, -77.0648),
    ("San Miguel", "Lima", -12.0773, -77.0860),
    ("Breña", "Lima", -12.0557, -77.0473),
    ("Lima", "Lima", -12.0464, -77.0428),
    ("La Victoria", "Lima", -12.0650, -77.0310),
    ("Los Olivos", "Lima", -11.9588, -77.0747),
    ("San Martín de Porres", "Lima", -12.0027, -77.0586),
    ("Chorrillos", "Lima", -12.1767, -77.0142),
    ("Callao", "Callao", -12.0566, -77.1181),
    ("Bellavista", "Callao", -12.0603, -77.1256),
)

TIPOS = ("supermercado", "mercado", "bodega", "bodega")


def _offset(
    lat: float, lng: float, distance_m: int, bearing_deg: int
) -> tuple[float, float]:
    bearing = math.radians(bearing_deg)
    angular = distance_m / 6_371_000
    lat_result = math.asin(
        math.sin(math.radians(lat)) * math.cos(angular)
        + math.cos(math.radians(lat)) * math.sin(angular) * math.cos(bearing)
    )
    lng_result = math.radians(lng) + math.atan2(
        math.sin(bearing) * math.sin(angular) * math.cos(math.radians(lat)),
        math.cos(angular) - math.sin(math.radians(lat)) * math.sin(lat_result),
    )
    return math.degrees(lat_result), math.degrees(lng_result)


def main() -> None:
    with Session(engine) as session:
        for nombre, provincia, latitud, longitud in DISTRITOS:
            district = session.exec(
                select(District).where(District.nombre == nombre)
            ).first()
            if district is None:
                district = District(
                    nombre=nombre,
                    provincia=provincia,
                    latitud=latitud,
                    longitud=longitud,
                )
                session.add(district)
                session.commit()
                session.refresh(district)
            elif (
                district.provincia != provincia
                or district.latitud != latitud
                or district.longitud != longitud
            ):
                district.provincia = provincia
                district.latitud = latitud
                district.longitud = longitud
                session.add(district)
                session.commit()

        for district_index, (nombre, _, latitud, longitud) in enumerate(DISTRITOS):
            district = session.exec(
                select(District).where(District.nombre == nombre)
            ).one()
            if district_index >= 8:
                continue
            for store_index, tipo in enumerate(TIPOS):
                store_name = (
                    f"Bodega Demo {nombre} {store_index + 1}"
                    if tipo == "bodega"
                    else f"{tipo.title()} Demo {nombre}"
                )
                existing = session.exec(
                    select(Store).where(
                        Store.nombre == store_name,
                        Store.district_id == district.id,
                    )
                ).first()
                if existing:
                    continue
                distance_m = (100, 600, 1600, 2500)[store_index]
                store_lat, store_lng = _offset(
                    latitud, longitud, distance_m, 45 + store_index * 90
                )
                session.add(
                    Store(
                        nombre=store_name,
                        tipo=tipo,
                        direccion=f"Referencial {store_index + 1}, {nombre}",
                        latitud=store_lat,
                        longitud=store_lng,
                        district_id=district.id,
                        referencial=True,
                    )
                )
        session.commit()


if __name__ == "__main__":
    main()
