# StreetView Crawler Skill (自然语言百度街景爬虫技能)

> An Agent Skill that turns natural-language requests into automated Baidu Street View image crawling — **zero API key required**.
>
> 一个基于自然语言的百度街景爬虫 Agent Skill，**无需申请任何 API Key**，一句话即可完成地名解析、OSM 路网采样、历史年份查询与多线程街景下载。

## Features

- **Zero API Key Required**: Local `WGS84 / GCJ02 / BD09 -> BD09MC` coordinate conversion + direct Baidu Panorama endpoints.
- **Natural Language First**: Just tell your AI agent what place, road, coordinates, bounding box, or GIS file you want to crawl.
- **Automatic Road Network Sampling**: Fetches real OSM roads via Overpass API (with automatic grid fallback) and samples points at any interval with local road bearings (`--along-road`).
- **Historical Time Machine**: Inspect available street view years (`--check-years`) and download historical imagery (`--year 2019`).
- **Safe & Resumable**: Built-in `--dry-run` workload estimation, concurrent downloads, automatic deduplication/resume, and structured outputs (`images/*.png`, `sampled_points.geojson`, `crawl_record.csv`, `crawl_record.xlsx`, `summary.json`).
- **Minimal Dependencies**: Pure Python + `requests` works for places, coordinates, OSM roads, GeoJSON, and CSV; optional `geopandas` / `pandas` / `openpyxl` unlock `.shp`, `.gpkg`, and `.xlsx`.

## Installation

### Option 1: Install as an Agent Skill (Antigravity / Claude Code / Codex / Cursor)

Clone into your global skills directory:

```bash
git clone https://github.com/Hatari130/streetview-crawler.git ~/.agents/skills/streetview-crawler
```

Or install into a specific project's `.agents/skills/`:

```bash
git clone https://github.com/Hatari130/streetview-crawler.git .agents/skills/streetview-crawler
```

Install Python dependencies:

```bash
pip install -r ~/.agents/skills/streetview-crawler/requirements.txt
```

### Option 2: Direct CLI Usage

```bash
# 1. Check which historical years exist near a landmark
python scripts/streetview_cli.py --place "北京天安门" --check-years

# 2. Preview sampling points along OSM roads around a place
python scripts/streetview_cli.py --place "南京大学鼓楼校区" --radius 300 --interval 100 --dry-run

# 3. Crawl 4-way street view images
python scripts/streetview_cli.py --place "南京大学鼓楼校区" --radius 300 --interval 100 --output ./out/nju

# 4. Crawl from an existing Shapefile / GeoJSON / CSV
python scripts/streetview_cli.py --input ./roads.shp --interval 50 --year 2021 --output ./out/roads_2021
```

## Example Natural-Language Prompts

Once installed, simply talk to your AI agent:

- *"帮我爬一下南京大学鼓楼校区周边 300 米路网的四向百度街景，每 100 米一个点"*
- *"先查一下上海外滩都有哪些年份的百度历史街景"*
- *"抓取南京市中山路沿线 2019 年前后两个方向的街景，每 80 米采一个点"*
- *"用我项目里的 `road_nanjing.shp` 每 50 米采样，抬头 15 度爬街景用来算绿视率"*
- *"下载高德坐标 `118.7841,32.0584` 的正北和正东街景图"*

## Project Structure

```
streetview-crawler/
├── SKILL.md                      # Agent Skill instructions & NL-to-CLI workflow
├── README.md                     # Documentation
├── requirements.txt              # Python dependencies
├── references/
│   ├── parameters-and-crs.md     # Full CLI reference, CRS rules, API endpoints
│   └── nl-examples.md            # Natural-language prompt mapping examples
└── scripts/
    ├── streetview_cli.py         # Unified CLI entry point
    └── streetview/
        ├── converter.py          # Local WGS84/GCJ02/BD09 -> BD09MC converter
        ├── baidu_api.py          # Thread-safe Baidu panorama client
        ├── geocoder.py           # Free OSM Nominatim + Overpass + grid fallback
        ├── sampler.py            # Road/point loader, interval sampler & bearing calc
        └── crawler.py            # Concurrent, resumable downloader & report exporter
```

## Credits & Disclaimer

Built upon the core Baidu street view crawling and local coordinate conversion architecture of `streetview_images_crawler`.

This tool is intended for **academic research and educational purposes only** (e.g., urban perception assessment, green view index analysis). Please respect server resources and applicable terms of service.
