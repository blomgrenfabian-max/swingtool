"""Kostnadsmodeller. Alla belopp för en position på POSITION kronor.

AKTIE (Avanza, courtageklass Mini – billigast för affärer under ~15 600 kr):
    courtage 0,25 % per köp och per sälj, minst 1 kr
    spread: halva spreaden betalas vid köp, halva vid sälj (= hela spreaden per tur-och-retur)
    Bara långa affärer (blankning av aktier är inget alternativ här).

CERTIFIKAT (Bull/Bear med daglig hävstång, t.ex. "BULL BOL X2"):
    courtage 0 kr för order över 1 000 kr
    spread på certifikatet (antagande, kontrollera på respektive certifikat)
    hävstången nollställs varje dag: certifikatets dagsavkastning = L x aktiens dagsavkastning
      -> i sidledes, svängig marknad tappar certifikatet värde (volatility decay)
    finansieringskostnad + avgift, dras dagligen (antagande: 1 %/år + (L-1) x 3 %/år)
    om aktien rör sig mer än 1/L mot dig på en dag blir certifikatet ~värdelöst (golv vid 0)

SIFFRORNA ÄR ANTAGANDEN – se ASSUMPTIONS nedan och ändra dem om du vet bättre.
"""
from __future__ import annotations

import pandas as pd

POSITION = 10_000          # kronor per affär

ASSUMPTIONS = {
    "courtage_pct": 0.0025,      # Avanza Mini
    "courtage_min": 1.0,
    "spread_omxs30": 0.0010,     # 0,10 % för de mest omsatta
    "spread_other": 0.0025,      # 0,25 % för övriga Large Cap
    "cert": {                    # hävstång: (spread på certifikatet, årskostnad)
        2: (0.003, 0.01 + 1 * 0.03),
        5: (0.005, 0.01 + 4 * 0.03),
    },
}


# Avanzas courtageklasser: (procent, minimum i kr). Källa: isk-guiden.se, dec 2026.
AVANZA_CLASSES = {"Mini": (0.0025, 1), "Small": (0.0015, 39), "Medium": (0.00069, 69),
                  "Fast pris": (0.0, 99)}


def avanza_courtage(amount: float) -> float:
    """Courtage för en order på `amount` kr i den billigaste klassen för den storleken.

    (Avanza tillåter byte av klass samma dag; i praktiken har man en klass åt gången.)
    """
    return min(max(minimum, pct * amount) if pct else minimum
               for pct, minimum in AVANZA_CLASSES.values())


def stock_cost_kr(spread: float) -> float:
    """Total kostnad i kronor för köp + sälj av en aktieposition."""
    a = ASSUMPTIONS
    courtage = max(a["courtage_min"], a["courtage_pct"] * POSITION)
    return 2 * courtage + spread * POSITION


def stock_net_ret(trades: pd.DataFrame, spread: pd.Series) -> pd.Series:
    """Nettoavkastning (andel av POSITION) för aktieaffärer. NaN för korta affärer."""
    cost = spread.map(stock_cost_kr) / POSITION
    net = trades["gross_ret"] - cost
    return net.where(trades["direction"] == 1)


def cert_net_ret(df: pd.DataFrame, t: dict, leverage: int) -> float:
    """Simulera ett certifikat med daglig hävstång över affärens dagar.

    Vi följer aktiens kurs: från entrékursen (öppning) till första dagens
    stängning, sedan stängning till stängning, och sista dagen till utgångskursen.
    """
    spread, annual = ASSUMPTIONS["cert"][leverage]
    C = df["Close"].to_numpy()
    e, x, d = t["e"], t["x"], t["direction"]

    value = 1.0
    prev = t["entry"]
    for j in range(e, x + 1):
        price = t["exit"] if j == x else C[j]
        day_ret = d * (price / prev - 1)                  # aktiens rörelse i vår riktning
        value *= max(0.0, 1 + leverage * day_ret)         # kan inte bli negativt
        if j < x:
            value *= 1 - annual / 252                     # kostnad per natt
        prev = price
    return value - 1 - spread


def add_cert_returns(df: pd.DataFrame, trades: pd.DataFrame) -> pd.DataFrame:
    """Lägg till kolumner cert_x2 och cert_x5 (nettoavkastning per affär)."""
    for lev in ASSUMPTIONS["cert"]:
        trades[f"cert_x{lev}"] = [cert_net_ret(df, t, lev) for t in trades.to_dict("records")]
    return trades
