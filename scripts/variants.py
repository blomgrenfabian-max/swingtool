"""Fas 3, tillägg: ger STARKA nivåer eller ett MARKNADSFILTER utbrotten en fördel?

Kör:  python scripts/variants.py [omxs30|largecap]

Varianter av utbrottsregeln (stänger över närmaste motstånd, volym > snitt,
RSI 40-65, över MA200):
  bas            nivåer med minst 2 vändningar (som tidigare)
  stark          bara nivåer med minst 4 vändningar
  bas+marknad    som bas, men bara när OMXS30 stänger över sin MA200
  stark+marknad  båda filtren

Två sorters utgång, med parametrar som walk-forward i fas 2/3 nästan alltid valde:
  fast mål       stop 1,5 ATR under nivån, mål nästa nivå, min R/R 2, max 20 dagar
  släpande stop  4 ATR under högsta stängning, max 60 dagar

Rättvis jämförelse: slumpvisa köp i upptrend med SAMMA marknadsfilter och samma
utgång. För "fast mål" får slumpköpen dessutom stop och mål från samma nivåer
(närmaste nivå under/över kursen), så att bara köpdagen skiljer. Annars kan ett filter se bra ut bara för att det undviker dåliga börsår.
Bara affärer från 2013 och framåt räknas (samma period som tidigare tester).
"""
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from swing import costs  # noqa: E402
from swing.data import fetch  # noqa: E402
from swing.indicators import add_all  # noqa: E402
from swing.levels import levels_asof_fast  # noqa: E402
from swing.signals import find_candidates, random_candidates  # noqa: E402
from swing.simulate import simulate, simulate_trailing  # noqa: E402
from swing.universe import OMXS30, get  # noqa: E402

warnings.filterwarnings("ignore")
OUT = ROOT / "output"
START = "2013-01-01"
SEEDS = 10
EXITS = {
    "fast mål": lambda df, c: simulate(df, c, k=1.5, min_rr=2.0, max_hold=20),
    "släpande stop": lambda df, c: simulate_trailing(df, c, trail_k=4.0, max_hold=60),
}


def per_day(t):
    return 100 * t["net"].sum() / t["days"].sum()


def bootstrap_edge(t, r, n=2000, seed=0):
    """95 %-intervall för (variantens %/dag - slumpens %/dag)."""
    rng = np.random.default_rng(seed)
    tn, td, rn, rd = t["net"].values, t["days"].values, r["net"].values, r["days"].values
    d = [100 * (tn[a].sum() / td[a].sum() - rn[b].sum() / rd[b].sum())
         for a, b in ((rng.integers(0, len(tn), len(tn)), rng.integers(0, len(rn), len(rn)))
                      for _ in range(n))]
    lo, hi = np.percentile(d, [2.5, 97.5])
    return lo, hi


def level_based(rc, lv, close):
    """Ge slumpvisa köpdagar stop-ankare och mål från SAMMA nivåer som utbrottsregeln.

    Ankare = närmaste nivå under kursen, mål = närmaste nivå över. Då skiljer sig
    slump och regel bara i VILKEN DAG man köper – inte i hur stop och mål sätts.
    """
    out = []
    for i in rc["i"]:
        lvl = lv[i - 1]
        below, above = lvl[lvl < close[i]], lvl[lvl > close[i] * 1.005]
        if len(below):
            out.append((i, 1, below[-1], above[0] if len(above) else np.nan))
    return pd.DataFrame(out, columns=["i", "direction", "anchor", "target"])


def main(universe):
    omx = fetch("^OMX", adjusted=True)["Close"]
    market_ok = omx > omx.rolling(200).mean()

    rows = []
    tickers = get(universe)
    for n, t in enumerate(tickers, 1):
        df = add_all(fetch(t, adjusted=True))
        df = df[df.index >= "2003-01-01"]
        spread = costs.ASSUMPTIONS["spread_omxs30" if t in OMXS30 else "spread_other"]
        start = df.index.searchsorted(pd.Timestamp(START)) - 1
        mkt = market_ok.reindex(df.index).ffill().fillna(False).to_numpy()
        levels = {"bas": levels_asof_fast(df, min_touches=2),
                  "stark": levels_asof_fast(df, min_touches=4)}

        def add(cands, variant, extra):
            for exit_name, sim in EXITS.items():
                tr = pd.DataFrame(sim(df, cands))
                if len(tr):
                    rows.append(tr.drop(columns=["e", "x"]).assign(
                        ticker=t, variant=variant, exit=exit_name, spread=spread, **extra))

        for lv_name, lv in levels.items():
            c = find_candidates(df, lv, "breakout_long", start=start)
            add(c, lv_name, {"seed": -1})
            add(c[mkt[c["i"]]], f"{lv_name}+marknad", {"seed": -1})
        for seed in range(SEEDS):
            rc = random_candidates(df, 1, 0.03, seed=seed * 1000 + n, start=start, uptrend_only=True)
            add(rc, "slump", {"seed": seed})
            add(rc[mkt[rc["i"]]], "slump+marknad", {"seed": seed})
            # Rättvisare slump för "fast mål": stop och mål från samma nivåer
            rl = level_based(rc, levels["bas"], df["Close"].to_numpy())
            for variant, cands in [("slump nivå", rl), ("slump nivå+marknad", rl[mkt[rl["i"]]])]:
                tr = pd.DataFrame(EXITS["fast mål"](df, cands))
                if len(tr):
                    rows.append(tr.drop(columns=["e", "x"]).assign(
                        ticker=t, variant=variant, exit="fast mål", spread=spread, seed=seed))
        print(f"  {n}/{len(tickers)} {t}      ", end="\r")
    print()

    tr = pd.concat(rows, ignore_index=True)
    tr = tr[tr["entry_date"] >= START]
    tr["net"] = tr["gross_ret"] - tr["spread"].map(costs.stock_cost_kr) / costs.POSITION

    out = []
    for exit_name in EXITS:
        for v in ["bas", "stark", "bas+marknad", "stark+marknad"]:
            t = tr[(tr.variant == v) & (tr.exit == exit_name)]
            base = "slump nivå" if exit_name == "fast mål" else "slump"
            rand = tr[(tr.variant == (base + "+marknad" if "marknad" in v else base))
                      & (tr.exit == exit_name)]
            net = t["net"]
            ci = 1.96 * net.std() / np.sqrt(len(net))
            lo, hi = bootstrap_edge(t, rand)
            out.append({
                "utgång": exit_name, "variant": v, "affärer": len(t),
                "träff %": round(100 * (net > 0).mean(), 1),
                "netto/affär %": round(100 * net.mean(), 2),
                "95 % intervall": f"{100 * (net.mean() - ci):+.2f} .. {100 * (net.mean() + ci):+.2f}",
                "netto %/dag": round(per_day(t), 3),
                "slump %/dag": round(per_day(rand), 3),
                "fördel mot slump %/dag (95 %)": f"{lo:+.3f} .. {hi:+.3f}",
                "tydlig fördel": "JA" if lo > 0 else "nej",
            })
    res = pd.DataFrame(out)
    pd.set_option("display.width", 250)
    print(f"\n=== Utbrott: starka nivåer och marknadsfilter, {universe}, affärer 2013-2026 ===")
    print("(netto = aktie, 10 000 kr per affär, Avanza Mini + spread)")
    print(res.to_string(index=False))

    # Per tvåårsperiod för den bästa varianten med släpande stop
    tr["period"] = (tr["entry_date"].dt.year - 2013) // 2 * 2 + 2013
    tr["period"] = tr["period"].astype(str) + "-" + (tr["period"] + 1).astype(str)
    sub = tr[tr.exit == "släpande stop"]
    pw = sub.groupby(["period", "variant"]).apply(per_day).unstack().round(3)
    print("\n=== Netto %/dag per period, släpande stop ===")
    print(pw.to_string())
    OUT.mkdir(exist_ok=True)
    res.to_csv(OUT / f"fas3_variants_{universe}.csv", index=False)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "largecap")
