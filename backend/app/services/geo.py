"""utilidades geometricas puras para comercios cercanos."""

from math import atan2, cos, radians, sin, sqrt

VELOCIDAD_A_PIE_M_MIN = 80


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """retorna la distancia haversine en metros."""

    earth_radius_m = 6_371_000.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = (
        sin(dlat / 2) ** 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    )
    return earth_radius_m * 2 * atan2(sqrt(a), sqrt(1 - a))


def filtrar_por_radio(
    lat: float,
    lng: float,
    candidatos: list[tuple[object, float, float]],
    radio_m: int,
) -> list[tuple[object, float, float, int]]:
    """filtra candidatos que estén dentro del radio solicitado."""

    resultado: list[tuple[object, float, float, int]] = []
    for candidato, latitud, longitud in candidatos:
        distancia = round(haversine_m(lat, lng, latitud, longitud))
        if distancia <= radio_m:
            resultado.append((candidato, latitud, longitud, distancia))
    return resultado


def ordenar_por_distancia(
    candidatos: list[tuple[object, float, float, int]],
) -> list[tuple[object, float, float, int]]:
    """ordena candidatos por distancia ascendente."""

    return sorted(candidatos, key=lambda item: item[3])


def minutos_a_pie(distancia_m: int) -> int:
    """estima minutos caminando a 80 metros por minuto."""

    return max(1, (distancia_m + VELOCIDAD_A_PIE_M_MIN - 1) // VELOCIDAD_A_PIE_M_MIN)
