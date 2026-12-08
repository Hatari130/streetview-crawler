"""Free geocoding (OSM Nominatim) and road network fetching (OSM Overpass).

No API keys required. Includes grid generation fallback when Overpass is unavailable
or when users prefer uniform area sampling.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import requests

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
HIGHWAY_REGEX = (
    "^(motorway|trunk|primary|secondary|tertiary|unclassified|"
    "residential|living_street|service|pedestrian)$"
)
HEADERS = {
    "User-Agent": "streetview-crawler-skill/1.0 (https://github.com/Hatari130/streetview-crawler)",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def geocode_place(place: str, timeout: int = 15) -> Optional[Dict[str, Any]]:
    """Geocode a place name using OpenStreetMap Nominatim (WGS84).

    Returns:
        {"name": str, "lng": float, "lat": float, "bbox": (min_lng, min_lat, max_lng, max_lat)}
        or None if not found.
    """
    params = {
        "q": place,
        "format": "jsonv2",
        "limit": 1,
        "addressdetails": 1,
    }
    try:
        resp = requests.get(NOMINATIM_URL, params=params, headers=HEADERS, timeout=timeout)
        if resp.status_code != 200:
            return None
        items = resp.json()
        if not items:
            return None
        top = items[0]
        bb = top.get("boundingbox")
        bbox = None
        if bb and len(bb) == 4:
            # Nominatim boundingbox is [south, north, west, east]
            bbox = (float(bb[2]), float(bb[0]), float(bb[3]), float(bb[1]))
        return {
            "name": top.get("display_name", place),
            "lng": float(top["lon"]),
            "lat": float(top["lat"]),
            "bbox": bbox,
        }
    except Exception:
        return None


def _run_overpass(query: str, timeout: int = 35) -> List[Dict[str, Any]]:
    """Run an Overpass QL query with automatic mirror fallback."""
    last_err = None
    for url in OVERPASS_URLS:
        try:
            resp = requests.post(
                url,
                data={"data": query},
                headers=HEADERS,
                timeout=timeout,
            )
            if resp.status_code == 200:
                data = resp.json()
                return data.get("elements", [])
        except Exception as exc:
            last_err = exc
            continue
    if last_err:
        raise RuntimeError(f"Overpass API request failed: {last_err}")
    return []


def _elements_to_polylines(elements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Convert Overpass way elements with geometry into polyline dicts."""
    roads: List[Dict[str, Any]] = []
    for el in elements:
        if el.get("type") != "way":
            continue
        geom = el.get("geometry") or []
        coords = [(float(pt["lon"]), float(pt["lat"])) for pt in geom if "lon" in pt and "lat" in pt]
        if len(coords) >= 2:
            tags = el.get("tags") or {}
            roads.append({
                "name": tags.get("name") or "",
                "highway": tags.get("highway") or "",
                "coords": coords,
            })
    return roads


def fetch_roads_around(lng: float, lat: float, radius_m: float = 500) -> List[Dict[str, Any]]:
    """Fetch OSM drivable/walkable roads within radius_m meters of (lng, lat)."""
    query = (
        f"[out:json][timeout:30];\n"
        f'way["highway"~"{HIGHWAY_REGEX}"](around:{int(radius_m)},{lat:.6f},{lng:.6f});\n'
        f"out geom;\n"
    )
    return _elements_to_polylines(_run_overpass(query))


def fetch_roads_in_bbox(
    min_lng: float, min_lat: float, max_lng: float, max_lat: float
) -> List[Dict[str, Any]]:
    """Fetch OSM roads inside a WGS84 bounding box."""
    query = (
        f"[out:json][timeout:30];\n"
        f'way["highway"~"{HIGHWAY_REGEX}"]({min_lat:.6f},{min_lng:.6f},{max_lat:.6f},{max_lng:.6f});\n'
        f"out geom;\n"
    )
    return _elements_to_polylines(_run_overpass(query))


def fetch_named_road(
    road_name: str,
    bbox: Optional[Tuple[float, float, float, float]] = None,
    center: Optional[Tuple[float, float]] = None,
    radius_m: float = 5000,
) -> List[Dict[str, Any]]:
    """Fetch OSM road segments whose name matches road_name within a bbox or radius."""
    safe_name = road_name.replace('"', "").replace("\\", "")
    if bbox is not None:
        min_lng, min_lat, max_lng, max_lat = bbox
        spatial = f"({min_lat:.6f},{min_lng:.6f},{max_lat:.6f},{max_lng:.6f})"
    elif center is not None:
        lng, lat = center
        spatial = f"(around:{int(radius_m)},{lat:.6f},{lng:.6f})"
    else:
        raise ValueError("Either bbox or center must be provided for fetch_named_road.")

    query = (
        f"[out:json][timeout:30];\n"
        f'way["highway"]["name"~"{safe_name}"]{spatial};\n'
        f"out geom;\n"
    )
    return _elements_to_polylines(_run_overpass(query))


def generate_grid_around(
    lng: float, lat: float, radius_m: float = 500, interval_m: float = 100
) -> List[Tuple[float, float]]:
    """Generate a uniform WGS84 point grid inside a circular radius (meters)."""
    meters_per_deg_lat = 111320.0
    meters_per_deg_lng = max(111320.0 * math.cos(math.radians(lat)), 1e-6)

    d_lat = interval_m / meters_per_deg_lat
    d_lng = interval_m / meters_per_deg_lng
    steps_lat = max(1, int(math.ceil(radius_m / interval_m)))
    steps_lng = max(1, int(math.ceil(radius_m / interval_m)))

    pts: List[Tuple[float, float]] = []
    for iy in range(-steps_lat, steps_lat + 1):
        for ix in range(-steps_lng, steps_lng + 1):
            px = lng + ix * d_lng
            py = lat + iy * d_lat
            dist = math.hypot((px - lng) * meters_per_deg_lng, (py - lat) * meters_per_deg_lat)
            if dist <= radius_m + 1e-6:
                pts.append((px, py))
    return pts


def generate_grid_in_bbox(
    min_lng: float,
    min_lat: float,
    max_lng: float,
    max_lat: float,
    interval_m: float = 100,
) -> List[Tuple[float, float]]:
    """Generate a uniform WGS84 point grid inside a bounding box."""
    mid_lat = (min_lat + max_lat) / 2.0
    d_lat = interval_m / 111320.0
    d_lng = interval_m / max(111320.0 * math.cos(math.radians(mid_lat)), 1e-6)

    pts: List[Tuple[float, float]] = []
    lat = min_lat
    while lat <= max_lat + 1e-9:
        lng = min_lng
        while lng <= max_lng + 1e-9:
            pts.append((lng, lat))
            lng += d_lng
        lat += d_lat
    return pts
