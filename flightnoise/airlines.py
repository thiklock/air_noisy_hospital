"""Airline name from the 3-letter ICAO prefix of an ADS-B callsign (e.g. TAM3040 -> LATAM)."""
from __future__ import annotations

import re

AIRLINES = {
    # Brazil / South America
    "TAM": "LATAM Brasil", "LAN": "LATAM Chile", "LPE": "LATAM Peru", "GLO": "GOL",
    "AZU": "Azul", "PTB": "Passaredo", "VRN": "VoePass", "TTL": "Total Linhas Aéreas",
    "ARG": "Aerolíneas Argentinas", "AVA": "Avianca", "CMP": "Copa Airlines", "SKU": "Sky Airline",
    "BOV": "Boliviana de Aviación", "PLM": "Paranair", "LCO": "LATAM Cargo",
    # North America
    "UAL": "United", "AAL": "American", "DAL": "Delta", "ACA": "Air Canada", "SWA": "Southwest",
    "FDX": "FedEx", "UPS": "UPS", "GTI": "Atlas Air",
    # Europe / Middle East / Africa / Asia
    "UAE": "Emirates", "QTR": "Qatar Airways", "ETD": "Etihad", "AFR": "Air France", "KLM": "KLM",
    "DLH": "Lufthansa", "BAW": "British Airways", "IBE": "Iberia", "TAP": "TAP Air Portugal",
    "THY": "Turkish Airlines", "ETH": "Ethiopian", "SAA": "South African", "ITY": "ITA Airways",
    "SWR": "Swiss", "CLX": "Cargolux", "GEC": "Lufthansa Cargo", "DHK": "DHL Air",
}

_CALL = re.compile(r"^([A-Z]{3})\d")


def airline_for(callsign: str) -> str:
    cs = (callsign or "").strip().upper()
    m = _CALL.match(cs)
    if not m:
        return "Private / general aviation" if cs else "Unknown"
    return AIRLINES.get(m.group(1), f"Unknown airline ({m.group(1)})")
