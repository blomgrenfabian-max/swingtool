"""Gemensamma utvärderingsfunktioner: portfölj, nyckeltal, grafer.

Används av walkforward.py (fas 2) och trend.py / momentum.py (fas 3).
"""
from __future__ import annotations

import pandas as pd

from . import costs

TEST_BLOCKS = [(y, y + 1) for y in range(2013, 2027, 2)]   # testfönster à 2 år
TRAIN_YEARS = 6                                           # träningsperiod före varje fönster
MAX_POSITIONS = 5
CAPITAL = MAX_POSITIONS * costs.POSITION                  # 50 000 kr

def portfolio(trades, ret_col, capital=CAPITAL):
    """Max MAX_POSITIONS samtidiga affärer à POSITION kr. Returnerar daglig kapitalkurva."""
    # Fler signaler än lediga platser samma dag: ta de med högst prioritet
    # (planerad R/R i fas 2, relativ styrka i fas 3).
    prio = "priority" if "priority" in trades else "rr_planned"
    trades = trades.sort_values(["entry_date", prio], ascending=[True, False])
    open_until = []                     # utgångsdatum för öppna positioner
    taken = []
    for t in trades.itertuples():
        open_until = [d for d in open_until if d >= t.entry_date]
        if len(open_until) < MAX_POSITIONS:
            open_until.append(t.exit_date)
            taken.append(t)
    taken = pd.DataFrame(taken)
    pnl = (taken[ret_col] * costs.POSITION).groupby(taken["exit_date"]).sum()
    days = pd.bdate_range(f"{TEST_BLOCKS[0][0]}-01-01", trades["exit_date"].max())
    equity = capital + pnl.reindex(days, fill_value=0).cumsum()
    # Om kapitalet tar slut kan man inte fortsätta handla: kurvan stannar på 0
    equity = equity.where(equity.cummin() > 0, 0.0)
    return equity, len(taken)

def curve_stats(equity):
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    if equity.iloc[-1] <= 0:
        return -100.0, -100.0, -100.0           # kapitalet förbrukat
    cagr = (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1
    dd = (equity / equity.cummax() - 1).min()
    return round(100 * (equity.iloc[-1] / equity.iloc[0] - 1), 1), round(100 * cagr, 1), round(100 * dd, 1)

def plot_curves(curves, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(12, 6))
    for name, eq in curves.items():
        style = (dict(color="black", lw=2.2) if name.startswith("OMXS30")
                 else dict(color="grey", lw=2, ls="--") if name.startswith("Alla aktier")
                 else dict(lw=1.2))
        ax.plot(eq.index, eq / 1000, label=name, **style)
    ax.axhline(MAX_POSITIONS * costs.POSITION / 1000, color="grey", lw=0.8, ls=":")
    ax.set_title(title)
    ax.set_ylabel("Tusen kronor")
    ax.legend(fontsize=8, loc="upper left")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def equal_weight_curve(closes: pd.DataFrame, start: str, capital: float = CAPITAL) -> pd.Series:
    """Jämförelse: äga ALLA aktier i listan lika mycket (ombalanseras dagligen, inga kostnader).

    Viktig jämförelse eftersom listan bara innehåller dagens bolag (survivorship bias):
    en strategi måste slå DENNA kurva för att visa att den väljer rätt aktier,
    inte bara att listan i efterhand består av vinnare.
    """
    rets = closes.pct_change(fill_method=None).loc[start:]
    daily = rets.mean(axis=1, skipna=True).fillna(0)
    return capital * (1 + daily).cumprod()


DIVIDEND_YIELD = 0.035     # uppskattad direktavkastning för OMXS30 per år
BENCH_LABEL = "OMXS30 inkl. ~3,5 % utd./år (köp & behåll)"


def benchmark_curve(start: str, capital: float = CAPITAL) -> pd.Series:
    """Jämförelse: OMXS30 köp och behåll, inklusive uppskattad utdelning.

    ^OMX hos Yahoo är ett KURSindex (utan utdelning). Fonden XACT OMXS30 (med
    utdelning) har för många luckor hos Yahoo, så vi lägger i stället på en
    uppskattad utdelning på DIVIDEND_YIELD per år, fördelad jämnt över dagarna.
    """
    from .data import fetch
    omx = fetch("^OMX", adjusted=True)["Close"].loc[start:]
    daily = omx.pct_change().fillna(0) + DIVIDEND_YIELD / 252
    daily.iloc[0] = 0
    return capital * (1 + daily).cumprod()
