"""Public "data" page: a read-only Looker Studio report (summary tables of the data platform) shown in an iframe.

The report address comes from DATA_REPORT_URL (public service only). Only a Looker Studio embed address is ever accepted,
and only this page is allowed to load frames (see App._r)."""
import html
import re

EMBED = re.compile(r"^https://lookerstudio\.google\.com/embed/reporting/[0-9A-Za-z_-]+(/page/[0-9A-Za-z_-]+)?$")
FRAME_HOST = "https://lookerstudio.google.com"
PATH = {"pt": "/dados", "en": "/en/data"}

TEXT = {
    "pt": {
        "title": "Dados do monitor",
        "lead": "Um painel só de leitura com o que o monitor já registrou: voos por dia e por hora, companhias mais ruidosas e se o modelo de ruído "
                "concorda com quem ouviu. Os números vêm de uma plataforma de dados própria; aqui só aparecem resumos, nada que identifique uma casa.",
        "open": "Abrir o painel em outra aba", "back": "Voltar ao monitor", "link": "Dados do monitor",
        "note": "Os dados são atualizados a cada poucos minutos. Passe o mouse sobre os gráficos para ver os valores.",
    },
    "en": {
        "title": "Monitor data",
        "lead": "A read-only dashboard of what the monitor has recorded so far: flights per day and per hour, the noisiest airlines, and whether the noise "
                "model agrees with the people who listened. The numbers come from a data platform of our own; only summaries appear here, nothing that identifies a home.",
        "open": "Open the dashboard in a new tab", "back": "Back to the monitor", "link": "Monitor data",
        "note": "The data refreshes every few minutes. Hover over the charts to see the values.",
    },
}


def clean_url(url: str | None) -> str | None:
    """The embed address if it is a Looker Studio report, otherwise None (never an arbitrary address)."""
    url = (url or "").strip()
    return url if EMBED.match(url) else None


def page(url: str, lang: str, nonce: str, menu_css: str, menu: str) -> str:
    t, e = TEXT[lang], html.escape
    other = "en" if lang == "pt" else "pt"
    return (f'<!doctype html><html lang="{"pt-BR" if lang == "pt" else "en"}"><meta charset=utf-8>'
            '<meta name=viewport content="width=device-width,initial-scale=1"><meta name=robots content="noindex,nofollow">'
            f'<title>{e(t["title"])}</title><style nonce="{nonce}">'
            'body{font:15px system-ui,sans-serif;margin:1rem auto;max-width:1100px;padding:0 1rem;background:#0b1220;color:#e6edf7}'
            'a{color:#7dd3fc}small{color:#9aa7ba}iframe{width:100%;height:1250px;border:0;border-radius:10px;background:#fff}'
            + menu_css + '</style>' + menu +
            f'<p><a href="{"/" if lang == "pt" else "/en"}">&larr; {e(t["back"])}</a> &middot; '
            f'<a href="{PATH[other]}" hreflang="{"en" if lang == "pt" else "pt-BR"}" rel="nofollow">{"English" if lang == "pt" else "Português"}</a></p>'
            f'<h1 style="font-size:1.5em">{e(t["title"])}</h1><p style="color:#9aa7ba;max-width:760px">{e(t["lead"])}</p>'
            f'<iframe src="{e(url, quote=True)}" title="{e(t["title"])}" loading=lazy referrerpolicy="no-referrer" sandbox="allow-scripts allow-same-origin allow-popups"></iframe>'
            f'<p><a href="{e(url.replace("/embed/", "/", 1), quote=True)}" target=_blank rel="noopener noreferrer">{e(t["open"])}</a></p>'
            f'<p><small>{e(t["note"])}</small></p>')
