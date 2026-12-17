"""Steg 2: Proof of concept på Boliden.

Kör:  python scripts/poc_bol.py [TICKER]
- hämtar all historik (minst 5 år)
- räknar ut indikatorerna
- skriver ut dagens viktigaste stöd/motstånd
- sparar graf i output/<ticker>_chart.png
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from swing.data import fetch  # noqa: E402
from swing.indicators import add_all  # noqa: E402
from swing.levels import key_levels  # noqa: E402
from swing.plot import plot_chart  # noqa: E402

ticker = sys.argv[1] if len(sys.argv) > 1 else "BOL.ST"

# Ojusterade priser = samma siffror som i Avanza/Nordnet
df = add_all(fetch(ticker, adjusted=False))
last = df.iloc[-1]
print(f"{ticker}: {len(df)} dagar, {df.index[0].date()} – {df.index[-1].date()}\n")

print(f"Senaste stängning {df.index[-1].date()}: {last.Close:.2f} kr")
print(f"  MA50  {last.MA50:8.2f}   ({'över' if last.Close > last.MA50 else 'under'})")
print(f"  MA200 {last.MA200:8.2f}   ({'över' if last.Close > last.MA200 else 'under'})")
print(f"  RSI14 {last.RSI14:8.1f}")
print(f"  MACD  {last.MACD:8.2f}   signal {last.MACD_signal:.2f}  hist {last.MACD_hist:+.2f}")
print(f"  Volym {last.Volume:,.0f} = {last.VolRatio:.2f} x 20-dagarssnittet")
print(f"  ATR14 {last.ATR14:8.2f}   ({last.ATR14 / last.Close:.1%} av kursen per dag)\n")

levels = key_levels(df)
print("Viktigaste nivåerna (senaste ~3 åren, inom ±30 % från kursen):")
for lv in reversed(levels):
    kind = "MOTSTÅND" if lv.price > last.Close else "STÖD    "
    print(f"  {kind} {lv.price:8.2f} kr  ({lv.price / last.Close - 1:+6.1%})  "
          f"{lv.touches} vändningar, senast {lv.last_touch.date()}, poäng {lv.score:.2f}")

out = ROOT / "output" / f"{ticker.replace('.', '_')}_chart.png"
out.parent.mkdir(exist_ok=True)
plot_chart(df, levels, f"{ticker} – kurs, MA50/MA200 och stöd/motstånd", str(out))
print(f"\nGraf sparad: {out}")
