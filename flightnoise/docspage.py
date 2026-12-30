"""Public documentation page: what the project is, how the monitor works, and what the data is.

All text is static and trusted. Numbers come from the running configuration through the same placeholders as the FAQ
({aud} {lo} {hi} {radius} {dradius}), so this page can never disagree with the real thresholds (see tests/test_texts.py)."""
import html

from . import glossary

PATH = {"pt": "/documentacao", "en": "/en/docs"}
LINK = {"pt": "Documentação", "en": "Documentation"}

# per language: (page title, lead, [(section id, heading, [paragraph | list of items])])
DOC = {
    "pt": (
        "Documentação",
        "Como este projeto funciona, do aviso no céu até os gráficos desta página. Tudo aqui descreve o que o site realmente faz hoje.",
        [
            ("projeto", "O projeto", [
                "O monitor de ruído de aeronaves acompanha, quase em tempo real, os aviões que passam perto do hospital e estima quanto barulho cada um faz no local. "
                "Ele nasceu para responder a uma pergunta simples: quando um avião passa, dá para ouvir? E com que frequência isso acontece?",
                "O site público é só leitura: qualquer pessoa vê o painel, a lista de tentativas de invasão e os dados resumidos. "
                "Existe também uma versão privada, só da pessoa que mantém o projeto, onde se marca \"estou ouvindo\" ou \"não estou ouvindo\" um avião.",
            ]),
            ("monitor", "O monitor", [
                "A cada leitura, o monitor pede a uma fonte pública de dados ADS-B (adsb.fi) todas as aeronaves num raio de {radius} km do hospital. "
                "ADS-B é o sinal que quase todo avião comercial transmite com sua posição, altitude e velocidade. Aeronaves sem transmissor não aparecem.",
                "Para cada aeronave, o monitor calcula o ponto de maior aproximação (CPA): a menor distância que ela terá do hospital se mantiver a velocidade e o rumo atuais, "
                "em linha reta. A partir dele estima o ruído em dBA (decibéis que seguem o ouvido humano):",
                [
                    "parte do nível típico da classe da aeronave (jato, turboélice, helicóptero etc.) a 300 m;",
                    "subtrai a perda por distância (20 x log10 da distância dividida por 300 m);",
                    "subtrai 2 dB por quilômetro pela absorção do ar.",
                ],
                "A estimativa é aproximada, não uma medição. A gravidade usa o nível no ponto mais próximo: silencioso (abaixo de {lo} dBA), perceptível ({lo} a {hi} dBA) "
                "e alto ({hi} dBA ou mais). Um voo conta como incômodo quando o nível estimado agora chega a {aud} dBA e a aeronave está a menos de {dradius} km.",
                "O painel mostra também o balanço do dia: voos, o mais alto e quantos minutos houve avião audível. O tempo incomodado é amostrado uma vez por minuto, "
                "então tem um minuto de erro por evento.",
            ]),
            ("marcacoes", "As marcações", [
                "Na versão privada, quem está no local aperta um botão quando ouve um avião, ou quando um avião aparece e não dá para ouvir. "
                "Cada marcação guarda a hora e o avião mais provável. Elas servem para calibrar o modelo: se ele estima barulho alto onde ninguém ouviu nada, está pessimista.",
                "A versão pública não tem botões de marcar e não guarda nada sobre quem a visita.",
            ]),
            ("dados", "Os dados", [
                "Os dados passam por uma plataforma de dados própria, em camadas:",
                [
                    "a cada minuto, uma fotografia de todas as aeronaves acompanhadas, com a estimativa de ruído, vai para um data lake (arquivos Parquet por dia);",
                    "a cada poucos minutos esses arquivos são carregados num data warehouse (BigQuery), junto com as marcações;",
                    "o dbt transforma as leituras em tabelas prontas: uma linha por visita de avião (uma \"passagem\": leituras seguidas, sem intervalo maior que 10 minutos) "
                    "e uma por marcação, ligada à passagem a que se refere;",
                    "a cada meia hora, só os totais são publicados para esta página: voos por dia e por hora, companhias mais frequentes e a comparação entre o modelo e quem ouviu.",
                ],
                "A página de dados mostra apenas totais, nada que identifique uma casa ou uma pessoa. As leituras por trás desta página começaram em 30/12/2026, então os gráficos ficam mais úteis com o tempo. "
                "As marcações mais antigas ainda não se ligam a nenhuma passagem, porque são de antes das leituras.",
                "Voos por dia e por hora contam passagens, não leituras. \"Minutos incomodados\" é o número de leituras com avião audível vezes o intervalo de um minuto.",
            ]),
            ("limites", "Limites", [
                [
                    "A estimativa de ruído é um modelo simples; ainda não foi calibrada com medições de verdade.",
                    "A trajetória é uma reta a partir da posição e do rumo atuais; curvas e arremetidas não são previstas.",
                    "Só aparecem aeronaves que transmitem ADS-B e que a fonte pública recebe; a fonte pode limitar o número de consultas por minuto.",
                    "Vento, relevo, prédios e o som de fundo mudam o que se ouve de verdade.",
                ],
            ]),
            ("privacidade", "Privacidade e segurança", [
                "O site público é só leitura e não guarda senha nem chave. Tentativas de invasão (caminhos que só scanners pedem, métodos proibidos, senhas erradas) ficam registradas com o endereço IP e aparecem na página pública de tentativas de invasão. "
                "Os registros de acesso do servidor, que podem conter o endereço IP de quem visita, são mantidos por apenas 24 horas. "
                "O Google Analytics, quando ligado, só carrega na página inicial e depois do consentimento.",
            ]),
        ],
    ),
    "en": (
        "Documentation",
        "How this project works, from the plane in the sky to the charts on this site. Everything here describes what the site actually does today.",
        [
            ("project", "The project", [
                "The aircraft noise monitor follows, almost in real time, the planes that pass near the hospital and estimates how much noise each one makes there. "
                "It exists to answer a simple question: when a plane passes, can you hear it? And how often does that happen?",
                "The public site is read-only: anyone can see the dashboard, the list of break-in attempts and the summarised data. "
                "There is also a private version, for the person who maintains the project, where a plane can be marked as \"I hear it\" or \"I can't hear it\".",
            ]),
            ("monitor", "The monitor", [
                "On every reading the monitor asks a public ADS-B data source (adsb.fi) for every aircraft within {radius} km of the hospital. "
                "ADS-B is the signal nearly every airliner broadcasts with its position, altitude and speed. Aircraft without a transmitter do not show up.",
                "For each aircraft the monitor computes the closest point of approach (CPA): the smallest distance it will have from the hospital if it keeps its current speed and heading, "
                "in a straight line. From that it estimates the noise in dBA (decibels that follow the human ear):",
                [
                    "it starts from the typical level of the aircraft's class (jet, turboprop, helicopter and so on) at 300 m;",
                    "subtracts the loss from distance (20 x log10 of the distance divided by 300 m);",
                    "subtracts 2 dB per kilometre for air absorption.",
                ],
                "The estimate is rough, not a measurement. Severity uses the level at the closest point: quiet (under {lo} dBA), noticeable ({lo} to {hi} dBA) "
                "and loud ({hi} dBA or more). A flight counts as disturbing when the estimated level right now reaches {aud} dBA and the aircraft is within {dradius} km.",
                "The dashboard also shows the day's tally: flights, the loudest, and how many minutes an audible plane was around. Time disturbed is sampled once a minute, "
                "so each event can be off by about a minute.",
            ]),
            ("marks", "The marks", [
                "In the private version, whoever is on site presses a button when they hear a plane, or when a plane shows up and cannot be heard. "
                "Each mark keeps the time and the most likely aircraft. Marks calibrate the model: if it estimates loud noise where nobody heard anything, it is too pessimistic.",
                "The public version has no mark buttons and stores nothing about its visitors.",
            ]),
            ("data", "The data", [
                "The data goes through a data platform of our own, in layers:",
                [
                    "every minute, a snapshot of every tracked aircraft, with its noise estimate, goes into a data lake (Parquet files, one folder per day);",
                    "every few minutes those files are loaded into a data warehouse (BigQuery), together with the marks;",
                    "dbt turns the readings into ready-made tables: one row per plane visit (a \"pass\": consecutive readings with no gap longer than 10 minutes) "
                    "and one per mark, linked to the pass it refers to;",
                    "every half hour only the totals are published for the data page: flights per day and per hour, the most frequent airlines, and the comparison between the model and what people heard.",
                ],
                "The data page shows totals only, nothing that identifies a home or a person. The readings behind this page started on 2026-12-30, so the charts get more useful over time. "
                "Older marks do not match any pass yet, because they predate the readings.",
                "Flights per day and per hour count passes, not readings. \"Minutes disturbed\" is the number of readings with an audible plane times the one-minute interval.",
            ]),
            ("limits", "Limits", [
                [
                    "The noise estimate is a simple model; it has not yet been calibrated with real measurements.",
                    "The path is a straight line from the current position and heading; turns and go-arounds are not predicted.",
                    "Only aircraft that transmit ADS-B and that the public source receives appear; the source may limit how many requests per minute it answers.",
                    "Wind, terrain, buildings and background sound change what you really hear.",
                ],
            ]),
            ("security", "Privacy and security", [
                "The public site is read-only and holds no password or key. Break-in attempts (paths only scanners ask for, forbidden methods, wrong passwords) are logged with the IP address and shown on the public break-in attempts page. "
                "The server's access logs, which can contain a visitor's IP address, are kept for only 24 hours. "
                "Google Analytics, when switched on, loads only on the home page and only after consent.",
            ]),
        ],
    ),
}


def subnav(lang: str, current: str) -> str:
    """The sub-tabs of the documentation: overview and dbt modelling."""
    from . import dbtpage                         # noqa: PLC0415 (dbtpage does not import this module)
    items = [("docs", PATH[lang], {"pt": "Visão geral", "en": "Overview"}[lang]), ("dbt", dbtpage.PATH[lang], dbtpage.TEXT[lang]["tab_dbt"])]
    return ('<nav class=tabs>' + "".join(f'<a href="{h}"{" aria-current=page" if k == current else ""}>{html.escape(n)}</a>' for k, h, n in items) + "</nav>")


def page(cfg: dict, lang: str, nonce: str, menu_css: str, menu: str, links: dict) -> str:
    """links: {key: href} of the sibling pages in this language, for the "see also" list."""
    e = html.escape
    lim = glossary._lim(cfg, lang)
    title, lead, sections = DOC[lang]
    other = "en" if lang == "pt" else "pt"
    toc = "".join(f'<li><a href="#{e(sid)}">{e(h)}</a></li>' for sid, h, _ in sections)
    out = []
    for sid, h, blocks in sections:
        out.append(f'<h2 id="{e(sid)}">{e(h)}</h2>')
        for b in blocks:
            if isinstance(b, list):
                out.append("<ul>" + "".join(f"<li>{e(glossary._fill(i, lim))}</li>" for i in b) + "</ul>")
            else:
                out.append(f"<p>{e(glossary._fill(b, lim))}</p>")
    see = {"pt": "Veja também", "en": "See also"}[lang]
    names = {"home": {"pt": "Monitor de ruído", "en": "Noise monitor"}, "data": {"pt": "Dados do monitor", "en": "Monitor data"},
             "attackers": {"pt": "Tentativas de invasão", "en": "Blocked break-in attempts"}}
    alsol = "".join(f'<li><a href="{e(h)}">{e(names[k][lang])}</a></li>' for k, h in links.items() if k in names)
    return (f'<!doctype html><html lang="{"pt-BR" if lang == "pt" else "en"}"><meta charset=utf-8>'
            '<meta name=viewport content="width=device-width,initial-scale=1"><meta name=robots content="noindex,nofollow">'
            f'<title>{e(title)}</title><style nonce="{nonce}">'
            'body{font:15px/1.55 system-ui,sans-serif;margin:1rem auto;max-width:760px;padding:0 1rem;background:#0b1220;color:#e6edf7}'
            'a{color:#7dd3fc}small{color:#9aa7ba}h2{font-size:1.2em;margin:1.8rem 0 .3rem}nav.toc ul{padding-left:1.1rem}li{margin:.25rem 0}'
            + '.tabs{margin:.8rem 0}.tabs a{display:inline-block;padding:.3rem .8rem;border:1px solid #8886;border-radius:8px;margin-right:.4rem;text-decoration:none}.tabs a[aria-current]{background:#1b2a44}' + menu_css + '</style>' + menu +
            f'<p><a href="{"/" if lang == "pt" else "/en"}">&larr; {e(names["home"][lang])}</a> &middot; '
            f'<a href="{PATH[other]}" hreflang="{"en" if lang == "pt" else "pt-BR"}" rel="nofollow">{"English" if lang == "pt" else "Português"}</a></p>' +
            subnav(lang, "docs") + f'<h1 style="font-size:1.5em">{e(title)}</h1><p style="color:#9aa7ba">{e(lead)}</p>'
            f'<nav class=toc><ul>{toc}</ul></nav>' + "".join(out) +
            f'<h2>{e(see)}</h2><ul>{alsol}</ul>')
