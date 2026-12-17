"""Hitta stöd- och motståndsnivåer automatiskt.

Algoritmen i tre steg:

1. PIVOTER: en dag är en lokal topp om dess High är högst av alla dagar
   `window` dagar före OCH efter. Samma sak för bottnar med Low.
   Viktigt: en pivot är bara "känd" `window` dagar i efterhand – det tar vi
   hänsyn till i backtesten så att vi inte fuskar med framtida data.

2. KLUSTRING: sortera alla pivotpriser och slå ihop dem som ligger nära
   varandra (inom `tolerance`, t.ex. 2 %) till en nivå. Nivåns pris blir
   medelvärdet i klustret. Toppar och bottnar blandas – en gammal topp blir
   ofta ett stöd senare och tvärtom.

3. POÄNG: varje nivå får poäng efter hur många gånger kursen vänt där
   (fler "touches" = starkare) och hur nyligen det hände (nyare = viktigare).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Level:
    price: float          # nivåns pris
    touches: int          # antal pivoter i klustret
    last_touch: pd.Timestamp
    score: float

    def __repr__(self) -> str:
        return f"Level({self.price:.2f}, touches={self.touches}, senast={self.last_touch.date()}, score={self.score:.2f})"


def find_pivots(df: pd.DataFrame, window: int = 5) -> pd.DataFrame:
    """Returnera en tabell med lokala toppar och bottnar: datum, pris, typ ('high'/'low')."""
    span = 2 * window + 1
    # center=True: jämför varje dag med `window` dagar på båda sidor
    is_high = df["High"] == df["High"].rolling(span, center=True).max()
    is_low = df["Low"] == df["Low"].rolling(span, center=True).min()
    highs = pd.DataFrame({"price": df.loc[is_high, "High"], "kind": "high"})
    lows = pd.DataFrame({"price": df.loc[is_low, "Low"], "kind": "low"})
    return pd.concat([highs, lows]).sort_index()


def cluster_levels(pivots: pd.DataFrame, asof: pd.Timestamp, tolerance: float = 0.02,
                   half_life_days: float = 365) -> list[Level]:
    """Slå ihop närliggande pivotpriser till nivåer och ge dem poäng."""
    if pivots.empty:
        return []
    piv = pivots.sort_values("price")
    prices = piv["price"].to_numpy()
    dates = piv.index.to_numpy()

    levels: list[Level] = []
    start = 0
    for i in range(1, len(prices) + 1):
        # Avsluta klustret när nästa pris ligger mer än `tolerance` över klustrets första pris
        if i == len(prices) or prices[i] > prices[start] * (1 + tolerance):
            p = prices[start:i]
            d = pd.to_datetime(dates[start:i])
            # Varje touch väger mindre ju äldre den är (halveras var `half_life_days`)
            age_days = (asof - d).days.to_numpy()
            weights = 0.5 ** (age_days / half_life_days)
            levels.append(Level(price=float(p.mean()), touches=len(p),
                                last_touch=d.max(), score=float(weights.sum())))
            start = i
    return levels


def key_levels(df: pd.DataFrame, lookback_days: int = 750, window: int = 5,
               tolerance: float = 0.02, min_touches: int = 2, per_side: int = 3,
               max_distance: float = 0.30) -> list[Level]:
    """De viktigaste nivåerna just nu (vid sista raden i df).

    Returnerar upp till `per_side` stöd (under kursen) och `per_side` motstånd
    (över kursen), de med högst poäng på respektive sida.

    lookback_days: hur långt bakåt vi letar pivoter (~3 år handelsdagar).
    max_distance:  ignorera nivåer längre än 30 % från dagens kurs – de spelar ingen roll för swing.
    """
    recent = df.iloc[-lookback_days:]
    asof = recent.index[-1]
    pivots = find_pivots(recent, window)
    # Pivoter de sista `window` dagarna är inte bekräftade än – ta bort dem
    pivots = pivots[pivots.index <= recent.index[-window - 1]]
    levels = cluster_levels(pivots, asof, tolerance)
    price = recent["Close"].iloc[-1]
    levels = [lv for lv in levels if lv.touches >= min_touches
              and abs(lv.price / price - 1) <= max_distance]
    best = lambda side: sorted(side, key=lambda lv: lv.score, reverse=True)[:per_side]  # noqa: E731
    supports = best([lv for lv in levels if lv.price < price])
    resistances = best([lv for lv in levels if lv.price >= price])
    return sorted(supports + resistances, key=lambda lv: lv.price)


def levels_asof_series(df: pd.DataFrame, **kwargs) -> list[np.ndarray]:
    """För backtest: nivåpriserna som de såg ut VARJE dag, bara med data fram till den dagen.

    Returnerar en lista (en post per rad i df) med en array av nivåpriser.
    Långsamt-ish (räknar om för varje dag) men enkelt och fritt från framtidsdata.
    """
    window = kwargs.get("window", 5)
    lookback = kwargs.get("lookback_days", 750)
    tolerance = kwargs.get("tolerance", 0.02)
    min_touches = kwargs.get("min_touches", 2)

    # Hitta alla pivoter en gång. En pivot på dag i blir känd först dag i + window.
    all_pivots = find_pivots(df, window)
    pos = df.index.get_indexer(all_pivots.index)
    all_pivots = all_pivots.assign(known_at=pos + window)

    out = []
    for t in range(len(df)):
        asof = df.index[t]
        piv = all_pivots[(all_pivots["known_at"] <= t) & (pos >= t - lookback)]
        lv = cluster_levels(piv[["price", "kind"]], asof, tolerance)
        out.append(np.array(sorted(l.price for l in lv if l.touches >= min_touches)))
    return out


def levels_asof_fast(df: pd.DataFrame, window: int = 5, lookback_days: int = 750,
                     tolerance: float = 0.02, min_touches: int = 2) -> list[np.ndarray]:
    """Samma resultat som levels_asof_series, men snabbare (ren numpy).

    Knepet: pivoterna sorteras efter datum. De som är "kända och inom lookback"
    dag t är då ett sammanhängande intervall i listan, som vi hittar med
    binärsökning (searchsorted) i stället för att filtrera en tabell varje dag.
    """
    piv = find_pivots(df, window)
    pos = df.index.get_indexer(piv.index)       # radnummer för varje pivot
    order = np.argsort(pos, kind="stable")
    pos, prices = pos[order], piv["price"].to_numpy()[order]

    out = []
    for t in range(len(df)):
        lo = np.searchsorted(pos, t - lookback_days, side="left")  # inte för gammal
        hi = np.searchsorted(pos, t - window, side="right")         # bekräftad senast idag
        p = np.sort(prices[lo:hi])
        levels = []
        start = 0
        for i in range(1, len(p) + 1):
            if i == len(p) or p[i] > p[start] * (1 + tolerance):
                if i - start >= min_touches:
                    levels.append(p[start:i].mean())
                start = i
        out.append(np.array(levels))
    return out
