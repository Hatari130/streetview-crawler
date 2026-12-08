# Natural Language to CLI Examples

Use these patterns to map diverse user requests cleanly to `scripts/streetview_cli.py`.

## 1. Landmark / Single Location

- **User**: "帮我抓一下北京天安门广场的四向百度街景"
  ```bash
  python scripts/streetview_cli.py --place "北京天安门广场" --headings "0,90,180,270" --output "./streetview_output/tiananmen"
  ```

## 2. Radius Around a Campus / District (OSM Road Sampling)

- **User**: "爬取南京大学鼓楼校区周边500米路网的街景，每100米采一个点"
  ```bash
  # Step 1: Preview point count
  python scripts/streetview_cli.py --place "南京大学鼓楼校区" --radius 500 --mode road --interval 100 --dry-run --output "./streetview_output/nju_gulou"
  # Step 2: Run crawl (after confirming if >120 images)
  python scripts/streetview_cli.py --place "南京大学鼓楼校区" --radius 500 --mode road --interval 100 --output "./streetview_output/nju_gulou"
  ```

## 3. Specific Named Street / Road

- **User**: "下载南京市中山路沿线2019年的街景，只要沿路前后两个方向，每80米一个点"
  ```bash
  python scripts/streetview_cli.py --road-name "中山路" --city "南京" --interval 80 --along-road --headings "front,back" --year 2019 --output "./streetview_output/nanjing_zhongshan_2019"
  ```

## 4. Check Historical Street View Years First

- **User**: "先查一下上海外滩都有哪些年份的历史百度街景，别急着下"
  ```bash
  python scripts/streetview_cli.py --place "上海外滩" --radius 300 --mode road --interval 100 --check-years --output "./streetview_output/bund_check"
  ```

## 5. Green View Index / Canopy Tilt

- **User**: "抓杭州西湖白堤周边300米，抬头15度看行道树，每50米一个点"
  ```bash
  python scripts/streetview_cli.py --place "杭州西湖白堤" --radius 300 --mode road --interval 50 --pitch 15 --output "./streetview_output/westlake_gvi"
  ```

## 6. Direct Coordinates (WGS84 or Gaode GCJ02)

- **User**: "下载高德坐标 118.7841,32.0584 和 118.7902,32.0611 的正北、正南街景"
  ```bash
  python scripts/streetview_cli.py --point "118.7841,32.0584" --point "118.7902,32.0611" --crs gcj02 --headings "north,south" --output "./streetview_output/custom_pts"
  ```

## 7. Existing Shapefile / GeoJSON / CSV

- **User**: "用 `./data/nanjing_road.shp` 按50米采样爬最新街景，存到 `./out/nj`"
  ```bash
  python scripts/streetview_cli.py --input "./data/nanjing_road.shp" --interval 50 --output "./out/nj"
  ```

- **User**: "读取 `points.csv` 下载四向街景，只要2022年的，宽1024高512"
  ```bash
  python scripts/streetview_cli.py --input "points.csv" --year 2022 --width 1024 --height 512 --output "./streetview_output/csv_2022"
  ```

## 8. Bounding Box Area

- **User**: "爬经纬度范围 118.77,32.04 到 118.78,32.05 内的道路街景，间隔100米，最多先采20个点测试"
  ```bash
  python scripts/streetview_cli.py --bbox "118.77,32.04,118.78,32.05" --interval 100 --max-points 20 --output "./streetview_output/bbox_test"
  ```
