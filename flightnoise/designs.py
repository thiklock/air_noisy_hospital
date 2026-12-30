"""Three visual designs for the public home page. Same content, same script, same element ids: only the stylesheet differs.
One is picked at random on every load; ?design=1|2|3 pins one (handy to compare). Plain CSS only: system fonts, no images, no external URLs."""
import random
import re

COUNT = 3
NAMES = {1: "radar", 2: "paper", 3: "glass"}

CSS = {
    # 1: radar, a dark cockpit/air-traffic screen with mono numerals and a faint grid
    1: """
body[data-d="1"]{max-width:1100px;margin:0 auto;padding:1.4rem 1.2rem 3rem;color:#cfe3f5;font:15px/1.5 system-ui,sans-serif;
 background:radial-gradient(1100px 500px at 15% -10%,#0d2a3f55,transparent),linear-gradient(#0f2a3d22 1px,transparent 1px) 0 0/100% 38px,linear-gradient(90deg,#0f2a3d22 1px,transparent 1px) 0 0/38px 100%,#05080f}
body[data-d="1"] a{color:#5eead4}
body[data-d="1"] h1{font:700 1.5rem ui-monospace,SFMono-Regular,Menlo,Consolas,monospace!important;letter-spacing:.1em;text-transform:uppercase;color:#5eead4;text-shadow:0 0 18px #5eead455;margin:.6em 0 .3em!important}
body[data-d="1"] h1 small{color:#5b7a8c;font-size:.6em;letter-spacing:.05em}
body[data-d="1"] #intro{color:#8aa3b6!important;font-size:1rem}
body[data-d="1"] #bar{color:#7e93a6}
body[data-d="1"] #bar button{border-color:#1d4a63;color:#cfe3f5;border-radius:999px}
body[data-d="1"] #bar button[aria-pressed=true]{background:#0f766e;border-color:#14b8a6;color:#fff}
body[data-d="1"] #tb{background:#08121dcc;border:1px solid #16405a;border-radius:10px;box-shadow:0 0 0 1px #0a1c2b,0 10px 40px #0007}
body[data-d="1"] th{font:600 11px ui-monospace,SFMono-Regular,Menlo,monospace;text-transform:uppercase;letter-spacing:.08em;color:#5fa3c7;border-bottom:1px solid #16405a;padding:.6rem}
body[data-d="1"] td{font:13px ui-monospace,SFMono-Regular,Menlo,monospace;border-bottom:1px solid #0f2a3d;padding:.5rem .6rem}
body[data-d="1"] tr:hover td{background:#0d2234}
body[data-d="1"] tr.sel td{outline:1px solid #5eead4;outline-offset:-1px}
body[data-d="1"] .loud{background:#ff8a3b26}body[data-d="1"] .noticeable{background:#f5c23b1c}
body[data-d="1"] #dash{background:#08121df0;border:1px solid #16405a;box-shadow:0 0 30px #0ea5a422;border-radius:12px}
body[data-d="1"] #dash .r b{font:700 1.3rem ui-monospace,Menlo,monospace;color:#5eead4}
body[data-d="1"] #hrs i.on::after{background:#ff5d5d}
body[data-d="1"] #mk,body[data-d="1"] #mq{border-radius:8px;border:1px solid #1d4a63;background:#0b1b29;color:#cfe3f5;cursor:pointer}
body[data-d="1"] svg{border:1px solid #16405a;box-shadow:0 0 40px #0ea5a41f}
body[data-d="1"] #card{color:#cfe3f5}
@media(min-width:1200px){body[data-d="1"]{max-width:1450px;padding-right:300px}}
body[data-d="1"] footer,body[data-d="1"] #about{border-color:#16405a!important;color:#7e93a6!important}
body[data-d="1"] #about h2,body[data-d="1"] #about h3{color:#a5d8ee}
""",
    # 2: paper, a warm newspaper page: serif, strong rules, flat ink-and-yellow accents
    2: """
body[data-d="2"]{max-width:980px;margin:0 auto;padding:1.4rem 1.2rem 3rem;background:#f6f1e4;color:#1b1b1b;font:17px/1.55 Georgia,"Iowan Old Style","Palatino Linotype",serif}
body[data-d="2"] a{color:#b3261e}
body[data-d="2"] h1{font:700 clamp(1.9rem,5vw,3rem)/1.05 Georgia,"Iowan Old Style",serif!important;letter-spacing:-.02em;margin:.5em 0 .25em!important;padding-bottom:.35em;border-bottom:4px double #1b1b1b}
body[data-d="2"] h1 small{font:italic 400 .4em Georgia,serif;color:#6b6252;margin-left:.4em}
body[data-d="2"] #intro{color:#3d3a33!important;font-size:1.12rem;max-width:42rem!important}
body[data-d="2"] #bar{color:#5b5446;font:13px system-ui,sans-serif}
body[data-d="2"] #bar button{border:2px solid #1b1b1b;border-radius:0;color:#1b1b1b;background:#fffdf5}
body[data-d="2"] #bar button[aria-pressed=true]{background:#ffd23f;color:#1b1b1b;border-color:#1b1b1b}
body[data-d="2"] #tb{background:#fffdf5;border:2px solid #1b1b1b;box-shadow:6px 6px 0 #1b1b1b}
body[data-d="2"] th{font:700 11px system-ui,sans-serif;text-transform:uppercase;letter-spacing:.1em;border-bottom:2px solid #1b1b1b;padding:.55rem .6rem;background:#efe7d2}
body[data-d="2"] td{font:14px system-ui,sans-serif;font-variant-numeric:tabular-nums;border-bottom:1px solid #1b1b1b33;padding:.5rem .6rem}
body[data-d="2"] tr:hover td{background:#f3ead0}
body[data-d="2"] tr.sel td{outline:3px solid #1b1b1b;outline-offset:-3px}
body[data-d="2"] .loud{background:#f7b98c}body[data-d="2"] .noticeable{background:#f8e08a}
body[data-d="2"] tr.hearing{background:#c62828;color:#fff}
body[data-d="2"] #dash{background:#fffdf5;color:#1b1b1b;border:2px solid #1b1b1b;border-radius:0;box-shadow:5px 5px 0 #1b1b1b;font-family:system-ui,sans-serif}
body[data-d="2"] #dash small{color:#6b6252}body[data-d="2"] #dash .r{border-bottom:1px solid #1b1b1b33}
body[data-d="2"] #dash .r b{font:700 1.5rem Georgia,serif}
body[data-d="2"] #hrs i::after{background:#cfc6ad}body[data-d="2"] #hrs i.on::after{background:#c62828}
body[data-d="2"] #mk,body[data-d="2"] #mq{border:2px solid #1b1b1b;border-radius:0;background:#ffd23f;color:#1b1b1b;font-weight:700;cursor:pointer;box-shadow:3px 3px 0 #1b1b1b}
body[data-d="2"] svg{border:2px solid #1b1b1b;border-radius:0;box-shadow:6px 6px 0 #1b1b1b}
body[data-d="2"] #card{font-family:system-ui,sans-serif}
@media(min-width:1200px){body[data-d="2"]{max-width:1300px;padding-right:300px}}
body[data-d="2"] footer{border-color:#1b1b1b!important;color:#5b5446!important}
body[data-d="2"] #about h2{font-family:Georgia,serif;border-bottom:2px solid #1b1b1b;padding-bottom:.2em}
""",
    # 3: glass, a soft gradient app with frosted cards, a sidebar for today's numbers and pill buttons
    3: """
body[data-d="3"]{max-width:1240px;margin:0 auto;padding:1.4rem 1.2rem 3rem;color:#e6e8ff;font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;
 background:radial-gradient(900px 600px at 90% -10%,#6d28d955,transparent),radial-gradient(800px 500px at -10% 20%,#0ea5e944,transparent),#0f172a;min-height:100vh}
body[data-d="3"] a{color:#a5b4fc}
body[data-d="3"] h1{font:800 clamp(1.6rem,3.2vw,2.3rem)/1.1 system-ui,sans-serif!important;margin:.5em 0 .3em!important;background:linear-gradient(90deg,#fff,#a5b4fc 60%,#67e8f9);-webkit-background-clip:text;background-clip:text;color:transparent}
body[data-d="3"] h1 small{-webkit-text-fill-color:#94a3b8;font:500 .45em system-ui,sans-serif}
body[data-d="3"] #intro{color:#b4bdf5!important;font-size:1.02rem}
body[data-d="3"] #bar{color:#94a3b8}
body[data-d="3"] #bar button{border:1px solid #ffffff2b;border-radius:999px;color:#e6e8ff;background:#ffffff0f}
body[data-d="3"] #bar button[aria-pressed=true]{background:linear-gradient(135deg,#6366f1,#8b5cf6);border-color:transparent;color:#fff}
body[data-d="3"] #tb{background:#ffffff0d;border:1px solid #ffffff22;border-radius:18px;backdrop-filter:blur(14px);box-shadow:0 20px 50px #0006}
body[data-d="3"] th{font:600 11px system-ui,sans-serif;text-transform:uppercase;letter-spacing:.08em;color:#a5b4fc;border-bottom:1px solid #ffffff22;padding:.7rem .6rem}
body[data-d="3"] td{border-bottom:1px solid #ffffff12;padding:.6rem}
body[data-d="3"] tr:hover td{background:#ffffff0f}
body[data-d="3"] tr.sel td{outline:2px solid #818cf8;outline-offset:-2px}
body[data-d="3"] .loud{background:#f43f5e33}body[data-d="3"] .noticeable{background:#fbbf2426}
body[data-d="3"] #dash{background:#ffffff12;border:1px solid #ffffff2b;border-radius:20px;backdrop-filter:blur(16px);box-shadow:0 20px 50px #0006;padding:1rem 1.1rem}
body[data-d="3"] #dash small{color:#a5b4fcb3}body[data-d="3"] #dash .r{border-bottom:1px solid #ffffff1a;padding:.45rem 0}
body[data-d="3"] #dash .r b{font-size:1.6rem;font-weight:800;color:#fff}
body[data-d="3"] #hrs i::after{background:#ffffff26}body[data-d="3"] #hrs i.on::after{background:linear-gradient(#fb7185,#f43f5e)}
body[data-d="3"] #mk,body[data-d="3"] #mq{border:0;border-radius:999px;background:linear-gradient(135deg,#6366f1,#8b5cf6);color:#fff;font-weight:700;cursor:pointer;box-shadow:0 8px 24px #6366f155}
body[data-d="3"] svg{border:1px solid #ffffff2b;border-radius:20px;box-shadow:0 20px 50px #0007}
body[data-d="3"] #card{color:#e6e8ff}
body[data-d="3"] footer{border-color:#ffffff22!important;color:#94a3b8!important}
body[data-d="3"] #about h2,body[data-d="3"] #about h3{color:#c7d2fe}
@media(min-width:1000px){
body[data-d="3"]{display:grid;grid-template-columns:minmax(0,1fr) 300px;column-gap:1.6rem;align-items:start}
body[data-d="3"] body>*{grid-column:1}
body[data-d="3"] #dash{grid-column:2;grid-row:1/span 30;position:sticky;top:1rem;width:auto;max-width:none;right:auto;margin:.8rem 0 0}
}
""",
}
DZ_CSS = ("nav.dz{margin:1.2rem 0 0;font-size:12px;opacity:.75}nav.dz a{display:inline-block;min-width:1.6rem;text-align:center;margin:0 .15rem;"
          "padding:.1rem .35rem;border:1px solid currentColor;border-radius:6px;text-decoration:none}nav.dz a[aria-current]{background:currentColor}"
          "nav.dz a[aria-current] span{filter:invert(1)}")


def pick(query: str = "", rng=random) -> int:
    """The design for this load: ?design=N pins one, anything else is random."""
    m = re.search(r"(?:^|&)design=([1-9])(?:&|$)", query or "")
    if m and 1 <= int(m.group(1)) <= COUNT:
        return int(m.group(1))
    return rng.randint(1, COUNT)


def css(d: int) -> str:
    return (CSS.get(d, "") + DZ_CSS) if d in CSS else ""


def switcher(d: int) -> str:
    """Tiny language-neutral picker (digits only) so the other designs can be compared on purpose."""
    if d not in CSS:
        return ""
    links = "".join(f'<a href="/?design={i}"{" aria-current=true" if i == d else ""} rel="nofollow"><span>{i}</span></a>' for i in range(1, COUNT + 1))
    return f'<nav class=dz aria-label="design">design {links}</nav>'
