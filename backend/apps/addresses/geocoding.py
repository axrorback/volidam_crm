"""Reverse geocoding providers. Coordinates are never treated as an exact street address."""

from __future__ import annotations

import logging

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils.module_loading import import_string

logger = logging.getLogger(__name__)


class BaseGeocoder:
    def reverse(self, latitude: float, longitude: float, language: str = "uz") -> dict | None:
        raise NotImplementedError


class NullGeocoder(BaseGeocoder):
    def reverse(self, latitude, longitude, language="uz"):
        return None


class NominatimGeocoder(BaseGeocoder):
    """OpenStreetMap Nominatim. Respect the usage policy (max 1 req/s, cache results);
    for production traffic run your own instance and set NOMINATIM_URL."""

    def reverse(self, latitude, longitude, language="uz"):
        key = f"geo:rev:{round(latitude, 5)}:{round(longitude, 5)}:{language}"
        cached = cache.get(key)
        if cached is not None:
            return cached
        try:
            resp = requests.get(
                f"{settings.NOMINATIM_URL}/reverse",
                params={"lat": latitude, "lon": longitude, "format": "jsonv2", "accept-language": language},
                headers={"User-Agent": settings.GEOCODER_USER_AGENT},
                timeout=5,
            )
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError):
            logger.warning("Reverse geocoding failed", exc_info=True)
            return None
        addr = data.get("address", {})
        result = {
            "display_name": data.get("display_name", ""),
            "road": addr.get("road", ""),
            "house_number": addr.get("house_number", ""),
            "neighbourhood": addr.get("neighbourhood") or addr.get("suburb", ""),
            "city": addr.get("city") or addr.get("town") or addr.get("village", ""),
            "region": addr.get("state", ""),
        }
        cache.set(key, result, 60 * 60 * 24)
        return result


def get_geocoder() -> BaseGeocoder:
    return import_string(settings.GEOCODER_BACKEND)()
