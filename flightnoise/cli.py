"""CLI: python -m flightnoise [check|watch] [--demo] [--config PATH]"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
import tomllib
from datetime import datetime
from pathlib import Path

from . import sources
from .geo import Pass, predict_pass, to_enu
from .airlines import airline_for
from .noise import classify, level_dba, severity

DEFAULTS = {
    "home": {"lat": None, "lon": None, "alt_m": 0.0},
    "source": {"name": "adsbfi", "radius_km": 25},
    "alert": {
        "horizon_s": 600,          # only consider passes within the next N seconds
        "noticeable_dba": 55.0,    # outdoor level thresholds
        "loud_dba": 70.0,
        "min_alt_m": 30,
        "disturb_radius_km": 12.5,  # an aircraft only counts as disturbing while it is inside this distance (map and list use source.radius_km)
        "audible_dba": 50.0,       # outdoor level now at which you can hear it ("in contact")           # ignore things on the ground
        "notify": True,
        "poll_s": 15,
    },
    "log": {"path": "flights.jsonl"},
    "ui": {"map": True},          # draw real map tiles under the radar (tile servers see the area you view)
    "levels": {},                  # per-class dBA@300m overrides, e.g. heavy = 104
}


def load_config(path: Path | None) -> dict:
    cfg = {k: dict(v) for k, v in DEFAULTS.items()}
    if path and path.exists():
        with path.open("rb") as f:
            user = tomllib.load(f)
        for k, v in user.items():
            cfg.setdefault(k, {}).update(v)
    return cfg


def analyse(aircraft, cfg) -> list[tuple[Pass, float, str]]:
    h, a = cfg["home"], cfg["alert"]
    rows = []
    for ac in aircraft:
        if ac.on_ground or ac.alt_m < a["min_alt_m"]:
            continue
        p = predict_pass(ac, h["lat"], h["lon"], h["alt_m"], a["horizon_s"])
        if p.cpa_m > cfg["source"]["radius_km"] * 1000:
            continue
        lvl = level_dba(ac, p.cpa_m, cfg["levels"])
        sev = severity(lvl, 0, (a["noticeable_dba"], a["loud_dba"]))
        p.now_dba = level_dba(ac, p.dist_now_m, cfg["levels"])
        p.hearing = p.now_dba >= a["audible_dba"] and p.dist_now_m <= a["disturb_radius_km"] * 1000
        p.x, p.y = to_enu(ac.lat, ac.lon, h["lat"], h["lon"])
        th = math.radians(ac.track_deg)
        p.cx = p.x + ac.speed_ms * math.sin(th) * p.t_cpa_s
        p.cy = p.y + ac.speed_ms * math.cos(th) * p.t_cpa_s
        rows.append((p, lvl, sev))
    rows.sort(key=lambda r: r[0].cpa_m)  # closest pass first
    return rows


COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def fmt_table(rows) -> str:
    if not rows:
        return "No aircraft on a pass within range."
    head = f"{'flight':<9}{'airline':<22}{'type':<6}{'class':<11}{'from':<5}{'now km':>7}{'CPA m':>8}{'in s':>6}{'AGL m':>7}{'dBA':>6}  level"
    lines = [head, "-" * len(head)]
    for p, lvl, sev in rows:
        ac = p.ac
        brg = COMPASS[round(p.bearing_now / 45) % 8]
        mark = "\033[1;5;31m>> HEARING NOW\033[0m " if p.hearing else {"loud": "!!", "noticeable": "! ", "quiet": "  "}[sev]
        lines.append(
            f"{(ac.callsign or ac.icao):<9}{airline_for(ac.callsign)[:21]:<22}{ac.type_code:<6}{classify(ac):<11}{brg:<5}"
            f"{p.dist_now_m/1000:>7.1f}{p.cpa_m:>8.0f}{p.t_cpa_s:>6.0f}{p.alt_agl_cpa_m:>7.0f}{lvl:>6.0f}  {mark}{sev}"
        )
    return "\n".join(lines)


def build_report(cfg, demo: bool, t0: float, note: str = "", heard: bool = True, icao: str | None = None) -> dict:
    """A user report: 'I heard this one' (heard=True) or 'I could NOT hear this one' (heard=False).
    Attaches the chosen aircraft (by icao) or else the one nearest to home right now."""
    rows = analyse(fetch(cfg, demo, t0), cfg)
    if icao:
        nearest = next((r for r in rows if r[0].ac.icao.lower() == icao), None)
    else:
        nearest = min(rows, key=lambda r: r[0].dist_now_m, default=None)
    rec = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "noisy": heard, "heard": heard, "source": "user",
           "note": note, "aircraft": None}
    if nearest:
        p, lvl, sev = nearest
        rec["aircraft"] = {
            "icao": p.ac.icao, "flight": p.ac.callsign, "airline": airline_for(p.ac.callsign),
            "type": p.ac.type_code, "dist_now_m": round(p.dist_now_m), "alt_m": round(p.ac.alt_m),
            "est_now_dba": round(p.now_dba, 1), "est_cpa_dba": round(lvl, 1),
        }
    return rec


def mark_noisy(cfg, demo: bool, t0: float, note: str = "") -> dict:
    rec = build_report(cfg, demo, t0, note)
    path = Path("reports.demo.jsonl" if demo else "reports.jsonl")
    with path.open("a") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def notify(title: str, body: str) -> None:
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-u", "critical", title, body], check=False)


def log_event(path: Path, p: Pass, lvl: float, sev: str) -> None:
    rec = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "icao": p.ac.icao, "flight": p.ac.callsign, "airline": airline_for(p.ac.callsign), "type": p.ac.type_code,
        "class": classify(p.ac), "cpa_m": round(p.cpa_m), "t_cpa_s": round(p.t_cpa_s),
        "agl_m": round(p.alt_agl_cpa_m), "dba": round(lvl, 1), "severity": sev,
    }
    with path.open("a") as f:
        f.write(json.dumps(rec) + "\n")


def fetch(cfg, demo: bool, t0: float):
    h = cfg["home"]
    if demo:
        return sources.demo(h["lat"], h["lon"], t=time.time() - t0)
    return sources.SOURCES[cfg["source"]["name"]](h["lat"], h["lon"], cfg["source"]["radius_km"])


def rows_json(rows) -> list[dict]:
    return [{
        "flight": p.ac.callsign or p.ac.icao, "airline": airline_for(p.ac.callsign),
        "icao": p.ac.icao, "type": p.ac.type_code, "class": classify(p.ac),
        "from": COMPASS[round(p.bearing_now / 45) % 8], "now_km": round(p.dist_now_m / 1000, 1),
        "cpa_m": round(p.cpa_m), "in_s": round(p.t_cpa_s), "agl_m": round(p.alt_agl_cpa_m),
        "dba": round(lvl), "now_dba": round(p.now_dba), "track": round(p.ac.track_deg),
        "x": round(p.x), "y": round(p.y), "cx": round(p.cx), "cy": round(p.cy), "hearing": p.hearing, "severity": sev,
    } for p, lvl, sev in rows]


PAGE = """<!doctype html><html lang=__LANG__><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>__TITLE__</title>
__HEAD__<style>body{font:15px system-ui;margin:2rem;max-width:900px}table{border-collapse:collapse;width:100%}
td,th{padding:.4rem .6rem;text-align:right;border-bottom:1px solid #8884}td:first-child,th:first-child{text-align:left}
tr{cursor:pointer}tr.sel td{outline:2px solid #3b82f6;outline-offset:-2px}
.loud{background:#e5484d33}.noticeable{background:#f5a62333}#t{color:#888}
@keyframes b{50%{background:#fff;color:#000}}@keyframes bs{50%{opacity:.25}}
tr.hearing{background:#e5484d;color:#fff;animation:b .8s step-end infinite}
#ban{display:none;padding:.8rem;margin:1rem 0;font-weight:700;font-size:1.2rem;color:#fff;background:#d00;animation:b .8s step-end infinite}
#map{display:flex;gap:1rem;margin-top:1.5rem;flex-wrap:wrap;align-items:flex-start}
svg{background:#0b1220;border-radius:10px;max-width:100%}.hb{animation:bs .8s step-end infinite}
#dash{background:#0b1220;color:#e6edf7;border-radius:10px;padding:.7rem .9rem;margin:0 0 1rem;font-size:14px;max-width:420px}
#dash summary{font-weight:700;cursor:pointer}#dash .r{display:flex;justify-content:space-between;gap:1rem;padding:.25rem 0;border-bottom:1px solid #ffffff22}
#dash .r b{font-size:1.15rem}#dash small{color:#9fb0c8}#hrs{display:flex;align-items:flex-end;gap:2px;height:36px;margin-top:.5rem}
#hrs i{flex:1;position:relative;height:100%;cursor:default}#hrs i::after{content:'';position:absolute;left:0;right:0;bottom:0;height:var(--h);min-height:2px;background:#2b3a52;border-radius:1px}#hrs i.on::after{background:#e5484d}#hrs i:hover::after{outline:1px solid #fff}
@media(min-width:1200px){#dash{position:fixed;top:1rem;right:1rem;width:250px;margin:0}}
#tb{display:block;overflow-x:auto}@media(max-width:700px){body{margin:1rem}}
#bar{display:flex;gap:.8rem;align-items:center;flex-wrap:wrap;font-size:13px;color:#888;margin-bottom:.4rem}
#bar button{font:inherit;padding:.15rem .6rem;border:1px solid #8886;border-radius:6px;background:none;color:inherit;cursor:pointer}
#bar button[aria-pressed=true]{background:#3b82f6;color:#fff;border-color:#3b82f6}
.g{border-bottom:1px dotted currentColor;cursor:help}
#tip{position:fixed;z-index:50;max-width:min(340px,calc(100vw - 16px));padding:.6rem .75rem;border-radius:8px;background:#0b1220;color:#e6edf7;
 font:13px/1.45 system-ui;box-shadow:0 6px 24px #0008;pointer-events:none;text-align:left;font-weight:400}
#tip[hidden]{display:none}#tip b{display:block;margin-bottom:.25rem;color:#7dd3fc}
#consent{position:fixed;left:50%;bottom:1rem;transform:translateX(-50%);z-index:60;max-width:min(560px,calc(100vw - 24px));
 background:#0b1220;color:#e6edf7;padding:.8rem 1rem;border-radius:10px;box-shadow:0 6px 24px #0008;font-size:13px;line-height:1.45}
#consent[hidden]{display:none}#consent button{font:inherit;margin:.5rem .5rem 0 0;padding:.3rem .9rem;border-radius:6px;border:1px solid #7dd3fc;background:none;color:#e6edf7;cursor:pointer}
#consent #c_yes{background:#3b82f6;border-color:#3b82f6}
__MENU_CSS__#card{min-width:220px;font-size:14px}#card img{width:240px;border-radius:8px;display:block;margin-top:.5rem}__DESIGN__</style>
<body data-d=__D__><div id=tip role=tooltip hidden></div>__MENU__
<div id=consent role=dialog aria-live=polite hidden><span data-k=consent></span><br><button id=c_yes type=button data-k=accept></button><button id=c_no type=button data-k=decline></button></div>
<details id=dash open><summary><span data-k=today></span> <small id=dd></small></summary>
<div class=r><span><span class=g data-g=detected data-k=detected></span><br><small id=dr></small></span><b id=dn>-</b></div>
<div class=r><span><span class=g data-g=disturbed data-k=disturbed></span><br><small id=da></small></span><b id=dx>-</b></div>
<div class=r><span><span class=g data-g=loudest data-k=loudest></span><br><small id=dl></small></span><b id=dm>-</b></div>
<div class=r><span class=g data-g=time data-k=time></span><b id=dh>-</b></div>
<div id=hrs></div><small class=g data-g=hours data-k=hours></small></details>
<div id=bar><span data-k=help></span><span><span data-k=language></span>: <button id=l_en type=button>EN</button> <button id=l_pt type=button>PT-BR</button></span><button id=c_open type=button data-k=cookies hidden></button></div>
<h1 style="font-size:1.5em;margin:.83em 0"><span data-k=title>__TITLE__</span> <small id=t></small></h1><p id=intro data-k=intro style="color:#888;max-width:760px;margin:.2rem 0 1rem">__DESC__</p><div id=ban></div><table id=tb><thead id=th></thead><tbody id=tr></tbody></table>
<div id=marks><button id=mk data-g=heard data-k=hear style="font-size:1rem;padding:.6rem 1rem;margin:.5rem 0"></button>
<button id=mq data-g=quiet data-k=cant style="font-size:1rem;padding:.6rem 1rem;margin:.5rem 0"></button> <span id=mm></span>
<div style="font-size:.8rem;color:#888"><span data-k=marksNote></span> <a href="/history" data-k=history></a></div></div>
<h3 data-k=where></h3>
<div id=map><svg id=sv width=560 height=560 viewBox="0 0 560 560"><g id=tl></g><g id=dy></g></svg><div id=card></div></div>
__ARTICLE__<footer style="margin-top:3rem;padding-top:.8rem;border-top:1px solid #8884;font-size:12px;color:#888;max-width:860px;line-height:1.5">
<details id=law><summary data-k=law></summary>
<p><small>Not legal advice. Summary of public sources; check the official texts before filing.</small></p>
<b>Legislation</b>
<ul>
<li><b>Código Brasileiro de Aeronáutica</b> (<a target=_blank rel="noopener noreferrer" href="https://planalto.gov.br/ccivil_03/LEIS/L7565.htm">Lei 7.565/1986</a>): base aviation law. Aviation is federal, so the city cannot regulate flights, only land use around the airport.</li>
<li><b>RBAC 161 (ANAC)</b>: every public airport needs a registered Noise Zoning Plan (PZR) with 75 and 65 dB contours. Latest found: <a target=_blank rel="noopener noreferrer" href="https://pergamum.anac.gov.br/pergamum/vinculos/RBAC161EMD03.pdf">Emenda 03 (2021)</a>; a <a target=_blank rel="noopener noreferrer" href="https://www.gov.br/anac/pt-br/acesso-a-informacao/participacao-social/consultas-publicas/consultas/2023/07/emenda-rbac-161.pdf">2023 draft amendment</a> exists (status unconfirmed).</li>
<li><b>RBAC 36 (ANAC)</b>: noise limits for the aircraft themselves, <a target=_blank rel="noopener noreferrer" href="https://www.anac.gov.br/assuntos/legislacao/legislacao-1/rbha-e-rbac/rbac/rbac-36/@@display-file/anexo_norma/RBAC36EMD31%20-%20Portugues.pdf">Emenda 31</a>.</li>
<li><b>CONAMA Res. 001/1990</b> and <b>Portaria 1.141/GM5/1987</b>: older noise references (content not confirmed).</li>
</ul>
<b>Who to complain to</b>
<ul>
<li><b>Airport operator</b> (Floripa Airport): must handle every noise complaint; airports above 7,000 movements/year keep a noise management commission (CGRA) with residents. <a target=_blank rel="noopener noreferrer" href="https://floripa-airport.com/assets/zurich-floripa-ptbr/media/content-page/blocks/files/FLN_Apresenta%C3%A7%C3%A3o%20CGRA%2028-11-2023.pdf">FLN CGRA presentation (2023)</a>.</li>
<li><b>ANAC</b>: complaint via its ombudsman on the Fala.BR platform. See ANAC's <a target=_blank rel="noopener noreferrer" href="https://www.gov.br/anac/pt-br/assuntos/regulados/aerodromos/ruido-aeronautico/arquivos/manual_5715255_caderno_de_boas_praticas_ruido_aeronautico_v3.pdf">aircraft noise good-practices guide</a>.</li>
<li><b>DECEA</b>: sets the flight routes, relevant if the issue is where planes fly over you.</li>
</ul>
<p>Tip: include date, time, flight number, airline and estimated dBA. Use the "Mark nearest plane as noisy" button above to build that record.</p>
</details>__ATTACKERS____SWITCH__</footer>
<script>
const HOME=__HOME__;
const I=__I18N__;
let L=HOME.lang||'pt';try{if(location.pathname=='/'&&localStorage.getItem('lang')=='en')location.replace('/en')}catch(e){}
const T=k=>(I.ui[L][k]??I.ui.en[k]??k);
const nf=v=>L=='pt'?String(v).replace('.',','):String(v);
const fill=(s,o)=>String(s).replace(/\{(\w+)\}/g,(m,k)=>(o&&o[k]!==undefined?nf(o[k]):I.lim[k]!==undefined?nf(I.lim[k]):m));
const fromV=v=>I.compass[L][v]||v;
const sevV=v=>I.ui[L][v+'W']||v;
const tip=document.getElementById('tip');
function place(el){const r=el.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;
 tip.style.left=Math.min(Math.max(8,r.left),Math.max(8,innerWidth-w-8))+'px';
 let top=r.bottom+8;if(top+h>innerHeight-8)top=Math.max(8,r.top-h-8);tip.style.top=top+'px'}
function showHour(el){const h=+el.dataset.h,m=+el.dataset.m,p=n=>String(n).padStart(2,'0');
 const b=document.createElement('b');b.textContent=p(h)+':00 – '+p(h)+':59';const d=document.createElement('span');d.textContent=m>0?T('hourDist').replace('%m',m):T('hourQuiet');
 tip.textContent='';tip.append(b,d);tip.hidden=false;place(el)}
function showTip(el){if(el.dataset.h!==undefined)return showHour(el);const g=I.g[el.dataset.g];if(!g)return;const x=g[L];
 const b=document.createElement('b');b.textContent=x.t;const d=document.createElement('span');d.textContent=fill(x.d);
 tip.textContent='';tip.append(b,d);tip.hidden=false;
 const r=el.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;
 tip.style.left=Math.min(Math.max(8,r.left),Math.max(8,innerWidth-w-8))+'px';
 let top=r.bottom+8;if(top+h>innerHeight-8)top=Math.max(8,r.top-h-8);tip.style.top=top+'px'}
const hideTip=()=>{tip.hidden=true};
document.addEventListener('mouseover',e=>{const g=e.target.closest&&e.target.closest('[data-g],[data-h]');g?showTip(g):hideTip()});
document.addEventListener('focusin',e=>{const g=e.target.closest&&e.target.closest('[data-g],[data-h]');g?showTip(g):hideTip()});
document.addEventListener('focusout',hideTip);
document.addEventListener('click',e=>{const g=e.target.closest&&e.target.closest('[data-g],[data-h]');g?showTip(g):hideTip()},true);
document.addEventListener('keydown',e=>{if(e.key=='Escape')hideTip()});
addEventListener('scroll',hideTip,{passive:true});
function apply(){document.documentElement.lang=L=='pt'?'pt-BR':'en';document.title=T('title');
 document.querySelectorAll('[data-k]').forEach(e=>{e.textContent=fill(T(e.dataset.k))});
 document.querySelectorAll('.g').forEach(e=>{e.tabIndex=0});
 l_en.setAttribute('aria-pressed',L=='en');l_pt.setAttribute('aria-pressed',L=='pt');
 const c=['flight','airline','type','class','from','now_km','cpa_m','in_s','agl_m','dba','severity'];
 th.innerHTML='<tr>'+c.map(x=>'<th><span class=g tabindex=0 data-g="'+x+'">'+esc(T('col_'+x))+'</span></th>').join('')+'<th><span class=g tabindex=0 data-g=route>'+esc(T('map'))+'</span></th></tr>'}
function setLang(l){try{localStorage.setItem('lang',l)}catch(e){}if(l!=L){location.href=l=='en'?'/en':'/';return}hideTip();apply();go();stats()}

const esc=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let R=[],sel=null,photo={},lastT=null;
const PL='M0,-12L3,-2L12,3L12,6L3,4L2,10L5,12L5,14L0,13L-5,14L-5,12L-2,10L-3,4L-12,6L-12,3L-3,-2Z';
const col=o=>o.hearing?'#ff3b3b':o.severity=='loud'?'#ff8a3b':o.severity=='noticeable'?'#f5c23b':'#7dd3fc';
function draw(){
 const C=280,S=C-30;let m=3000;
 R.forEach(o=>{m=Math.max(m,Math.hypot(o.x,o.y),Math.hypot(o.cx,o.cy))});
 m=Math.ceil(m*1.1/1000)*1000;const s=S/m;
 let h='',th='';
 if(HOME.map){const la=HOME.lat*Math.PI/180,z=Math.max(8,Math.min(17,Math.round(Math.log2(156543.03*Math.cos(la)*s)))),n=2**z,
  k=156543.03*Math.cos(la)/n*s,px=(HOME.lon+180)/360*256*n,py=(1-Math.log(Math.tan(la)+1/Math.cos(la))/Math.PI)/2*256*n,rr=C/k;
  th+=`<g style="filter:invert(1) hue-rotate(180deg) brightness(.8) contrast(.9)">`;
  for(let tx=Math.floor((px-rr)/256);tx<=Math.floor((px+rr)/256);tx++)for(let ty=Math.floor((py-rr)/256);ty<=Math.floor((py+rr)/256);ty++){
   if(ty<0||ty>=n)continue;
   th+=`<image href="https://tile.openstreetmap.org/${z}/${((tx%n)+n)%n}/${ty}.png" x=${C+(tx*256-px)*k} y=${C+(ty*256-py)*k} width=${256*k+.5} height=${256*k+.5} />`}
  th+=`</g><text x=552 y=554 text-anchor=end fill=#94a3b8 font-size=9>© OpenStreetMap contributors</text>`}
 if(th!==lastT){tl.innerHTML=th;lastT=th}
 for(let i=1;i<=3;i++){const r=S*i/3;h+=`<circle cx=${C} cy=${C} r=${r} fill=none stroke=#334155 stroke-dasharray="3 4"/><text x=${C+4} y=${C-r+12} fill=#64748b font-size=11>${(m*i/3000).toFixed(1)} km</text>`}
 h+=`<line x1=${C} y1=20 x2=${C} y2=540 stroke=#1e293b /><line x1=20 y1=${C} x2=540 y2=${C} stroke=#1e293b />`;
 h+=`<text x=${C-4} y=16 fill=#94a3b8 font-size=12>N</text>`;
 R.forEach(o=>{
  const x=C+o.x*s,y=C-o.y*s,cx=C+o.cx*s,cy=C-o.cy*s,c=col(o),on=sel==o.icao;
  h+=`<line x1=${x} y1=${y} x2=${cx} y2=${cy} stroke=${c} stroke-width=${on?2.5:1.2} stroke-dasharray="6 4" opacity=${on?1:.6} />`;
  h+=`<circle cx=${cx} cy=${cy} r=3 fill=${c} />`;
  h+=`<g class="${o.hearing?'hb':''}" transform="translate(${x},${y}) rotate(${o.track}) scale(${on?1.5:1})"><path d="${PL}" fill=${c} stroke=#0b1220 /></g>`;
  h+=`<text x=${x+14} y=${y-8} fill=#e2e8f0 font-size=12 font-weight=${on?700:400}>${esc(o.flight)} · ${esc(o.airline)}</text>`;
 });
 h+=`<g transform="translate(${C},${C})"><rect x=-11 y=-11 width=22 height=22 rx=4 fill=#fff stroke=#7f1d1d stroke-width=1.5 /><path d="M-2.5,-8 h5 v5.5 h5.5 v5 h-5.5 v5.5 h-5 v-5.5 h-5.5 v-5 h5.5Z" fill=#dc2626 /><text y=26 text-anchor=middle fill=#fca5a5 font-size=12 font-weight=700>HOSPITAL</text></g>`;
 dy.innerHTML=h;
 const o=R.find(o=>o.icao==sel);
 card.innerHTML=o?`<b>${esc(o.flight)}</b> — ${esc(o.airline)}<br><span class=g tabindex=0 data-g=type>${esc(o.type)}</span> · <span class=g tabindex=0 data-g=class>${esc(o.class)}</span><br>${esc(o.now_km)} ${esc(T('kmAway'))} ${esc(fromV(o.from))}<br><span class=g tabindex=0 data-g=cpa_m>${esc(T('closest'))}</span>: ${o.cpa_m} m ${esc(T('in'))} ${o.in_s}s<br><span class=g tabindex=0 data-g=dba>${esc(T('estimated'))}</span> ${o.dba} dBA<div id=ph></div>`:esc(T('click'));
 if(o){if(photo[o.icao]===undefined){photo[o.icao]=null;fetch('https://api.planespotters.net/pub/photos/hex/'+o.icao).then(r=>r.json()).then(d=>{const u=d.photos&&d.photos[0]?d.photos[0].thumbnail_large.src:'';photo[o.icao]=String(u).startsWith('https://t.plnspttrs.net/')?u:'';draw()}).catch(()=>{photo[o.icao]=''})}
  if(photo[o.icao])ph.innerHTML='<img src="'+esc(photo[o.icao])+'" alt="aircraft photo"><small>'+esc(T('photo'))+': planespotters.net</small>'}
}
async function go(){const r=await (await fetch('/api')).json();if(!Array.isArray(r))return;R=r;
 if(!R.find(o=>o.icao==sel))sel=R.length?R[0].icao:null;
 const h=R.filter(o=>o.hearing);
 ban.style.display=h.length?'block':'none';ban.textContent='';if(h.length){const g=document.createElement('span');g.className='g';g.tabIndex=0;g.dataset.g='hearing';g.textContent=T('hearingNow');ban.append(g,' '+h.map(o=>o.airline+' '+o.flight+' ('+o.now_dba+' dBA)').join(', '))}
 const c=['flight','airline','type','class','from','now_km','cpa_m','in_s','agl_m','dba','severity'];
 tr.innerHTML=(R.length?R.map(o=>'<tr data-i="'+esc(o.icao)+'" class="'+esc(o.hearing?'hearing':o.severity)+(o.icao==sel?' sel':'')+'">'+c.map(x=>'<td>'+esc(x=='from'?fromV(o[x]):x=='severity'?sevV(o[x]):o[x])+'</td>').join('')+'<td><a target=_blank rel="noopener noreferrer" href="https://globe.adsb.fi/?icao='+encodeURIComponent(o.icao)+'">'+esc(T('route'))+'</a></td></tr>').join(''):'<tr><td colspan=12>'+esc(T('none'))+'</td></tr>');
 t.textContent=new Date().toLocaleTimeString(L=='pt'?'pt-BR':undefined);draw()}
const mark=async heard=>{const r=await (await fetch('/mark',{method:'POST',headers:{'X-Mark':'1','X-Heard':heard?'1':'0','X-Icao':sel||''}})).json();mm.textContent=r.aircraft?T('saved')+' ('+(heard?T('heardWord'):T('couldNot'))+'): '+r.aircraft.airline+' '+r.aircraft.flight+' ('+r.aircraft.dist_now_m+' '+T('away')+')':(r.error?T('error')+': '+r.error:T('noAc'))};
if(!HOME.readonly){mk.onclick=()=>mark(true);mq.onclick=()=>mark(false)}
l_en.onclick=()=>setLang('en');l_pt.onclick=()=>setLang('pt');apply();
function loadGA(){if(!HOME.ga||window.__ga)return;window.__ga=1;window['ga-disable-'+HOME.ga]=false;window.dataLayer=window.dataLayer||[];window.gtag=function(){dataLayer.push(arguments)};
 gtag('js',new Date());gtag('config',HOME.ga,{anonymize_ip:true,allow_google_signals:false,allow_ad_personalization_signals:false});
 const s=document.createElement('script');s.async=true;const n=document.querySelector('script[nonce]');if(n)s.nonce=n.nonce;
 s.src='https://www.googletagmanager.com/gtag/js?id='+encodeURIComponent(HOME.ga);document.head.appendChild(s)}
let ch=null;try{ch=localStorage.getItem('ga')}catch(e){}
const askGA=()=>{consent.hidden=false};
if(HOME.ga){c_open.hidden=false;ch=='yes'?loadGA():ch=='no'?0:askGA()}
c_yes.onclick=()=>{try{localStorage.setItem('ga','yes')}catch(e){}consent.hidden=true;loadGA()};
c_no.onclick=()=>{try{localStorage.setItem('ga','no')}catch(e){}consent.hidden=true;if(HOME.ga)window['ga-disable-'+HOME.ga]=true};
c_open.onclick=askGA;

if(innerWidth<700)dash.open=false;
const fh=m=>m>=60?Math.floor(m/60)+' '+T('h')+' '+Math.round(m%60)+' '+T('min'):Math.round(m)+' '+T('min');
async function stats(){try{const S=await (await fetch('/stats.json')).json();
 dd.textContent=S.day;dr.textContent=fill(T('within'),{radius:S.radius_km});da.textContent=fill(T('audible'),{aud:S.audible_dba});
 dn.textContent=S.detected;dx.textContent=S.disturbed;dm.textContent=S.max_dba==null?'-':Math.round(S.max_dba)+' dBA';dl.textContent=S.max_flight?S.max_flight:'';
 dh.textContent=fh(S.disturbed_min);const mx=Math.max(1,...S.hours_min);
 hrs.innerHTML=S.hours_min.map((m,i)=>'<i class="'+(m>0?'on':'')+'" style="--h:'+Math.max(6,Math.round(100*m/mx))+'%" data-h="'+i+'" data-m="'+Math.round(m)+'"></i>').join('')}catch(e){}}
stats();setTimeout(stats,4000);setInterval(stats,60000);
tb.onclick=e=>{const r=e.target.closest('tr[data-i]');if(r&&e.target.tagName!='A'){sel=r.dataset.i;go()}};
go();setInterval(go,5000)
</script>
"""


def serve(cfg, demo: bool, port: int, host: str = "127.0.0.1") -> int:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from .stats import make_store
    from .web import MIN_PASSWORD, App, make_loader, make_saver
    pw = os.environ.get("APP_PASSWORD") or None
    local = host in ("127.0.0.1", "localhost", "::1")
    public = os.environ.get("FLIGHTNOISE_MODE") == "public"   # read-only, no password, no storage
    if public:
        pw = None
    if not local and not pw and not public and os.environ.get("FLIGHTNOISE_OPEN") != "1":
        print("Refusing to listen on a non-local address without APP_PASSWORD "
              "(set FLIGHTNOISE_OPEN=1 to allow an open server on a private network).", file=sys.stderr)
        return 2
    if pw and len(pw) < MIN_PASSWORD:
        print(f"Refusing to start: APP_PASSWORD must be at least {MIN_PASSWORD} characters.", file=sys.stderr)
        return 2
    app = App(cfg, demo, pw, None if public else make_saver(demo), public=public,
              loader=None if public else make_loader(demo),
              stats=make_store(demo), stats_write=public or os.environ.get("STATS_WRITE") == "1" or os.environ.get("STATS_STORE") != "gcs")

    class H(BaseHTTPRequestHandler):
        timeout = 10                 # drop slow or stalled connections (slowloris)
        server_version = "flightnoise"
        sys_version = ""             # do not advertise the Python version

        def _go(self, method):
            status, headers, body = app.respond(method, self.path, {k.lower(): v for k, v in self.headers.items()},
                                                self.client_address[0])
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if method != "HEAD":
                self.wfile.write(body)

        do_GET = lambda self: self._go("GET")
        do_POST = lambda self: self._go("POST")
        do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = lambda self: self._go(self.command)

        def log_message(self, *a):   # access logging is done by the app as structured security events
            pass

        def log_error(self, *a):
            pass

    print(f"serving on http://{host}:{port}" + (" (PUBLIC read-only)" if public else " (password required)" if pw else ""), flush=True)
    ThreadingHTTPServer((host, port), H).serve_forever()
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="flightnoise")
    ap.add_argument("cmd", nargs="?", default="check", choices=["check", "watch", "serve", "mark"])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1", help="bind address (use 0.0.0.0 inside a container)")
    ap.add_argument("--config", type=Path, default=Path("config.toml"))
    ap.add_argument("--demo", action="store_true", help="use synthetic traffic, no network")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    if args.lat is not None:
        cfg["home"]["lat"] = args.lat
    if args.lon is not None:
        cfg["home"]["lon"] = args.lon
    import os
    if cfg["home"]["lat"] is None and os.environ.get("HOME_LAT"):
        cfg["home"]["lat"] = float(os.environ["HOME_LAT"])
    if cfg["home"]["lon"] is None and os.environ.get("HOME_LON"):
        cfg["home"]["lon"] = float(os.environ["HOME_LON"])
    if cfg["home"]["lat"] is None or cfg["home"]["lon"] is None:
        print("Home coordinates missing. Copy config.example.toml to config.toml and fill in lat/lon.",
              file=sys.stderr)
        return 2

    if args.cmd == "serve":
        return serve(cfg, args.demo, args.port, args.host)
    if args.cmd == "mark":
        print(json.dumps(mark_noisy(cfg, args.demo, time.time()), indent=1))
        return 0
    logp = Path(cfg["log"]["path"])
    t0 = time.time()
    seen: dict[str, str] = {}
    while True:
        try:
            rows = analyse(fetch(cfg, args.demo, t0), cfg)
        except Exception as e:  # network hiccups shouldn't kill watch mode
            print(f"fetch failed: {e}", file=sys.stderr)
            rows = []
            if args.cmd == "check":
                return 1
        print(f"\n[{datetime.now():%H:%M:%S}]")
        print(fmt_table(rows))
        for p, lvl, sev in rows:
            if sev == "quiet":
                continue
            key = p.ac.icao
            if seen.get(key) == sev:
                continue
            seen[key] = sev
            log_event(logp, p, lvl, sev)
            if cfg["alert"]["notify"] and args.cmd == "watch":
                notify(f"Flight noise: {sev}",
                       f"{airline_for(p.ac.callsign)} {p.ac.callsign or p.ac.icao} ({p.ac.type_code}) ~{lvl:.0f} dBA in {p.t_cpa_s:.0f}s")
        if args.cmd == "check":
            return 0
        time.sleep(cfg["alert"]["poll_s"])


if __name__ == "__main__":
    raise SystemExit(main())
