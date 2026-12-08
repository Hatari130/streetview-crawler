---
name: streetview-crawler
description: >-
  Natural-language Baidu Street View image crawler with zero API key required.
  Use this skill whenever the user wants to crawl, download, batch-collect, or
  inspect street view images (百度街景、街景图、街景爬虫、历史街景、四向街景、沿路街景)
  from a place name, landmark, street/road name, coordinates, bounding box,
  radius, or GIS/tabular files (.shp, .geojson, .gpkg, .csv, .xlsx) — including
  urban perception, green view index (绿视率), streetscape analysis, or checking
  which historical years of street view exist at a location.
---

# StreetView Crawler (自然语言百度街景爬虫)

Translate natural-language street view requests into deterministic executions of `scripts/streetview_cli.py`. No Baidu API key is required: coordinate conversion (`WGS84 / GCJ02 / BD09 -> BD09MC`) runs locally in Python, and panorama metadata/images are fetched directly from Baidu's panorama endpoints.

## Core Workflow

### 1. Parse Natural-Language Intent into Parameters

Extract these dimensions from the user's request (use sensible defaults for anything omitted):

- **Target location**:
  - Place / landmark / campus / district → `--place "<name>"` (add `--radius <meters>` when the user says "周边/附近/范围内", e.g., 500m default for "周边")
  - Specific street / road → `--road-name "<road>" --city "<city>"`
  - Explicit coordinates → `--point "lng,lat"` (repeatable; add `--radius <meters>` if sampling around it)
  - Rectangular area → `--bbox "min_lng,min_lat,max_lng,max_lat"`
  - Existing file (`.shp`, `.geojson`, `.gpkg`, `.csv`, `.xlsx`) → `--input "<path>"`
- **Sampling strategy**:
  - Single point vs. area: `--mode auto` (default: single point if no `--radius`, OSM road sampling if `--radius` or `--bbox` is given), `--mode road` (OSM Overpass roads, auto-falls back to grid), `--mode grid` (uniform grid), `--mode point`.
  - Spacing: `--interval <meters>` (default `50`).
- **Camera & time**:
  - Directions: `--headings` (default `0,90,180,270` for 4-way N/E/S/W; accepts degrees or names like `north,east` / `北,东` / `front,back,left,right`).
  - Road-relative view ("沿道路前后左右 / 街道两侧"): pass `--along-road --headings "front,back,left,right"` (or `"0,180"` for front/back, `"90,270"` for left/right facades).
  - Pitch: `--pitch` (`0` = eye level, `+10` to `+20` = look up at trees/sky/facades, `-10` = look down).
  - Resolution & FOV: `--width 1024 --height 1024 --fov 90`.
  - Historical year: `--year 2019` (omit for latest).
- **Coordinate system**: `--crs wgs84` (default), `gcj02` (Gaode/Tencent), or `bd09` (Baidu).
- **Output directory**: `--output <dir>` (choose a clean descriptive folder inside the user's workspace, e.g., `./streetview_output/<task_name>`).

### 2. Inspect First for Large or Ambiguous Tasks

Before downloading, choose the right safety check:

- **User asks which years are available** → run with `--check-years`. It queries up to 10 sample points and returns exact `available_years` and coverage without downloading images.
- **Area / road / GIS file crawl** → run with `--dry-run` first to see `point_count` and `estimated_images`.
  - If `estimated_images <= 120` (roughly ≤30 points × 4 headings) and the user explicitly asked to download, proceed directly.
  - If `estimated_images > 120`, report the estimate to the user and ask whether to proceed as-is, increase `--interval`, narrow `--radius`, or cap with `--max-points`.
- **Single point or small explicit coordinate list (≤10 points)** → safe to run directly without `--dry-run`.

### 3. Execute the CLI

Locate `scripts/streetview_cli.py` relative to this skill directory and run it with Python 3:

```bash
python <skill-dir>/scripts/streetview_cli.py \
  --place "南京大学鼓楼校区" \
  --radius 300 \
  --interval 100 \
  --headings "0,90,180,270" \
  --output "./streetview_output/nju_gulou"
```

Only `requests` is strictly required for places, coordinates, OSM roads, GeoJSON, and CSV. If the user passes `.shp` or `.gpkg`, `geopandas` is used; for `.xlsx`, `pandas` + `openpyxl` are used. If a dependency is missing, install it or tell the user clearly.

### 4. Handle Common Edge Cases

- **Nominatim fails to geocode a specific Chinese POI**: Nominatim sometimes misses niche POIs or colloquial names. Retry with a fuller name (`"南京市 鼓楼区 南京大学"`), or resolve the WGS84 coordinates yourself and pass `--point "lng,lat"` (with `--radius` if an area is needed).
- **Overpass timeout or sparse OSM coverage**: The CLI automatically falls back to a uniform grid (`--mode grid`). Mention this to the user if the summary reports `*_grid_fallback`.
- **No coverage for a specific `--year`**: If many points return `无XXXX年街景`, inspect `available_years_seen` in `summary.json` (or run `--check-years`) and offer the closest available year.
- **Resuming interrupted crawls**: Simply re-run the same command targeting the same `--output` directory; existing `.png` files are automatically skipped (`status: 已存在`).

### 5. Report Results Concisely

Read the JSON output (or `<output>/summary.json`) and present:
- Total points sampled and images downloaded / skipped / missing
- Available historical years seen (if relevant)
- Clickable paths to the output image folder, `sampled_points.geojson`, and `crawl_record.csv` / `crawl_record.xlsx`

## References

Load these only when needed:
- [references/parameters-and-crs.md](./references/parameters-and-crs.md) — Full CLI flag reference, CRS conversion rules, heading/pitch conventions, and Baidu endpoint behavior.
- [references/nl-examples.md](./references/nl-examples.md) — Concrete natural-language prompts mapped to exact CLI commands across common urban research scenarios.

## Disclaimer

For academic research and personal learning only. Keep `--workers` (default `4`) and `--delay` (default `0.05`s) polite to avoid overloading map servers.
