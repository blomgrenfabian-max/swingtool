"""Kvällsrapport för din bevakningslista (+ larm till Telegram).

Kör:  python scripts/evening.py            (läser config.toml)
      python scripts/evening.py --no-send  (skickar inget, skriver bara rapporten)
      python scripts/evening.py --force    (kör även om senaste handelsdag inte är idag)

För varje aktie i watchlist:
  - läge: kurs, dagens förändring, MA50/MA200, RSI, volym, ATR, närmaste stöd/motstånd
  - relativ styrka: rangordning på 3/6/12 månaders uppgång bland aktierna i rank_universe
  - HÄNDELSER (det som larmas):
      bröt ett motstånd / stöd idag
      stängde nära ett stöd / motstånd (inom near_level_atr x ATR)
      korsade MA50 eller MA200, MA50 korsade MA200
      RSI passerade rsi_high / rsi_low
      volym >= volume_spike x 20-dagarssnittet
Resultat: output/evening/<datum>/rapport.md + graf per aktie, och ett Telegram-meddelande.

Detta är analysstöd. Backtesterna (RAPPORT_FAS2/FAS3) visade att reglerna för
köp/sälj inte gav någon säker fördel – händelserna är till för att du ska titta,
inte för att handla automatiskt.
"""
import os
import sys
import tomllib
import warnings
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from swing import notify  # noqa: E402
from swing.analysis import analyse, kr, pct, relative_strength  # noqa: E402
from swing.plot import plot_chart  # noqa: E402
from swing.universe import get  # noqa: E402

warnings.filterwarnings("ignore")


def main(send: bool = True, force: bool = False):
    cfg = tomllib.loads((ROOT / "config.toml").read_text())
    results = [analyse(t, cfg["alerts"]) for t in cfg["watchlist"]]
    for r in results:                       # här räcker texten, inte riktningen
        r["events"] = [text for _, text in r["events"]
                       if cfg["telegram"].get("include_near", False) or not text.startswith("Nära")]
    today = pd.Timestamp.now(tz="Europe/Stockholm").date()
    if results[0]["date"] != today and not force:
        # Helgdag, helg eller körning före stängning: senaste data är från en tidigare dag.
        # Skicka inget, så att samma larm inte kommer två gånger. (--force kör ändå.)
        print(f"Senaste handelsdag är {results[0]['date']}, inte idag ({today}). "
              "Inget skickas. Kör med --force för att skapa rapporten ändå.")
        return
    rs = relative_strength(sorted(set(get(cfg["rank_universe"]) + cfg["watchlist"])))
    date = results[0]["date"]
    out = ROOT / "output" / "evening" / str(date)
    out.mkdir(parents=True, exist_ok=True)

    md = [f"# Kvällsrapport {date}", "",
          "> Analysstöd, inte köp- eller säljråd. Reglerna har i backtest inte gett",
          "> någon säker fördel (se RAPPORT_FAS3.md).", ""]
    tg = [f"Kvällsrapport {date}"]
    # Adressen till webbsidan (sätts automatiskt i GitHub Actions), används för länkar i larmen
    site_url = os.environ.get("SITE_URL", "").rstrip("/") + "/" if os.environ.get("SITE_URL") else ""
    for r in results:
        name = r["ticker"].replace(".ST", "")
        trend = (("över" if r["close"] > r["ma50"] else "under") + " MA50, "
                 + ("över" if r["close"] > r["ma200"] else "under") + " MA200")
        rsr = rs.loc[r["ticker"]] if r["ticker"] in rs.index else None
        rs_txt = (f"rang {int(rsr['rang 3m'])}/{int(rsr['rang 6m'])}/{int(rsr['rang 12m'])} av {len(rs)} "
                  f"(3/6/12 mån: {pct(rsr['3m'])} / {pct(rsr['6m'])} / {pct(rsr['12m'])})"
                  if rsr is not None else "–")
        sup = f"{kr(r['support'])} ({pct(r['support'] / r['close'] - 1)})" if r["support"] else "–"
        res = f"{kr(r['resistance'])} ({pct(r['resistance'] / r['close'] - 1)})" if r["resistance"] else "–"

        png = out / f"{name}.png"
        plot_chart(r["df"], r["key_levels"], f"{r['ticker']} {date}", str(png), days=250)

        md += [f"## {name}  {kr(r['close'])} kr ({pct(r['change'])})", "",
               "| | |", "|---|---|",
               f"| Trend | {trend} (MA50 {kr(r['ma50'])}, MA200 {kr(r['ma200'])}) |",
               f"| RSI14 | {r['rsi']:.0f} |",
               f"| Volym | {r['volratio']:.1f} x 20-dagarssnittet |".replace(".", ","),
               f"| Dagsrörelse (ATR) | {r['atr_pct']:.1%} |".replace(".", ","),
               f"| Närmaste stöd | {sup} |", f"| Närmaste motstånd | {res} |",
               f"| Relativ styrka | {rs_txt} |", "",
               "**Händelser:** " + ("; ".join(r["events"]) if r["events"] else "inga"), "",
               f"![{name}]({png.name})", ""]
        if r["events"]:
            tg += ["", f"{name} {kr(r['close'])} ({pct(r['change'])}), RSI {r['rsi']:.0f}"]
            tg += [f"- {e}" for e in r["events"]]
            if site_url:
                tg.append(f"{site_url}aktie/{name.lower()}.html")

    top = rs.sort_values("rang 12m").head(10)
    md += ["## Starkast relativ styrka senaste 12 månaderna (information)", "",
           "| Aktie | 3 mån | 6 mån | 12 mån |", "|---|---|---|---|"]
    md += [f"| {t.replace('.ST', '')} | {pct(x['3m'])} | {pct(x['6m'])} | {pct(x['12m'])} |"
           for t, x in top.iterrows()]
    (out / "rapport.md").write_text("\n".join(md))
    print(f"Rapport: {out / 'rapport.md'}")

    n_events = sum(len(r["events"]) for r in results)
    if not n_events:
        tg.append("Inga larm idag.")
    if site_url:
        tg += ["", f"Översikt: {site_url}"]
    if send and cfg["telegram"]["enabled"] and (n_events or cfg["telegram"]["send_when_quiet"]):
        notify.send_text("\n".join(tg))
        if cfg["telegram"]["send_charts"]:
            for r in results:
                if r["events"]:
                    name = r["ticker"].replace(".ST", "")
                    notify.send_photo(out / f"{name}.png", f"{name}: " + "; ".join(r["events"]))
    else:
        print("\n".join(tg))


if __name__ == "__main__":
    main(send="--no-send" not in sys.argv, force="--force" in sys.argv)
