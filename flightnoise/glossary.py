"""Page texts in English and Brazilian Portuguese, including the hover glossary.

Everything here is static, trusted text. The page inserts glossary entries with the numbers from the
running configuration ({aud}, {lo}, {hi}, {radius}) so the explanations always match the real thresholds.
"""
from __future__ import annotations

import json

LANGS = ("en", "pt")

# key -> {lang: (title, explanation)}
GLOSSARY: dict[str, dict[str, tuple[str, str]]] = {
    "flight": {
        "en": ("Flight", "The flight number or callsign the aircraft is broadcasting (for example GLO1234), or its registration for private aircraft."),
        "pt": ("Voo", "Número do voo ou indicativo de chamada que a aeronave transmite (por exemplo GLO1234), ou a matrícula, no caso de aeronaves particulares."),
    },
    "airline": {
        "en": ("Airline", "Operator guessed from the callsign prefix. Private and general aviation aircraft have no airline."),
        "pt": ("Companhia", "Operadora deduzida pelo prefixo do indicativo. Aeronaves particulares e da aviação geral não têm companhia."),
    },
    "type": {
        "en": ("Aircraft type", "ICAO aircraft type code, for example A320 (Airbus A320), B738 (Boeing 737-800), PC12 (Pilatus PC-12), R44 (Robinson R44 helicopter)."),
        "pt": ("Tipo de aeronave", "Código ICAO do tipo da aeronave, por exemplo A320 (Airbus A320), B738 (Boeing 737-800), PC12 (Pilatus PC-12), R44 (helicóptero Robinson R44)."),
    },
    "class": {
        "en": ("Class", "Rough noise class used by the estimate: heavy (large widebody jets), jet (airliners), bizjet, turboprop, helicopter, light (small propeller planes) or unknown. Each class has a typical level at 300 m directly below: heavy 100, helicopter 92, jet 94, turboprop 88, bizjet 88, light 80, unknown 90 dBA."),
        "pt": ("Classe", "Classe de ruído aproximada usada na estimativa: heavy (jatos grandes de dois corredores), jet (jatos comerciais), bizjet (jato executivo), turboprop (turboélice), helicopter (helicóptero), light (aviões pequenos a hélice) ou unknown (desconhecida). Cada classe tem um nível típico a 300 m diretamente abaixo: heavy 100, helicopter 92, jet 94, turboprop 88, bizjet 88, light 80, unknown 90 dBA."),
    },
    "from": {
        "en": ("From", "Compass direction, as seen from the hospital, where the aircraft is right now (N, NE, E, SE, S, SW, W, NW)."),
        "pt": ("De", "Direção da bússola, vista do hospital, em que a aeronave está agora (N, NE, L, SE, S, SO, O, NO)."),
    },
    "now_km": {
        "en": ("Distance now", "Straight-line distance in kilometres between the aircraft and the hospital at this moment."),
        "pt": ("Distância agora", "Distância em linha reta, em quilômetros, entre a aeronave e o hospital neste momento."),
    },
    "cpa_m": {
        "en": ("CPA, closest point of approach", "The smallest distance, in metres, the aircraft is predicted to reach from the hospital if it keeps its current speed and heading. The noise estimate uses this distance. A small number means it passes close."),
        "pt": ("CPA, ponto de maior aproximação", "A menor distância, em metros, que a aeronave deve atingir do hospital se mantiver a velocidade e o rumo atuais. A estimativa de ruído usa essa distância. Um número pequeno significa que ela passa perto."),
    },
    "in_s": {
        "en": ("In (seconds)", "Seconds until the aircraft reaches its closest point to the hospital. 0 means it is at or past that point now."),
        "pt": ("Em (segundos)", "Segundos até a aeronave chegar ao ponto mais próximo do hospital. 0 significa que ela já está nesse ponto ou passou dele."),
    },
    "agl_m": {
        "en": ("AGL, above ground level", "Height of the aircraft above the ground, in metres, at the closest point. Lower means louder on the ground."),
        "pt": ("AGL, altura sobre o solo", "Altura da aeronave acima do solo, em metros, no ponto mais próximo. Quanto mais baixo, mais ruído no chão."),
    },
    "dba": {
        "en": ("dBA, estimated noise", "Estimated sound level at the hospital, in A-weighted decibels (dBA), which follows how the human ear hears. It is a rough estimate, not a measurement: the typical level of the aircraft class at 300 m, minus 20 x log10(distance / 300 m) for spreading, minus 2 dB per km for air absorption. A normal conversation is about 60 dBA; a busy street about 70 dBA. Every +10 dBA sounds about twice as loud."),
        "pt": ("dBA, ruído estimado", "Nível de som estimado no hospital, em decibéis ponderados A (dBA), que acompanham a forma como o ouvido humano percebe o som. É uma estimativa aproximada, não uma medição: o nível típico da classe da aeronave a 300 m, menos 20 x log10(distância / 300 m) pela dispersão, menos 2 dB por km pela absorção do ar. Uma conversa normal tem cerca de 60 dBA; uma rua movimentada, cerca de 70 dBA. Cada +10 dBA soa cerca de duas vezes mais alto."),
    },
    "severity": {
        "en": ("Severity", "How the estimated level at the closest point is rated: quiet (under {lo} dBA), noticeable ({lo} to {hi} dBA), loud ({hi} dBA or more). The row colour follows it: yellow = noticeable, red = loud."),
        "pt": ("Gravidade", "Como o nível estimado no ponto mais próximo é classificado: silencioso (abaixo de {lo} dBA), perceptível ({lo} a {hi} dBA), alto ({hi} dBA ou mais). A cor da linha acompanha: amarelo = perceptível, vermelho = alto."),
    },
    "route": {
        "en": ("Route", "Opens this flight on the public ADS-B map (globe.adsb.fi) in a new tab, to see where it came from and where it is going."),
        "pt": ("Rota", "Abre este voo no mapa público ADS-B (globe.adsb.fi) em uma nova aba, para ver de onde veio e para onde vai."),
    },
    "hearing": {
        "en": ("Hearing now", "Flashing red means the estimated level at the hospital right now is {aud} dBA or more, the level at which an aircraft can be heard outdoors."),
        "pt": ("Audível agora", "Vermelho piscando significa que o nível estimado no hospital neste momento é de {aud} dBA ou mais, o nível em que uma aeronave pode ser ouvida ao ar livre."),
    },
    "adsb": {
        "en": ("ADS-B", "The position signal aircraft broadcast. This page reads it from the public service adsb.fi, so only aircraft that broadcast are shown, and positions can be a few seconds old."),
        "pt": ("ADS-B", "O sinal de posição que as aeronaves transmitem. Esta página o lê do serviço público adsb.fi, então só aparecem aeronaves que transmitem, e as posições podem ter alguns segundos de atraso."),
    },
    "radius": {
        "en": ("Radius", "Only aircraft within {radius} km of the hospital are counted and shown."),
        "pt": ("Raio", "Só aeronaves a até {radius} km do hospital são contadas e mostradas."),
    },
    "detected": {
        "en": ("Flights detected", "Different aircraft seen within {radius} km of the hospital so far today. Each aircraft is counted once per day."),
        "pt": ("Voos detectados", "Aeronaves diferentes vistas a até {radius} km do hospital até agora hoje. Cada aeronave é contada uma vez por dia."),
    },
    "disturbed": {
        "en": ("Flights that disturbed", "Aircraft whose estimated level at the hospital reached {aud} dBA or more at some moment today, which means they could be heard."),
        "pt": ("Voos que incomodaram", "Aeronaves cujo nível estimado no hospital chegou a {aud} dBA ou mais em algum momento hoje, ou seja, podiam ser ouvidas."),
    },
    "loudest": {
        "en": ("Loudest", "The highest estimated level of the day and the flight that caused it."),
        "pt": ("Mais alto", "O maior nível estimado do dia e o voo que o causou."),
    },
    "time": {
        "en": ("Time disturbed", "Total time today during which at least one aircraft was estimated at {aud} dBA or more at the hospital. Overlapping flights are not counted twice."),
        "pt": ("Tempo incomodado", "Tempo total hoje em que pelo menos uma aeronave ficou estimada em {aud} dBA ou mais no hospital. Voos sobrepostos não são contados duas vezes."),
    },
    "hours": {
        "en": ("Hours chart", "One bar for each hour of the day, from 00 to 23. Taller means more minutes disturbed in that hour; red means at least some disturbance."),
        "pt": ("Gráfico por hora", "Uma barra para cada hora do dia, de 00 a 23. Mais alta significa mais minutos de incômodo naquela hora; vermelho significa que houve algum incômodo."),
    },
    "heard": {
        "en": ("I hear it", "Saves a private record that you could hear the selected flight, with the time and the estimated level. Use it as evidence when complaining. Only on the private site."),
        "pt": ("Eu ouço", "Salva um registro privado de que você ouviu o voo selecionado, com a hora e o nível estimado. Serve como prova numa reclamação. Só no site privado."),
    },
    "quiet": {
        "en": ("I can't hear it", "Saves a private record that you could not hear the selected flight. It helps check whether the estimate is too high. Only on the private site."),
        "pt": ("Eu não ouço", "Salva um registro privado de que você não ouviu o voo selecionado. Ajuda a conferir se a estimativa está alta demais. Só no site privado."),
    },
}

UI: dict[str, dict[str, str]] = {
    "en": {
        "title": "Flights disturbing the rest and agonizing the patients of Hospital Florianópolis",
        "intro": "Live monitoring of aircraft noise over Hospital Florianópolis (Canto): flights within {radius} km, estimated noise level in dBA, hours disturbed, and a glossary for every term. Public ADS-B data from adsb.fi.", "today": "Today at the hospital", "within": "within {radius} km",
        "audible": "audible: est. {aud} dBA or more", "detected": "Flights detected",
        "disturbed": "Flights that disturbed", "loudest": "Loudest", "time": "Time disturbed",
        "hours": "hours of the day, 00 to 23 (red = disturbed)", "hourDist": "%m min disturbed", "hourQuiet": "no disturbance", "hearingNow": "HEARING NOW:",
        "where": "Where it is relative to you", "click": "Click a flight.", "none": "No aircraft on a pass.",
        "hear": "🔊 I hear it (mark noisy)", "cant": "🔇 I can't hear it",
        "marksNote": "Marks the plane selected in the table (or the nearest one). Saved privately.",
        "history": "View history", "kmAway": "km away, from", "closest": "Closest", "in": "in", "estimated": "Estimated",
        "photo": "Photo", "route": "route", "map": "map", "help": "Hover over (or tap) the underlined terms for an explanation.",
        "saved": "Saved", "heardWord": "heard", "couldNot": "could not hear", "away": "m away", "noAc": "Saved (no aircraft found)",
        "error": "Error", "min": "min", "h": "h", "law": "Footnote: aircraft noise legislation and where to complain (Brazil), in English",
        "col_flight": "flight", "col_airline": "airline", "col_type": "type", "col_class": "class", "col_from": "from",
        "col_now_km": "now_km", "col_cpa_m": "cpa_m", "col_in_s": "in_s", "col_agl_m": "agl_m", "col_dba": "dba", "col_severity": "severity",
        "quietW": "quiet", "noticeableW": "noticeable", "loudW": "loud", "language": "Language", "cookies": "Cookies",
        "consent": "May we use Google Analytics (cookies) to count visits? Nothing is sent to Google unless you accept.", "accept": "Accept", "decline": "Decline",
    },
    "pt": {
        "title": "Voos perturbando o descanso e agoniando os pacientes do Hospital Florianópolis",
        "intro": "Monitoramento em tempo real do ruído de aeronaves sobre o Hospital Florianópolis (Canto): voos num raio de {radius} km, nível de ruído estimado em dBA, horas de incômodo e um glossário de cada termo. Dados públicos de ADS-B (adsb.fi).", "today": "Hoje no hospital", "within": "dentro de {radius} km",
        "audible": "audível: est. {aud} dBA ou mais", "detected": "Voos detectados",
        "disturbed": "Voos que incomodaram", "loudest": "Mais alto", "time": "Tempo incomodado",
        "hours": "horas do dia, 00 a 23 (vermelho = incomodou)", "hourDist": "%m min de incômodo", "hourQuiet": "sem incômodo", "hearingNow": "AUDÍVEL AGORA:",
        "where": "Onde está em relação a você", "click": "Clique em um voo.", "none": "Nenhuma aeronave em passagem.",
        "hear": "🔊 Eu ouço (marcar ruído)", "cant": "🔇 Eu não ouço",
        "marksNote": "Marca o avião selecionado na tabela (ou o mais próximo). Salvo de forma privada.",
        "history": "Ver histórico", "kmAway": "km de distância, vindo de", "closest": "Mais próximo", "in": "em", "estimated": "Estimado",
        "photo": "Foto", "route": "rota", "map": "mapa", "help": "Passe o mouse (ou toque) sobre os termos sublinhados para ver a explicação.",
        "saved": "Salvo", "heardWord": "ouvido", "couldNot": "não ouvido", "away": "m de distância", "noAc": "Salvo (nenhuma aeronave encontrada)",
        "error": "Erro", "min": "min", "h": "h", "law": "Nota: legislação de ruído aeronáutico e onde reclamar (Brasil), em inglês",
        "col_flight": "voo", "col_airline": "companhia", "col_type": "tipo", "col_class": "classe", "col_from": "de",
        "col_now_km": "agora_km", "col_cpa_m": "cpa_m", "col_in_s": "em_s", "col_agl_m": "agl_m", "col_dba": "dba", "col_severity": "gravidade",
        "quietW": "silencioso", "noticeableW": "perceptível", "loudW": "alto", "language": "Idioma", "cookies": "Cookies",
        "consent": "Podemos usar o Google Analytics (cookies) para contar as visitas? Nada é enviado ao Google se você não aceitar.", "accept": "Aceitar", "decline": "Recusar",
    },
}

# Compass points as shown in the table.
COMPASS_PT = {"N": "N", "NE": "NE", "E": "L", "SE": "SE", "S": "S", "SW": "SO", "W": "O", "NW": "NO"}


def bundle(cfg: dict) -> str:
    """JSON for the page, safe to embed inside a <script> element."""
    limits = {"aud": cfg["alert"].get("audible_dba", 50.0), "lo": cfg["alert"]["noticeable_dba"],
              "hi": cfg["alert"]["loud_dba"], "radius": cfg["source"]["radius_km"]}
    data = {"g": {k: {lang: {"t": v[0], "d": v[1]} for lang, v in per.items()} for k, per in GLOSSARY.items()},
            "ui": UI, "compass": {"en": {}, "pt": COMPASS_PT}, "lim": limits}
    return json.dumps(data, ensure_ascii=True).replace("</", "<\\/")


def seo(cfg: dict) -> dict:
    """Server-rendered texts (Portuguese, the default) so search engines see real content without running scripts."""
    pt = UI["pt"]
    return {"title": pt["title"], "intro": pt["intro"].replace("{radius}", str(cfg["source"]["radius_km"]))}
