"""Public "data" page: charts of what the monitor has recorded, drawn on the server as plain SVG (no script, no iframe, no third party).

The numbers are aggregates only. They come from the data platform, which publishes one small JSON summary into the site's stats bucket
(key "datasummary"); the public service only reads it. Everything read from it is validated and HTML-escaped."""
import html
from datetime import datetime, timedelta, timezone

PATH = {"pt": "/dados", "en": "/en/data"}
TZ_OFFSET_H = -3          # Brasília
BAR, BAR2, GRID = "#7dd3fc", "#f97316", "#8886"

TEXT = {
    "pt": {
        "title": "Dados do monitor",
        "lead": "O que o monitor já registrou, em resumo: voos por dia e por hora, companhias mais frequentes e se o modelo de ruído concorda com quem ouviu. "
                "Os números vêm de uma plataforma de dados própria; aqui só aparecem totais, nada que identifique uma casa.",
        "updated": "Atualizado em {when} (Brasília). {n} leituras de aviões até agora.",
        "none": "Ainda não há dados publicados. Volte em alguns minutos.",
        "daily": "Voos por dia", "hourly": "Voos por hora do dia (Brasília)", "airlines": "Companhias mais frequentes",
        "calib": "O modelo concorda com quem ouviu?",
        "all": "voos", "dist": "voos que incomodaram",
        "airline": "Companhia", "flights": "Voos", "peak": "Pico médio (dBA)", "loud": "Mais alto (dBA)",
        "said": "Quem ouviu disse", "marks": "Marcações", "est": "Estimativa média do modelo (dBA)", "agree": "Modelo concordou",
        "heard": "ouviu", "could not hear": "não ouviu", "unknown": "desconhecida",
        "calib_note": "O botão de marcar registra se alguém ouviu ou não o avião. Se o modelo estima barulho alto quando ninguém ouviu, ele está pessimista.",
        "back": "Voltar ao monitor", "link": "Dados do monitor", "empty_chart": "Sem dados ainda.",
    },
    "en": {
        "title": "Monitor data",
        "lead": "What the monitor has recorded so far, in summary: flights per day and per hour, the most frequent airlines, and whether the noise model "
                "agrees with the people who listened. The numbers come from a data platform of our own; only totals appear here, nothing that identifies a home.",
        "updated": "Updated {when} (Brasília time). {n} aircraft readings so far.",
        "none": "No data published yet. Check back in a few minutes.",
        "daily": "Flights per day", "hourly": "Flights by hour of day (Brasília time)", "airlines": "Most frequent airlines",
        "calib": "Does the model agree with who listened?",
        "all": "flights", "dist": "disturbing flights",
        "airline": "Airline", "flights": "Flights", "peak": "Average peak (dBA)", "loud": "Loudest (dBA)",
        "said": "Listener said", "marks": "Marks", "est": "Average model estimate (dBA)", "agree": "Model agreed",
        "heard": "heard it", "could not hear": "could not hear it", "unknown": "unknown",
        "calib_note": "The mark button records whether someone heard the plane. If the model estimates loud noise when nobody heard it, the model is too pessimistic.",
        "back": "Back to the monitor", "link": "Monitor data", "empty_chart": "No data yet.",
    },
}


def _n(v, default=0.0) -> float:
    try:
        x = float(v)
        return x if x == x and abs(x) < 1e12 else default       # NaN and absurd values become the default
    except (TypeError, ValueError):
        return default


def _fmt(v, lang: str, digits: int = 0) -> str:
    s = f"{_n(v):,.{digits}f}"
    return s.replace(",", " ") if lang == "en" else s.replace(",", "X").replace(".", ",").replace("X", ".")


def _list(d, key, limit) -> list[dict]:
    v = d.get(key) if isinstance(d, dict) else None
    return [x for x in v if isinstance(x, dict)][:limit] if isinstance(v, list) else []


def _bars(items: list[tuple[str, float, float]], lang: str, label: str, every: int = 1) -> str:
    """items: (x label, total, disturbing). Vertical bars, the disturbing part drawn on top in orange."""
    t, e = TEXT[lang], html.escape
    if not items:
        return f'<p><small>{e(t["empty_chart"])}</small></p>'
    w, h, left, bottom, top = 720, 220, 34, 26, 10
    top_v = max(max(a for _, a, _ in items), 1.0)
    ph = h - bottom - top
    step = (w - left - 8) / len(items)
    bw = min(max(step * 0.7, 2), 34)
    out = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{e(label)}" style="width:100%;height:auto;max-width:{w}px">']
    for frac in (0, .5, 1):
        y = top + ph * (1 - frac)
        out.append(f'<line x1="{left}" x2="{w - 8}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>'
                   f'<text x="{left - 5}" y="{y + 4:.1f}" fill="#9aa7ba" font-size="11" text-anchor="end">{_fmt(top_v * frac, lang)}</text>')
    for i, (lab, total, dist) in enumerate(items):
        x = left + i * step + (step - bw) / 2
        hh, hd = ph * total / top_v, ph * min(dist, total) / top_v
        tip = f"{lab}: {_fmt(total, lang)} {t['all']}, {_fmt(dist, lang)} {t['dist']}"
        out.append(f'<g><title>{e(tip)}</title><rect x="{x:.1f}" y="{top + ph - hh:.1f}" width="{bw:.1f}" height="{max(hh, 0):.1f}" fill="{BAR}"/>'
                   f'<rect x="{x:.1f}" y="{top + ph - hd:.1f}" width="{bw:.1f}" height="{max(hd, 0):.1f}" fill="{BAR2}"/></g>')
        if i % every == 0:
            out.append(f'<text x="{x + bw / 2:.1f}" y="{h - 8}" fill="#9aa7ba" font-size="11" text-anchor="middle">{e(lab)}</text>')
    out.append("</svg>")
    return "".join(out)


def _legend(lang: str) -> str:
    t = TEXT[lang]
    return (f'<p><small><span style="color:{BAR}">&#9632;</span> {html.escape(t["all"])} &nbsp; '
            f'<span style="color:{BAR2}">&#9632;</span> {html.escape(t["dist"])}</small></p>')


def _when(iso: str) -> str:
    try:
        d = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) + timedelta(hours=TZ_OFFSET_H)
        return d.strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return "-"


def _day_label(v) -> str:
    s = str(v)[:10]
    return s[8:10] + "/" + s[5:7] if len(s) == 10 and s[4] == "-" else "?"


def page(summary, lang: str, nonce: str, menu_css: str, menu: str) -> str:
    t, e = TEXT[lang], html.escape
    other = "en" if lang == "pt" else "pt"
    head = (f'<!doctype html><html lang="{"pt-BR" if lang == "pt" else "en"}"><meta charset=utf-8>'
            '<meta name=viewport content="width=device-width,initial-scale=1"><meta name=robots content="noindex,nofollow">'
            f'<title>{e(t["title"])}</title><style nonce="{nonce}">'
            'body{font:15px system-ui,sans-serif;margin:1rem auto;max-width:900px;padding:0 1rem;background:#0b1220;color:#e6edf7}'
            'a{color:#7dd3fc}small{color:#9aa7ba}h2{font-size:1.15em;margin:1.6rem 0 .4rem}table{border-collapse:collapse;width:100%}'
            'td,th{padding:.35rem .5rem;border-bottom:1px solid #8884;text-align:left}td.n,th.n{text-align:right}.w{overflow-x:auto}'
            + menu_css + '</style>' + menu +
            f'<p><a href="{"/" if lang == "pt" else "/en"}">&larr; {e(t["back"])}</a> &middot; '
            f'<a href="{PATH[other]}" hreflang="{"en" if lang == "pt" else "pt-BR"}" rel="nofollow">{"English" if lang == "pt" else "Português"}</a></p>'
            f'<h1 style="font-size:1.5em">{e(t["title"])}</h1><p style="color:#9aa7ba;max-width:760px">{e(t["lead"])}</p>')
    if not isinstance(summary, dict) or not summary.get("generated_at"):
        return head + f'<p>{e(t["none"])}</p>'
    snaps = summary.get("snapshots") if isinstance(summary.get("snapshots"), dict) else {}
    daily = sorted(_list(summary, "daily", 60), key=lambda r: str(r.get("day")))[-30:]
    hourly = {int(_n(r.get("hour"), -1)): r for r in _list(summary, "hourly", 24)}
    airlines = _list(summary, "airlines", 12)
    body = [f'<p><small>{e(t["updated"].format(when=_when(str(summary.get("generated_at"))), n=_fmt(snaps.get("snapshots"), lang)))}</small></p>']
    body.append(f'<h2>{e(t["daily"])}</h2>' + _legend(lang) +
                _bars([(_day_label(r.get("day")), _n(r.get("flights")), _n(r.get("disturbing_flights"))) for r in daily], lang, t["daily"],
                      every=max(1, len(daily) // 8)))
    body.append(f'<h2>{e(t["hourly"])}</h2>' + _legend(lang) +
                _bars([(f"{h:02d}", _n(hourly.get(h, {}).get("flights")), _n(hourly.get(h, {}).get("disturbing_flights"))) for h in range(24)],
                      lang, t["hourly"], every=3))
    rows = "".join(
        f'<tr><td>{e(t["unknown"] if r.get("airline") in (None, "unknown") else str(r.get("airline"))[:40])}</td>'
        f'<td class=n>{_fmt(r.get("flights"), lang)}</td><td class=n>{_fmt(r.get("disturbing_flights"), lang)}</td>'
        f'<td class=n>{_fmt(r.get("avg_peak_dba"), lang, 1)}</td><td class=n>{_fmt(r.get("loudest_dba"), lang, 1)}</td></tr>' for r in airlines)
    empty = f'<tr><td colspan=5>{e(t["empty_chart"])}</td></tr>'
    body.append(f'<h2>{e(t["airlines"])}</h2><div class=w><table><thead><tr><th>{e(t["airline"])}</th><th class=n>{e(t["flights"])}</th>'
                f'<th class=n>{e(t["dist"])}</th><th class=n>{e(t["peak"])}</th><th class=n>{e(t["loud"])}</th></tr></thead>'
                f'<tbody>{rows or empty}</tbody></table></div>')
    crows = "".join(
        f'<tr><td>{e(t.get(str(r.get("listener_said")), str(r.get("listener_said"))[:30]))}</td><td class=n>{_fmt(r.get("marks"), lang)}</td>'
        f'<td class=n>{_fmt(r.get("avg_est_dba"), lang, 1)}</td><td class=n>{_fmt(r.get("model_agreement_pct"), lang)}%</td></tr>'
        for r in _list(summary, "calibration", 4))
    body.append(f'<h2>{e(t["calib"])}</h2><div class=w><table><thead><tr><th>{e(t["said"])}</th><th class=n>{e(t["marks"])}</th>'
                f'<th class=n>{e(t["est"])}</th><th class=n>{e(t["agree"])}</th></tr></thead><tbody>{crows}</tbody></table></div>'
                f'<p><small>{e(t["calib_note"])}</small></p>')
    return head + "".join(body)
