"""Relativ styrka (momentum): äg de N aktier som gått bäst, byt en gång i månaden.

Regler (kontrolleras på stängningen dagen före första handelsdagen i varje månad,
affärerna görs på öppningen den dagen):
  1. Tillåtna aktier: stängning över MA200 (egen upptrend).
  2. Rangordna efter avkastning senaste `lookback` handelsdagar (63 = ~3 mån, 126 = ~6 mån, 252 = ~1 år).
  3. Behåll en aktie vi redan äger så länge den är tillåten och rankad bland de
     top_n * buffer bästa (minskar onödiga byten = mindre courtage).
  4. Fyll upp till top_n aktier med de högst rankade vi inte äger.
  5. Marknadsfilter (valfritt): om OMXS30 stänger under sin MA200 säljs allt (kontanter).
Kapitalet för nya köp delas lika mellan de nya aktierna. Courtage: Avanzas billigaste
klass för ordern + halva spreaden per köp och per sälj. Ledigt kapital ger ingen ränta.

Slumpvarianten (seed=...) väljer slumpvisa tillåtna aktier i stället för de bästa,
och behåller dem så länge de ligger över MA200 (färre byten än momentum, så
slumpen inte straffas av extra courtage). Visar om rangordningen tillför något.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .costs import avanza_courtage


def build_panel(data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Gör tabeller (datum x aktie) av öppning, stängning och MA200."""
    opens = pd.DataFrame({t: d["Open"] for t, d in data.items()}).sort_index()
    closes = pd.DataFrame({t: d["Close"] for t, d in data.items()}).sort_index()
    ma200 = closes.rolling(200, min_periods=200).mean()
    return {"open": opens, "close": closes, "ma200": ma200}


def run(panel: dict, spreads: pd.Series, market_ok: pd.Series, lookback: int,
        use_market_filter: bool, top_n: int = 5, buffer: int = 2, capital: float = 50_000,
        start: str = "2008-01-01", seed: int | None = None) -> tuple[pd.Series, int]:
    """Simulera strategin. Returnerar (daglig kapitalkurva, antal affärer)."""
    O = panel["open"].loc[start:]
    C_all = panel["close"]
    C = C_all.loc[start:]
    dates = C.index
    tickers = C.columns
    o, c = O.to_numpy(), C.ffill().to_numpy()
    has_data = C.notna().to_numpy()
    mom = (C_all / C_all.shift(lookback) - 1).loc[start:].to_numpy()
    eligible = (C_all > panel["ma200"]).loc[start:].to_numpy()
    mkt = market_ok.reindex(dates).ffill().fillna(False).to_numpy()
    spread = spreads.reindex(tickers).to_numpy()
    rng = np.random.default_rng(seed) if seed is not None else None

    shares = np.zeros(len(tickers))
    cash = capital
    equity = np.empty(len(dates))
    n_trades = 0
    for t in range(len(dates)):
        new_month = t > 0 and dates[t].month != dates[t - 1].month
        if new_month:
            y = t - 1                                    # beslutet tas på gårdagens stängning
            ok = eligible[y] & has_data[t] & ~np.isnan(mom[y]) & ~np.isnan(o[t])
            if use_market_filter and not mkt[y]:
                ok[:] = False                            # marknaden i nedtrend: allt till kontanter
            score = np.where(ok, mom[y], -np.inf)
            if rng is not None:                          # slumpvariant: slumpad rangordning
                score = np.where(ok, rng.random(len(score)), -np.inf)
            rank = np.empty(len(score), dtype=int)
            rank[np.argsort(-score)] = np.arange(len(score))

            held = shares > 0
            keep = held & ok & (rank < top_n * buffer)
            if rng is not None:
                keep = held & ok      # slump: behåll så länge aktien är tillåten (låg omsättning)
            # Sälj det som inte ska behållas
            for k in np.where(held & ~keep)[0]:
                price = o[t, k] if not np.isnan(o[t, k]) else c[t - 1, k]
                value = shares[k] * price
                cash += value - avanza_courtage(value) - value * spread[k] / 2
                shares[k] = 0
                n_trades += 1
            # Köp nya upp till top_n
            slots = top_n - int(keep.sum())
            candidates = [k for k in np.argsort(-score) if ok[k] and not keep[k]][:max(slots, 0)]
            if candidates:
                amount = cash / len(candidates)
                for k in candidates:
                    cost = avanza_courtage(amount) + amount * spread[k] / 2
                    shares[k] = (amount - cost) / o[t, k]
                    cash -= amount
                    n_trades += 1
        equity[t] = cash + np.nansum(shares * c[t])
    return pd.Series(equity, index=dates), n_trades
