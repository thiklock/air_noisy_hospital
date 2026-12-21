"""Daily statistics for the side panel: flights detected, flights that were audible, loudest, time disturbed.

The server is stateless (Cloud Run scales to zero), so each day's tally lives in a small JSON object:
a file locally, or a Cloud Storage object in production (REST + metadata-server token, no client library).
Updates are compare-and-swap on the object generation, so two instances cannot overwrite each other.
"""
from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

MAX_AIRCRAFT = 3000      # bound the size of one day's object
TZ_OFFSET_H = -3         # Florianopolis, no daylight saving


def day_and_hour(now: float, offset_h: float = TZ_OFFSET_H) -> tuple[str, int]:
    d = datetime.fromtimestamp(now, timezone(timedelta(hours=offset_h)))
    return d.strftime("%Y-%m-%d"), d.hour


def empty(day: str, radius_km: float, audible_dba: float, disturb_km: float | None = None) -> dict:
    return {"day": day, "radius_km": radius_km, "disturb_km": disturb_km, "audible_dba": audible_dba, "aircraft": {},
            "disturbed_s": 0.0, "hours_s": [0.0] * 24, "last_ts": None, "was_disturbed": False}


def record(st: dict, rows, now: float, offset_h: float = TZ_OFFSET_H) -> dict:
    """Fold one sample (the analysed aircraft list) into the day's tally."""
    disturbed_now = False
    for p, _lvl, _sev in rows:
        ac = p.ac
        a = st["aircraft"].get(ac.icao)
        if a is None:
            if len(st["aircraft"]) >= MAX_AIRCRAFT:
                continue
            a = st["aircraft"][ac.icao] = {"flight": ac.callsign, "type": ac.type_code, "max_dba": 0.0,
                                           "min_dist_m": round(p.dist_now_m), "disturbed": False}
        a["max_dba"] = max(a["max_dba"], round(p.now_dba, 1))
        a["min_dist_m"] = min(a["min_dist_m"], round(p.dist_now_m))
        if p.hearing:
            a["disturbed"] = True
            a["max_dba_heard"] = max(a.get("max_dba_heard", 0.0), round(p.now_dba, 1))
            disturbed_now = True
    # Trapezoid over the gap since the previous sample: half credit at each end of a disturbed sample.
    if st["last_ts"] is not None:
        dt = min(max(now - st["last_ts"], 0.0), 150.0)
        share = (0.5 if st["was_disturbed"] else 0.0) + (0.5 if disturbed_now else 0.0)
        if dt and share:
            st["disturbed_s"] += dt * share
            st["hours_s"][day_and_hour(now, offset_h)[1]] += dt * share
    st["last_ts"], st["was_disturbed"] = now, disturbed_now
    return st


def summary(st: dict | None, day: str, radius_km: float, audible_dba: float) -> dict:
    st = st or empty(day, radius_km, audible_dba)
    hit = {k: v for k, v in st["aircraft"].items() if v.get("disturbed")}
    top = max(hit.items(), key=lambda kv: kv[1].get("max_dba_heard", 0), default=(None, None))[1]
    return {"day": st["day"], "radius_km": st["radius_km"], "audible_dba": st["audible_dba"],
            "detected": len(st["aircraft"]), "disturbed": len(hit),
            "max_dba": top.get("max_dba_heard") if top else None, "max_flight": top.get("flight") if top else None,
            "disturbed_min": round(st["disturbed_s"] / 60, 1),
            "hours_min": [round(s / 60, 1) for s in st["hours_s"]]}


class FileStore:
    def __init__(self, folder: str):
        self.dir, self.lock = Path(folder), threading.Lock()

    def _p(self, day):
        return self.dir / f"stats-{day}.json"

    def read(self, day):
        try:
            return json.loads(self._p(day).read_text())
        except (OSError, ValueError):
            return None

    def update(self, day, fn):
        with self.lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            st = fn(self.read(day))
            self._p(day).write_text(json.dumps(st))
            return st


def _token() -> str:
    req = urllib.request.Request(
        "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
        headers={"Metadata-Flavor": "Google"})
    return json.loads(urllib.request.urlopen(req, timeout=5).read())["access_token"]


class GcsStore:
    def __init__(self, bucket: str):
        self.bucket = bucket

    def _name(self, day):
        return f"flightnoise/stats-{day}.json"

    def _get(self, day):
        url = (f"https://storage.googleapis.com/storage/v1/b/{self.bucket}/o/"
               f"{urllib.parse.quote(self._name(day), safe='')}?alt=media")
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": "Bearer " + _token()}), timeout=10)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None, 0
            raise
        return json.loads(r.read()), int(r.headers.get("x-goog-generation", "0"))

    def read(self, day):
        return self._get(day)[0]

    def update(self, day, fn, attempts=4):
        for _ in range(attempts):
            cur, gen = self._get(day)
            st = fn(cur)
            url = (f"https://storage.googleapis.com/upload/storage/v1/b/{self.bucket}/o?uploadType=media"
                   f"&name={urllib.parse.quote(self._name(day), safe='')}&ifGenerationMatch={gen}")
            req = urllib.request.Request(url, data=json.dumps(st).encode(), method="POST", headers={
                "Authorization": "Bearer " + _token(), "Content-Type": "application/json"})
            try:
                urllib.request.urlopen(req, timeout=10).read()
                return st
            except urllib.error.HTTPError as e:
                if e.code != 412:      # 412 = another instance wrote first; re-read and retry
                    raise
        raise RuntimeError("stats update kept conflicting")


def make_store(demo: bool):
    if os.environ.get("STATS_STORE") == "gcs":
        return GcsStore(os.environ["STATS_BUCKET"])
    return FileStore("stats.demo" if demo else "stats")
