from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from .geo import LatLon, distance_to_polyline_m


@dataclass(frozen=True)
class Hub:
    id: str
    lat: float
    lon: float


@dataclass(frozen=True)
class Locality:
    name: str
    lat: float
    lon: float
    weight: float


HUB: Final = Hub("TNAGAR-01", 13.0418, 80.2341)

LOCALITIES: Final = (
    Locality("West Mambalam", 13.0409, 80.2200, 3.0),
    Locality("Kodambakkam", 13.0492, 80.2243, 3.0),
    Locality("Teynampet", 13.0443, 80.2498, 3.0),
    Locality("Nandanam", 13.0286, 80.2403, 2.5),
    Locality("CIT Nagar", 13.0294, 80.2343, 2.0),
    Locality("Ashok Nagar", 13.0359, 80.2146, 2.0),
    Locality("Alwarpet", 13.0339, 80.2545, 1.5),
    Locality("Vadapalani", 13.0526, 80.2127, 1.5),
    Locality("Mahalinga Puram", 13.0568, 80.2364, 1.5),
    Locality("Saidapet", 13.0208, 80.2240, 1.2),
    Locality("Nungambakkam", 13.0621, 80.2405, 1.0),
    Locality("Gopalapuram", 13.0497, 80.2582, 1.0),
    Locality("Kotturpuram", 13.0194, 80.2436, 0.8),
)

ANNA_SALAI_BUFFER_M: Final = 150.0
ANNA_SALAI_POLYLINE: Final[tuple[LatLon, ...]] = (
    (13.0465, 80.2483),
    (13.0425, 80.2477),
    (13.0395, 80.2470),
    (13.0356, 80.2460),
    (13.0340, 80.2445),
    (13.0312, 80.2400),
    (13.0290, 80.2364),
    (13.0265, 80.2330),
)


def locality_by_name(name: str) -> Locality:
    for locality in LOCALITIES:
        if locality.name == name:
            return locality
    raise KeyError(name)


def in_anna_salai_corridor(lat: float, lon: float) -> bool:
    return distance_to_polyline_m(lat, lon, ANNA_SALAI_POLYLINE) <= ANNA_SALAI_BUFFER_M
