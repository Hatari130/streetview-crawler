#!/usr/bin/env python3
"""Unified CLI for natural-language-driven Baidu Street View crawling.

Supports:
  - Place name geocoding + OSM road network or uniform grid sampling
  - Named road / street sampling within a city or bounding box
  - Direct coordinates (--point lng,lat) or bounding box (--bbox)
  - Existing GIS / tabular files (.shp, .geojson, .gpkg, .csv, .xlsx)
  - Historical year discovery (--check-years) and safe preview (--dry-run)
  - Zero API keys required.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional, Tuple

# Ensure sibling package `streetview` is importable regardless of CWD
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from streetview.crawler import StreetViewCrawler
from streetview.geocoder import (
    fetch_named_road,
    fetch_roads_around,
    fetch_roads_in_bbox,
    generate_grid_around,
    generate_grid_in_bbox,
    geocode_place,
)
from streetview.sampler import (
    SamplePoint,
    load_points_from_file,
    sample_polylines,
    save_points_geojson,
)

HEADING_PRESETS = {
    "north": 0, "n": 0, "北": 0,
    "northeast": 45, "ne": 45, "东北": 45,
    "east": 90, "e": 90, "东": 90,
    "southeast": 135, "se": 135, "东南": 135,
    "south": 180, "s": 180, "南": 180,
    "southwest": 225, "sw": 225, "西南": 225,
    "west": 270, "w": 270, "西": 270,
    "northwest": 315, "nw": 315, "西北": 315,
    "front": 0, "forward": 0, "前": 0,
    "right": 90, "右": 90,
    "back": 180, "rear": 180, "后": 180,
    "left": 270, "左": 270,
}


def parse_headings(raw: str) -> List[int]:
    result: List[int] = []
    for token in raw.replace("，", ",").split(","):
        t = token.strip().lower()
        if not t:
            continue
        if t in HEADING_PRESETS:
            result.append(HEADING_PRESETS[t])
        else:
            result.append(int(round(float(t))) % 360)
    return result or [0, 90, 180, 270]


def parse_point(raw: str) -> Tuple[float, float]:
    parts = raw.replace("，", ",").split(",")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError(f"Invalid point '{raw}'. Expected 'lng,lat'.")
    return float(parts[0].strip()), float(parts[1].strip())


def parse_bbox(raw: str) -> Tuple[float, float, float, float]:
    parts = raw.replace("，", ",").split(",")
    if len(parts) != 4:
        raise argparse.ArgumentTypeError(
            f"Invalid bbox '{raw}'. Expected 'min_lng,min_lat,max_lng,max_lat'."
        )
    vals = [float(p.strip()) for p in parts]
    return vals[0], vals[1], vals[2], vals[3]


def resolve_points(args: argparse.Namespace) -> Tuple[List[SamplePoint], dict]:
    """Resolve user target options into a list of SamplePoints + resolution metadata."""
    meta: dict = {}

    if args.input:
        pts = load_points_from_file(args.input, interval_m=args.interval, dedup_m=args.dedup_meters)
        meta["source"] = f"file:{args.input}"
        return pts, meta

    if args.road_name:
        bbox = parse_bbox(args.bbox) if args.bbox else None
        center = None
        if bbox is None and args.city:
            geo = geocode_place(f"{args.city} {args.road_name}") or geocode_place(args.city)
            if not geo:
                raise RuntimeError(f"Failed to geocode city/road: {args.city} {args.road_name}")
            meta["geocoded"] = geo
            bbox = geo.get("bbox")
            center = (geo["lng"], geo["lat"])
        elif bbox is None and args.point:
            center = parse_point(args.point[0])
        else:
            geo = geocode_place(args.road_name)
            if not geo:
                raise RuntimeError(f"Failed to geocode road: {args.road_name}. Try adding --city or --bbox.")
            meta["geocoded"] = geo
            bbox = geo.get("bbox")
            center = (geo["lng"], geo["lat"])

        roads = fetch_named_road(args.road_name, bbox=bbox, center=center, radius_m=args.radius or 5000)
        if not roads:
            raise RuntimeError(
                f"No OSM road segments found matching '{args.road_name}'. "
                "Try broadening --city/--bbox or switching to --place with --mode road."
            )
        pts = sample_polylines(roads, interval_m=args.interval, dedup_m=args.dedup_meters)
        meta["source"] = f"osm_road:{args.road_name}"
        meta["road_segments"] = len(roads)
        return pts, meta

    if args.bbox:
        min_lng, min_lat, max_lng, max_lat = parse_bbox(args.bbox)
        meta["bbox"] = [min_lng, min_lat, max_lng, max_lat]
        if args.mode == "grid":
            coords = generate_grid_in_bbox(min_lng, min_lat, max_lng, max_lat, interval_m=args.interval)
            pts = [SamplePoint(pid=i, lng=x, lat=y) for i, (x, y) in enumerate(coords)]
            meta["source"] = "bbox_grid"
            return pts, meta

        try:
            roads = fetch_roads_in_bbox(min_lng, min_lat, max_lng, max_lat)
        except RuntimeError as exc:
            print(f"[warn] Overpass failed ({exc}); falling back to uniform grid.", file=sys.stderr)
            roads = []
        if roads:
            pts = sample_polylines(roads, interval_m=args.interval, dedup_m=args.dedup_meters)
            meta["source"] = "bbox_osm_roads"
            meta["road_segments"] = len(roads)
            return pts, meta
        coords = generate_grid_in_bbox(min_lng, min_lat, max_lng, max_lat, interval_m=args.interval)
        pts = [SamplePoint(pid=i, lng=x, lat=y) for i, (x, y) in enumerate(coords)]
        meta["source"] = "bbox_grid_fallback"
        return pts, meta

    if args.place:
        geo = geocode_place(args.place)
        if not geo:
            raise RuntimeError(
                f"Could not geocode place '{args.place}' via Nominatim. "
                "Try a more standard name (e.g., include city) or pass --point lng,lat directly."
            )
        meta["geocoded"] = geo
        lng, lat = geo["lng"], geo["lat"]

        if args.mode == "point" or (args.radius is None and args.mode == "auto"):
            pts = [SamplePoint(pid=0, lng=lng, lat=lat, road_name=args.place)]
            meta["source"] = "place_point"
            return pts, meta

        radius_m = args.radius if args.radius is not None else 500.0
        meta["radius_m"] = radius_m
        if args.mode == "grid":
            coords = generate_grid_around(lng, lat, radius_m=radius_m, interval_m=args.interval)
            pts = [SamplePoint(pid=i, lng=x, lat=y) for i, (x, y) in enumerate(coords)]
            meta["source"] = "place_grid"
            return pts, meta

        try:
            roads = fetch_roads_around(lng, lat, radius_m=radius_m)
        except RuntimeError as exc:
            print(f"[warn] Overpass failed ({exc}); falling back to uniform grid.", file=sys.stderr)
            roads = []
        if roads:
            pts = sample_polylines(roads, interval_m=args.interval, dedup_m=args.dedup_meters)
            meta["source"] = "place_osm_roads"
            meta["road_segments"] = len(roads)
            return pts, meta
        coords = generate_grid_around(lng, lat, radius_m=radius_m, interval_m=args.interval)
        pts = [SamplePoint(pid=i, lng=x, lat=y) for i, (x, y) in enumerate(coords)]
        meta["source"] = "place_grid_fallback"
        return pts, meta

    if args.point:
        parsed_pts = [parse_point(p) for p in args.point]
        if len(parsed_pts) == 1 and args.radius is not None:
            lng, lat = parsed_pts[0]
            meta["center"] = [lng, lat]
            meta["radius_m"] = args.radius
            if args.mode == "grid":
                coords = generate_grid_around(lng, lat, radius_m=args.radius, interval_m=args.interval)
                pts = [SamplePoint(pid=i, lng=x, lat=y) for i, (x, y) in enumerate(coords)]
                meta["source"] = "point_radius_grid"
                return pts, meta
            try:
                roads = fetch_roads_around(lng, lat, radius_m=args.radius)
            except RuntimeError as exc:
                print(f"[warn] Overpass failed ({exc}); falling back to uniform grid.", file=sys.stderr)
                roads = []
            if roads:
                pts = sample_polylines(roads, interval_m=args.interval, dedup_m=args.dedup_meters)
                meta["source"] = "point_radius_osm_roads"
                meta["road_segments"] = len(roads)
                return pts, meta
            coords = generate_grid_around(lng, lat, radius_m=args.radius, interval_m=args.interval)
            pts = [SamplePoint(pid=i, lng=x, lat=y) for i, (x, y) in enumerate(coords)]
            meta["source"] = "point_radius_grid_fallback"
            return pts, meta

        pts = [SamplePoint(pid=i, lng=x, lat=y) for i, (x, y) in enumerate(parsed_pts)]
        meta["source"] = "direct_points"
        return pts, meta

    raise RuntimeError(
        "No target specified. Provide one of: --place, --point, --road-name, --bbox, or --input."
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Baidu Street View Crawler CLI (zero API key required)."
    )
    # Target specification
    p.add_argument("--place", type=str, help="Place/landmark/address name (geocoded via OSM Nominatim)")
    p.add_argument("--point", action="append", help="Coordinate 'lng,lat' (can be specified multiple times)")
    p.add_argument("--road-name", type=str, help="Specific road/street name to sample from OSM")
    p.add_argument("--city", type=str, help="City name to scope --road-name")
    p.add_argument("--bbox", type=str, help="Bounding box 'min_lng,min_lat,max_lng,max_lat' (WGS84)")
    p.add_argument("--input", type=str, help="Input file (.shp, .geojson, .gpkg, .csv, .xlsx)")

    # Sampling options
    p.add_argument(
        "--mode",
        choices=["auto", "point", "road", "grid"],
        default="auto",
        help="Sampling mode: auto (point if no radius, else road), point, road (OSM), or grid",
    )
    p.add_argument("--radius", type=float, default=None, help="Search radius in meters around --place or --point")
    p.add_argument("--interval", type=float, default=50.0, help="Sampling interval in meters (default: 50)")
    p.add_argument("--dedup-meters", type=float, default=None, help="Spatial deduplication distance in meters")
    p.add_argument("--max-points", type=int, default=None, help="Cap maximum number of points to process")
    p.add_argument("--crs", choices=["wgs84", "gcj02", "bd09"], default="wgs84", help="CRS of input coordinates")

    # Camera & time options
    p.add_argument(
        "--headings",
        type=str,
        default="0,90,180,270",
        help="Comma-separated azimuths (0-360) or direction names (north,east,south,west,front,left,right,back)",
    )
    p.add_argument(
        "--along-road",
        action="store_true",
        help="Interpret --headings as offsets relative to the road's local bearing",
    )
    p.add_argument("--pitch", type=int, default=0, help="Vertical pitch angle in degrees (-90 to 90, default: 0)")
    p.add_argument("--fov", type=int, default=90, help="Field of view in degrees (default: 90)")
    p.add_argument("--width", type=int, default=1024, help="Image width in pixels (default: 1024)")
    p.add_argument("--height", type=int, default=1024, help="Image height in pixels (default: 1024)")
    p.add_argument("--year", type=int, default=None, help="Historical street view year (e.g., 2019); omit for latest")

    # Execution & inspection options
    p.add_argument("--output", type=str, default="./streetview_output", help="Output directory")
    p.add_argument("--workers", type=int, default=4, help="Concurrent download threads (default: 4)")
    p.add_argument("--delay", type=float, default=0.05, help="Delay between image downloads per worker (seconds)")
    p.add_argument("--dry-run", action="store_true", help="Sample points and estimate workload without downloading")
    p.add_argument("--check-years", action="store_true", help="Query available historical years without downloading")
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        points, res_meta = resolve_points(args)
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    if args.max_points is not None and len(points) > args.max_points:
        points = points[: args.max_points]
        res_meta["truncated_to_max_points"] = args.max_points

    headings = parse_headings(args.headings)
    os.makedirs(args.output, exist_ok=True)
    points_geojson = os.path.join(args.output, "sampled_points.geojson")
    save_points_geojson(points, points_geojson)

    if args.check_years:
        crawler = StreetViewCrawler(output_dir=args.output, crs=args.crs)
        info = crawler.inspect_years(points, sample_limit=min(10, len(points)))
        info["resolution"] = res_meta
        info["sampled_points_geojson"] = os.path.abspath(points_geojson)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0

    if args.dry_run:
        preview = {
            "dry_run": True,
            "resolution": res_meta,
            "point_count": len(points),
            "headings": headings,
            "along_road": args.along_road,
            "estimated_images": len(points) * len(headings),
            "sampled_points_geojson": os.path.abspath(points_geojson),
            "sample_preview": [
                {"pid": p.pid, "lng": round(p.lng, 6), "lat": round(p.lat, 6), "road_name": p.road_name}
                for p in points[:5]
            ],
        }
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return 0

    crawler = StreetViewCrawler(
        output_dir=args.output,
        headings=headings,
        along_road=args.along_road,
        pitch=args.pitch,
        fov=args.fov,
        width=args.width,
        height=args.height,
        year=args.year,
        crs=args.crs,
        workers=args.workers,
        delay=args.delay,
    )
    summary = crawler.crawl_points(points)
    summary["resolution"] = res_meta
    summary["sampled_points_geojson"] = os.path.abspath(points_geojson)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
