"""Ledger of addresses that tried to break in, shown on the public "attackers" page.

What counts as an attempt: asking for a path only scanners ask for (`/.env`, `/wp-login.php`, ...), using a
method the public site never accepts (POST, PUT, ...) or failing a login. Heavy use alone is *not* listed.

The address is the real client address (`client_ip`: right-most public `X-Forwarded-For` entry, added by
Google, so a visitor cannot make someone else's address appear). Storage is one small JSON object in the
same store as the daily tally. Writes are batched at most once a minute per instance and the list is
capped, so a flood costs a bounded amount of storage and requests.
The DNS name is a reverse lookup; it is shown as confirmed only when the forward lookup returns the same
address, because anyone can set their own reverse DNS to any text.
"""
from __future__ import annotations

import html
import ipaddress
import re
import socket
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime, timedelta, timezone

KEY = "attackers"          # stored next to the daily tallies as stats-attackers.json
MAX_ITEMS = 300            # addresses kept in the list
MAX_PENDING = 500          # addresses waiting to be written, per instance
FLUSH_EVERY = 60           # seconds between writes, per instance
LOOKUPS_PER_FLUSH = 8
TZ_OFFSET_H = -3           # Florianopolis, same as the daily tally
KINDS = {"probe": "scanner path", "method": "forbidden method", "login": "failed login"}
HOST_OK = re.compile(r"^[a-z0-9]([a-z0-9._-]{0,251}[a-z0-9])?$")

_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="rdns")


def lookup(ip: str, timeout: float = 2.0) -> tuple[str | None, bool]:
    """Reverse DNS for ip: (name, confirmed). Never raises; (None, False) if there is no usable name."""
    def work():
        name = socket.gethostbyaddr(ip)[0].rstrip(".").lower()
        if not HOST_OK.match(name):
            return None, False
        try:
            forward = {a[4][0] for a in socket.getaddrinfo(name, None)}
        except OSError:
            return name, False
        same = ipaddress.ip_address(ip)
        return name, any(_same(f, same) for f in forward)
    try:
        return _pool.submit(work).result(timeout=timeout)
    except (OSError, FutureTimeout, ValueError):
        return None, False


def _same(text: str, addr) -> bool:
    try:
        return ipaddress.ip_address(text.split("%")[0]) == addr
    except ValueError:
        return False


def _iso(now: float) -> str:
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Ledger:
    def __init__(self, store, clock, resolver=lookup):
        self.store, self.clock, self.resolver = store, clock, resolver
        self.pending: dict[str, dict] = {}
        self.names: dict[str, tuple[str | None, bool]] = {}
        self.last_flush = 0.0
        self._cache: tuple[float, dict] = (0.0, {})

    def note(self, ip: str, kind: str) -> None:
        """Remember one attempt. Cheap; the write to storage happens at most once per FLUSH_EVERY."""
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            return
        if not a.is_global or kind not in KINDS:
            return
        now = self.clock()
        if ip not in self.pending and len(self.pending) >= MAX_PENDING:
            return
        p = self.pending.setdefault(ip, {"first": _iso(now), "n": 0, "kinds": []})
        p["n"] += 1
        p["last"] = _iso(now)
        if kind not in p["kinds"]:
            p["kinds"].append(kind)
        if now - self.last_flush >= FLUSH_EVERY:
            self.flush()

    def flush(self) -> None:
        """Merge what this instance saw into the stored list. Never raises."""
        now = self.clock()
        self.last_flush = now
        batch, self.pending = self.pending, {}
        if not batch:
            return
        for ip in list(batch)[:LOOKUPS_PER_FLUSH]:
            if ip not in self.names:
                self.names[ip] = self.resolver(ip)
        if len(self.names) > 2000:
            self.names = {}

        def merge(cur):
            items = dict((cur or {}).get("items", {}))
            for ip, p in batch.items():
                old = items.get(ip, {})
                name, ok = self.names.get(ip, (None, False))
                items[ip] = {
                    "first": min(old.get("first", p["first"]), p["first"]),
                    "last": max(old.get("last", p["last"]), p["last"]),
                    "n": int(old.get("n", 0)) + p["n"],
                    "kinds": sorted(set(old.get("kinds", [])) | set(p["kinds"])),
                    "host": name or old.get("host"),
                    "host_ok": ok if name else bool(old.get("host_ok", False)),
                }
            keep = sorted(items, key=lambda k: items[k]["last"], reverse=True)[:MAX_ITEMS]
            return {"items": {k: items[k] for k in keep}}
        try:
            self.store.update(KEY, merge)
            self._cache = (0.0, {})
        except Exception as e:      # keep the batch for the next try, bounded
            from .web import log
            log("ERROR", "attackers_failed", error=e)
            for ip, p in batch.items():
                if len(self.pending) < MAX_PENDING and ip not in self.pending:
                    self.pending[ip] = p

    def listing(self) -> list[dict]:
        """Newest first. Stored list plus what this instance has not written yet; read from storage at most every 30 s."""
        now = self.clock()
        if now - self._cache[0] > 30:
            try:
                self._cache = (now, (self.store.read(KEY) or {}).get("items", {}))
            except Exception as e:
                from .web import log
                log("ERROR", "attackers_failed", error=e)
                self._cache = (now, self._cache[1])
        items = {k: dict(v) for k, v in self._cache[1].items()}
        for ip, p in self.pending.items():
            old = items.get(ip)
            if old:
                old["n"] = int(old["n"]) + p["n"]
                old["last"] = max(old["last"], p["last"])
                old["kinds"] = sorted(set(old["kinds"]) | set(p["kinds"]))
            else:
                items[ip] = {**p, "host": None, "host_ok": False}
        return [{"ip": ip, **v} for ip, v in sorted(items.items(), key=lambda kv: kv[1]["last"], reverse=True)]


TEXT = {
    "pt": {
        "title": "Tentativas de invasão bloqueadas",
        "lead": "Endereços que tentaram invadir este site: pediram caminhos que só scanners pedem, usaram métodos que o site não aceita ou erraram a senha. "
                "Nenhuma delas deu certo: o site público é só leitura, não guarda senha nem chave.",
        "ip": "Endereço IP", "dns": "Nome DNS", "last": "Última tentativa (Brasília)", "n": "Tentativas", "kind": "Tipo",
        "none": "Nenhuma tentativa registrada ainda.", "nodns": "sem nome", "unconf": "não confirmado",
        "note": "O nome DNS é o que o próprio dono do endereço declara; só é confirmado quando o endereço de volta é o mesmo. "
                "Um endereço pode ser de uma máquina invadida ou de um serviço compartilhado: não é prova de quem está por trás. "
                "A lista guarda os {max} mais recentes.",
        "back": "Voltar ao monitor", "link": "Tentativas de invasão", "menu": "Menu", "monitor": "Monitor de ruído",
        "kinds": {"probe": "caminho de scanner", "method": "método proibido", "login": "senha errada"},
    },
    "en": {
        "title": "Blocked break-in attempts",
        "lead": "Addresses that tried to break into this site: they asked for paths only scanners ask for, used methods the site does not accept, or failed a login. "
                "None of them worked: the public site is read-only and holds no password or key.",
        "ip": "IP address", "dns": "DNS name", "last": "Last attempt (Brasília time)", "n": "Attempts", "kind": "Kind",
        "none": "No attempts recorded yet.", "nodns": "no name", "unconf": "unconfirmed",
        "note": "The DNS name is what the address owner claims; it is only confirmed when the name points back to the same address. "
                "An address can belong to a hacked machine or a shared service, so it is not proof of who is behind it. "
                "The list keeps the {max} most recent.",
        "back": "Back to the monitor", "link": "Blocked break-in attempts", "menu": "Menu", "monitor": "Noise monitor",
        "kinds": {"probe": "scanner path", "method": "forbidden method", "login": "failed login"},
    },
}
PATH = {"pt": "/agressores", "en": "/en/attackers"}


MENU_CSS = ("#hm{position:relative;margin:0 0 .4rem}#hm summary{list-style:none;cursor:pointer;font-size:1.5rem;line-height:1;width:2.4rem;height:2.4rem;"
            "display:flex;align-items:center;justify-content:center;border:1px solid #8886;border-radius:8px;user-select:none}"
            "#hm summary::-webkit-details-marker{display:none}#hm ul{position:absolute;z-index:70;left:0;top:2.8rem;margin:0;padding:.3rem;list-style:none;"
            "min-width:230px;background:#0b1220;border-radius:10px;box-shadow:0 6px 24px #0008}"
            "#hm a{display:block;padding:.55rem .8rem;color:#e6edf7;text-decoration:none;border-radius:6px}#hm a:hover,#hm a[aria-current]{background:#1b2a44}")
HOME_PATH = {"pt": "/", "en": "/en"}


def menu_html(lang: str, current: str, show: tuple = ("attackers",)) -> str:
    """Hamburger menu (a <details>, no script needed). current is 'home', 'docs', 'data' or 'attackers'; show lists the optional entries."""
    from . import datapage, docspage            # noqa: PLC0415 (those modules do not import this one)
    t, e = TEXT[lang], html.escape
    known = {"docs": (docspage.PATH[lang], docspage.LINK[lang]), "data": (datapage.PATH[lang], datapage.TEXT[lang]["link"]),
             "attackers": (PATH[lang], t["link"])}
    items = [("home", HOME_PATH[lang], t["monitor"])] + [(k, *known[k]) for k in ("docs", "data", "attackers") if k in show]
    li = "".join(f'<li><a href="{h}"{" aria-current=page" if k == current else ""}>{e(n)}</a></li>' for k, h, n in items)
    return f'<nav id=hm><details><summary aria-label="{e(t["menu"])}" title="{e(t["menu"])}">&#9776;</summary><ul>{li}</ul></details></nav>'


def link_html(lang: str) -> str:
    t = TEXT[lang]
    return f'<p style="margin:.6rem 0"><a href="{PATH[lang]}" rel="nofollow">{html.escape(t["link"])}</a></p>'


def _when(iso: str) -> str:
    try:
        d = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) + timedelta(hours=TZ_OFFSET_H)
        return d.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return "-"


def page(items: list[dict], lang: str, nonce: str, show: tuple = ()) -> str:
    t = TEXT[lang]
    e = html.escape
    rows = []
    for it in items:
        host = it.get("host")
        dns = (e(host) + ("" if it.get("host_ok") else f' <small>({e(t["unconf"])})</small>')) if host else f'<small>{e(t["nodns"])}</small>'
        kinds = ", ".join(e(t["kinds"].get(k, k)) for k in it.get("kinds", []))
        rows.append(f'<tr><td><code>{e(str(it["ip"]))}</code></td><td>{dns}</td><td>{e(_when(str(it["last"])))}</td>'
                    f'<td>{int(it["n"])}</td><td>{kinds}</td></tr>')
    body = "".join(rows) or f'<tr><td colspan=5>{e(t["none"])}</td></tr>'
    other = "en" if lang == "pt" else "pt"
    return (f'<!doctype html><html lang="{"pt-BR" if lang == "pt" else "en"}"><meta charset=utf-8>'
            '<meta name=viewport content="width=device-width,initial-scale=1"><meta name=robots content="noindex,nofollow">'
            f'<title>{e(t["title"])}</title><style nonce="{nonce}">'
            'body{font:15px system-ui,sans-serif;margin:1rem auto;max-width:980px;padding:0 1rem;background:#0b1220;color:#e6edf7}'
            'a{color:#7dd3fc}table{border-collapse:collapse;width:100%}td,th{padding:.35rem .5rem;border-bottom:1px solid #8884;text-align:left;vertical-align:top}'
            'small{color:#9aa7ba}code{font-size:14px}.w{overflow-x:auto}' + MENU_CSS + '</style>'
            + menu_html(lang, "attackers", ("attackers",) + tuple(show)) +
            f'<p><a href="{"/" if lang == "pt" else "/en"}">&larr; {e(t["back"])}</a> &middot; '
            f'<a href="{PATH[other]}" hreflang="{"en" if lang == "pt" else "pt-BR"}" rel="nofollow">{"English" if lang == "pt" else "Português"}</a></p>'
            f'<h1 style="font-size:1.5em">{e(t["title"])}</h1><p style="color:#9aa7ba;max-width:760px">{e(t["lead"])}</p>'
            f'<div class=w><table><thead><tr><th>{e(t["ip"])}</th><th>{e(t["dns"])}</th><th>{e(t["last"])}</th><th>{e(t["n"])}</th><th>{e(t["kind"])}</th></tr></thead>'
            f'<tbody>{body}</tbody></table></div><p><small>{e(t["note"].format(max=MAX_ITEMS))}</small></p>')
