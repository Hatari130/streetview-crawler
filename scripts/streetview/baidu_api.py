"""Baidu Street View HTTP client (no API key required)."""
from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DEFAULT_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36",
]


class BaiduStreetViewAPI:
    """Thread-safe client for Baidu Panorama endpoints (https://mapsv0.bdimg.com/)."""

    BASE_URL = "https://mapsv0.bdimg.com/"

    def __init__(self, timeout: int = 15, retry_times: int = 3, retry_delay: float = 0.8):
        self.timeout = timeout
        self.retry_times = retry_times
        self.retry_delay = retry_delay
        self._local = threading.local()
        self._ua_index = 0
        self._ua_lock = threading.Lock()

    def _get_session(self) -> requests.Session:
        session = getattr(self._local, "session", None)
        if session is None:
            session = requests.Session()
            retry = Retry(
                total=self.retry_times,
                backoff_factor=self.retry_delay,
                status_forcelist=[429, 500, 502, 503, 504],
                allowed_methods=["GET"],
            )
            adapter = HTTPAdapter(max_retries=retry, pool_connections=16, pool_maxsize=16)
            session.mount("http://", adapter)
            session.mount("https://", adapter)
            self._local.session = session
        return session

    def _headers(self) -> Dict[str, str]:
        with self._ua_lock:
            ua = DEFAULT_USER_AGENTS[self._ua_index % len(DEFAULT_USER_AGENTS)]
            self._ua_index += 1
        return {
            "User-Agent": ua,
            "Accept": "application/json,image/webp,image/*,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": "https://map.baidu.com/",
        }

    def _get(self, params: Dict[str, Any]) -> Optional[requests.Response]:
        try:
            resp = self._get_session().get(
                self.BASE_URL,
                params=params,
                headers=self._headers(),
                timeout=self.timeout,
            )
            return resp if resp.status_code == 200 else None
        except requests.RequestException:
            return None

    def get_panoid_by_coord(self, bd_x: float, bd_y: float) -> Optional[str]:
        """Look up the nearest panorama ID from Baidu Mercator coordinates."""
        resp = self._get({"qt": "qsdata", "x": bd_x, "y": bd_y})
        if not resp:
            return None
        try:
            payload = resp.json()
        except ValueError:
            return None
        content = payload.get("content")
        if isinstance(content, dict):
            return content.get("id")
        return None

    def get_metadata(self, panoid: str, year: Optional[int] = None) -> Optional[Dict[str, Any]]:
        """Fetch panorama metadata and optionally select a specific historical year."""
        resp = self._get({"qt": "sdata", "sid": panoid, "pc": 1})
        if not resp:
            return None
        try:
            payload = resp.json()
        except ValueError:
            return None

        contents = payload.get("content")
        if not isinstance(contents, list) or not contents:
            return None
        info = contents[0]
        if not isinstance(info, dict):
            return None

        road_name = info.get("Rname") or ""
        timeline_raw = info.get("TimeLine") or []
        timeline: List[Dict[str, str]] = []
        available_years: List[str] = []
        for item in timeline_raw:
            if not isinstance(item, dict):
                continue
            y = str(item.get("Year") or "").strip()
            tl_id = item.get("ID")
            tl_date = str(item.get("TimeLine") or y)
            if y and tl_id:
                timeline.append({"year": y, "date": tl_date, "id": tl_id})
                if y not in available_years:
                    available_years.append(y)

        if year is None:
            latest_date = str(info.get("Date") or "")
            if not available_years and len(latest_date) >= 4:
                available_years.append(latest_date[:4])
            return {
                "id": info.get("ID") or panoid,
                "date": latest_date,
                "name": road_name,
                "available_years": sorted(available_years),
                "timeline": timeline,
            }

        target_year = str(year)
        # Prefer the latest capture within the requested year
        matches = [t for t in timeline if t["year"] == target_year]
        if matches:
            chosen = sorted(matches, key=lambda t: t["date"])[-1]
            return {
                "id": chosen["id"],
                "date": chosen["date"],
                "name": road_name,
                "available_years": sorted(available_years),
                "timeline": timeline,
            }

        # Fallback: check if top-level Date matches requested year
        top_date = str(info.get("Date") or "")
        if top_date.startswith(target_year):
            return {
                "id": info.get("ID") or panoid,
                "date": top_date,
                "name": road_name,
                "available_years": sorted(available_years),
                "timeline": timeline,
            }
        return None

    def get_image(
        self,
        panoid: str,
        heading: int = 0,
        pitch: int = 0,
        fov: int = 90,
        width: int = 1024,
        height: int = 1024,
    ) -> Optional[bytes]:
        """Download a street view perspective image as bytes."""
        params = {
            "qt": "pr3d",
            "fovy": fov,
            "quality": 100,
            "panoid": panoid,
            "heading": heading % 360,
            "pitch": pitch,
            "width": width,
            "height": height,
        }
        resp = self._get(params)
        if resp and resp.headers.get("Content-Type", "").startswith("image/") and len(resp.content) > 1000:
            return resp.content
        return None
