"""Daglig skanner: vilka aktier ger signal på senaste stängningen?

Kör:  python scripts/scan.py [omxs30|largecap]
Skriver  output/scan/<datum>_<lista>/rapport.md  + en graf per signal.

Parametrar (k, min_rr) läses från output/params_<lista>.json, som walkforward.py skriver
(de senast valda). Finns filen inte används standardvärden.

Skannern använder OJUSTERADE kurser (samma som i din app). Backtesten använder
utdelningsjusterade kurser, så nivåer långt bak i tiden kan skilja lite.

OBS: I backtesten (se RAPPORT_FAS2.md) har ingen regel visat en säker fördel.
Signalerna är underlag för egen bedömning, inte köprekommendationer.
"""
import json
import sys
import warnings
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from swing.costs import POSITION  # noqa: E402
from swing.data import fetch  # noqa: E402
from swing.indicators import add_all  # noqa: E402
from swing.levels import key_levels, levels_asof_fast  # noqa: E402
from swing.plot import plot_chart  # noqa: E402
from swing.signals import DESCRIPTIONS, STRATEGIES, find_candidates  # noqa: E402
from swing.simulate import plan_trade  # noqa: E402
from swing.universe import get  # noqa: E402

warnings.filterwarnings("ignore")
DEFAULT_PARAMS = {s: {"k": 1.0, "min_rr": 2.0} for s in STRATEGIES}


def scan(universe: str = "largecap"):
    params_file = ROOT / "output" / f"params_{universe}.json"
    params = json.loads(params_file.read_text()) if params_file.exists() else DEFAULT_PARAMS

    # Historiskt out-of-sample-resultat per regel (från walkforward.py), visas bredvid signalen
    summary_file = ROOT / "output" / f"fas2_{universe}_summary.csv"
    history = {}
    if summary_file.exists():
        sm = pd.read_csv(summary_file).set_index("regel")
        history = {r: f"{sm.loc[r, 'netto % (huvud)']:+.2f} % ({sm.loc[r, '95 % intervall']})"
                   for r in sm.index}

    signals, overview = [], []
    for t in get(universe):
        try:
            df = add_all(fetch(t, adjusted=False)).iloc[-1000:]   # ~4 år räcker
        except Exception as e:
            print(f"  hoppar över {t}: {e}")
            continue
        last = df.iloc[-1]
        lv = levels_asof_fast(df)
        now = lv[-1]
        overview.append({
            "Aktie": t.replace(".ST", ""), "Stängn.": round(last.Close, 2),
            "Trend": "upp" if last.Close > last.MA200 else "ned",
            "RSI": round(last.RSI14), "Vol/snitt": round(last.VolRatio, 1),
            "Närmaste stöd": round(now[now < last.Close].max(), 2) if (now < last.Close).any() else None,
            "Närmaste motst.": round(now[now > last.Close].min(), 2) if (now > last.Close).any() else None,
        })
        for s in STRATEGIES:
            c = find_candidates(df, lv, s, start=len(df) - 1)
            for cand in c.itertuples():
                p = plan_trade(last.Close, last.ATR14, cand.direction, cand.anchor,
                               cand.target, **params[s])
                if p is None:
                    continue
                signals.append({
                    "Aktie": t.replace(".ST", ""), "Regel": s,
                    "Instrument": "aktie / bull" if cand.direction == 1 else "bear",
                    "Stängn.": round(last.Close, 2), "Stop": round(p["stop"], 2),
                    "Mål": round(p["target"], 2), "Måltyp": p["target_type"],
                    "R/R": round(p["rr"], 1),
                    "Risk %": round(100 * p["risk_pct"], 1),
                    "Risk kr (10 000 kr i aktien)": round(POSITION * p["risk_pct"]),
                    "Hist. netto/affär (95 % int.)": history.get(s, "–"),
                    "_ticker": t, "_df": df,
                    "_trade": {"anchor": cand.anchor, "stop": p["stop"], "target": p["target"]},
                })
    date = df.index[-1].date()
    out = ROOT / "output" / "scan" / f"{date}_{universe}"
    out.mkdir(parents=True, exist_ok=True)

    lines = [f"# Skanning {date} ({universe})", "",
             "> Underlag för egen analys, inte köprekommendationer. Ingen av reglerna har i",
             "> backtesten visat en säker fördel mot slumpen eller indexfond (se RAPPORT_FAS2.md).", "",
             "## Signaler", ""]
    if signals:
        sig = pd.DataFrame(signals)
        lines.append(sig.drop(columns=["_ticker", "_df", "_trade"]).to_markdown(index=False))
        for row in signals:
            png = out / f"{row['Aktie']}_{row['Regel']}.png"
            plot_chart(row["_df"], key_levels(row["_df"]),
                       f"{row['_ticker']} – {DESCRIPTIONS[row['Regel']]}", str(png), days=250,
                       trade=row["_trade"])
            lines.append(f"\n![{row['Aktie']}]({png.name})")
    else:
        lines.append("Inga signaler idag.")
    lines += ["", "## Reglerna", ""] + [f"- **{s}**: {DESCRIPTIONS[s]} (k={params[s]['k']}, "
                                         f"min R/R={params[s]['min_rr']})" for s in STRATEGIES]
    lines += ["", "## Översikt", "", pd.DataFrame(overview).to_markdown(index=False)]
    (out / "rapport.md").write_text("\n".join(lines))

    print(f"{len(signals)} signaler {date}. Rapport: {out / 'rapport.md'}")
    for s in signals:
        print(f"  {s['Aktie']:10s} {s['Regel']:16s} stängn {s['Stängn.']:>8}  stop {s['Stop']:>8}  "
              f"mål {s['Mål']:>8}  R/R {s['R/R']}")


if __name__ == "__main__":
    scan(sys.argv[1] if len(sys.argv) > 1 else "largecap")
