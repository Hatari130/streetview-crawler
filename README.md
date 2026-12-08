<div align="center">

# 🗺️ StreetView Crawler

**一句话爬取百度街景的 Agent Skill · 零 API Key · 开箱即用**

*Natural-Language Baidu Street View Crawler Skill — Zero API Key Required*

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![API Key](https://img.shields.io/badge/API%20Key-Not%20Required-2ea44f)](./references/parameters-and-crs.md)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Antigravity%20%7C%20Claude%20%7C%20Codex%20%7C%20Cursor-7c3aed)](./SKILL.md)

[核心特性](#-核心特性) · [快速安装](#-快速安装) · [自然语言用法](#-自然语言用法示例) · [CLI 命令参考](#-cli-直接使用) · [输出结构](#-输出文件结构) · [开源协议](#-license)

</div>

---

## ✨ 核心特性

| 能力 | 说明 |
| :--- | :--- |
| **零 API Key 运行** | 内置纯 Python 本地坐标转换（`WGS84 / GCJ02 / BD09 → BD09MC`），直连百度全景接口，无需注册开发者账号 |
| **自然语言驱动** | 直接说出地名、地标、道路名、经纬度、矩形范围或 GIS 文件路径，Agent 自动拆解参数并执行 |
| **自动路网采样** | 自动通过 OSM Nominatim 解析地名、Overpass 拉取真实道路网并按指定间距采样（超时自动回退均匀网格），支持 `--along-road` 沿路前进/两侧视角 |
| **历史街景时光机** | 支持 `--check-years` 先探测某地可用的历史街景年份，再通过 `--year 2019` 精准抓取指定年份 |
| **安全可控 & 断点续爬** | 内置 `--dry-run` 预估点位与图片总数，支持多线程并发、限速保护与已下载文件自动跳过 |
| **极简依赖** | 仅需 `requests` 即可覆盖地名、坐标、OSM 路网、GeoJSON、CSV；可选安装 `geopandas` / `openpyxl` 解锁 `.shp` / `.gpkg` / `.xlsx` |

### 工作流架构

```mermaid
flowchart LR
    A["自然语言指令"] --> B["Agent 解析参数"]
    B --> C{"目标解析"}
    C -->|地名 / 路名| D["OSM Nominatim + Overpass"]
    C -->|坐标 / BBox / GIS 文件| E["点位读取 / 路网等距采样"]
    D --> E
    E --> F["本地坐标转换\nWGS84/GCJ02/BD09 → BD09MC"]
    F --> G["百度全景接口\nqsdata → sdata → pr3d"]
    G --> H["images/*.png + GeoJSON\nCSV / Excel + summary.json"]
```

---

## 🚀 快速安装

### 1. 作为 Agent Skill 安装（推荐）

兼容 **Antigravity / Claude Code / Codex / Cursor** 等支持 `SKILL.md` 的 AI 编程工具：

```bash
# 全局安装（所有项目可用）
git clone https://github.com/Hatari130/streetview-crawler.git ~/.agents/skills/streetview-crawler

# 或安装到当前项目目录
git clone https://github.com/Hatari130/streetview-crawler.git .agents/skills/streetview-crawler
```

### 2. 安装 Python 依赖

```bash
# 最小安装（支持地名、坐标、OSM 路网、GeoJSON、CSV）
pip install requests

# 完整安装（额外支持 Shapefile .shp / GeoPackage .gpkg / Excel .xlsx）
pip install -r ~/.agents/skills/streetview-crawler/requirements.txt
```

---

## 💬 自然语言用法示例

安装完成后，在对话中直接提出需求即可触发技能：

| 场景 | 你可以直接对 Agent 说 |
| :--- | :--- |
| **查历史年份** | 「先查一下上海外滩都有哪些年份的百度历史街景，别急着下载」 |
| **地标四向街景** | 「帮我抓一下北京天安门广场的四向百度街景」 |
| **校园/区域路网** | 「爬取南京大学鼓楼校区周边 300 米路网的街景，每 100 米采一个点」 |
| **指定道路历史图** | 「下载南京市中山路沿线 2019 年的街景，只要沿路前后两个方向，每 80 米一个点」 |
| **绿视率仰拍** | 「抓杭州西湖白堤周边 300 米，抬头 15 度看行道树，每 50 米一个点」 |
| **高德/百度坐标** | 「下载高德坐标 `118.7841,32.0584` 的正北和正东街景图」 |
| **已有 GIS 文件** | 「用 `./data/nanjing_road.shp` 按 50 米采样爬最新街景，存到 `./out/nj`」 |

> [!TIP]
> 当预估下载图片超过 120 张时，Agent 会先执行 `--dry-run` 汇报点位数与图片总数，待你确认后再正式下载，避免误爬大范围区域。

---

## 🛠️ CLI 直接使用

除了配合 AI Agent 使用，也可以直接运行内置命令行工具 [`scripts/streetview_cli.py`](./scripts/streetview_cli.py)：

```bash
# 1. 探测可用历史街景年份（不下载图片）
python scripts/streetview_cli.py --place "北京天安门" --check-years

# 2. 预估采样点与任务量（dry-run）
python scripts/streetview_cli.py --place "南京大学鼓楼校区" --radius 300 --interval 100 --dry-run

# 3. 正式爬取四向街景
python scripts/streetview_cli.py --place "南京大学鼓楼校区" --radius 300 --interval 100 --output ./out/nju

# 4. 沿道路相对方向抓取指定年份历史街景
python scripts/streetview_cli.py --road-name "中山路" --city "南京" --interval 80 --along-road --headings "front,back" --year 2019 --output ./out/zhongshan_2019

# 5. 从已有 Shapefile / GeoJSON / CSV 批量爬取
python scripts/streetview_cli.py --input ./roads.shp --interval 50 --pitch 15 --output ./out/roads
```

<details>
<summary><b>展开查看常用 CLI 参数表</b></summary>

| 参数 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `--place` | - | 地名 / 地标 / 地址（通过 OSM Nominatim 解析） |
| `--point` | - | 直接指定坐标 `lng,lat`（可多次传入） |
| `--road-name` / `--city` | - | 指定道路名及所属城市（通过 OSM Overpass 抓取） |
| `--bbox` | - | 矩形范围 `min_lng,min_lat,max_lng,max_lat` |
| `--input` | - | 输入文件路径（`.shp` / `.geojson` / `.gpkg` / `.csv` / `.xlsx`） |
| `--mode` | `auto` | 采样模式：`auto` / `point` / `road` / `grid` |
| `--radius` | - | 周边搜索半径（米） |
| `--interval` | `50` | 路网或网格采样间隔（米） |
| `--headings` | `0,90,180,270` | 水平方向角或名称（`north,east,south,west` / `front,back,left,right`） |
| `--along-road` | `false` | 将 `--headings` 按道路走向相对偏移 |
| `--pitch` / `--fov` | `0` / `90` | 垂直俯仰角（`-90~90`）与视场角 |
| `--year` | 最新 | 指定历史街景年份（如 `2017`、`2019`、`2022`） |
| `--crs` | `wgs84` | 输入坐标系：`wgs84` / `gcj02` / `bd09` |
| `--workers` / `--delay` | `4` / `0.05` | 并发线程数与单次请求间隔（秒） |
| `--dry-run` / `--check-years` | `false` | 仅预估点位数量 / 仅探测可用历史年份 |

完整参数与坐标系细节见 [`references/parameters-and-crs.md`](./references/parameters-and-crs.md)。

</details>

---

## 📂 输出文件结构

```text
<output>/
├── images/
│   └── {date}_{lng}_{lat}_{heading}_{pitch}.png   # 街景图片（默认 1024×1024）
├── sampled_points.geojson                         # WGS84 采样点（含 PID、路名、道路方位角）
├── crawl_record.csv                               # 爬取明细（UTF-8 BOM，Excel 直接打开不乱码）
├── crawl_record.xlsx                              # Excel 明细（安装 pandas + openpyxl 时自动生成）
└── summary.json                                   # 结构化统计摘要（成功/跳过/失败/可用年份）
```

---

## 📁 项目结构

```text
streetview-crawler/
├── SKILL.md                      # Agent Skill 主规范（自然语言解析与执行流）
├── README.md                     # 项目文档
├── LICENSE                       # MIT 开源协议
├── requirements.txt              # Python 依赖清单
├── references/
│   ├── parameters-and-crs.md     # 完整参数、坐标系转换与接口说明
│   └── nl-examples.md            # 自然语言到 CLI 的映射示例库
└── scripts/
    ├── streetview_cli.py         # 统一命令行入口
    └── streetview/
        ├── converter.py          # 本地 WGS84 / GCJ02 / BD09 → BD09MC 转换器
        ├── baidu_api.py          # 线程安全的百度全景 API 客户端
        ├── geocoder.py           # OSM Nominatim + Overpass 路网抓取与网格回退
        ├── sampler.py            # 多格式数据读取、路网采样与方位角计算
        └── crawler.py            # 并发可续爬下载器与报告导出器
```

---

## 🙏 致谢与免责声明

- 本项目基于 `streetview_images_crawler` 的百度街景本地坐标转换与全景抓取核心思路重构并扩展为自然语言 Agent Skill。
- **免责声明**：本工具仅供**学术研究与个人学习**使用（如城市感知评估、绿视率测算、建成环境分析等），请合理控制并发与请求频率，遵守相关服务条款，切勿用于任何非法或商业侵权用途。

---

## 📄 License

本项目基于 [MIT License](./LICENSE) 开源，你可以自由使用、修改和分发。
