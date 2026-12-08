"""Road sampling, GIS/CSV file loading, bearing calculation, and GeoJSON export.

Works in pure Python for GeoJSON, CSV, and Overpass polylines.
Automatically uses geopandas/pandas when loading .shp, .gpkg, or .xlsx files.
"""
from __future__ import annotations

import csv
import json
import math
import os
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


@dataclass
class SamplePoint:
    """A single WGS84 sampling point."""

    pid: int
    lng: float
    lat: float
    road_name: str = ""
    road_heading: Optional[float] = None  # 0-360 clockwise from North


def haversine_m(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    """Great-circle distance in meters between two WGS84 points."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def bearing_deg(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    """Initial bearing in degrees (0=North, 90=East, 180=South, 270=West)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_lam = math.radians(lng2 - lng1)
    y = math.sin(d_lam) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(d_lam)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def sample_polylines(
    roads: Sequence[Dict[str, Any]],
    interval_m: float = 50.0,
    dedup_m: Optional[float] = None,
) -> List[SamplePoint]:
    """Sample evenly spaced points along road polylines with local road bearings."""
    if interval_m <= 0:
        raise ValueError("interval_m must be > 0")

    raw_points: List[Tuple[float, float, str, Optional[float]]] = []
    for road in roads:
        coords = road.get("coords") or []
        road_name = str(road.get("name") or "")
        if len(coords) < 2:
            continue

        # Compute cumulative segment distances
        seg_lens: List[float] = []
        total_len = 0.0
        for i in range(len(coords) - 1):
            d = haversine_m(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
            seg_lens.append(d)
            total_len += d

        if total_len < 1e-6:
            raw_points.append((coords[0][0], coords[0][1], road_name, None))
            continue

        num_segments = max(1, round(total_len / interval_m))
        step = total_len / num_segments

        for k in range(num_segments + 1):
            target_d = min(k * step, total_len)
            acc = 0.0
            for i, seg_len in enumerate(seg_lens):
                if acc + seg_len >= target_d or i == len(seg_lens) - 1:
                    frac = 0.0 if seg_len < 1e-9 else max(0.0, min(1.0, (target_d - acc) / seg_len))
                    lng1, lat1 = coords[i]
                    lng2, lat2 = coords[i + 1]
                    lng = lng1 + (lng2 - lng1) * frac
                    lat = lat1 + (lat2 - lat1) * frac
                    hdg = bearing_deg(lng1, lat1, lng2, lat2)
                    raw_points.append((lng, lat, road_name, round(hdg, 1)))
                    break
                acc += seg_len

    # Optional spatial deduplication (grid-bucket accelerated)
    if dedup_m is None:
        dedup_m = max(5.0, interval_m * 0.35)

    kept: List[SamplePoint] = []
    if dedup_m > 0:
        cell_deg = max(dedup_m / 111320.0, 1e-6)
        buckets: Dict[Tuple[int, int], List[Tuple[float, float]]] = {}
        for lng, lat, road_name, hdg in raw_points:
            cx, cy = int(math.floor(lng / cell_deg)), int(math.floor(lat / cell_deg))
            too_close = False
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for klng, klat in buckets.get((cx + dx, cy + dy), ()):
                        if haversine_m(lng, lat, klng, klat) < dedup_m:
                            too_close = True
                            break
                    if too_close:
                        break
                if too_close:
                    break
            if not too_close:
                buckets.setdefault((cx, cy), []).append((lng, lat))
                kept.append(SamplePoint(pid=len(kept), lng=lng, lat=lat, road_name=road_name, road_heading=hdg))
    else:
        for lng, lat, road_name, hdg in raw_points:
            kept.append(SamplePoint(pid=len(kept), lng=lng, lat=lat, road_name=road_name, road_heading=hdg))

    return kept


def load_points_from_file(
    filepath: str,
    interval_m: float = 50.0,
    dedup_m: Optional[float] = None,
) -> List[SamplePoint]:
    """Load points or sample roads from .geojson, .json, .csv, .shp, .gpkg, or .xlsx."""
    ext = os.path.splitext(filepath)[1].lower()
    if ext in (".geojson", ".json"):
        return _load_geojson(filepath, interval_m=interval_m, dedup_m=dedup_m)
    if ext == ".csv":
        return _load_csv(filepath)
    if ext in (".xlsx", ".xls"):
        return _load_excel(filepath)
    if ext in (".shp", ".gpkg", ".kml"):
        return _load_geopandas(filepath, interval_m=interval_m, dedup_m=dedup_m)
    raise ValueError(f"Unsupported input file extension: {ext}")


def _load_geojson(
    filepath: str, interval_m: float, dedup_m: Optional[float]
) -> List[SamplePoint]:
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    features = data.get("features") if data.get("type") == "FeatureCollection" else [data]
    pts: List[SamplePoint] = []
    roads: List[Dict[str, Any]] = []

    for feat in features:
        geom = feat.get("geometry") if feat.get("type") == "Feature" else feat
        props = feat.get("properties") or {}
        if not geom:
            continue
        gtype = geom.get("type")
        coords = geom.get("coordinates")
        name = str(props.get("name") or props.get("NAME") or props.get("Rname") or "")

        if gtype == "Point":
            pts.append(SamplePoint(pid=len(pts), lng=float(coords[0]), lat=float(coords[1]), road_name=name))
        elif gtype == "MultiPoint":
            for c in coords:
                pts.append(SamplePoint(pid=len(pts), lng=float(c[0]), lat=float(c[1]), road_name=name))
        elif gtype == "LineString":
            roads.append({"name": name, "coords": [(float(c[0]), float(c[1])) for c in coords]})
        elif gtype == "MultiLineString":
            for line in coords:
                roads.append({"name": name, "coords": [(float(c[0]), float(c[1])) for c in line]})

    if roads:
        sampled = sample_polylines(roads, interval_m=interval_m, dedup_m=dedup_m)
        offset = len(pts)
        for sp in sampled:
            sp.pid += offset
            pts.append(sp)
    return pts


def _detect_lng_lat_columns(columns: Iterable[str]) -> Tuple[str, str]:
    col_map = {c.strip().lower(): c for c in columns}
    lng_candidates = ("lng", "lon", "longitude", "wgs_x", "x", "经度")
    lat_candidates = ("lat", "latitude", "wgs_y", "y", "纬度")
    lng_col = next((col_map[k] for k in lng_candidates if k in col_map), None)
    lat_col = next((col_map[k] for k in lat_candidates if k in col_map), None)
    if not lng_col or not lat_col:
        raise ValueError(
            f"Could not detect longitude/latitude columns from {list(columns)}. "
            "Expected column names like lng/lon/longitude/x and lat/latitude/y."
        )
    return lng_col, lat_col


def _load_csv(filepath: str) -> List[SamplePoint]:
    with open(filepath, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            return []
        lng_col, lat_col = _detect_lng_lat_columns(reader.fieldnames)
        pts: List[SamplePoint] = []
        for row in reader:
            try:
                lng = float(row[lng_col])
                lat = float(row[lat_col])
            except (TypeError, ValueError):
                continue
            name = str(row.get("name") or row.get("road_name") or "")
            pts.append(SamplePoint(pid=len(pts), lng=lng, lat=lat, road_name=name))
        return pts


def _load_excel(filepath: str) -> List[SamplePoint]:
    try:
        import pandas as pd
    except ImportError as exc:
        raise RuntimeError("Reading Excel files requires pandas and openpyxl: pip install pandas openpyxl") from exc

    df = pd.read_excel(filepath)
    lng_col, lat_col = _detect_lng_lat_columns(df.columns)
    pts: List[SamplePoint] = []
    for _, row in df.iterrows():
        try:
            lng = float(row[lng_col])
            lat = float(row[lat_col])
        except (TypeError, ValueError):
            continue
        name = str(row.get("name", "") or "")
        pts.append(SamplePoint(pid=len(pts), lng=lng, lat=lat, road_name=name))
    return pts


def _load_geopandas(
    filepath: str, interval_m: float, dedup_m: Optional[float]
) -> List[SamplePoint]:
    try:
        import geopandas as gpd
    except ImportError as exc:
        raise RuntimeError(
            f"Reading {filepath} requires geopandas: pip install geopandas"
        ) from exc

    gdf = gpd.read_file(filepath)
    if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs("EPSG:4326")

    pts: List[SamplePoint] = []
    roads: List[Dict[str, Any]] = []
    for _, row in gdf.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        name = str(row.get("name") or row.get("NAME") or "")
        gtype = geom.geom_type
        if gtype == "Point":
            pts.append(SamplePoint(pid=len(pts), lng=float(geom.x), lat=float(geom.y), road_name=name))
        elif gtype == "MultiPoint":
            for p in geom.geoms:
                pts.append(SamplePoint(pid=len(pts), lng=float(p.x), lat=float(p.y), road_name=name))
        elif gtype == "LineString":
            roads.append({"name": name, "coords": [(float(x), float(y)) for x, y in geom.coords]})
        elif gtype == "MultiLineString":
            for line in geom.geoms:
                roads.append({"name": name, "coords": [(float(x), float(y)) for x, y in line.coords]})

    if roads:
        sampled = sample_polylines(roads, interval_m=interval_m, dedup_m=dedup_m)
        offset = len(pts)
        for sp in sampled:
            sp.pid += offset
            pts.append(sp)
    return pts


def save_points_geojson(points: Sequence[SamplePoint], filepath: str) -> None:
    """Save sampling points to a standard WGS84 GeoJSON file."""
    os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
    fc = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "PID": p.pid,
                    "road_name": p.road_name,
                    "road_heading": p.road_heading,
                },
                "geometry": {
                    "type": "Point",
                    "coordinates": [round(p.lng, 6), round(p.lat, 6)],
                },
            }
            for p in points
        ],
    }
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False, indent=2)
