"""Concurrent, resumable Baidu Street View crawler with CSV/Excel/JSON reporting."""
from __future__ import annotations

import csv
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Sequence

from streetview.baidu_api import BaiduStreetViewAPI
from streetview.converter import CoordinateConverter
from streetview.sampler import SamplePoint


@dataclass
class CrawlRecord:
    pid: int
    wgs_x: float
    wgs_y: float
    name: str = ""
    date: str = ""
    direction: Optional[int] = None
    pitch: Optional[int] = None
    status: str = "pending"
    filename: str = ""
    panoid: str = ""


class StreetViewCrawler:
    """Batch Baidu Street View downloader with resumable deduplication."""

    def __init__(
        self,
        output_dir: str = "./output",
        headings: Sequence[int] = (0, 90, 180, 270),
        along_road: bool = False,
        pitch: int = 0,
        fov: int = 90,
        width: int = 1024,
        height: int = 1024,
        year: Optional[int] = None,
        crs: str = "wgs84",
        workers: int = 4,
        delay: float = 0.05,
    ):
        self.output_dir = os.path.abspath(output_dir)
        self.images_dir = os.path.join(self.output_dir, "images")
        self.headings = [int(h) for h in headings]
        self.along_road = along_road
        self.pitch = int(pitch)
        self.fov = int(fov)
        self.width = int(width)
        self.height = int(height)
        self.year = year
        self.crs = crs
        self.workers = max(1, int(workers))
        self.delay = max(0.0, float(delay))

        self.converter = CoordinateConverter()
        self.api = BaiduStreetViewAPI()

        os.makedirs(self.images_dir, exist_ok=True)
        self._existing_files = set(
            f for f in os.listdir(self.images_dir) if f.lower().endswith(".png")
        )
        self._lock = threading.Lock()
        self.records: List[CrawlRecord] = []
        self.available_years_seen: set[str] = set()

    def inspect_years(self, points: Sequence[SamplePoint], sample_limit: int = 10) -> Dict[str, Any]:
        """Inspect available historical street view years for a set of points without downloading."""
        checked = points[:sample_limit]
        year_counts: Dict[str, int] = {}
        details: List[Dict[str, Any]] = []

        for pt in checked:
            bd = self.converter.to_bd09mc(pt.lng, pt.lat, crs=self.crs)
            if not bd:
                continue
            panoid = self.api.get_panoid_by_coord(*bd)
            if not panoid:
                details.append({"pid": pt.pid, "lng": pt.lng, "lat": pt.lat, "has_pano": False, "years": []})
                continue
            meta = self.api.get_metadata(panoid, year=None)
            years = meta.get("available_years", []) if meta else []
            for y in years:
                year_counts[y] = year_counts.get(y, 0) + 1
            details.append({
                "pid": pt.pid,
                "lng": round(pt.lng, 6),
                "lat": round(pt.lat, 6),
                "has_pano": True,
                "road_name": (meta or {}).get("name", ""),
                "latest_date": (meta or {}).get("date", ""),
                "years": years,
            })

        return {
            "checked_points": len(checked),
            "points_with_pano": sum(1 for d in details if d.get("has_pano")),
            "available_years": sorted(year_counts.keys()),
            "year_coverage": dict(sorted(year_counts.items())),
            "details": details,
        }

    def crawl_points(self, points: Sequence[SamplePoint]) -> Dict[str, Any]:
        """Crawl street view images for all given SamplePoints and export reports."""
        total_pts = len(points)
        if total_pts == 0:
            return self._write_reports(total_points=0)

        completed = 0
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            futures = {pool.submit(self._crawl_one, pt): pt for pt in points}
            for fut in as_completed(futures):
                recs = fut.result()
                with self._lock:
                    self.records.extend(recs)
                    completed += 1
                    if completed % max(1, min(10, total_pts)) == 0 or completed == total_pts:
                        print(f"[progress] {completed}/{total_pts} points processed", flush=True)

        self.records.sort(key=lambda r: (r.pid, r.direction if r.direction is not None else -1))
        return self._write_reports(total_points=total_pts)

    def _effective_headings(self, pt: SamplePoint) -> List[int]:
        if self.along_road and pt.road_heading is not None:
            return [int(round(pt.road_heading + h)) % 360 for h in self.headings]
        return [h % 360 for h in self.headings]

    def _crawl_one(self, pt: SamplePoint) -> List[CrawlRecord]:
        wgs_lng, wgs_lat = self.converter.to_wgs84(pt.lng, pt.lat, crs=self.crs)
        bd_coord = self.converter.to_bd09mc(pt.lng, pt.lat, crs=self.crs)
        if not bd_coord:
            return [CrawlRecord(pid=pt.pid, wgs_x=wgs_lng, wgs_y=wgs_lat, status="坐标转换失败")]

        panoid = self.api.get_panoid_by_coord(*bd_coord)
        if not panoid:
            return [CrawlRecord(pid=pt.pid, wgs_x=wgs_lng, wgs_y=wgs_lat, status="无街景覆盖")]

        meta = self.api.get_metadata(panoid, year=self.year)
        if not meta:
            status = f"无{self.year}年街景" if self.year else "获取元数据失败"
            return [CrawlRecord(pid=pt.pid, wgs_x=wgs_lng, wgs_y=wgs_lat, status=status, panoid=panoid)]

        with self._lock:
            self.available_years_seen.update(meta.get("available_years") or [])

        target_panoid = meta.get("id") or panoid
        date_str = str(meta.get("date") or "unknown")
        safe_date = date_str.replace("/", "-").replace(":", "-").replace(" ", "_")
        road_name = str(meta.get("name") or pt.road_name or "")

        out_records: List[CrawlRecord] = []
        for heading in self._effective_headings(pt):
            filename = f"{safe_date}_{wgs_lng:.6f}_{wgs_lat:.6f}_{heading}_{self.pitch}.png"
            with self._lock:
                already_exists = filename in self._existing_files

            if already_exists:
                out_records.append(
                    CrawlRecord(
                        pid=pt.pid,
                        wgs_x=wgs_lng,
                        wgs_y=wgs_lat,
                        name=road_name,
                        date=date_str,
                        direction=heading,
                        pitch=self.pitch,
                        status="已存在",
                        filename=filename,
                        panoid=target_panoid,
                    )
                )
                continue

            if self.delay > 0:
                time.sleep(self.delay)

            img_bytes = self.api.get_image(
                panoid=target_panoid,
                heading=heading,
                pitch=self.pitch,
                fov=self.fov,
                width=self.width,
                height=self.height,
            )
            if img_bytes:
                filepath = os.path.join(self.images_dir, filename)
                with open(filepath, "wb") as f:
                    f.write(img_bytes)
                with self._lock:
                    self._existing_files.add(filename)
                status = "成功"
            else:
                status = "下载失败"

            out_records.append(
                CrawlRecord(
                    pid=pt.pid,
                    wgs_x=wgs_lng,
                    wgs_y=wgs_lat,
                    name=road_name,
                    date=date_str,
                    direction=heading,
                    pitch=self.pitch,
                    status=status,
                    filename=filename,
                    panoid=target_panoid,
                )
            )
        return out_records

    def _write_reports(self, total_points: int) -> Dict[str, Any]:
        csv_path = os.path.join(self.output_dir, "crawl_record.csv")
        fieldnames = ["pid", "wgs_x", "wgs_y", "name", "date", "direction", "pitch", "status", "filename", "panoid"]
        with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in self.records:
                writer.writerow(asdict(r))

        xlsx_path = None
        try:
            import pandas as pd

            xlsx_candidate = os.path.join(self.output_dir, "crawl_record.xlsx")
            pd.DataFrame([asdict(r) for r in self.records], columns=fieldnames).to_excel(
                xlsx_candidate, index=False
            )
            xlsx_path = xlsx_candidate
        except Exception:
            pass

        status_counts: Dict[str, int] = {}
        for r in self.records:
            status_counts[r.status] = status_counts.get(r.status, 0) + 1

        summary = {
            "total_points": total_points,
            "total_records": len(self.records),
            "downloaded": status_counts.get("成功", 0),
            "skipped_existing": status_counts.get("已存在", 0),
            "failed_or_missing": sum(
                v for k, v in status_counts.items() if k not in ("成功", "已存在")
            ),
            "status_breakdown": status_counts,
            "available_years_seen": sorted(self.available_years_seen),
            "output_dir": self.output_dir,
            "images_dir": self.images_dir,
            "record_csv": csv_path,
            "record_xlsx": xlsx_path,
        }
        summary_path = os.path.join(self.output_dir, "summary.json")
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        summary["summary_json"] = summary_path
        return summary
