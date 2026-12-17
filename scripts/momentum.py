"""Fas 3A, del 2: relativ styrka (momentum) med månatliga byten.

Kör:  python scripts/momentum.py [omxs30|largecap]

Parametrar som provas: lookback 63/126/252 dagar, marknadsfilter av/på.
Walk-forward: för varje 2-årsfönster 2013-2026 väljs den kombination som hade
högst avkastning de 6 åren innan, och testfönstrets dagliga avkastning tas
från den kombinationen. Fönstren kedjas ihop till en out-of-sample-kurva.

Jämförelser: OMXS30 (inkl. uppskattad utdelning), alla aktier i listan lika viktade, och 20 slumpportföljer
(samma regler men slumpvisa aktier) med samma parameterval.
"""
import itertools
import sys
import warnings
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from swing import costs  # noqa: E402
from swing.data import fetch  # noqa: E402
from swing.evaluate import (BENCH_LABEL, CAPITAL, TEST_BLOCKS, TRAIN_YEARS,  # noqa: E402
                            benchmark_curve, curve_stats, plot_curves)
from swing.momentum import build_panel, run  # noqa: E402
from swing.universe import OMXS30, get  # noqa: E402

warnings.filterwarnings("ignore")
OUT = ROOT / "output"
LOOKBACKS = [63, 126, 252]
FILTERS = [False, True]
RANDOM_SEEDS = 20
TOP_N = 5


def stitch(returns: dict, chosen: dict) -> pd.Series:
    """Kedja ihop testfönstrens dagliga avkastning från vald kombination -> kapitalkurva."""
    parts = []
    for (y0, y1), combo in chosen.items():
        r = returns[combo]
        parts.append(r[(r.index.year >= y0) & (r.index.year <= y1)])
    r = pd.concat(parts)
    return CAPITAL * (1 + r).cumprod()


def main(universe):
    tickers = get(universe)
    print(f"Relativ styrka, {len(tickers)} aktier ({universe}), top {TOP_N}, byte varje månad ...")
    data = {}
    for t in tickers:
        d = fetch(t, adjusted=True)
        data[t] = d[d.index >= "2003-01-01"]
    panel = build_panel(data)
    spreads = pd.Series({t: costs.ASSUMPTIONS["spread_omxs30" if t in OMXS30 else "spread_other"]
                         for t in tickers})
    omx = fetch("^OMX", adjusted=True)["Close"]
    market_ok = omx > omx.rolling(200).mean()

    combos = list(itertools.product(LOOKBACKS, FILTERS))
    curves, trades_count, returns = {}, {}, {}
    for lb, mf in combos:
        eq, n = run(panel, spreads, market_ok, lb, mf, top_n=TOP_N)
        curves[(lb, mf)], trades_count[(lb, mf)] = eq, n
        returns[(lb, mf)] = eq.pct_change().fillna(0)

    # --- Walk-forward-val ---
    chosen, rows = {}, []
    for y0, y1 in TEST_BLOCKS:
        def train_ret(combo):
            r = returns[combo]
            r = r[(r.index.year >= y0 - TRAIN_YEARS) & (r.index.year < y0)]
            return (1 + r).prod() - 1
        best = max(combos, key=train_ret)
        chosen[(y0, y1)] = best
        rows.append({"test": f"{y0}-{y1}", "lookback": best[0], "marknadsfilter": best[1],
                     "träning total %": round(100 * train_ret(best), 1)})
    print("\n=== Valda parametrar per testfönster ===")
    print(pd.DataFrame(rows).to_string(index=False))

    print("\n=== Alla kombinationer, hela perioden 2008-2026 (INTE out-of-sample, bara för översikt) ===")
    full = pd.DataFrame([(lb, mf, trades_count[(lb, mf)], *curve_stats(curves[(lb, mf)]))
                         for lb, mf in combos],
                        columns=["lookback", "marknadsfilter", "affärer", "total %", "årlig %", "max DD %"])
    print(full.to_string(index=False))

    # --- Out-of-sample 2013-2026 ---
    start = f"{TEST_BLOCKS[0][0]}-01-01"
    oos = stitch(returns, chosen)
    ew = panel["close"].pct_change(fill_method=None).loc[start:].mean(axis=1).fillna(0)
    out_curves = {BENCH_LABEL: benchmark_curve(start),
                  "Alla aktier i listan, lika viktat": CAPITAL * (1 + ew).cumprod(),
                  "Relativ styrka top 5 (walk-forward)": oos}

    # Slumpportföljer med samma parameterval per fönster
    rand_stats, rand_trades = [], []
    for seed in range(RANDOM_SEEDS):
        rr = {}
        for combo in set(chosen.values()):
            eq, n = run(panel, spreads, market_ok, *combo, top_n=TOP_N, seed=seed)
            rr[combo] = eq.pct_change().fillna(0)
            rand_trades.append(n)
        req = stitch(rr, chosen)
        rand_stats.append(curve_stats(req))
        if seed == 0:
            out_curves["Slumpvisa 5 aktier (ett av 20 exempel)"] = req
    rand_stats = pd.DataFrame(rand_stats, columns=["total %", "årlig %", "max DD %"])

    res = pd.DataFrame([(k, *curve_stats(v)) for k, v in out_curves.items()],
                       columns=["", "total %", "årlig %", "max DD %"])
    print("\n=== OUT-OF-SAMPLE 2013-2026, 50 000 kr ===")
    print(res.to_string(index=False))
    mom_cagr = curve_stats(oos)[1]
    print(f"\nSlumpportföljer (20 st): årlig avkastning median {rand_stats['årlig %'].median():.1f} %, "
          f"spann {rand_stats['årlig %'].min():.1f} .. {rand_stats['årlig %'].max():.1f} %. "
          f"Relativ styrka slår {int((mom_cagr > rand_stats['årlig %']).sum())} av 20.\n"
          f"Antal affärer 2008-2026: relativ styrka {trades_count[chosen[TEST_BLOCKS[-1]]]} "
          f"(senast valda param.), slump i snitt {int(sum(rand_trades) / len(rand_trades))}.")

    yearly = pd.DataFrame({k: v.resample("YE").last().pct_change() for k, v in out_curves.items()})
    first = {k: v.resample("YE").last().iloc[0] / v.iloc[0] - 1 for k, v in out_curves.items()}
    yearly.iloc[0] = pd.Series(first)
    yearly.index = yearly.index.year
    print("\n=== Avkastning per år (%) ===")
    print((100 * yearly).round(1).to_string())

    OUT.mkdir(exist_ok=True)
    res.to_csv(OUT / f"fas3_momentum_{universe}_summary.csv", index=False)
    (100 * yearly).round(1).to_csv(OUT / f"fas3_momentum_{universe}_yearly.csv")
    plot_curves(out_curves, OUT / f"fas3_momentum_{universe}_equity.png",
                f"Relativ styrka (top 5, byte varje månad), out-of-sample 2013–2026 ({universe})")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "omxs30")
