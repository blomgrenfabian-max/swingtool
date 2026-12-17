"""Steg 3: Backtesta utbrottsregeln med separat utvecklings- och testperiod.

Kör:  python scripts/fas1_backtest.py [TICKER]

Upplägg för att undvika överanpassning:
  1. UTVECKLINGSPERIOD (in-sample) 2007–2018: vi provar ett litet antal
     parameterkombinationer och väljer den bästa.
  2. TESTPERIOD (out-of-sample) 2019–idag: vi kör den valda kombinationen
     EN gång. Den siffran är den ärliga. Vi justerar inte efter att ha sett den.
  3. Som extra kontroll körs samma regel (utan omjustering) på några andra aktier.

Kostnader: 0,15 % courtage per affär (köp och sälj var för sig) + 0,10 % spread.
Data före 2007 används bara som "uppvärmning" för MA200 och nivåer – den äldsta
Yahoo-datan har kvalitetsproblem (se check_data.py).
"""
import itertools
import sys
import warnings
from pathlib import Path

import pandas as pd
from backtesting import Backtest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from swing.data import fetch  # noqa: E402
from swing.indicators import add_all  # noqa: E402
from swing.levels import levels_asof_series  # noqa: E402
from swing.strategy import BreakoutStrategy, BuyAndHold  # noqa: E402

warnings.filterwarnings("ignore")  # backtesting.py varnar för småsaker vi inte bryr oss om

COMMISSION = 0.0015   # 0,15 % per affär
SPREAD = 0.001        # 0,10 % skillnad mellan köp- och säljkurs (rimligt för stora bolag)
CASH = 100_000        # startkapital i kronor (påverkar inte procentresultaten)
DEV = ("2007-01-01", "2018-12-31")
TEST = ("2019-01-01", None)

# Parametrar vi provar i utvecklingsperioden. Medvetet få för att inte överanpassa.
GRID = {
    "stop_mode": ["broken", "prior"],
    "min_rr": [1.0, 1.5, 2.0],
    "trend_filter": [False, True],
}


def prepare(ticker: str) -> tuple[pd.DataFrame, pd.Series]:
    """Hämta justerad data, räkna indikatorer och nivåer för varje dag."""
    df = add_all(fetch(ticker, adjusted=True))
    lv = levels_asof_series(df)
    return df, pd.Series(lv, index=df.index)


def run(df, levels, period, strategy=BreakoutStrategy, **params):
    """Kör en backtest på en tidsperiod. Returnerar backtesting.py:s statistik."""
    data = df.loc[period[0]:period[1]].dropna(subset=["MA200", "RSI14"])
    bt = Backtest(data, strategy, cash=CASH, commission=COMMISSION, spread=SPREAD,
                  finalize_trades=True)
    if strategy is BreakoutStrategy:
        params["levels"] = levels
    return bt.run(**params)


def summary(stats, label: str) -> dict:
    """Plocka ut de nyckeltal vi bryr oss om."""
    trades = stats._trades
    wins = trades[trades.ReturnPct > 0].ReturnPct
    losses = trades[trades.ReturnPct <= 0].ReturnPct
    return {
        "": label,
        "affärer": len(trades),
        "träff %": round(100 * len(wins) / len(trades), 1) if len(trades) else None,
        "snittvinst %": round(100 * wins.mean(), 2) if len(wins) else None,
        "snittförlust %": round(100 * losses.mean(), 2) if len(losses) else None,
        "snitt/affär %": round(100 * trades.ReturnPct.mean(), 2) if len(trades) else None,
        "snitt dagar": round(trades.Duration.dt.days.mean(), 1) if len(trades) else None,
        "avkastning %": round(stats["Return [%]"], 1),
        "årlig %": round(stats["Return (Ann.) [%]"], 1),
        "max DD %": round(stats["Max. Drawdown [%]"], 1),
        "i marknaden %": round(stats["Exposure Time [%]"], 1),
    }


def main(ticker: str = "BOL.ST"):
    df, levels = prepare(ticker)
    pd.set_option("display.width", 200)

    # --- 1. Utvecklingsperiod: prova kombinationerna ---
    print(f"\n=== {ticker}: UTVECKLINGSPERIOD {DEV[0]} – {DEV[1]} ===")
    rows = []
    for combo in itertools.product(*GRID.values()):
        params = dict(zip(GRID.keys(), combo))
        stats = run(df, levels, DEV, **params)
        rows.append({**params, **summary(stats, "")})
    dev = pd.DataFrame(rows).drop(columns="")
    print(dev.to_string(index=False))

    # Välj bästa: högst snitt per affär bland de med minst 15 affärer
    # (för få affärer = slumpen styr).
    eligible = dev[dev["affärer"] >= 15]
    best = (eligible if len(eligible) else dev).sort_values("snitt/affär %").iloc[-1]
    chosen = {k: best[k] for k in GRID}
    chosen["min_rr"] = float(chosen["min_rr"])
    chosen["trend_filter"] = bool(chosen["trend_filter"])
    print(f"\nVald kombination: {chosen}")

    # --- 2. Testperiod: kör en gång ---
    print(f"\n=== {ticker}: TESTPERIOD (out-of-sample) {TEST[0]} – idag ===")
    baseline = dict(stop_mode="broken", min_rr=1.0, trend_filter=False)
    out = pd.DataFrame([
        summary(run(df, levels, DEV, **chosen), "Regel, utv.period"),
        summary(run(df, levels, DEV, strategy=BuyAndHold), "Köp & behåll, utv.period"),
        summary(run(df, levels, TEST, **chosen), "Regel, TEST"),
        summary(run(df, levels, TEST, **baseline), "Grundregel (ej optimerad), TEST"),
        summary(run(df, levels, TEST, strategy=BuyAndHold), "Köp & behåll, TEST"),
    ])
    print(out.to_string(index=False))

    # Spara affärslistan och en interaktiv graf för testperioden
    stats = run(df, levels, TEST, **chosen)
    stats._trades.to_csv(ROOT / "output" / f"{ticker.replace('.', '_')}_trades_test.csv")
    return chosen, df, levels


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "BOL.ST"
    chosen, *_ = main(ticker)

    # --- 3. Robusthetskontroll: samma regel på andra aktier, ingen omjustering ---
    print("\n=== Samma regel på andra aktier, TESTPERIOD (ingen omjustering) ===")
    rows = []
    for other in ["INVE-B.ST", "VOLV-B.ST", "ATCO-A.ST", "SAND.ST", "SEB-A.ST", "ERIC-B.ST"]:
        df, levels = prepare(other)
        rows.append(summary(run(df, levels, TEST, **chosen), f"{other} regel"))
        rows.append(summary(run(df, levels, TEST, strategy=BuyAndHold), f"{other} köp&behåll"))
    print(pd.DataFrame(rows).to_string(index=False))
