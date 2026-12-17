"""Gemensam analys för kvällsrapporten, Telegram-larmen och webbsidan.

analyse(ticker)   -> läge just nu + dagens händelser + händelselogg för senaste veckorna
relative_strength -> avkastning och rang på 3/6/12 månader för en lista aktier

Händelser är FAKTA om vad kursen gjorde (bröt en nivå, korsade MA200 osv.),
inte köp- eller säljråd. Varje händelse har en "riktning":
  "upp" (positivt tecken), "ned" (negativt tecken) eller "info".
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import fetch
from .indicators import add_all
from .levels import key_levels, levels_asof_fast

DEFAULT_ALERTS = {"near_level_atr": 0.5, "break_margin_atr": 0.2, "volume_spike": 2.0,
                  "rsi_high": 70, "rsi_low": 30}


def kr(x: float) -> str:
    """Svenskt talformat: 1234.5 -> '1 234,50'."""
    return f"{x:,.2f}".replace(",", " ").replace(".", ",")


def pct(x: float) -> str:
    return f"{x:+.1%}".replace(".", ",")


def events_at(df: pd.DataFrame, levels: list[np.ndarray], i: int, a: dict) -> list[tuple[str, str]]:
    """Händelser på rad i (jämfört med rad i-1). Nivåerna är de som var kända dagen före."""
    now, prev = df.iloc[i], df.iloc[i - 1]
    lv = levels[i - 1]
    c, pc, atr = now.Close, prev.Close, now.ATR14
    ev = []

    # Brott av nivåer (minst break_margin_atr x ATR förbi nivån, annars är det brus)
    broken = set()
    margin = a["break_margin_atr"] * atr
    for level in lv:
        if pc < level and c >= level + margin:
            ev.append(("upp", f"Bröt motstånd {kr(level)}"))
            broken.add(level)
        elif pc > level and c <= level - margin:
            ev.append(("ned", f"Bröt stöd {kr(level)}"))
            broken.add(level)
    # Nära en nivå (inom near_level_atr x ATR)
    above, below = lv[lv > c], lv[lv < c]
    res = above.min() if len(above) else None
    sup = below.max() if len(below) else None
    if res is not None and res not in broken and 0 < res - c <= a["near_level_atr"] * atr:
        ev.append(("info", f"Nära motstånd {kr(res)} ({pct(res / c - 1)})"))
    if sup is not None and sup not in broken and 0 < c - sup <= a["near_level_atr"] * atr:
        ev.append(("info", f"Nära stöd {kr(sup)} ({pct(sup / c - 1)})"))

    # Glidande medelvärden
    for ma in ["MA50", "MA200"]:
        if pc <= prev[ma] and c > now[ma]:
            ev.append(("upp", f"Korsade upp över {ma} ({kr(now[ma])})"))
        elif pc >= prev[ma] and c < now[ma]:
            ev.append(("ned", f"Korsade ned under {ma} ({kr(now[ma])})"))
    if prev.MA50 <= prev.MA200 and now.MA50 > now.MA200:
        ev.append(("upp", "MA50 korsade upp över MA200 (\"golden cross\")"))
    elif prev.MA50 >= prev.MA200 and now.MA50 < now.MA200:
        ev.append(("ned", "MA50 korsade ned under MA200 (\"death cross\")"))

    # RSI och volym
    if prev.RSI14 <= a["rsi_high"] < now.RSI14:
        ev.append(("info", f"RSI över {a['rsi_high']} ({now.RSI14:.0f})"))
    if prev.RSI14 >= a["rsi_low"] > now.RSI14:
        ev.append(("info", f"RSI under {a['rsi_low']} ({now.RSI14:.0f})"))
    if now.VolRatio >= a["volume_spike"]:
        ev.append(("info", f"Hög volym: {now.VolRatio:.1f} x snittet".replace(".", ",")))
    return ev


def analyse(ticker: str, alerts: dict | None = None, history_days: int = 30) -> dict:
    """Läge, dagens händelser och händelselogg för en aktie.

    Ojusterade kurser används (samma siffror som i Avanza/Nordnet).
    """
    a = {**DEFAULT_ALERTS, **(alerts or {})}
    df = add_all(fetch(ticker, adjusted=False)).iloc[-1000:]
    levels = levels_asof_fast(df)
    n = len(df)
    now, prev = df.iloc[-1], df.iloc[-2]
    lv = levels[-1]
    c = now.Close

    log = []
    for i in range(max(1, n - history_days), n):
        for kind, text in events_at(df, levels, i, a):
            log.append((df.index[i].date(), kind, text))

    above, below = lv[lv > c], lv[lv < c]
    return {
        "ticker": ticker, "df": df, "date": df.index[-1].date(),
        "close": c, "change": c / prev.Close - 1,
        "ma50": now.MA50, "ma200": now.MA200, "rsi": now.RSI14,
        "macd_hist": now.MACD_hist, "volratio": now.VolRatio, "atr_pct": now.ATR14 / c,
        "support": below.max() if len(below) else None,
        "resistance": above.min() if len(above) else None,
        "key_levels": key_levels(df),
        "events": [(k, t) for d, k, t in log if d == df.index[-1].date()],
        "log": list(reversed(log)),
        "high52": df["High"].iloc[-252:].max(), "low52": df["Low"].iloc[-252:].min(),
    }


def relative_strength(tickers: list[str]) -> pd.DataFrame:
    """Avkastning 1/3/6/12 mån (utdelningsjusterat) och rang (1 = starkast)."""
    rows = {}
    for t in tickers:
        try:
            c = fetch(t, adjusted=True)["Close"]
        except Exception:
            continue
        rows[t] = {f"{m}m": c.iloc[-1] / c.iloc[-1 - d] - 1 if len(c) > d else np.nan
                   for m, d in [(1, 21), (3, 63), (6, 126), (12, 252)]}
    rs = pd.DataFrame(rows).T
    for col in ["3m", "6m", "12m"]:
        rs[f"rang {col}"] = rs[col].rank(ascending=False).astype("Int64")
    return rs
