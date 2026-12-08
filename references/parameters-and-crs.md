# Parameters, Coordinate Systems & Technical Reference

## Full CLI Reference (`scripts/streetview_cli.py`)

| Flag | Default | Description |
|------|---------|-------------|
| `--place TEXT` | - | Place/landmark/address name (geocoded via OSM Nominatim) |
| `--point LNG,LAT` | - | Direct coordinate; repeatable (`--point x1,y1 --point x2,y2`) |
| `--road-name TEXT` | - | Specific road/street name queried from OSM Overpass |
| `--city TEXT` | - | City name to scope `--road-name` |
| `--bbox MIN_LNG,MIN_LAT,MAX_LNG,MAX_LAT` | - | WGS84 bounding box |
| `--input PATH` | - | Input file: `.geojson`, `.json`, `.csv`, `.shp`, `.gpkg`, `.xlsx` |
| `--mode` | `auto` | `auto` (single point if no radius, else OSM road), `point`, `road`, `grid` |
| `--radius METERS` | - | Search radius around `--place` or single `--point` |
| `--interval METERS` | `50` | Sampling interval along roads or grid spacing |
| `--dedup-meters METERS` | `interval * 0.35` | Spatial deduplication threshold to avoid overlapping intersection points |
| `--max-points N` | - | Cap maximum number of sampled points |
| `--crs` | `wgs84` | Input coordinate system: `wgs84`, `gcj02`, or `bd09` |
| `--headings TEXT` | `0,90,180,270` | Azimuths (`0-360`) or names (`north,east,south,west,front,right,back,left` / Chinese) |
| `--along-road` | `false` | Treat `--headings` as offsets relative to local road bearing |
| `--pitch DEG` | `0` | Vertical tilt (`-90` straight down to `+90` straight up) |
| `--fov DEG` | `90` | Horizontal/vertical field of view (typically `60`–`120`) |
| `--width PX` | `1024` | Output image width |
| `--height PX` | `1024` | Output image height |
| `--year YYYY` | latest | Historical street view year (e.g., `2017`, `2019`, `2022`) |
| `--output DIR` | `./streetview_output` | Output root directory |
| `--workers N` | `4` | Concurrent download threads |
| `--delay SEC` | `0.05` | Per-worker delay between image requests |
| `--dry-run` | `false` | Sample points and output workload estimate without downloading |
| `--check-years` | `false` | Query available historical years on up to 10 sample points |

## Coordinate Systems (CRS)

- **WGS84 (`wgs84`)**: GPS, OpenStreetMap, GeoJSON, most Shapefiles. Converted locally via `WGS84 -> GCJ02 -> BD09 -> BD09MC`.
- **GCJ02 (`gcj02`)**: Amap (高德), Tencent Maps, Google Maps China. Converted locally via `GCJ02 -> BD09 -> BD09MC`.
- **BD09 (`bd09`)**: Baidu Maps web/API coordinates. Converted locally via `BD09 -> BD09MC`.

When using `--input` with `.shp` or `.gpkg`, any projected CRS (e.g., `EPSG:3857`, `CGCS2000 / UTM`) is automatically reprojected to `EPSG:4326` (WGS84) by GeoPandas.

## Camera Conventions

- **Absolute headings (default)**:
  - `0°` = North (正北), `90°` = East (正东), `180°` = South (正南), `270°` = West (正西).
- **Road-relative headings (`--along-road`)**:
  - `0°` (`front`) = along road direction
  - `90°` (`right`) = right-side street facade
  - `180°` (`back`) = opposite road direction
  - `270°` (`left`) = left-side street facade
- **Pitch (`--pitch`)**:
  - `0` = standard horizontal eye-level view (urban perception, streetscape)
  - `10` to `20` = tilted upward (green view index / canopy / building height)
  - `-10` to `-20` = tilted downward (sidewalk / pavement quality)

## Output Structure

```
<output>/
├── images/
│   └── {date}_{lng}_{lat}_{heading}_{pitch}.png
├── sampled_points.geojson    # WGS84 points with PID, road_name, road_heading
├── crawl_record.csv          # Always generated (UTF-8 with BOM for Excel)
├── crawl_record.xlsx         # Generated when pandas + openpyxl are installed
└── summary.json              # Machine-readable statistics and paths
```

## Baidu Panorama Endpoints Used

1. `https://mapsv0.bdimg.com/?qt=qsdata&x={bd_x}&y={bd_y}` — Nearest panorama ID (`panoid`)
2. `https://mapsv0.bdimg.com/?qt=sdata&sid={panoid}&pc=1` — Metadata (`Rname`, `Date`, `TimeLine` historical IDs)
3. `https://mapsv0.bdimg.com/?qt=pr3d&fovy={fov}&quality=100&panoid={panoid}&heading={h}&pitch={p}&width={w}&height={h}` — Street view image bytes
