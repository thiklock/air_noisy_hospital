"""Live ADS-B sources and a synthetic demo source. stdlib only."""
from __future__ import annotations

import json
import math
import re
import urllib.request

from .geo import FT, KT, Aircraft

UA = "flightnoise/0.1"
NM = 1852.0


def _get_json(url: str, timeout: float = 10.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


_HEX = re.compile(r"^[0-9a-fA-F]{6}$")


def _clean(value, bad: str, n: int) -> str:
    return re.sub(bad, "", str(value or ""))[:n]


def _num(value, lo: float, hi: float, default: float = 0.0) -> float:
    v = float(value if value is not None else default)
    if not math.isfinite(v):
        raise ValueError("non-finite")
    return min(max(v, lo), hi)


def parse_readsb(payload: dict) -> list[Aircraft]:
    """Parse readsb-style v2 JSON (adsb.fi, adsb.lol, airplanes.live share this shape).

    Everything in this feed is attacker-controllable (anyone can transmit ADS-B), so every field is
    validated: identifiers are restricted to safe characters, numbers are range-checked, and one bad
    record is skipped instead of breaking the whole feed.
    """
    out = []
    for a in payload.get("ac") or payload.get("aircraft") or []:
        try:
            icao = str(a.get("hex", ""))
            if not _HEX.match(icao) or a.get("lat") is None or a.get("lon") is None:
                continue
            alt = a.get("alt_geom", a.get("alt_baro"))
            on_ground = alt == "ground"
            alt_m = 0.0 if on_ground or alt is None else _num(alt, -500, 30_000 / FT) * FT
            rate = a.get("geom_rate", a.get("baro_rate", 0)) or 0
            out.append(Aircraft(
                icao=icao.lower(),
                callsign=_clean(a.get("flight"), r"[^A-Za-z0-9 -]", 8).strip().upper(),
                lat=_num(a["lat"], -90, 90), lon=_num(a["lon"], -180, 180),
                alt_m=alt_m,
                speed_ms=_num(a.get("gs"), 0, 1500) * KT,
                track_deg=_num(a.get("track"), 0, 360) % 360,
                vrate_ms=_num(rate, -30_000, 30_000) * FT / 60.0,
                category=_clean(a.get("category"), r"[^A-Za-z0-9]", 2).upper(),
                type_code=_clean(a.get("t"), r"[^A-Za-z0-9]", 4).upper(),
                on_ground=on_ground,
            ))
        except (TypeError, ValueError, AttributeError):
            continue  # malformed or hostile record
    return out


def fetch_adsblol(lat: float, lon: float, radius_km: float) -> list[Aircraft]:
    nm = min(250, max(1, math.ceil(radius_km * 1000 / NM)))
    return parse_readsb(_get_json(f"https://api.adsb.lol/v2/point/{lat:.4f}/{lon:.4f}/{nm}"))


def fetch_airplaneslive(lat: float, lon: float, radius_km: float) -> list[Aircraft]:
    nm = min(250, max(1, math.ceil(radius_km * 1000 / NM)))
    return parse_readsb(_get_json(f"https://api.airplanes.live/v2/point/{lat:.4f}/{lon:.4f}/{nm}"))


def fetch_adsbfi(lat: float, lon: float, radius_km: float) -> list[Aircraft]:
    nm = min(250, max(1, math.ceil(radius_km * 1000 / NM)))
    return parse_readsb(_get_json(f"https://opendata.adsb.fi/api/v2/lat/{lat:.4f}/lon/{lon:.4f}/dist/{nm}"))


SOURCES = {"adsbfi": fetch_adsbfi, "adsblol": fetch_adsblol, "airplaneslive": fetch_airplaneslive}


def demo(lat: float, lon: float, radius_km: float = 0, t: float = 0.0) -> list[Aircraft]:
    """Synthetic traffic near (lat, lon) so the pipeline can be exercised offline."""
    m_deg = 111_320.0
    def at(dx_m: float, dy_m: float):
        return lat + dy_m / m_deg, lon + dx_m / (m_deg * math.cos(math.radians(lat)))
    specs = [
        # icao, call, type, cat, dx, dy, alt_ft, kt, track, vrate_fpm
        ("DEMO01", "TAM3040", "A320", "A3", -9000, -300, 2400, 150, 90, -700),   # low approach, passes close
        ("DEMO02", "GLO1234", "B738", "A3", 6000, 8000, 11000, 400, 200, 0),     # high cruise, offset
        ("DEMO03", "N123HX", "R44", "A7", 800, -4000, 700, 80, 0, 0),            # helicopter low
        ("DEMO04", "UAE773", "B77W", "A5", 0, 15000, 5200, 230, 180, -900),      # heavy inbound over home
    ]
    out = []
    for icao, call, typ, cat, dx, dy, alt_ft, kt, trk, vr in specs:
        th = math.radians(trk)
        sp = kt * KT
        x, y = dx + sp * math.sin(th) * t, dy + sp * math.cos(th) * t
        la, lo = at(x, y)
        out.append(Aircraft(icao, call, la, lo, max(0, alt_ft * FT + vr * FT / 60 * t), sp, trk,
                            vr * FT / 60, cat, typ))
    return out
