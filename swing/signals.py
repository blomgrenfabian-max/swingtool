"""Signalregler (kandidater) för fas 2.

Varje regel går igenom en akties historik och returnerar "kandidater": dagar då
regeln säger köp (lång, direction=+1) eller blanka/bear (kort, direction=-1).
För varje kandidat sparas:
    i          radnummer för signaldagen (vi agerar nästa dags öppning)
    direction  +1 = lång (aktie/bull), -1 = kort (bear-certifikat)
    anchor     nivån som stoppen placeras bakom (brutet motstånd, stödet som höll ...)
    target     nästa nivå i affärens riktning (NaN om ingen finns -> 3R används)

Stopp och risk/reward räknas först i simulatorn, eftersom de beror på
parametrar (k = antal ATR bakom nivån, min_rr) som vi testar olika värden på.

Alla regler använder bara nivåer kända dagen FÖRE signalen och indikatorer
till och med signaldagens stängning – ingen framtidsdata.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

STRATEGIES = ["breakout_long", "pullback_long", "breakdown_short", "rally_short"]
DESCRIPTIONS = {
    "breakout_long": "Utbrott (lång): stänger över motstånd, volym > snitt, RSI 40-65, över MA200",
    "pullback_long": "Rekyl (lång): upptrend, dyker ned mot stöd men stänger över, RSI < 55",
    "breakdown_short": "Nedbrott (kort/bear): stänger under stöd, volym > snitt, RSI 35-60, under MA200",
    "rally_short": "Studs (kort/bear): nedtrend, når upp mot motstånd men stänger under, RSI > 45",
    "donchian_long": "Ny 50-dagarstopp (lång): stänger över högsta kursen senaste 50 dagarna, upptrend",
    "random_long": "Slump (lång): slumpvisa dagar – jämförelse",
    "random_uptrend": "Slump i upptrend (lång): slumpvisa dagar när aktien är i upptrend – jämförelse",
    "random_short": "Slump (kort): slumpvisa dagar – jämförelse",
}


def _next_above(lv: np.ndarray, price: float) -> float:
    above = lv[lv > price]
    return above[0] if len(above) else np.nan


def _next_below(lv: np.ndarray, price: float) -> float:
    below = lv[lv < price]
    return below[-1] if len(below) else np.nan


def find_candidates(df: pd.DataFrame, levels: list[np.ndarray], strategy: str,
                    start: int = 1) -> pd.DataFrame:
    """Gå igenom dag för dag (från rad `start`) och samla kandidater för en regel."""
    C, H, L = df["Close"].to_numpy(), df["High"].to_numpy(), df["Low"].to_numpy()
    rsi, vol = df["RSI14"].to_numpy(), df["VolRatio"].to_numpy()
    ma50, ma200, atr = df["MA50"].to_numpy(), df["MA200"].to_numpy(), df["ATR14"].to_numpy()
    # Högsta kursen de 50 dagarna FÖRE idag (shift(1) = idag räknas inte)
    high50 = df["High"].rolling(50).max().shift(1).to_numpy()

    rows = []
    for i in range(max(start, 1), len(df)):
        if strategy == "donchian_long":         # behöver inga nivåer
            if C[i] > high50[i] and C[i] > ma200[i] and ma50[i] > ma200[i]:
                rows.append((i, 1, C[i], np.nan))
            continue

        lv = levels[i - 1]                      # nivåer kända igår
        if len(lv) < 2 or np.isnan(ma200[i]) or np.isnan(atr[i]):
            continue
        c, prev = C[i], C[i - 1]

        if strategy == "breakout_long":
            r = _next_above(lv, prev)           # närmaste motstånd
            if (r < c and vol[i] > 1.0 and 40 <= rsi[i] <= 65 and c > ma200[i]):
                rows.append((i, 1, r, _next_above(lv, c * 1.005)))

        elif strategy == "pullback_long":
            s = _next_below(lv, prev)           # närmaste stöd
            if (c > ma200[i] and ma50[i] > ma200[i] and rsi[i] < 55
                    and L[i] <= s + 0.25 * atr[i] and c > s):
                rows.append((i, 1, s, _next_above(lv, c * 1.005)))

        elif strategy == "breakdown_short":
            s = _next_below(lv, prev)
            if (s > c and vol[i] > 1.0 and 35 <= rsi[i] <= 60 and c < ma200[i]):
                rows.append((i, -1, s, _next_below(lv, c * 0.995)))

        elif strategy == "rally_short":
            r = _next_above(lv, prev)
            if (c < ma200[i] and ma50[i] < ma200[i] and rsi[i] > 45
                    and H[i] >= r - 0.25 * atr[i] and c < r):
                rows.append((i, -1, r, _next_below(lv, c * 0.995)))
        else:
            raise ValueError(strategy)

    return pd.DataFrame(rows, columns=["i", "direction", "anchor", "target"])


def random_candidates(df: pd.DataFrame, direction: int, prob: float, seed: int,
                      start: int = 1, uptrend_only: bool = False) -> pd.DataFrame:
    """Slumpvisa signaldagar. Stopp läggs k ATR från stängningen, mål 3R.

    Används som nollhypotes: är våra regler bättre än att kasta tärning?
    uptrend_only: bara dagar då aktien är i upptrend (över MA200, MA50 > MA200).
    Då ser vi om själva entrésignalen tillför något utöver trendfiltret.
    """
    rng = np.random.default_rng(seed)
    ok = df["ATR14"].notna().to_numpy() & df["MA200"].notna().to_numpy()
    if uptrend_only:
        ok &= ((df["Close"] > df["MA200"]) & (df["MA50"] > df["MA200"])).to_numpy()
    idx = np.where(ok & (rng.random(len(df)) < prob))[0]
    idx = idx[idx >= start]
    close = df["Close"].to_numpy()[idx]
    return pd.DataFrame({"i": idx, "direction": direction, "anchor": close, "target": np.nan})
