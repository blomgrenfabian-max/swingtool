"""Hämta dagsdata (OHLCV) och kontrollera kvaliteten.

Vi använder yfinance (gratis data från Yahoo Finance). Svenska aktier har
suffixet .ST, t.ex. BOL.ST (Boliden), INVE-B.ST (Investor B), VOLV-B.ST (Volvo B).

Två varianter av priser:
  * adjusted=False -> de priser som faktiskt handlades (som i Avanza/Nordnets graf).
                      Används för att visa nivåer "just nu".
  * adjusted=True  -> justerade för utdelningar och splittar. Används i backtest
                      så att köp-och-behåll får med utdelningen och jämförelsen blir rättvis.
"""
from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import yfinance as yf

CACHE_DIR = Path(__file__).resolve().parent.parent / "data"


def fetch(ticker: str, start: str = "2000-01-01", adjusted: bool = False,
          use_cache: bool = True, drop_today: bool = True, clean: bool = True) -> pd.DataFrame:
    """Hämta dagsdata och returnera en DataFrame med kolumnerna Open, High, Low, Close, Volume.

    use_cache:  sparar en CSV i data/ så att vi inte laddar ner samma sak varje gång.
                Cachen gäller bara samma dag (filnamnet innehåller datumet), och en
                cache från börstid används inte efter 18:00.
    clean:      ta bort skräprader (se clean_data). Sätt False för att se rådatan.
    drop_today: tar bort dagens rad om börsen fortfarande är öppen – annars
                räknar vi på en halvfärdig dag (Yahoo levererar löpande kurs).
    """
    CACHE_DIR.mkdir(exist_ok=True)
    today = pd.Timestamp.now(tz="Europe/Stockholm")
    kind = "adj" if adjusted else "raw"
    cache_file = CACHE_DIR / f"{ticker}_{kind}_{today:%Y%m%d}.csv"

    # En cache som skrevs medan börsen var öppen innehåller en halvfärdig dag:
    # använd den bara om den skrevs efter 18:00 eller om klockan fortfarande är före 18.
    cache_ok = False
    if use_cache and cache_file.exists():
        written = pd.Timestamp(cache_file.stat().st_mtime, unit="s", tz="UTC").tz_convert(today.tz)
        cache_ok = today.hour < 18 or written.hour >= 18
    if cache_ok:
        df = pd.read_csv(cache_file, index_col=0, parse_dates=True)
    else:
        for attempt in range(3):             # Yahoo svarar ibland "för många anrop": försök igen
            df = yf.download(ticker, start=start, auto_adjust=adjusted, progress=False,
                             multi_level_index=False, actions=False)
            if not df.empty:
                break
            time.sleep(3 * (attempt + 1))
        if df.empty:
            raise RuntimeError(f"Ingen data för {ticker} – fel ticker eller nätverksproblem?")
        df = df[["Open", "High", "Low", "Close", "Volume"]]
        df.index = pd.to_datetime(df.index).tz_localize(None)
        df.to_csv(cache_file)

    # Stockholmsbörsen stänger 17:30. Före ca 18:00 är dagens rad inte slutgiltig.
    if drop_today and len(df) and df.index[-1].date() == today.date() and today.hour < 18:
        df = df.iloc[:-1]
    return clean_data(df) if clean else df


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """Rensa bort rader som inte är riktiga handelsdagar.

    Yahoo har ibland rader på helgdagar (t.ex. juldagen) med volym 0 där priset
    bara är kopierat från dagen innan. De skulle förvränga volymsnitt och pivoter.

    En rad tas bort om dagen inte är en handelsdag, ELLER om volymen är 0 och
    stängningen är exakt densamma som dagen innan (kopierad kurs).
    OBS: index (t.ex. ^OMX) och vissa fonder har alltid volym 0 hos Yahoo, så
    volym 0 ensamt räcker inte som skäl att ta bort en rad.
    """
    import exchange_calendars as xc

    cal = xc.get_calendar("XSTO", start=min(df.index[0], pd.Timestamp("2000-01-01")))
    sessions = cal.sessions_in_range(df.index[0], df.index[-1]).tz_localize(None)
    stale = (df["Volume"] == 0) & (df["Close"] == df["Close"].shift())
    # Yahoo levererar ibland dagens rad med tom stängningskurs (NaN) en stund
    # efter stängning. En sådan rad förstör nivåer och indikatorer – ta bort den.
    incomplete = df[["Open", "High", "Low", "Close"]].isna().any(axis=1)
    keep = df.index.isin(sessions) & ~stale & ~incomplete
    return drop_before_bad_jumps(df[keep])


def drop_before_bad_jumps(df: pd.DataFrame, up: float = 2.0, down: float = 0.4) -> pd.DataFrame:
    """Klipp bort historik före orimliga hopp (sannolikt datafel / ojusterad split).

    Om stängningen någon dag är mer än `up` gånger (eller mindre än `down` gånger)
    gårdagens, behålls bara datan från och med den dagen.
    Exempel: HPOL-B.ST har fel data före juni 2008 (hopp x3 och /18).
    """
    ratio = df["Close"] / df["Close"].shift()
    bad = ratio[(ratio > up) | (ratio < down)]
    if len(bad):
        df = df[df.index >= bad.index[-1]]
    return df


def quality_report(df: pd.DataFrame, ticker: str) -> dict:
    """Kontrollera datan mot Stockholmsbörsens riktiga handelskalender.

    Returnerar en dict med nyckeltal: saknade handelsdagar, extra dagar,
    dagar med noll volym, tomma värden, orimliga staplar och stora hopp.
    """
    import exchange_calendars as xc

    start, end = df.index[0], df.index[-1]
    # Kalendern måste få ett startdatum, annars börjar den bara 20 år bakåt.
    cal = xc.get_calendar("XSTO", start=min(start, pd.Timestamp("2000-01-01")))
    sessions = cal.sessions_in_range(start, end).tz_localize(None)

    missing = sessions.difference(df.index)        # börsen var öppen men vi saknar rad
    extra = df.index.difference(sessions)          # rad på en dag börsen var stängd
    daily_ret = df["Close"].pct_change()
    big_moves = daily_ret[daily_ret.abs() > 0.15]  # >15 % på en dag: kan vara split-fel

    bad_bars = df[(df["High"] < df[["Open", "Close"]].max(axis=1)) |
                  (df["Low"] > df[["Open", "Close"]].min(axis=1))]

    return {
        "ticker": ticker,
        "första dag": start.date(),
        "sista dag": end.date(),
        "antal rader": len(df),
        "handelsdagar enligt kalender": len(sessions),
        "saknade dagar": len(missing),
        "saknade dagar (senaste 5 år)": int((missing > end - pd.DateOffset(years=5)).sum()),
        "exempel saknade": [d.date() for d in missing[-5:]],
        "extra dagar (börsen stängd)": len(extra),
        "dagar med volym 0": int((df["Volume"] == 0).sum()),
        "tomma värden (NaN)": int(df.isna().any(axis=1).sum()),
        "orimliga staplar (High<Close etc)": len(bad_bars),
        "dagsrörelser > 15 %": [(d.date(), f"{r:+.1%}") for d, r in big_moves.items()],
    }
