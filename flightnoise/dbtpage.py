"""Documentation sub-page: how the data is modelled with dbt (medallion layers + star schema).

The explanations are static, trusted text. The model list, grains, lineage, foreign keys and test counts come from dbt's own manifest,
published by the data platform inside the data summary (key "dbt"), so this page cannot drift from the models. Everything read from
it is validated and escaped; names must look like dbt identifiers or they are dropped."""
import html
import re

PATH = {"pt": "/documentacao/dbt", "en": "/en/docs/dbt"}
NAME = re.compile(r"^[a-z][a-z0-9_]{0,60}$")
LAYERS = ("bronze", "silver", "gold")
FACT, DIM = "#f97316", "#7dd3fc"

TEXT = {
    "pt": {
        "title": "Modelagem com dbt",
        "lead": "Como os dados saem das leituras brutas e chegam aos gráficos: três camadas (medalhão) e, no topo, um esquema estrela.",
        "tab_docs": "Visão geral", "tab_dbt": "Modelagem dbt", "back": "Voltar à documentação",
        "h_medal": "Arquitetura medalhão",
        "medal": "Os dados passam por três camadas, cada uma com uma regra clara. Assim, um erro numa camada se corrige refazendo a seguinte, sem tocar na origem.",
        "bronze": ("Bronze", "O dado como chegou. Tabelas carregadas dos arquivos do data lake, sem nenhuma correção. O dbt só lê esta camada; ela pode ser refeita a qualquer momento a partir do lake."),
        "silver": ("Prata", "O dado limpo e conformado. Tipos acertados, duplicatas removidas, linhas inválidas descartadas, e as leituras agrupadas em passagens. Uma tabela de prata por tabela de bronze, sem regra de negócio."),
        "gold": ("Ouro", "O dado pronto para responder perguntas: o esquema estrela e, sobre ele, pequenos resumos. É daqui que saem os gráficos da página de dados."),
        "h_star": "Esquema estrela",
        "star": "No ouro, os dados se organizam em fatos e dimensões. Um fato é algo que aconteceu e se mede (uma leitura, uma passagem, uma marcação). Uma dimensão descreve o contexto "
                "(quando, qual aeronave, qual companhia, quão alto). Cada fato aponta para as dimensões por chaves, e qualquer pergunta vira um fato ligado a algumas dimensões.",
        "diagram": "Fatos (laranja) no centro e dimensões (azul) ao redor; cada linha é uma chave estrangeira verificada por teste.",
        "grain": "Grão", "kind": "Tipo", "model": "Modelo", "what": "O que é", "mat": "Armazenamento", "tests": "Testes", "cols": "Colunas", "from": "Depende de",
        "kinds": {"dimension": "dimensão", "fact": "fato", "mart": "resumo", "staging": "limpeza", "intermediate": "intermediário", "source": "origem"},
        "mats": {"table": "tabela", "view": "visão"},
        "h_models": "Modelos por camada", "h_lineage": "Linhagem",
        "lineage": "De que cada modelo depende. Ler de baixo para cima mostra o caminho de uma leitura até um gráfico.",
        "h_quality": "Testes e qualidade",
        "quality": ["Chaves das dimensões e dos fatos são únicas e nunca vazias.",
                    "Toda chave estrangeira de um fato tem de existir na dimensão (teste de relacionamento).",
                    "Os níveis de ruído têm de ficar numa faixa plausível, e nenhuma leitura pode estar no futuro.",
                    "Os testes rodam a cada construção; se algum falha, o dbt para e avisa."],
        "tests_total": "{n} testes ao todo hoje.",
        "h_rules": "Convenções",
        "rules": ["Nomes dizem a função: stg_ (limpeza), int_ (intermediário), dim_ (dimensão), fct_ (fato), mart_ (resumo).",
                  "Todo modelo declara o seu grão: o que uma linha representa.",
                  "As chaves são naturais e legíveis (endereço ICAO, nome da companhia, data, hora) porque são estáveis e os dados são pequenos; não usamos chaves substitutas.",
                  "Dimensões guardam só o valor mais recente (tipo 1), sem histórico.",
                  "Datas e horas do dia usam o horário de Brasília; os instantes continuam em UTC.",
                  "Textos livres (como as notas das marcações) ficam na prata e nunca chegam ao ouro."],
        "none": "A lista de modelos ainda não foi publicada. Volte em alguns minutos.",
        "updated": "Gerado do projeto dbt em {when} (Brasília).",
    },
    "en": {
        "title": "dbt modelling",
        "lead": "How the data goes from raw readings to the charts: three layers (medallion) and, on top, a star schema.",
        "tab_docs": "Overview", "tab_dbt": "dbt modelling", "back": "Back to the documentation",
        "h_medal": "Medallion architecture",
        "medal": "The data goes through three layers, each with a clear rule. A mistake in one layer is fixed by rebuilding the next one, without touching the source.",
        "bronze": ("Bronze", "The data as it arrived. Tables loaded from the data lake files, with no correction at all. dbt only reads this layer; it can be rebuilt at any time from the lake."),
        "silver": ("Silver", "The data cleaned and conformed. Types fixed, duplicates removed, invalid rows dropped, and readings grouped into passes. One silver table per bronze table, no business rules."),
        "gold": ("Gold", "The data ready to answer questions: the star schema and, on top of it, small summaries. The charts on the data page come from here."),
        "h_star": "Star schema",
        "star": "In gold the data is organised into facts and dimensions. A fact is something that happened and can be measured (a reading, a pass, a mark). A dimension describes the context "
                "(when, which aircraft, which airline, how loud). Each fact points to its dimensions through keys, and any question becomes a fact joined to a few dimensions.",
        "diagram": "Facts (orange) in the middle and dimensions (blue) around them; every line is a foreign key checked by a test.",
        "grain": "Grain", "kind": "Kind", "model": "Model", "what": "What it is", "mat": "Stored as", "tests": "Tests", "cols": "Columns", "from": "Depends on",
        "kinds": {"dimension": "dimension", "fact": "fact", "mart": "mart", "staging": "staging", "intermediate": "intermediate", "source": "source"},
        "mats": {"table": "table", "view": "view"},
        "h_models": "Models by layer", "h_lineage": "Lineage",
        "lineage": "What each model depends on. Reading from the bottom up shows the path from a reading to a chart.",
        "h_quality": "Tests and quality",
        "quality": ["Dimension and fact keys are unique and never empty.",
                    "Every foreign key of a fact must exist in its dimension (relationship test).",
                    "Noise levels must stay in a plausible range, and no reading may be in the future.",
                    "The tests run on every build; if one fails, dbt stops and reports it."],
        "tests_total": "{n} tests in total today.",
        "h_rules": "Conventions",
        "rules": ["Names say the role: stg_ (staging), int_ (intermediate), dim_ (dimension), fct_ (fact), mart_ (summary).",
                  "Every model states its grain: what one row stands for.",
                  "Keys are natural and readable (ICAO address, airline name, date, hour) because they are stable and the data is small; we do not use surrogate keys.",
                  "Dimensions keep only the latest value (type 1), no history.",
                  "Dates and hours of the day use Brasília time; timestamps stay in UTC.",
                  "Free text (such as the marks' notes) stays in silver and never reaches gold."],
        "none": "The model list has not been published yet. Check back in a few minutes.",
        "updated": "Generated from the dbt project on {when} (Brasília time).",
    },
}


def _s(v, n=300) -> str:
    return str(v)[:n] if isinstance(v, (str, int, float)) else ""


def _name(v) -> str | None:
    return v if isinstance(v, str) and NAME.match(v) else None


def _models(dbt) -> list[dict]:
    out = []
    for m in (dbt.get("models") if isinstance(dbt, dict) and isinstance(dbt.get("models"), list) else [])[:60]:
        if isinstance(m, dict) and _name(m.get("name")):
            out.append(m)
    return out


def star_svg(models: list[dict], edges: list, lang: str) -> str:
    """Facts in the middle column, dimensions split on both sides, one line per foreign key."""
    e = html.escape
    kinds = {m["name"]: m.get("kind") for m in models if m.get("layer") == "gold"}
    facts = sorted(n for n, k in kinds.items() if k == "fact")
    dims = sorted(n for n, k in kinds.items() if k == "dimension")
    if not facts or not dims:
        return ""
    bw, bh, gap = 170, 28, 22
    rows = max(len(facts), (len(dims) + 1) // 2)
    h = max(rows * (bh + gap) + gap, 120)
    w = 740
    pos = {}
    for i, n in enumerate(facts):
        pos[n] = (w / 2 - bw / 2, (h - len(facts) * (bh + gap) + gap) / 2 + i * (bh + gap))
    left = dims[::2]
    right = dims[1::2]
    for col, names, x in ((0, left, 8), (1, right, w - bw - 8)):
        top = (h - len(names) * (bh + gap) + gap) / 2
        for i, n in enumerate(names):
            pos[n] = (x, top + i * (bh + gap))
    out = [f'<svg viewBox="0 0 {w} {h:.0f}" role="img" aria-label="{e(TEXT[lang]["diagram"])}" style="width:100%;height:auto;max-width:{w}px">']
    seen = set()
    for ed in edges[:80] if isinstance(edges, list) else []:
        if not isinstance(ed, dict):
            continue
        a, b = _name(ed.get("from")), _name(ed.get("to"))
        if a in pos and b in pos and (a, b) not in seen and kinds.get(a) == "fact" and kinds.get(b) == "dimension":
            seen.add((a, b))
            (ax, ay), (bx, by) = pos[a], pos[b]
            x1 = ax if bx < ax else ax + bw
            x2 = bx + bw if bx < ax else bx
            out.append(f'<line x1="{x1:.0f}" y1="{ay + bh / 2:.0f}" x2="{x2:.0f}" y2="{by + bh / 2:.0f}" stroke="#8888" stroke-width="1.5"/>')
    for n, (x, y) in pos.items():
        col = FACT if kinds.get(n) == "fact" else DIM
        out.append(f'<g><rect x="{x:.0f}" y="{y:.0f}" width="{bw}" height="{bh}" rx="6" fill="#0b1220" stroke="{col}" stroke-width="2"/>'
                   f'<text x="{x + bw / 2:.0f}" y="{y + 18:.0f}" fill="#e6edf7" font-size="12" text-anchor="middle">{e(n)}</text></g>')
    out.append("</svg>")
    return "".join(out)


def page(summary, lang: str, nonce: str, menu_css: str, menu: str, subnav: str, docs_href: str) -> str:
    t, e = TEXT[lang], html.escape
    other = "en" if lang == "pt" else "pt"
    from datetime import datetime, timedelta, timezone
    head = (f'<!doctype html><html lang="{"pt-BR" if lang == "pt" else "en"}"><meta charset=utf-8>'
            '<meta name=viewport content="width=device-width,initial-scale=1"><meta name=robots content="noindex,nofollow">'
            f'<title>{e(t["title"])}</title><style nonce="{nonce}">'
            'body{font:15px/1.55 system-ui,sans-serif;margin:1rem auto;max-width:900px;padding:0 1rem;background:#0b1220;color:#e6edf7}'
            'a{color:#7dd3fc}small{color:#9aa7ba}h2{font-size:1.2em;margin:1.8rem 0 .3rem}h3{font-size:1em;margin:1rem 0 .2rem}'
            'table{border-collapse:collapse;width:100%;font-size:14px}td,th{padding:.3rem .5rem;border-bottom:1px solid #8884;text-align:left;vertical-align:top}'
            '.w{overflow-x:auto}code{font-size:13px}.tabs a{display:inline-block;padding:.3rem .8rem;border:1px solid #8886;border-radius:8px;margin-right:.4rem;text-decoration:none}'
            '.tabs a[aria-current]{background:#1b2a44}' + menu_css + '</style>' + menu +
            f'<p><a href="{e(docs_href)}">&larr; {e(t["back"])}</a> &middot; '
            f'<a href="{PATH[other]}" hreflang="{"en" if lang == "pt" else "pt-BR"}" rel="nofollow">{"English" if lang == "pt" else "Português"}</a></p>'
            + subnav + f'<h1 style="font-size:1.5em">{e(t["title"])}</h1><p style="color:#9aa7ba">{e(t["lead"])}</p>')
    dbt = summary.get("dbt") if isinstance(summary, dict) else None
    models = _models(dbt)
    body = [f'<h2>{e(t["h_medal"])}</h2><p>{e(t["medal"])}</p><dl>']
    for key in LAYERS:
        title, text = t[key]
        body.append(f"<dt><strong>{e(title)}</strong></dt><dd>{e(text)}</dd>")
    body.append("</dl>")
    body.append(f'<h2>{e(t["h_star"])}</h2><p>{e(t["star"])}</p>')
    if models:
        svg = star_svg(models, dbt.get("relationships"), lang)
        if svg:
            body.append(svg + f'<p><small>{e(t["diagram"])}</small></p>')
        body.append(f'<h2>{e(t["h_models"])}</h2>')
        desc_key, grain_key = ("description_pt", "grain_pt") if lang == "pt" else ("description", "grain")
        for layer in LAYERS:
            ms = [m for m in models if m.get("layer") == layer]
            if layer == "bronze":
                src = [s for s in (dbt.get("sources") or []) if isinstance(s, dict) and _name(s.get("name"))] if isinstance(dbt.get("sources"), list) else []
                rows = "".join(f'<tr><td><code>{e(s["name"])}</code></td><td>{e(t["kinds"]["source"])}</td><td>{e(_s(s.get("description")))}</td></tr>' for s in src)
                if rows:
                    body.append(f'<h3>{e(t[layer][0])}</h3><div class=w><table><thead><tr><th>{e(t["model"])}</th><th>{e(t["kind"])}</th><th>{e(t["what"])}</th></tr></thead><tbody>{rows}</tbody></table></div>')
                continue
            if not ms:
                continue
            rows = "".join(
                f'<tr><td><code>{e(m["name"])}</code></td><td>{e(t["kinds"].get(_s(m.get("kind"), 20), _s(m.get("kind"), 20)))}</td>'
                f'<td>{e(_s(m.get(grain_key) or m.get("grain"), 120))}</td><td>{e(_s(m.get(desc_key) or m.get("description")))}</td>'
                f'<td>{e(t["mats"].get(_s(m.get("materialized"), 12), _s(m.get("materialized"), 12)))}</td><td>{int(m["tests"]) if isinstance(m.get("tests"), int) else 0}</td></tr>'
                for m in ms)
            body.append(f'<h3>{e(t[layer][0])}</h3><div class=w><table><thead><tr><th>{e(t["model"])}</th><th>{e(t["kind"])}</th><th>{e(t["grain"])}</th>'
                        f'<th>{e(t["what"])}</th><th>{e(t["mat"])}</th><th>{e(t["tests"])}</th></tr></thead><tbody>{rows}</tbody></table></div>')
        body.append(f'<h2>{e(t["h_lineage"])}</h2><p>{e(t["lineage"])}</p><div class=w><table><thead><tr><th>{e(t["model"])}</th><th>{e(t["from"])}</th></tr></thead><tbody>')
        for m in models:
            deps = [d for d in (m.get("depends_on") if isinstance(m.get("depends_on"), list) else []) if _name(d)]
            body.append(f'<tr><td><code>{e(m["name"])}</code></td><td>{", ".join("<code>" + e(d) + "</code>" for d in deps) or "-"}</td></tr>')
        body.append("</tbody></table></div>")
    else:
        body.append(f'<p><small>{e(t["none"])}</small></p>')
    n = dbt.get("tests_total") if isinstance(dbt, dict) and isinstance(dbt.get("tests_total"), int) else None
    body.append(f'<h2>{e(t["h_quality"])}</h2><ul>' + "".join(f"<li>{e(x)}</li>" for x in t["quality"]) + "</ul>")
    if n is not None:
        body.append(f'<p><small>{e(t["tests_total"].format(n=n))}</small></p>')
    body.append(f'<h2>{e(t["h_rules"])}</h2><ul>' + "".join(f"<li>{e(x)}</li>" for x in t["rules"]) + "</ul>")
    gen = summary.get("generated_at") if isinstance(summary, dict) else None
    if isinstance(gen, str):
        try:
            when = (datetime.strptime(gen, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) + timedelta(hours=-3)).strftime("%Y-%m-%d %H:%M")
            body.append(f'<p><small>{e(t["updated"].format(when=when))}</small></p>')
        except ValueError:
            pass
    return head + "".join(body)
