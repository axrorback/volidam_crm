from __future__ import annotations

import math

from django.contrib.gis.geos import Point

EARTH_RADIUS_M = 6_371_008.8


def make_point(latitude: float, longitude: float) -> Point:
    validate_coordinates(latitude, longitude)
    return Point(float(longitude), float(latitude), srid=4326)


def validate_coordinates(latitude: float, longitude: float) -> None:
    lat, lng = float(latitude), float(longitude)
    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lng <= 180.0):
        raise ValueError("Coordinates out of range")
    if math.isnan(lat) or math.isnan(lng):
        raise ValueError("Coordinates are not numbers")


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in meters."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def point_distance_m(a: Point, b: Point) -> float:
    return haversine_m(a.y, a.x, b.y, b.x)


def bearing_deg(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lng2 - lng1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def angle_between(b1: float, b2: float) -> float:
    d = abs(b1 - b2) % 360
    return 360 - d if d > 180 else d


def point_to_dict(point: Point | None) -> dict | None:
    if point is None:
        return None
    return {"latitude": point.y, "longitude": point.x}
