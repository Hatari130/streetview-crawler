"""Local coordinate converter: WGS84 / GCJ02 / BD09 -> BD09MC (Baidu Mercator).

Zero external API keys required. Based on standard Mars/Baidu offset formulas
and Baidu's piecewise polynomial LL2MC projection matrix.
"""
from __future__ import annotations

import math
from typing import Optional, Tuple


class CoordinateConverter:
    """Pure-Python local coordinate converter."""

    PI = 3.1415926535897932384626
    AXIS = 6378245.0
    EE = 0.00669342162296594323
    X_PI = 3.14159265358979324 * 3000.0 / 180.0

    LLBAND = [75, 60, 45, 30, 15, 0]
    LL2MC = [
        [
            -0.0015702102444, 111320.7020616939, 1704480524535203,
            -10338987376042340, 26112667856603880, -35149669176653700,
            26595700718403920, -10725012454188240, 1800819912950474, 82.5,
        ],
        [
            0.0008277824516172526, 111320.7020463578, 647795574.6671607,
            -4082003173.641316, 10774905663.51142, -15171875531.51559,
            12053065338.62167, -5124939663.577472, 913311935.9512032, 67.5,
        ],
        [
            0.00337398766765, 111320.7020202162, 4481351.045890365,
            -23393751.19931662, 79682215.47186455, -115964993.2797253,
            97236711.15602145, -43661946.33752821, 8477230.501135234, 52.5,
        ],
        [
            0.00220636496208, 111320.7020209128, 51751.86112841131,
            3796837.749470245, 992013.7397791013, -1221952.21711287,
            1340652.697009075, -620943.6990984312, 144416.9293806241, 37.5,
        ],
        [
            -0.0003441963504368392, 111320.7020576856, 278.2353980772752,
            2485758.6900354393, 6070.750963243378, 54821.18345352118,
            9540.606633304236, -2710.55326746645, 1405.483844121726, 22.5,
        ],
        [
            -0.0003218135878613132, 111320.7020701615, 0.0036938343128948,
            228235.47444223555, 799.4164660580113, 57.91163052261706,
            11.99583609560176, 0.4527239216103158, 0.002276987264243687, 7.5,
        ],
    ]

    def to_bd09mc(
        self, lng: float, lat: float, crs: str = "wgs84"
    ) -> Optional[Tuple[float, float]]:
        """Convert coordinates from wgs84, gcj02, or bd09 to BD09MC."""
        crs_norm = (crs or "wgs84").strip().lower()
        if crs_norm in ("wgs84", "epsg:4326", "4326"):
            return self.wgs84_to_bd09mc(lng, lat)
        if crs_norm in ("gcj02", "mars", "amap", "gaode"):
            return self.gcj02_to_bd09mc(lng, lat)
        if crs_norm in ("bd09", "bd09ll", "baidu"):
            return self.bd09_to_bd09mc(lng, lat)
        raise ValueError(f"Unsupported CRS: {crs}. Expected wgs84, gcj02, or bd09.")

    def to_wgs84(self, lng: float, lat: float, crs: str = "wgs84") -> Tuple[float, float]:
        """Normalize input coordinates to WGS84 for standardized output metadata."""
        crs_norm = (crs or "wgs84").strip().lower()
        if crs_norm in ("wgs84", "epsg:4326", "4326"):
            return lng, lat
        if crs_norm in ("gcj02", "mars", "amap", "gaode"):
            return self.gcj02_to_wgs84(lng, lat)
        if crs_norm in ("bd09", "bd09ll", "baidu"):
            gcj_lng, gcj_lat = self.bd09_to_gcj02(lng, lat)
            return self.gcj02_to_wgs84(gcj_lng, gcj_lat)
        raise ValueError(f"Unsupported CRS: {crs}")

    def wgs84_to_bd09mc(self, lng: float, lat: float) -> Optional[Tuple[float, float]]:
        """Convert WGS84 (lng, lat) to Baidu Mercator (bd_x, bd_y)."""
        try:
            gcj_lng, gcj_lat = self.wgs84_to_gcj02(lng, lat)
            bd_lng, bd_lat = self.gcj02_to_bd09(gcj_lng, gcj_lat)
            return self.bd09_to_bd09mc(bd_lng, bd_lat)
        except Exception:
            return None

    def gcj02_to_bd09mc(self, lng: float, lat: float) -> Optional[Tuple[float, float]]:
        """Convert GCJ02 (lng, lat) to Baidu Mercator (bd_x, bd_y)."""
        try:
            bd_lng, bd_lat = self.gcj02_to_bd09(lng, lat)
            return self.bd09_to_bd09mc(bd_lng, bd_lat)
        except Exception:
            return None

    def bd09_to_bd09mc(self, lng: float, lat: float) -> Tuple[float, float]:
        """Convert BD09 (lng, lat) to Baidu Mercator (bd_x, bd_y)."""
        x = self._get_loop(lng, -180.0, 180.0)
        y = self._get_range(lat, -74.0, 74.0)

        row = None
        for i, band in enumerate(self.LLBAND):
            if y >= band:
                row = self.LL2MC[i]
                break
        if row is None:
            for i in range(len(self.LLBAND) - 1, -1, -1):
                if y <= -self.LLBAND[i]:
                    row = self.LL2MC[i]
                    break
        if row is None:
            row = self.LL2MC[-1]

        t = row[0] + row[1] * abs(x)
        cb = abs(y) / row[9]
        ce = (
            row[2]
            + row[3] * cb
            + row[4] * cb * cb
            + row[5] * (cb ** 3)
            + row[6] * (cb ** 4)
            + row[7] * (cb ** 5)
            + row[8] * (cb ** 6)
        )
        if x < 0:
            t = -t
        if y < 0:
            ce = -ce
        return t, ce

    def wgs84_to_gcj02(self, lng: float, lat: float) -> Tuple[float, float]:
        if self._out_of_china(lng, lat):
            return lng, lat
        d_lat = self._transform_lat(lng - 105.0, lat - 35.0)
        d_lng = self._transform_lng(lng - 105.0, lat - 35.0)
        rad_lat = lat / 180.0 * self.PI
        magic = math.sin(rad_lat)
        magic = 1 - self.EE * magic * magic
        sqrt_magic = math.sqrt(magic)
        d_lat = (d_lat * 180.0) / ((self.AXIS * (1 - self.EE)) / (magic * sqrt_magic) * self.PI)
        d_lng = (d_lng * 180.0) / (self.AXIS / sqrt_magic * math.cos(rad_lat) * self.PI)
        return lng + d_lng, lat + d_lat

    def gcj02_to_wgs84(self, lng: float, lat: float) -> Tuple[float, float]:
        if self._out_of_china(lng, lat):
            return lng, lat
        g_lng, g_lat = self.wgs84_to_gcj02(lng, lat)
        return lng * 2 - g_lng, lat * 2 - g_lat

    def gcj02_to_bd09(self, lng: float, lat: float) -> Tuple[float, float]:
        z = math.sqrt(lng * lng + lat * lat) + 0.00002 * math.sin(lat * self.X_PI)
        theta = math.atan2(lat, lng) + 0.000003 * math.cos(lng * self.X_PI)
        bd_lng = z * math.cos(theta) + 0.0065
        bd_lat = z * math.sin(theta) + 0.006
        return bd_lng, bd_lat

    def bd09_to_gcj02(self, bd_lng: float, bd_lat: float) -> Tuple[float, float]:
        x = bd_lng - 0.0065
        y = bd_lat - 0.006
        z = math.sqrt(x * x + y * y) - 0.00002 * math.sin(y * self.X_PI)
        theta = math.atan2(y, x) - 0.000003 * math.cos(x * self.X_PI)
        return z * math.cos(theta), z * math.sin(theta)

    @staticmethod
    def _get_range(cc: float, cb: float, ct: float) -> float:
        return min(max(cc, cb), ct)

    @staticmethod
    def _get_loop(cc: float, cb: float, ct: float) -> float:
        span = ct - cb
        while cc > ct:
            cc -= span
        while cc < cb:
            cc += span
        return cc

    def _transform_lat(self, lng: float, lat: float) -> float:
        ret = -100.0 + 2.0 * lng + 3.0 * lat + 0.2 * lat * lat + 0.1 * lng * lng + 0.2 * math.sqrt(abs(lng))
        ret += (20.0 * math.sin(6.0 * lng * self.PI) + 20.0 * math.sin(2.0 * lng * self.PI)) * 2.0 / 3.0
        ret += (20.0 * math.sin(lat * self.PI) + 40.0 * math.sin(lat / 3.0 * self.PI)) * 2.0 / 3.0
        ret += (160.0 * math.sin(lat / 12.0 * self.PI) + 320 * math.sin(lat * self.PI / 30.0)) * 2.0 / 3.0
        return ret

    def _transform_lng(self, lng: float, lat: float) -> float:
        ret = 300.0 + lng + 2.0 * lat + 0.1 * lng * lng + 0.1 * lng * lat + 0.1 * math.sqrt(abs(lng))
        ret += (20.0 * math.sin(6.0 * lng * self.PI) + 20.0 * math.sin(2.0 * lng * self.PI)) * 2.0 / 3.0
        ret += (20.0 * math.sin(lng * self.PI) + 40.0 * math.sin(lng / 3.0 * self.PI)) * 2.0 / 3.0
        ret += (150.0 * math.sin(lng / 12.0 * self.PI) + 300.0 * math.sin(lng / 30.0 * self.PI)) * 2.0 / 3.0
        return ret

    @staticmethod
    def _out_of_china(lng: float, lat: float) -> bool:
        return lng < 72.004 or lng > 137.8347 or lat < 0.8293 or lat > 55.8271
