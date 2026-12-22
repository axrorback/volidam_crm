"""Lightweight route heuristics used for batching decisions.

These are straight-line (great-circle) estimates with a nearest-neighbour stop
ordering. They are NOT road-network routes and do not claim optimality; a
routing provider (OSRM/GraphHopper/Yandex) can replace ``route_length_km``.
"""

from __future__ import annotations

from apps.common.geo import angle_between, bearing_deg, haversine_m

LatLng = tuple[float, float]


def nearest_neighbour_order(start: LatLng, stops: list[LatLng]) -> list[int]:
    remaining = list(range(len(stops)))
    order: list[int] = []
    cur = start
    while remaining:
        nxt = min(remaining, key=lambda i: haversine_m(cur[0], cur[1], stops[i][0], stops[i][1]))
        order.append(nxt)
        remaining.remove(nxt)
        cur = stops[nxt]
    return order


def route_length_km(path: list[LatLng]) -> float:
    return sum(haversine_m(a[0], a[1], b[0], b[1]) for a, b in zip(path, path[1:], strict=False)) / 1000.0


def plan(start: LatLng, via: LatLng | None, stops: list[LatLng]) -> tuple[list[int], float]:
    origin = via or start
    seq = nearest_neighbour_order(origin, stops)
    path = [start] + ([via] if via else []) + [stops[i] for i in seq]
    return seq, route_length_km(path)


def max_bearing_deviation(origin: LatLng, stops: list[LatLng], min_dist_m: float = 300) -> float:
    bearings = [bearing_deg(origin[0], origin[1], s[0], s[1]) for s in stops if haversine_m(origin[0], origin[1], s[0], s[1]) > min_dist_m]
    if len(bearings) < 2:
        return 0.0
    ref = bearings[0]
    return max(angle_between(ref, b) for b in bearings[1:])
