"""Steg 1: Hur bra är yfinance för svenska aktier?

Kör:  python scripts/check_data.py
Hämtar några tickers och jämför mot Stockholmsbörsens handelskalender.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from swing.data import fetch, quality_report  # noqa: E402

TICKERS = ["BOL.ST", "INVE-B.ST", "VOLV-B.ST", "ERIC-B.ST", "HM-B.ST", "SINCH.ST"]

for t in TICKERS:
    try:
        df = fetch(t, adjusted=False, clean=False)  # rådata, okontrollerad
    except Exception as e:  # visa felet men fortsätt med nästa
        print(f"{t}: FEL {e}")
        continue
    print("-" * 60)
    for k, v in quality_report(df, t).items():
        print(f"  {k:36s} {v}")
