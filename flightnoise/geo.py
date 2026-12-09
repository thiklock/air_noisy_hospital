"""Geometry: local ENU frame around home and closest-point-of-approach (CPA)."""
from __future__ import annotations

import math
from dataclasses import dataclass

R_EARTH = 6_371_000.0
FT = 0.3048
KT = 0.514444


@dataclass
class Aircraft:
    icao: str
    callsign: str
    lat: float
    lon: float
    alt_m: float          # above sea level
    speed_ms: float       # ground speed
    track_deg: float      # true course, 0 = north
    vrate_ms: float = 0.0
    category: str = ""    # ADS-B emitter category, e.g. "A3"
    type_code: str = ""   # ICAO type, e.g. "A320"
    on_ground: bool = False


def to_enu(lat: float, lon: float, lat0: float, lon0: float) -> tuple[float, float]:
    """Equirectangular approximation; accurate to <1 m within ~50 km."""
    x = math.radians(lon - lon0) * R_EARTH * math.cos(math.radians(lat0))
    y = math.radians(lat - lat0) * R_EARTH
    return x, y


def bearing_deg(x: float, y: float) -> float:
    return (math.degrees(math.atan2(x, y)) + 360) % 360


@dataclass
class Pass:
    """Predicted pass of one aircraft relative to home (straight-line extrapolation)."""
    ac: Aircraft
    dist_now_m: float         # slant distance now
    cpa_m: float              # slant distance at closest approach
    t_cpa_s: float            # seconds until CPA (0 if already receding)
    alt_agl_cpa_m: float      # height above home at CPA
    ground_cpa_m: float       # horizontal distance at CPA
    bearing_now: float        # compass bearing from home to aircraft


def predict_pass(ac: Aircraft, lat0: float, lon0: float, home_alt_m: float,
                 horizon_s: float = 600.0) -> Pass:
    x, y = to_enu(ac.lat, ac.lon, lat0, lon0)
    z = ac.alt_m - home_alt_m
    th = math.radians(ac.track_deg)
    vx, vy, vz = ac.speed_ms * math.sin(th), ac.speed_ms * math.cos(th), ac.vrate_ms
    v2 = vx * vx + vy * vy + vz * vz
    if v2 < 1e-6:
        t = 0.0
    else:
        t = -(x * vx + y * vy + z * vz) / v2
        t = max(0.0, min(horizon_s, t))
    cx, cy, cz = x + vx * t, y + vy * t, z + vz * t
    # Never extrapolate through the ground.
    cz = max(cz, 0.0)
    return Pass(
        ac=ac,
        dist_now_m=math.sqrt(x * x + y * y + z * z),
        cpa_m=math.sqrt(cx * cx + cy * cy + cz * cz),
        t_cpa_s=t,
        alt_agl_cpa_m=cz,
        ground_cpa_m=math.hypot(cx, cy),
        bearing_now=bearing_deg(x, y),
    )
