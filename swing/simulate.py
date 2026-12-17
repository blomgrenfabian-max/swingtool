"""Enkel affärssimulator (en aktie i taget, en position i taget per regel).

Varför egen kod i stället för backtesting.py? backtesting.py hanterar en aktie
per körning; här vill vi köra ~100 aktier och flera regler och slå ihop alla
affärer till en portfölj. Logiken är kort och står nedan.

För varje kandidat (signaldag i):
  stop   = anchor - direction * k * ATR(i)
  target = kandidatens nivå, eller 3R om ingen nivå finns
  hoppa över om risk/reward < min_rr
  ENTRÉ  på öppningen dag i+1 (hoppa över om öppningen redan passerat stop/mål)
  UTGÅNG den första av:
    - stop:  priset når stoppen (vid gap: öppningskursen, dvs sämre)
    - mål:   priset når målet  (vid gap: öppningskursen, dvs bättre)
    - tid:   stängningen efter max_hold handelsdagar
  Om både stop och mål nås samma dag antar vi stop (försiktigt antagande).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FALLBACK_RR = 3.0


def plan_trade(close: float, atr: float, d: int, anchor: float, target: float,
               k: float, min_rr: float) -> dict | None:
    """Räkna stop, mål och risk/reward för en signal. None om affären inte ska tas.

    Används både av backtesten och av den dagliga skannern, så att de alltid
    räknar likadant.
    """
    stop = anchor - d * k * atr
    risk = d * (close - stop)
    if risk <= 0:
        return None
    target_type = "nivå"
    if np.isnan(target):
        target = close + d * FALLBACK_RR * risk
        target_type = f"{FALLBACK_RR:.0f}R (ingen nivå)"
    rr = d * (target - close) / risk
    if rr < min_rr:
        return None
    return {"stop": stop, "target": target, "rr": rr, "risk_pct": risk / close,
            "target_type": target_type}


def simulate(df: pd.DataFrame, cands: pd.DataFrame, k: float, min_rr: float,
             max_hold: int = 20) -> list[dict]:
    O, H = df["Open"].to_numpy(), df["High"].to_numpy()
    L, C = df["Low"].to_numpy(), df["Close"].to_numpy()
    atr = df["ATR14"].to_numpy()
    dates = df.index
    n = len(df)

    trades = []
    next_free = 0                                  # första dag vi får gå in igen
    for i, d, anchor, target in cands[["i", "direction", "anchor", "target"]].itertuples(index=False):
        i, d = int(i), int(d)
        e = i + 1                                  # entrédag
        if i < next_free or e >= n:
            continue
        p = plan_trade(C[i], atr[i], d, anchor, target, k, min_rr)
        if p is None:
            continue
        stop, target = p["stop"], p["target"]

        entry = O[e]
        if d * (entry - stop) <= 0 or d * (target - entry) <= 0:
            continue                               # gap förbi stop/mål: ingen affär
        risk = d * (entry - stop)

        exit_price, reason, x = None, "tid", min(e + max_hold - 1, n - 1)
        for j in range(e, min(e + max_hold, n)):
            if d == 1:
                hit_stop, hit_tgt = L[j] <= stop, H[j] >= target
                gap_stop, gap_tgt = O[j] <= stop, O[j] >= target
            else:
                hit_stop, hit_tgt = H[j] >= stop, L[j] <= target
                gap_stop, gap_tgt = O[j] >= stop, O[j] <= target
            if j > e and gap_stop:
                exit_price, reason = O[j], "stop"
            elif j > e and gap_tgt:
                exit_price, reason = O[j], "mål"
            elif hit_stop:
                exit_price, reason = stop, "stop"
            elif hit_tgt:
                exit_price, reason = target, "mål"
            if exit_price is not None:
                x = j
                break
        if exit_price is None:
            exit_price = C[x]
            if x == n - 1 and x < e + max_hold - 1:
                reason = "öppen"                   # datan tar slut, affären pågår

        trades.append({
            "signal_date": dates[i], "entry_date": dates[e], "exit_date": dates[x],
            "e": e, "x": x, "direction": d, "entry": entry, "exit": exit_price,
            "stop": stop, "target": target, "risk_pct": risk / entry,
            "rr_planned": d * (target - entry) / risk,
            "gross_ret": d * (exit_price / entry - 1),
            "R": d * (exit_price - entry) / risk,
            "days": x - e + 1, "reason": reason,
        })
        next_free = x + 1
    return trades


def simulate_trailing(df: pd.DataFrame, cands: pd.DataFrame, trail_k: float,
                      max_hold: int) -> list[dict]:
    """Långa affärer med SLÄPANDE STOP och utan fast mål (fas 3).

    ENTRÉ på öppningen dagen efter signalen.
    STOP börjar trail_k x ATR under entrékursen. Efter varje stängning flyttas den
         upp till (högsta stängning sedan köpet - trail_k x ATR), men aldrig nedåt.
         Den nya stoppen gäller från nästa dag. ("Chandelier exit".)
    UTGÅNG när stoppen nås (vid gap: öppningskursen), annars stängningen efter max_hold dagar.

    Tanken: låt vinnarna löpa så länge trenden håller, i stället för att sälja vid nästa nivå.
    Prioritet (för portföljen) = aktiens uppgång senaste ~6 månaderna (relativ styrka).
    """
    O, L, C = df["Open"].to_numpy(), df["Low"].to_numpy(), df["Close"].to_numpy()
    atr = df["ATR14"].to_numpy()
    dates = df.index
    n = len(df)

    trades = []
    next_free = 0
    for i, d in cands[["i", "direction"]].itertuples(index=False):
        i = int(i)
        e = i + 1
        if d != 1 or i < next_free or e >= n:
            continue
        entry = O[e]
        stop = initial_stop = entry - trail_k * atr[i]
        highest = entry
        exit_price, reason, x = None, "tid", min(e + max_hold - 1, n - 1)
        for j in range(e, min(e + max_hold, n)):
            if j > e and O[j] <= stop:
                exit_price, reason, x = O[j], "stop", j
                break
            if L[j] <= stop:
                exit_price, reason, x = stop, "stop", j
                break
            highest = max(highest, C[j])
            stop = max(stop, highest - trail_k * atr[j])   # flyttas bara uppåt
        if exit_price is None:
            exit_price = C[x]
            if x == n - 1 and x < e + max_hold - 1:
                reason = "öppen"
        risk = entry - initial_stop
        trades.append({
            "signal_date": dates[i], "entry_date": dates[e], "exit_date": dates[x],
            "e": e, "x": x, "direction": 1, "entry": entry, "exit": exit_price,
            "stop": initial_stop, "target": np.nan, "risk_pct": risk / entry,
            "rr_planned": np.nan,
            "priority": C[i] / C[max(i - 126, 0)] - 1,
            "gross_ret": exit_price / entry - 1, "R": (exit_price - entry) / risk,
            "days": x - e + 1, "reason": reason,
        })
        next_free = x + 1
    return trades
