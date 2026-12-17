"""Fas 3A, del 1: trendföljning med släpande stop.

Kör:  python scripts/trend.py [omxs30|largecap]

Entréregler (långa):
  breakout_long  – utbrott över motståndsnivå (från fas 2)
  donchian_long  – stänger på ny 50-dagarstopp i upptrend
Utgång: släpande stop trail_k x ATR under högsta stängning (simulate_trailing), max max_hold dagar.
Prioritet i portföljen: starkast relativ styrka (uppgång senaste ~6 mån).

Parametrar väljs walk-forward (6 år träning -> 2 år test) på
AVKASTNING PER POSITIONSDAG (summa netto / summa dagar), så att längre
innehav inte vinner bara för att börsen stigit.

Jämförelser: slumpvisa köp i upptrend med samma utgång, OMXS30-fond,
och "alla aktier i listan lika viktade".
"""
import itertools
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
                            benchmark_curve, curve_stats, equal_weight_curve, plot_curves,
                            portfolio)
from swing.indicators import add_all  # noqa: E402
from swing.levels import levels_asof_fast  # noqa: E402
from swing.signals import find_candidates, random_candidates  # noqa: E402
from swing.simulate import simulate_trailing  # noqa: E402
from swing.universe import OMXS30, get  # noqa: E402

warnings.filterwarnings("ignore")
OUT = ROOT / "output"

ENTRIES = ["breakout_long", "donchian_long"]
GRID_TRAIL = [2.0, 3.0, 4.0]       # släpande stop, antal ATR
GRID_HOLD = [20, 40, 60]           # max antal handelsdagar
RANDOM_SEEDS = 10
RANDOM_PROB = 0.03
MIN_TRAIN_TRADES = 30


def run_all(tickers):
    rows, rand_rows, closes = [], [], {}
    for n, t in enumerate(tickers, 1):
        df = add_all(fetch(t, adjusted=True))
        df = df[df.index >= "2003-01-01"]
        closes[t] = df["Close"]
        lv = levels_asof_fast(df)
        spread = costs.ASSUMPTIONS["spread_omxs30" if t in OMXS30 else "spread_other"]
        start = df.index.searchsorted(pd.Timestamp("2007-01-01"))

        def collect(cands, label, trail, hold, target, extra):
            tr = pd.DataFrame(simulate_trailing(df, cands, trail, hold))
            if tr.empty:
                return
            tr = costs.add_cert_returns(df, tr)
            target.append(tr.drop(columns=["e", "x"]).assign(
                ticker=t, strategy=label, trail=trail, hold=hold, spread=spread, **extra))

        cands = {s: find_candidates(df, lv, s, start=start) for s in ENTRIES}
        for trail, hold in itertools.product(GRID_TRAIL, GRID_HOLD):
            for s in ENTRIES:
                collect(cands[s], s, trail, hold, rows, {})
            for seed in range(RANDOM_SEEDS):
                rc = random_candidates(df, 1, RANDOM_PROB, seed=seed * 1000 + n,
                                       start=start, uptrend_only=True)
                collect(rc, "random_uptrend", trail, hold, rand_rows, {"seed": seed})
        print(f"  {n}/{len(tickers)} {t}      ", end="\r")
    print()
    trades, rand = pd.concat(rows, ignore_index=True), pd.concat(rand_rows, ignore_index=True)
    for tr in (trades, rand):
        tr["net"] = tr["gross_ret"] - tr["spread"].map(costs.stock_cost_kr) / costs.POSITION
    return trades, rand, pd.DataFrame(closes)


def per_day(df, col="net"):
    """Avkastning per positionsdag i procent (summa avkastning / summa dagar)."""
    return 100 * df[col].sum() / df["days"].sum()


def walk_forward(trades, rand):
    chosen, oos, rand_oos = [], [], []
    year = trades["entry_date"].dt.year
    ryear = rand["entry_date"].dt.year
    for s in ENTRIES:
        for y0, y1 in TEST_BLOCKS:
            train = trades[(trades.strategy == s) & (year >= y0 - TRAIN_YEARS) & (year < y0)]
            g = train.groupby(["trail", "hold"])
            stats = pd.DataFrame({"per_day": g.apply(per_day), "n": g.size()})
            stats = stats[stats["n"] >= MIN_TRAIN_TRADES]
            if stats.empty:
                continue
            trail, hold = stats["per_day"].idxmax()
            chosen.append({"strategy": s, "test": f"{y0}-{y1}", "trail": trail, "hold": hold,
                           "train % per dag": round(stats["per_day"].max(), 3),
                           "train n": int(stats.loc[(trail, hold), "n"])})
            sel = (trades.trail == trail) & (trades.hold == hold) & (year >= y0) & (year <= y1)
            oos.append(trades[sel & (trades.strategy == s)].assign(window=f"{y0}-{y1}"))
            rsel = (rand.trail == trail) & (rand.hold == hold) & (ryear >= y0) & (ryear <= y1)
            rand_oos.append(rand[rsel].assign(strategy=s, window=f"{y0}-{y1}"))
    return pd.DataFrame(chosen), pd.concat(oos, ignore_index=True), pd.concat(rand_oos, ignore_index=True)


def bootstrap_edge(t, r, n_boot=2000, seed=0):
    """95 %-intervall för (regelns %/dag - slumpens %/dag), genom att dra om affärerna.

    Bootstrap: dra lika många affärer med återläggning, räkna om, upprepa 2000 gånger.
    Ligger hela intervallet över 0 är fördelen mot slumpen statistiskt tydlig.
    """
    rng = np.random.default_rng(seed)
    tn, td = t["net"].to_numpy(), t["days"].to_numpy()
    rn, rd = r["net"].to_numpy(), r["days"].to_numpy()
    diffs = []
    for _ in range(n_boot):
        a = rng.integers(0, len(tn), len(tn))
        b = rng.integers(0, len(rn), len(rn))
        diffs.append(100 * (tn[a].sum() / td[a].sum() - rn[b].sum() / rd[b].sum()))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return f"{lo:+.3f} .. {hi:+.3f}"


def summarize(oos, rand_oos):
    rows = []
    for s in ENTRIES:
        t, r = oos[oos.strategy == s], rand_oos[rand_oos.strategy == s]
        net = t["net"]
        wins, losses = net[net > 0], net[net <= 0]
        ci = 1.96 * net.std() / np.sqrt(len(net))
        rand_per_day = r.groupby("seed").apply(per_day)
        rows.append({
            "regel": s, "affärer": len(t), "träff %": round(100 * len(wins) / len(t), 1),
            "snittvinst %": round(100 * wins.mean(), 2), "snittförlust %": round(100 * losses.mean(), 2),
            "brutto %": round(100 * t["gross_ret"].mean(), 2),
            "netto aktie %": round(100 * net.mean(), 2),
            "95 % intervall": f"{100 * (net.mean() - ci):+.2f} .. {100 * (net.mean() + ci):+.2f}",
            "cert X2 %": round(100 * t["cert_x2"].mean(), 2),
            "cert X5 %": round(100 * t["cert_x5"].mean(), 2),
            "snitt dagar": round(t["days"].mean(), 1),
            "netto %/dag": round(per_day(t), 3),
            "slump %/dag": round(rand_per_day.mean(), 3),
            "slår slump (av 10)": int((per_day(t) > rand_per_day).sum()),
            "fördel mot slump %/dag (95 %)": bootstrap_edge(t, r),
        })
    return pd.DataFrame(rows)


def main(universe):
    tickers = get(universe)
    print(f"Trendföljning med släpande stop, {len(tickers)} aktier ({universe}) ...")
    trades, rand, closes = run_all(tickers)
    chosen, oos, rand_oos = walk_forward(trades, rand)

    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print("\n=== Valda parametrar per testfönster ===")
    print(chosen.to_string(index=False))
    print("\n=== OUT-OF-SAMPLE 2013-2026, per affär à 10 000 kr ===")
    summary = summarize(oos, rand_oos)
    print(summary.to_string(index=False))
    print("\n=== Netto % per positionsdag per testfönster (aktie) ===")
    pw = oos.groupby(["window", "strategy"]).apply(per_day).unstack()
    rw = rand_oos.groupby(["window", "strategy"]).apply(per_day).unstack()
    pw = pw.join(rw, rsuffix=" (slump, samma param.)").round(3)
    print(pw.to_string())

    start = f"{TEST_BLOCKS[0][0]}-01-01"
    curves = {BENCH_LABEL: benchmark_curve(start),
              "Alla aktier i listan, lika viktat": equal_weight_curve(closes, start)}
    rows = [(k, None, *curve_stats(v)) for k, v in curves.items()]
    for s in ENTRIES:
        for col, label in [("net", "aktie"), ("cert_x2", "cert X2")]:
            eq, n = portfolio(oos[oos.strategy == s], col)
            curves[f"{s} ({label})"] = eq
            rows.append((f"{s} ({label})", n, *curve_stats(eq)))
    # Slumpportfölj (frö 0) för jämförelse
    eq, n = portfolio(rand_oos[(rand_oos.strategy == "donchian_long") & (rand_oos.seed == 0)], "net")
    curves["Slump i upptrend (aktie)"] = eq
    rows.append(("Slump i upptrend (aktie)", n, *curve_stats(eq)))
    port = pd.DataFrame(rows, columns=["", "affärer tagna", "total %", "årlig %", "max DD %"])
    print(f"\n=== PORTFÖLJ 2013-2026: max {MAX_POSITIONS} positioner à 10 000 kr ===")
    print(port.to_string(index=False))

    OUT.mkdir(exist_ok=True)
    oos.to_csv(OUT / f"fas3_trend_{universe}_oos_trades.csv", index=False)
    summary.to_csv(OUT / f"fas3_trend_{universe}_summary.csv", index=False)
    port.to_csv(OUT / f"fas3_trend_{universe}_portfolio.csv", index=False)
    chosen.to_csv(OUT / f"fas3_trend_{universe}_params.csv", index=False)
    plot_curves(curves, OUT / f"fas3_trend_{universe}_equity.png",
                f"Trendföljning med släpande stop, out-of-sample 2013–2026 ({universe})")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "omxs30")
