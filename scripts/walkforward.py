"""Fas 2: walk-forward-test av fyra regler på många aktier.

Kör:  python scripts/walkforward.py [omxs30|largecap]

Upplägg
-------
1. Alla affärer simuleras för varje aktie, regel och parameterkombination
   (k = stoppavstånd i ATR bakom nivån, min_rr = minsta risk/reward).
2. WALK-FORWARD: för varje testfönster på 2 år väljs parametrarna som var bäst
   de 6 åren innan (bara den historiken). Sedan tas affärerna i testfönstret.
   Testfönstren 2013-14, 2015-16, ..., 2025-26 sätts ihop till ett ärligt
   out-of-sample-resultat för 2013-2026.
3. NOLLHYPOTES: samma stopp/mål men på slumpvisa dagar (10 olika slumpfrön).
   En regel med verklig fördel ska slå slumpen tydligt.
4. PORTFÖLJ: max 5 samtidiga positioner à 10 000 kr (50 000 kr kapital),
   jämfört med 50 000 kr i OMXS30 (kursindex + uppskattad utdelning 3,5 %/år).

Positiv avkastning räcker inte – regeln måste slå både slumpen och indexfonden.
"""
import itertools
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from swing import costs  # noqa: E402
from swing.data import fetch  # noqa: E402
from swing.evaluate import (BENCH_LABEL, MAX_POSITIONS, TEST_BLOCKS, TRAIN_YEARS,  # noqa: E402
                            benchmark_curve, curve_stats, plot_curves, portfolio)
from swing.indicators import add_all  # noqa: E402
from swing.levels import levels_asof_fast  # noqa: E402
from swing.signals import STRATEGIES, find_candidates, random_candidates  # noqa: E402
from swing.simulate import simulate  # noqa: E402
from swing.universe import OMXS30, get  # noqa: E402

warnings.filterwarnings("ignore")
OUT = ROOT / "output"

GRID_K = [0.5, 1.0, 1.5]           # stoppavstånd bakom nivån, i ATR
GRID_RR = [1.0, 1.5, 2.0, 3.0]     # minsta risk/reward för att ta affären
MAX_HOLD = 20                      # max antal handelsdagar i en affär (~4 veckor)
MIN_TRAIN_TRADES = 30
RANDOM_SEEDS = 10
RANDOM_PROB = 0.02                 # ~5 slumpsignaler per aktie och år


def load(ticker):
    df = add_all(fetch(ticker, adjusted=True))
    df = df[df.index >= "2003-01-01"]            # äldre Yahoo-data är opålitlig
    return df, levels_asof_fast(df)


def run_all(tickers):
    """Simulera alla affärer. Returnerar (regelaffärer, slumpaffärer)."""
    rows, rand_rows = [], []
    for n, t in enumerate(tickers, 1):
        try:
            df, lv = load(t)
        except Exception as e:
            print(f"  hoppar över {t}: {e}")
            continue
        spread = costs.ASSUMPTIONS["spread_omxs30" if t in OMXS30 else "spread_other"]
        start = df.index.searchsorted(pd.Timestamp("2007-01-01"))

        def collect(cands, label, k, rr, target_list, extra):
            tr = pd.DataFrame(simulate(df, cands, k, rr, MAX_HOLD))
            if tr.empty:
                return
            tr = costs.add_cert_returns(df, tr)
            tr = tr.assign(ticker=t, strategy=label, k=k, min_rr=rr, spread=spread, **extra)
            target_list.append(tr.drop(columns=["e", "x"]))

        for s in STRATEGIES:
            cands = find_candidates(df, lv, s, start=start)
            for k, rr in itertools.product(GRID_K, GRID_RR):
                collect(cands, s, k, rr, rows, {})
        for seed in range(RANDOM_SEEDS):
            for d, label in [(1, "random_long"), (-1, "random_short")]:
                cands = random_candidates(df, d, RANDOM_PROB, seed=seed * 1000 + n, start=start)
                for k in GRID_K:
                    collect(cands, label, k, 0.0, rand_rows, {"seed": seed})
        print(f"  {n}/{len(tickers)} {t}", end="\r")
    print()
    trades, rand = pd.concat(rows, ignore_index=True), pd.concat(rand_rows, ignore_index=True)
    for tr in (trades, rand):
        tr["stock_net"] = tr["gross_ret"] - tr["spread"].map(costs.stock_cost_kr) / costs.POSITION
        # "Huvudinstrument": aktie för långa affärer, bear X2 för korta
        tr["net"] = np.where(tr["direction"] == 1, tr["stock_net"], tr["cert_x2"])
    return trades, rand


def walk_forward(trades):
    """Välj parametrar per testfönster utifrån de föregående TRAIN_YEARS åren."""
    chosen, oos = [], []
    year = trades["entry_date"].dt.year
    for s in STRATEGIES:
        for y0, y1 in TEST_BLOCKS:
            train = trades[(trades.strategy == s) & (year >= y0 - TRAIN_YEARS) & (year < y0)]
            stats = train.groupby(["k", "min_rr"])["net"].agg(["mean", "count"])
            stats = stats[stats["count"] >= MIN_TRAIN_TRADES]
            if stats.empty:
                continue
            k, rr = stats["mean"].idxmax()
            chosen.append({"strategy": s, "test": f"{y0}-{y1}", "k": k, "min_rr": rr,
                           "train_mean_%": round(100 * stats["mean"].max(), 2),
                           "train_n": int(stats.loc[(k, rr), "count"])})
            test = trades[(trades.strategy == s) & (trades.k == k) & (trades.min_rr == rr)
                          & (year >= y0) & (year <= y1)]
            oos.append(test.assign(window=f"{y0}-{y1}"))
    return pd.DataFrame(chosen), pd.concat(oos, ignore_index=True)


def random_baseline(rand, chosen, strategy):
    """Slumpaffärer med samma stoppavstånd (k) som regeln valde i varje fönster.

    Returnerar snittnetto per slumpfrö (en siffra per frö)."""
    label = "random_long" if strategy.endswith("long") else "random_short"
    year = rand["entry_date"].dt.year
    parts = []
    for row in chosen[chosen.strategy == strategy].itertuples():
        y0, y1 = map(int, row.test.split("-"))
        parts.append(rand[(rand.strategy == label) & (rand.k == row.k)
                          & (year >= y0) & (year <= y1)])
    r = pd.concat(parts)
    return r.groupby("seed")["net"].mean()


def summarize(oos, rand, chosen):
    rows = []
    for s in STRATEGIES:
        t = oos[oos.strategy == s]
        if t.empty:
            continue
        net = t["net"]
        wins, losses = net[net > 0], net[net <= 0]
        ci = 1.96 * net.std() / np.sqrt(len(net))
        rb = random_baseline(rand, chosen, s)
        rows.append({
            "regel": s,
            "affärer": len(t),
            "per år": round(len(t) / 14, 1),
            "träff %": round(100 * len(wins) / len(t), 1),
            "snittvinst %": round(100 * wins.mean(), 2),
            "snittförlust %": round(100 * losses.mean(), 2),
            "brutto %": round(100 * t["gross_ret"].mean(), 2),
            "netto % (huvud)": round(100 * net.mean(), 2),
            "95 % intervall": f"{100 * (net.mean() - ci):+.2f} .. {100 * (net.mean() + ci):+.2f}",
            "aktie %": round(100 * t["stock_net"].mean(), 2) if s.endswith("long") else None,
            "cert X2 %": round(100 * t["cert_x2"].mean(), 2),
            "cert X5 %": round(100 * t["cert_x5"].mean(), 2),
            "slump netto %": round(100 * rb.mean(), 2),
            "slår slump (av 10)": int((net.mean() > rb).sum()),
            "snitt dagar": round(t["days"].mean(), 1),
        })
    return pd.DataFrame(rows)


def main(universe="omxs30"):
    tickers = get(universe)
    print(f"Simulerar {len(tickers)} aktier ({universe}) ...")
    trades, rand = run_all(tickers)
    chosen, oos = walk_forward(trades)

    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print("\n=== Valda parametrar per testfönster (valda på de 6 föregående åren) ===")
    print(chosen.to_string(index=False))

    print("\n=== OUT-OF-SAMPLE 2013-2026, per affär à 10 000 kr ===")
    print("(netto 'huvud' = aktie med Mini-courtage för lång, bear-cert X2 för kort)")
    summary = summarize(oos, rand, chosen)
    print(summary.to_string(index=False))

    print("\n=== Netto % per affär per testfönster (huvudinstrument) ===")
    per_window = oos.pivot_table(index="window", columns="strategy", values="net",
                                 aggfunc="mean").mul(100).round(2)
    print(per_window.to_string())

    # --- Portfölj ---
    bench_eq = benchmark_curve(f"{TEST_BLOCKS[0][0]}-01-01")
    curves = {BENCH_LABEL: bench_eq}
    port_rows = [(BENCH_LABEL, None, *curve_stats(bench_eq))]
    for s in STRATEGIES:
        t = oos[oos.strategy == s]
        cols = ["net"] if s.endswith("short") else ["stock_net", "cert_x2"]
        for col in cols:
            eq, n = portfolio(t, col)
            name = f"{s} ({'aktie' if col == 'stock_net' else 'cert X2'})"
            curves[name] = eq
            port_rows.append((name, n, *curve_stats(eq)))
    port = pd.DataFrame(port_rows, columns=["", "affärer tagna", "total %", "årlig %", "max DD %"])
    print(f"\n=== PORTFÖLJ 2013-2026: max {MAX_POSITIONS} positioner à 10 000 kr, 50 000 kr kapital ===")
    print("(ledigt kapital ger ingen ränta i simuleringen)")
    print(port.to_string(index=False))

    # --- Spara ---
    OUT.mkdir(exist_ok=True)
    oos.to_csv(OUT / f"fas2_{universe}_oos_trades.csv", index=False)
    summary.to_csv(OUT / f"fas2_{universe}_summary.csv", index=False)
    plot_curves(curves, OUT / f"fas2_{universe}_equity.png",
                f"Walk-forward out-of-sample 2013–2026 ({universe}): "
                "50 000 kr, max 5 positioner à 10 000 kr")
    latest = chosen.groupby("strategy").last()[["k", "min_rr"]].to_dict("index")
    (OUT / f"params_{universe}.json").write_text(json.dumps(
        {s: {"k": float(v["k"]), "min_rr": float(v["min_rr"])} for s, v in latest.items()}, indent=2))
    print(f"\nSparat i {OUT}/ (affärer, sammanfattning, graf, params_<lista>.json för skannern)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "omxs30")
