"""Fundamentala uppgifter och "varför står aktien här?" – från Yahoo Finance.

fetch_fundamentals(ticker) -> nyckeltal, analytiker, rapportdatum, utdelningar
why(...)                   -> aktien jämförd med OMXS30 och sin sektor
report_reactions(...)      -> hur kursen rörde sig vid tidigare rapporter
merge_report_history(...)  -> spara rapportdatum över tid (Yahoo ger bara nästa rapport)

Allt hämtas via yfinance, samma inofficiella källa som kurserna. Uppgifterna
kan saknas eller vara fel; funktionerna returnerar då None/tomt i stället för
att krascha, så att sidan alltid byggs.

OBS valuta: för bolag som redovisar i annan valuta än SEK (t.ex. AstraZeneca i USD,
EQT i EUR) blandar Yahoo ibland valutor i nyckeltalen. Framåtriktat P/E och P/B
visas därför bara när redovisningsvalutan är SEK.
"""
from __future__ import annotations

import json
import time
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import yfinance as yf

from .data import CACHE_DIR

SECTOR_SV = {
    "Basic Materials": "Råvaror", "Communication Services": "Telekom & media",
    "Consumer Cyclical": "Sällanköp", "Consumer Defensive": "Dagligvaror",
    "Energy": "Energi", "Financial Services": "Finans", "Healthcare": "Hälsovård",
    "Industrials": "Industri", "Real Estate": "Fastigheter", "Technology": "Teknik",
    "Utilities": "Kraftförsörjning",
}


def _ts_to_date(ts) -> date | None:
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).date() if ts else None
    except (TypeError, ValueError, OSError):
        return None


def _num(x) -> float | None:
    """Tal eller None (Yahoo ger ibland strängar, 'Infinity' eller None)."""
    try:
        x = float(x)
        return x if np.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def consensus_text(mean: float | None) -> str | None:
    """Yahoos snittbetyg 1 (stark köp) – 5 (sälj) i ord."""
    if mean is None:
        return None
    for limit, text in [(1.5, "Starkt köp"), (2.5, "Köp"), (3.5, "Behåll"), (4.5, "Sälj")]:
        if mean <= limit:
            return text
    return "Starkt sälj"


def fetch_fundamentals(ticker: str, use_cache: bool = True) -> dict:
    """Nyckeltal, analytiker, rapport- och utdelningsdatum för en aktie.

    Sparas i data/ en gång per dag (fundamentala uppgifter ändras sällan).
    Returnerar en tom dict om Yahoo inte svarar.
    """
    CACHE_DIR.mkdir(exist_ok=True)
    cache = CACHE_DIR / f"{ticker}_fund_{date.today():%Y%m%d}.json"
    if use_cache and cache.exists():
        return json.loads(cache.read_text())

    tk = yf.Ticker(ticker)
    info = {}
    for attempt in range(3):
        try:
            info = tk.info or {}
            break
        except Exception:                                   # noqa: BLE001
            time.sleep(2 * (attempt + 1))
    if not info:
        return {}

    same_ccy = info.get("financialCurrency") in (None, info.get("currency"))
    f = {
        "name": info.get("longName") or info.get("shortName"),
        "sector": SECTOR_SV.get(info.get("sector"), info.get("sector")),
        "industry": info.get("industry"),
        "website": info.get("website"),
        "summary": info.get("longBusinessSummary"),
        "market_cap": _num(info.get("marketCap")),
        "pe": _num(info.get("trailingPE")),
        "forward_pe": _num(info.get("forwardPE")) if same_ccy else None,
        "pb": _num(info.get("priceToBook")) if same_ccy else None,
        "dividend_yield": _num(info.get("dividendYield")),   # redan i procent, t.ex. 2.45
        "revenue_growth": _num(info.get("revenueGrowth")),   # senaste kvartalet mot året före
        "earnings_growth": _num(info.get("earningsGrowth")),
        "profit_margin": _num(info.get("profitMargins")),
        "analysts": int(info["numberOfAnalystOpinions"]) if info.get("numberOfAnalystOpinions") else None,
        "target_mean": _num(info.get("targetMeanPrice")),
        "target_low": _num(info.get("targetLowPrice")),
        "target_high": _num(info.get("targetHighPrice")),
        "rec_mean": _num(info.get("recommendationMean")),
        "financial_currency": info.get("financialCurrency"),
        "next_report": None, "ex_dividend": None,
        "dividends": [],
    }
    f["consensus"] = consensus_text(f["rec_mean"])

    # Rapportdatum: Yahoo anger nästa (eller senaste) rapport som tidsstämpel
    rep = _ts_to_date(info.get("earningsTimestamp"))
    if rep and rep >= date.today():
        f["next_report"] = rep.isoformat()
    exd = _ts_to_date(info.get("exDividendDate"))
    if exd:
        f["ex_dividend"] = exd.isoformat()

    # Utdelningar senaste ~3 åren (förklarar kursfall på x-dagen i grafen)
    try:
        dv = tk.dividends
        if dv is not None and len(dv):
            dv.index = pd.to_datetime(dv.index).tz_localize(None)
            dv = dv[dv.index >= pd.Timestamp.now() - pd.DateOffset(years=3)]
            f["dividends"] = [[d.date().isoformat(), float(v)] for d, v in dv.items()]
    except Exception:                                       # noqa: BLE001
        pass

    f["estimates"] = fetch_estimates(tk)
    cache.write_text(json.dumps(f, ensure_ascii=False))
    time.sleep(0.5)                       # var snäll mot Yahoo – för många anrop ger spärr
    return f


def _row(df, key: str = "0q") -> dict:
    """En rad ur Yahoos prognostabeller som dict, med None i stället för NaN/0."""
    if df is None or not len(df) or key not in df.index:
        return {}
    out = {}
    for k, v in df.loc[key].to_dict().items():
        if isinstance(v, str):
            out[k] = v
        else:
            v = _num(v)
            out[k] = None if v is None or (v == 0 and k not in ("upLast7days", "upLast30days",
                                                                 "downLast30days", "downLast7Days")) else v
    return out


def fetch_estimates(tk) -> dict:
    """Analytikernas förväntningar inför NÄSTA rapport ("0q" = kvartalet som rapporteras härnäst).

    eps       vinst per aktie: snitt, lägsta, högsta, antal analytiker, samma kvartal i fjol
    revenue   försäljning: samma uppgifter
    trend     vinstprognosen nu jämfört med 7/30/60/90 dagar sedan (höjs eller sänks den?)
    revisions antal analytiker som höjt/sänkt prognosen senaste 7/30 dagarna
    history   de senaste kvartalen: utfall mot prognos (slog bolaget förväntningarna?)
    Saknas uppgifterna (vanligt för mindre bolag) blir det tomma dicts.
    """
    est = {"eps": {}, "revenue": {}, "trend": {}, "revisions": {}, "history": []}
    for attempt in range(2):
        try:
            est["eps"] = _row(tk.earnings_estimate)
            est["revenue"] = _row(tk.revenue_estimate)
            est["trend"] = _row(tk.eps_trend)
            est["revisions"] = _row(tk.eps_revisions)
            h = tk.earnings_history
            if h is not None and len(h):
                est["history"] = [
                    {"quarter": pd.Timestamp(q).date().isoformat(), "actual": _num(r.get("epsActual")),
                     "estimate": _num(r.get("epsEstimate")), "surprise": _num(r.get("surprisePercent"))}
                    for q, r in h.iterrows()]
            break
        except Exception:                                   # noqa: BLE001
            time.sleep(3 * (attempt + 1))
    return est


# ---------------------------------------------------------------------------
# Varför står aktien här? Aktien mot börsen och sektorn.
# ---------------------------------------------------------------------------
WINDOWS = [("1 v", 5), ("1 mån", 21), ("3 mån", 63), ("6 mån", 126), ("1 år", 252)]


def returns(close: pd.Series) -> dict[str, float]:
    """Kursutveckling (utan utdelning) för perioderna i WINDOWS."""
    return {lab: close.iloc[-1] / close.iloc[-1 - d] - 1 if len(close) > d else np.nan
            for lab, d in WINDOWS}


def explain(r: float, market: float, sector: float | None, sector_name: str | None,
            period: str) -> str:
    """En mening om VAR rörelsen kommer ifrån: börsen, sektorn eller bolaget.

    Bolagsspecifikt = aktien minus sektorn (eller minus börsen om sektor saknas).
    """
    def p(x):
        return f"{x:+.1%}".replace(".", ",").replace("-", "−")

    if any(pd.isna(x) for x in (r, market)):
        return ""
    head = f"Senaste {period}: aktien {p(r)}, OMXS30 {p(market)}"
    if sector is not None and not pd.isna(sector):
        head += f", sektorn {sector_name.lower() if sector_name else ''} {p(sector)}".replace("  ", " ")
    head += ". "
    own = r - (sector if sector is not None and not pd.isna(sector) else market)
    sect = (sector - market) if sector is not None and not pd.isna(sector) else 0.0
    if abs(r - market) < 0.03:
        return head + "Aktien följer i stort sett börsen."
    if abs(sect) > abs(own):
        return head + (f"Rörelsen förklaras mest av sektorn ({p(sect)} mot börsen), "
                       "inte av bolaget självt.")
    return head + (f"Rörelsen är mest bolagsspecifik ({p(own)} mot sektorn) – "
                   "titta efter rapport, nyheter eller analytikerändringar.")


def report_reactions(df: pd.DataFrame, index_close: pd.Series, report_dates: list[str],
                     n: int = 6) -> list[dict]:
    """Kursrörelse runt tidigare rapporter: stängning dagen FÖRE till stängning dagen EFTER.

    Två dagar eftersom rapporten kan komma före öppning eller efter stängning.
    Jämförs med OMXS30 samma dagar, så att man ser bolagets egen reaktion.
    """
    out = []
    c = df["Close"]
    for d in sorted(report_dates)[-n:]:
        pos = c.index.searchsorted(pd.Timestamp(d))
        if pos < 1 or pos + 1 >= len(c):
            continue
        a, b = c.index[pos - 1], c.index[pos + 1]
        move = c.iloc[pos + 1] / c.iloc[pos - 1] - 1
        try:
            m = index_close.asof(b) / index_close.asof(a) - 1
        except Exception:                                   # noqa: BLE001
            m = np.nan
        out.append({"date": d, "move": move, "vs_index": move - m if not pd.isna(m) else np.nan})
    return list(reversed(out))


def merge_report_history(history: dict[str, list[str]], funds: dict[str, dict]) -> dict[str, list[str]]:
    """Lägg till varje akties kommande rapportdatum i historiken.

    Yahoo ger bara NÄSTA rapportdatum (tidigare datum finns bara på Yahoos webbsida,
    och den läser vi inte av). Därför sparas datumen varje kväll i rapporter.json på
    den publicerade sidan; när datumet passerat blir det en "tidigare rapport".
    Om bolaget flyttar sin rapport ersätts det gamla framtida datumet.
    """
    today = date.today().isoformat()
    out = {t: sorted(set(d)) for t, d in history.items()}
    for t, f in funds.items():
        nxt = f.get("next_report")
        if not nxt:
            continue
        past = [d for d in out.get(t, []) if d < today]
        out[t] = sorted(set(past + [nxt]))
    return out
