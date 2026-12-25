"""Bygg webbsidan (statisk HTML) med teknisk översikt.

Kör:  python scripts/build_site.py      -> skriver mappen site/
Öppna site/index.html i webbläsaren för att titta lokalt.

Sidor:
  index.html          översikt: bevakningslistan, dagens händelser, tabell över alla aktier
  aktie/<namn>.html   en sida per aktie: interaktiv graf, nivåer, indikatorer, händelselogg
  om.html             hur allt räknas + vad backtesterna visade

På GitHub byggs sidan automatiskt varje vardagskväll (.github/workflows/kvallsrapport.yml)
och publiceras med GitHub Pages.
"""
import html
import json
import shutil
import sys
import os
import tomllib
import warnings
from datetime import date as _date
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from swing.analysis import analyse, kr, pct, relative_strength  # noqa: E402
from swing.data import fetch  # noqa: E402
from swing.fundamentals import (WINDOWS, explain, fetch_fundamentals,  # noqa: E402
                                merge_report_history, report_reactions, returns)
from swing.report_guide import GENERAL, watch_points  # noqa: E402
from swing.universe import get, name  # noqa: E402

warnings.filterwarnings("ignore")
SITE = ROOT / "site"
TODAY = _date.today()
e = html.escape

CSS = """
:root { --bg:#f6f7f9; --card:#fff; --text:#1d2330; --muted:#6b7280; --line:#e5e7eb;
        --up:#15803d; --down:#b91c1c; --info:#1d4ed8; --accent:#0f172a; }
* { box-sizing: border-box; }
body { margin:0; font-family: system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
       background:var(--bg); color:var(--text); font-size:15px; line-height:1.45; }
header { background:var(--accent); color:#fff; padding:14px 20px; }
header a { color:#fff; text-decoration:none; }
header .sub { color:#cbd5e1; font-size:13px; }
nav a { color:#cbd5e1; margin-right:16px; font-size:14px; }
main { max-width:1200px; margin:0 auto; padding:16px; }
h1 { font-size:22px; margin:0; } h2 { font-size:18px; margin:24px 0 10px; }
.grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(260px,1fr)); gap:12px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px 14px; }
.card a.title { font-weight:600; color:var(--text); text-decoration:none; font-size:16px; }
.card .price { font-size:20px; font-weight:600; }
.muted { color:var(--muted); font-size:13px; }
.up { color:var(--up); } .down { color:var(--down); }
.badge { display:inline-block; padding:1px 8px; border-radius:999px; font-size:12px;
         margin:2px 4px 2px 0; border:1px solid; }
.badge.up { border-color:var(--up); } .badge.down { border-color:var(--down); }
.badge.info { color:var(--info); border-color:var(--info); }
.facts { display:grid; grid-template-columns:repeat(auto-fill,minmax(160px,1fr)); gap:8px; }
.cols { display:grid; grid-template-columns:3fr 2fr; gap:20px; align-items:start; }
@media (max-width:900px) { .cols { grid-template-columns:1fr; } }
h2 .price { margin-left:12px; } details summary { cursor:pointer; color:var(--muted, #64748b); }
.facts div { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:8px 10px; }
.facts b { display:block; font-size:16px; white-space:nowrap; }
table { width:100%; border-collapse:collapse; background:var(--card); font-size:14px; }
th, td { padding:6px 8px; border-bottom:1px solid var(--line); text-align:right; white-space:nowrap; }
th:first-child, td:first-child { text-align:left; }
th { cursor:pointer; background:#eef1f5; position:sticky; top:0; user-select:none; }
.tablewrap { overflow-x:auto; max-height:75vh; border:1px solid var(--line); border-radius:8px; }
input[type=search] { padding:8px 10px; width:100%; max-width:320px; border:1px solid var(--line);
                     border-radius:8px; margin-bottom:8px; font-size:15px; }
.note { background:#fff7ed; border:1px solid #fed7aa; border-radius:8px; padding:10px 12px; font-size:14px; }
footer { color:var(--muted); font-size:13px; padding:24px 16px; max-width:1200px; margin:0 auto; }
ul.log { list-style:none; padding:0; margin:0; } ul.log li { padding:4px 0; border-bottom:1px solid var(--line); }
ul.log li:last-child { border-bottom:none; }
.badge.warn { color:#b45309; border-color:#f59e0b; background:#fffbeb; font-weight:600; }
td.warn { color:#b45309; font-weight:600; }
.card h3 { font-size:15px; margin:4px 0 8px; } .card h3 ~ h3 { margin-top:16px; }
.card p { margin:6px 0; }
.cols > div > .card { height:100%; }
.cols { margin-top:16px; } .cols.top { margin-top:0; } .cols h2 { margin-top:8px; }
table.mini, table.kv { font-size:13px; background:transparent; margin:8px 0; }
table.mini th { background:#f1f5f9; cursor:default; position:static; }
table.mini td, table.mini th { padding:4px 6px; }
table.kv td { white-space:normal; text-align:left; padding:5px 6px; vertical-align:top; }
table.kv td:first-child { width:42%; }
.pills { display:flex; flex-wrap:wrap; gap:6px; }
a.pill { display:inline-block; padding:4px 10px; border:1px solid var(--line); border-radius:999px;
         text-decoration:none; color:var(--info); font-size:13px; background:#f8fafc; }
a.pill:hover { background:#eef2ff; border-color:#c7d2fe; }
.card.report { border-left:4px solid #7c3aed; margin-top:16px; }
.card.report.soon { border-left-color:#f59e0b; background:#fffdf7; }
ul.bullets { margin:4px 0 8px; padding-left:20px; } ul.bullets li { margin:2px 0; }
svg.spark { width:100%; height:40px; display:block; margin:6px 0 4px; }
.facts.market { grid-template-columns:repeat(5,1fr); }
@media (max-width:700px) { .facts.market { grid-template-columns:repeat(2,1fr); } }
.facts.market span { display:block; }
"""

SORT_JS = """
function sortTable(th) {
  const table = th.closest('table'), idx = [...th.parentNode.children].indexOf(th);
  const rows = [...table.tBodies[0].rows], asc = th.dataset.asc !== '1';
  const val = r => { const c = r.children[idx]; const v = c.dataset.v;
                     return v !== undefined ? parseFloat(v) : c.textContent.toLowerCase(); };
  rows.sort((a, b) => { const x = val(a), y = val(b);
    if (typeof x === 'number' && typeof y === 'number') {
      if (isNaN(x)) return 1; if (isNaN(y)) return -1; return asc ? x - y : y - x; }
    return asc ? String(x).localeCompare(y, 'sv') : String(y).localeCompare(x, 'sv'); });
  [...table.querySelectorAll('th')].forEach(h => h.dataset.asc = '');
  th.dataset.asc = asc ? '1' : '0';
  rows.forEach(r => table.tBodies[0].appendChild(r));
}
function filterTable(input) {
  const q = input.value.toLowerCase();
  document.querySelectorAll('#alla tbody tr').forEach(r =>
    r.style.display = r.textContent.toLowerCase().includes(q) ? '' : 'none');
}
"""


def dec2(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def dec1(x: float) -> str:
    """En decimal med komma: 1.25 -> '1,3'."""
    return f"{x:.1f}".replace(".", ",")


def slug(ticker: str) -> str:
    return ticker.replace(".ST", "").lower()


def page(title: str, body: str, depth: int = 0, date: str = "") -> str:
    """Gemensam HTML-ram för alla sidor."""
    up = "../" * depth
    return f"""<!DOCTYPE html>
<html lang="sv"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{e(title)}</title><style>{CSS}</style></head>
<body><header><h1><a href="{up}index.html">Swingtool</a></h1>
<div class="sub">Teknisk översikt, Stockholmsbörsen{(' · stängning ' + e(date)) if date else ''}</div>
<nav><a href="{up}index.html">Översikt</a><a href="{up}om.html">Hur det fungerar</a></nav></header>
<main>{body}</main>
<footer>Automatiskt genererad från gratisdata (Yahoo Finance), kan innehålla fel och fördröjningar.
Analysstöd, inte köp- eller säljråd. Ingen koppling till något mäklarkonto.</footer>
<script>{SORT_JS}</script></body></html>"""


KIND_CSS = {"upp": "up", "ned": "down", "info": "info"}   # händelsens riktning -> färg


def badges(events) -> str:
    return "".join(f'<span class="badge {KIND_CSS[k]}">{e(t)}</span>' for k, t in events) or \
        '<span class="muted">Inga händelser</span>'


def trend_text(r) -> tuple[str, str]:
    above50, above200 = r["close"] > r["ma50"], r["close"] > r["ma200"]
    if above50 and above200:
        return "Upptrend", "up"
    if not above50 and not above200:
        return "Nedtrend", "down"
    return "Blandad", ""


def chart(r) -> str:
    """Interaktiv graf: candlesticks + MA + nivåer, volym, RSI."""
    df = r["df"].iloc[-504:]                     # ~2 år
    up_c, down_c = "#16a34a", "#dc2626"
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.025,
                        row_heights=[0.68, 0.13, 0.19])
    # Fyllda staplar i samma färg som kanten blir tydligare än Plotlys halvgenomskinliga standard
    fig.add_trace(go.Candlestick(x=df.index, open=df.Open, high=df.High, low=df.Low,
                                 close=df.Close, name="Kurs",
                                 increasing=dict(line=dict(color=up_c, width=1), fillcolor=up_c),
                                 decreasing=dict(line=dict(color=down_c, width=1), fillcolor=down_c)),
                  row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df.MA50, name="MA50", line=dict(color="#2563eb", width=1.6)),
                  row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df.MA200, name="MA200", line=dict(color="#f59e0b", width=1.6)),
                  row=1, col=1)

    def level(price, text, color, dash):
        """Horisontell linje + etikett i högermarginalen (täcker inte staplarna)."""
        fig.add_hline(y=price, line_color=color, line_dash=dash, line_width=1.2, opacity=0.85,
                      row=1, col=1)
        fig.add_annotation(xref="paper", yref="y", x=1.0, y=price, xanchor="left", showarrow=False,
                           text=text, font=dict(size=11, color=color), bgcolor="white",
                           bordercolor=color, borderwidth=1, borderpad=2)

    for lv in r["key_levels"]:
        color = "#15803d" if lv.price < r["close"] else "#b91c1c"
        level(lv.price, f"{kr(lv.price)} ({lv.touches}x)", color, "dash")
    # Grafen visar de starkaste nivåerna. Närmaste stöd/motstånd (som visas i
    # rutorna) kan vara en svagare nivå – rita då ut den också.
    drawn = [lv.price for lv in r["key_levels"]]
    for price in (r["support"], r["resistance"]):
        if price and not any(abs(price / p - 1) < 0.002 for p in drawn):
            color = "#15803d" if price < r["close"] else "#b91c1c"
            level(price, f"{kr(price)} (närmast)", color, "dot")
    # Senaste kurs som en mörk etikett, som i en handelsapp
    # (innanför grafens högerkant, så den inte krockar med nivåetiketterna i marginalen)
    fig.add_annotation(xref="paper", yref="y", x=1.0, y=r["close"], xanchor="right", showarrow=False,
                       text=f"<b>{kr(r['close'])}</b>", font=dict(size=11, color="white"),
                       bgcolor="#0f172a", borderpad=3)

    # Rapporter (R) och utdelningar (U) som lodräta linjer – förklarar många kursgap
    marks = [(d, "R", "#7c3aed") for d in r.get("past_reports", [])]
    marks += [(d, "U", "#0891b2") for d, _ in r.get("fund", {}).get("dividends", [])]
    for d, label, color in marks:
        ts = pd.Timestamp(d)
        if not (df.index[0] <= ts <= df.index[-1]):
            continue
        fig.add_vline(x=ts, line_color=color, line_dash="dot", line_width=1, opacity=0.7,
                      row=1, col=1)
        fig.add_annotation(x=ts, yref="y domain", y=1.0, text=label, showarrow=False,
                           font=dict(size=10, color="white"), bgcolor=color, borderpad=2,
                           yanchor="bottom", row=1, col=1)

    colors = [up_c if c >= o else down_c for o, c in zip(df.Open, df.Close)]
    fig.add_trace(go.Bar(x=df.index, y=df.Volume, name="Volym", marker_color=colors, opacity=0.5,
                         showlegend=False), row=2, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df.VolMA20, name="Volym snitt 20d",
                             line=dict(color="#64748b", width=1.2), showlegend=False), row=2, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df.RSI14, name="RSI14", line=dict(color="#7c3aed", width=1.4),
                             showlegend=False), row=3, col=1)
    fig.add_hrect(y0=30, y1=70, fillcolor="#7c3aed", opacity=0.05, line_width=0, row=3, col=1)
    for y in (30, 70):
        fig.add_hline(y=y, line_color="#9ca3af", line_dash="dot", line_width=1, row=3, col=1)

    # Hoppa över helger OCH helgdagar (vardagar utan handel) så att det inte blir luckor
    all_days = pd.bdate_range(df.index[0], df.index[-1])
    holidays = [d.strftime("%Y-%m-%d") for d in all_days.difference(df.index)]
    start = df.index[-63] if len(df) > 63 else df.index[0]      # visa 3 mån från början
    fig.update_layout(
        height=820, margin=dict(l=10, r=120, t=40, b=10), separators=", ",
        hovermode="x unified", template="plotly_white", bargap=0.1,
        showlegend=True, legend=dict(orientation="h", x=1, xanchor="right", y=1.06, font=dict(size=11)),
        xaxis=dict(rangeslider=dict(visible=False),
                   rangeselector=dict(y=1.06, x=0, buttons=[
                       dict(count=1, label="1 mån", step="month", stepmode="backward"),
                       dict(count=3, label="3 mån", step="month", stepmode="backward"),
                       dict(count=6, label="6 mån", step="month", stepmode="backward"),
                       dict(count=1, label="1 år", step="year", stepmode="backward"),
                       dict(step="all", label="2 år")])),
    )
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"]), dict(values=holidays)],
                     range=[start - pd.Timedelta(days=1), df.index[-1] + pd.Timedelta(days=2)],
                     showspikes=True, spikemode="across", spikethickness=1, spikecolor="#94a3b8",
                     spikedash="dot", gridcolor="#f1f5f9", hoverformat="%-d %b %Y")
    fig.update_yaxes(gridcolor="#f1f5f9", showspikes=True, spikethickness=1, spikecolor="#94a3b8",
                     spikedash="dot")
    fig.update_yaxes(title_text="SEK", row=1, col=1)
    fig.update_yaxes(title_text="Volym", row=2, col=1)
    fig.update_yaxes(title_text="RSI", range=[0, 100], tickvals=[30, 50, 70], row=3, col=1)
    # Startläge: kursaxeln anpassad efter de visade 3 månaderna,
    # och utökad så att närmaste stöd och motstånd alltid syns.
    near = [x for x in (r["support"], r["resistance"]) if x]
    vis = df.loc[start:]
    lo, hi = min([vis.Low.min()] + near), max([vis.High.max()] + near)
    pad = (hi - lo) * 0.06
    fig.update_yaxes(range=[lo - pad, hi + pad], row=1, col=1)
    js = FIT_Y_JS.replace("NEAR_LEVELS", json.dumps([round(float(x), 2) for x in near]))
    return fig.to_html(full_html=False, include_plotlyjs="cdn", post_script=js,
                       config={"displaylogo": False, "responsive": True, "locale": "sv"})


# När man väljer en annan period (knapparna eller zoom) skalas kursaxeln om efter
# högsta/lägsta kurs i den synliga perioden (plus närmaste stöd/motstånd).
# Plotly gör inte det av sig självt.
FIT_Y_JS = """
var gd = document.getElementById('{plot_id}');
// Svenska månads- och dagnamn (Plotly har bara engelska inbyggt)
Plotly.register({moduleType: 'locale', name: 'sv', dictionary: {}, format: {
  days: ['söndag','måndag','tisdag','onsdag','torsdag','fredag','lördag'],
  shortDays: ['sön','mån','tis','ons','tor','fre','lör'],
  months: ['januari','februari','mars','april','maj','juni','juli','augusti',
           'september','oktober','november','december'],
  shortMonths: ['jan','feb','mar','apr','maj','jun','jul','aug','sep','okt','nov','dec'],
  date: '%Y-%m-%d', decimal: ',', thousands: ' '}});
Plotly.relayout(gd, {'xaxis.tickformat': '%-d %b', 'xaxis3.tickformat': '%-d %b'});
function fitY() {
  var xr = gd._fullLayout.xaxis.range, t = gd._fullData[0];
  var a = new Date(xr[0]), b = new Date(xr[1]), lo = Infinity, hi = -Infinity;
  NEAR_LEVELS.forEach(function (v) { lo = Math.min(lo, v); hi = Math.max(hi, v); });
  for (var i = 0; i < t.x.length; i++) {
    var d = new Date(t.x[i]);
    if (d >= a && d <= b) { lo = Math.min(lo, t.low[i]); hi = Math.max(hi, t.high[i]); }
  }
  if (lo < hi) { var p = (hi - lo) * 0.06; Plotly.relayout(gd, {'yaxis.range': [lo - p, hi + p]}); }
}
gd.on('plotly_relayout', function (ev) {
  var keys = Object.keys(ev);
  if (keys.some(function (k) { return k.indexOf('yaxis.range') === 0; })) return;
  if (keys.some(function (k) { return k.indexOf('xaxis') === 0; })) fitY();
});
"""


# ---------------------------------------------------------------------------
# Fundamentalt: "varför står aktien här?", nyckeltal, analytiker, rapporter, nyheter
# ---------------------------------------------------------------------------
MONTHS_SV = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]


def date_sv(d: str) -> str:
    """'2027-02-03' -> '3 feb 2027'."""
    t = pd.Timestamp(d)
    return f"{t.day} {MONTHS_SV[t.month - 1]} {t.year}"


def days_until(d: str | None) -> int | None:
    return (pd.Timestamp(d).date() - TODAY).days if d else None


def report_badge(f: dict, max_days: int = 14) -> str:
    """Varning när en rapport närmar sig – då kan kursen hoppa kraftigt."""
    n = days_until(f.get("next_report"))
    if n is None or n > max_days:
        return ""
    when = "idag" if n == 0 else "imorgon" if n == 1 else f"om {n} dagar"
    return (f'<span class="badge warn">Rapport {when} ({date_sv(f["next_report"])[:-5]})</span>')


def search_name(ticker: str) -> str:
    """Bolagsnamn att söka nyheter på: 'Atlas Copco A' -> 'Atlas Copco'."""
    n = name(ticker)
    return n[:-2] if n[-2:] in (" A", " B", " C") else n


def news_links(r) -> str:
    """Länkar som öppnar en sökning på bolaget. Inget hämtas automatiskt härifrån.

    DI-länken söker bara på di.se senaste månaden; är du inloggad på DI i
    webbläsaren kan du läsa artiklarna direkt.
    """
    q = search_name(r["ticker"])
    g = "https://www.google.com/search?tbs=qdr:m&q="
    links = [
        ("Dagens Industri", g + quote(f"site:di.se {q}")),
        ("Google Nyheter", f"https://news.google.com/search?q={quote(q)}&hl=sv&gl=SE&ceid=SE:sv"),
        ("Placera", g + quote(f"site:placera.se {q}")),
        ("Affärsvärlden", g + quote(f"site:affarsvarlden.se {q}")),
        ("Pressmeddelanden", g + quote(f"{q} pressmeddelande")),
    ]
    site_url = r["fund"].get("website")
    if site_url and site_url.startswith("http"):
        links.append(("Bolagets webbplats", site_url))
    return "".join(f'<a class="pill" href="{e(u)}" target="_blank" rel="noopener">{e(t)} ↗</a>'
                   for t, u in links)


def fmt_pct_signed(x) -> str:
    return "–" if x is None or pd.isna(x) else pct(x)


def why_card(r) -> str:
    """Aktien mot börsen och sektorn + rörelser vid tidigare rapporter."""
    w = r["why"]
    sector = r["fund"].get("sector")
    rows = []
    for lab, _ in WINDOWS:
        s, m, sec = w["stock"].get(lab), w["index"].get(lab), w["sector"].get(lab)
        own = s - (sec if sec is not None and not pd.isna(sec) else m) if not pd.isna(s) else np.nan
        cls = lambda x: "" if x is None or pd.isna(x) else ("up" if x >= 0 else "down")  # noqa: E731
        rows.append(f"<tr><td>{lab}</td><td class='{cls(s)}'>{fmt_pct_signed(s)}</td>"
                    f"<td class='{cls(m)}'>{fmt_pct_signed(m)}</td><td class='{cls(sec)}'>{fmt_pct_signed(sec)}</td>"
                    f"<td class='{cls(own)}'><b>{fmt_pct_signed(own)}</b></td></tr>")
    sector_head = f"Sektorn ({e(sector.lower())})" if sector else "Sektorn"
    table = (f"<table class='mini'><thead><tr><th>Period</th><th>Aktien</th><th>OMXS30</th>"
             f"<th>{sector_head}</th><th>Bolagets egen</th></tr></thead><tbody>{''.join(rows)}</tbody></table>")
    text = "".join(f"<p>{e(t)}</p>" for t in w["text"] if t)

    reac = r.get("reactions") or []
    if reac:
        avg = np.nanmean([abs(x["move"]) for x in reac])
        items = "".join(f"<li><span class='muted'>{date_sv(x['date'])}</span> "
                        f"<b class='{'up' if x['move'] >= 0 else 'down'}'>{pct(x['move'])}</b> "
                        f"<span class='muted'>({fmt_pct_signed(x['vs_index'])} mot börsen)</span></li>"
                        for x in reac)
        reac_html = (f"<h3>Tidigare rapporter</h3><p class='muted'>Kursrörelse dagen före till dagen efter. "
                     f"I snitt ±{abs(avg):.0%} – med X5-certifikat blir det ×5.</p><ul class='log'>{items}</ul>")
    else:
        reac_html = ("<p class='muted'>Rörelser vid tidigare rapporter visas här när sidan sparat "
                     "rapportdatum en tid (Yahoo ger bara nästa datum).</p>")
    return (f"<div class='card'><h3>Varför står aktien här?</h3>{text}{table}"
            f"<p class='muted'>\"Bolagets egen\" = aktien minus sektorn (utan utdelningar). "
            f"Stor egen rörelse betyder oftast rapport, nyhet eller ändrade förväntningar – läs vidare nedan.</p>"
            f"{reac_html}<h3>Läs vidare</h3><div class='pills'>{news_links(r)}</div></div>")


def fund_card(r) -> str:
    """Nyckeltal, analytiker och kalender från Yahoo."""
    f = r["fund"]
    if not f:
        return "<div class='card'><h3>Analytiker och nyckeltal</h3><p class='muted'>Inga uppgifter från Yahoo idag.</p></div>"

    def num1(x, suffix=""):
        return "–" if x is None else f"{x:.1f}{suffix}".replace(".", ",")

    rows = []
    if f.get("analysts"):
        cons = f" · snittbetyg <b>{e(f['consensus'])}</b>" if f.get("consensus") else ""
        rows.append(("Analytiker", f"{f['analysts']} st{cons}"))
    if f.get("target_mean"):
        up = f["target_mean"] / r["close"] - 1
        span = (f"<br><span class='muted'>spann {kr(f['target_low'])} – {kr(f['target_high'])}</span>"
                if f.get("target_low") and f.get("target_high") else "")
        rows.append(("Riktkurs (snitt)", f"{kr(f['target_mean'])} kr "
                     f"<b class='{'up' if up >= 0 else 'down'}'>({pct(up)})</b>{span}"))
    nr = f.get("next_report")
    if nr:
        n = days_until(nr)
        rows.append(("Nästa rapport", f"{date_sv(nr)} <span class='muted'>(om {n} dagar)</span>"))
    if f.get("ex_dividend"):
        lbl = "Nästa x-dag" if days_until(f["ex_dividend"]) >= 0 else "Senaste x-dag"
        rows.append((lbl, date_sv(f["ex_dividend"])))
    if f.get("market_cap"):
        rows.append(("Börsvärde", f"{f['market_cap'] / 1e9:,.0f} mdr kr".replace(",", " ")))
    pe = num1(f.get("pe"))
    if f.get("forward_pe"):
        pe += f" <span class='muted'>(framåt {num1(f['forward_pe'])})</span>"
    rows.append(("P/E", pe))
    rows.append(("Direktavkastning", num1(f.get("dividend_yield"), " %")))
    if f.get("revenue_growth") is not None:
        rows.append(("Försäljningstillväxt", f"{pct(f['revenue_growth'])} "
                     "<span class='muted'>(senaste kvartalet mot året före)</span>"))
    if f.get("profit_margin") is not None:
        rows.append(("Vinstmarginal", f"{f['profit_margin']:.0%}".replace(".", ",")))
    if f.get("sector"):
        ind = f" <span class='muted'>· {e(f['industry'])}</span>" if f.get("industry") else ""
        rows.append(("Sektor", f"{e(f['sector'])}{ind}"))
    note = ""
    if f.get("financial_currency") and f["financial_currency"] != "SEK":
        note = (f"<p class='muted'>Bolaget redovisar i {e(f['financial_currency'])}; "
                "vissa nyckeltal kan därför vara missvisande hos Yahoo.</p>")
    body = "".join(f"<tr><td class='muted'>{k}</td><td>{v}</td></tr>" for k, v in rows)
    summary = (f"<details><summary>Om bolaget (engelska, från Yahoo)</summary>"
               f"<p class='muted'>{e(f['summary'])}</p></details>") if f.get("summary") else ""
    return (f"<div class='card'><h3>Analytiker och nyckeltal</h3><table class='kv'>{body}</table>{note}"
            f"<p class='muted'>Riktkurser och betyg släpar ofta efter kursen och säger lite om de "
            f"närmaste veckorna. Rapportdagen betyder mer för en swingaffär: då kan kursen hoppa.</p>"
            f"{summary}</div>")


def money(x, ccy: str) -> str:
    """Belopp: stora tal i miljarder/miljoner, valuta efteråt."""
    if x is None:
        return "–"
    unit = "kr" if ccy == "SEK" else ccy
    if abs(x) >= 1e9:
        return f"{x / 1e9:,.1f} mdr {unit}".replace(",", " ").replace(".", ",")
    if abs(x) >= 1e6:
        return f"{x / 1e6:,.0f} mn {unit}".replace(",", " ")
    return f"{x:,.2f} {unit}".replace(",", " ").replace(".", ",")


def report_card(r) -> str:
    """'Inför rapporten': förväntningar, hur de ändrats, historik och vad man ska titta efter."""
    f = r["fund"]
    est = f.get("estimates") or {}
    nr = f.get("next_report")
    n = days_until(nr)
    title = (f"Inför rapporten {date_sv(nr)} <span class='muted'>(om {n} dagar)</span>"
             if nr else "Inför nästa rapport <span class='muted'>(datum okänt)</span>")
    parts = []

    # 1) Förväntningar för kvartalet
    eps, rev = est.get("eps") or {}, est.get("revenue") or {}
    rows = []
    for label, d, prev_key in (("Vinst per aktie", eps, "yearAgoEps"), ("Försäljning", rev, "yearAgoRevenue")):
        if not d.get("avg"):
            continue
        ccy = d.get("currency") or "SEK"
        span = f"{money(d.get('low'), ccy)} – {money(d.get('high'), ccy)}" if d.get("low") and d.get("high") else "–"
        g = d.get("growth")
        rows.append(f"<tr><td>{label}</td><td><b>{money(d['avg'], ccy)}</b></td><td>{span}</td>"
                    f"<td>{money(d.get(prev_key), ccy)}</td>"
                    f"<td class='{'' if g is None else 'up' if g >= 0 else 'down'}'>{fmt_pct_signed(g)}</td>"
                    f"<td>{int(d['numberOfAnalysts']) if d.get('numberOfAnalysts') else '–'}</td></tr>")
    if rows:
        parts.append("<h3>Vad analytikerna väntar sig för kvartalet</h3>"
                     "<table class='mini'><thead><tr><th>Snitt för</th><th>Väntat</th><th>Spann</th>"
                     "<th>Samma kvartal i fjol</th><th>Förändring</th><th>Analytiker</th></tr></thead>"
                     f"<tbody>{''.join(rows)}</tbody></table>")
        notes = []
        if eps.get("avg") and eps.get("low") and eps.get("high"):
            width = (eps["high"] - eps["low"]) / abs(eps["avg"])
            if width > 0.4:
                notes.append(f"Stort spann mellan analytikerna (±{width / 2:.0%}) – osäkert läge, "
                             "rapporten kan ge en stor kursrörelse åt något håll.")
        tr, rv = est.get("trend") or {}, est.get("revisions") or {}
        if tr.get("current") and tr.get("90daysAgo"):
            ch = tr["current"] / tr["90daysAgo"] - 1
            word = "höjts" if ch > 0.03 else "sänkts" if ch < -0.03 else "legat i stort sett still"
            ups = int((rv.get("upLast30days") or 0))
            downs = int((rv.get("downLast30days") or 0))
            notes.append(f"Vinstprognosen har {word} senaste 90 dagarna ({pct(ch)}). "
                         f"Senaste 30 dagarna: {ups} höjningar, {downs} sänkningar." +
                         (" Sänkta förväntningar gör ribban lägre." if ch < -0.03 else
                          " Höjda förväntningar gör ribban högre." if ch > 0.03 else ""))
        parts.append("".join(f"<p>{e(x)}</p>" for x in notes))
    else:
        parts.append("<p class='muted'>Yahoo har inga kvartalsprognoser för bolaget. "
                     "DI:s förhandsartikel brukar ha analytikernas förväntningar (länk nedan).</p>")

    # 2) Tidigare utfall mot prognos
    hist = [h for h in est.get("history") or [] if h.get("actual") is not None and h.get("estimate")]
    if hist:
        beats = sum(h["actual"] > h["estimate"] for h in hist)
        items = "".join(
            f"<tr><td>{h['quarter'][:7]}</td><td>{dec2(h['actual'])}</td><td>{dec2(h['estimate'])}</td>"
            f"<td class='{'up' if h['actual'] >= h['estimate'] else 'down'}'>"
            f"{fmt_pct_signed(h['actual'] / h['estimate'] - 1)}</td></tr>" for h in reversed(hist))
        parts.append(f"<h3>Tidigare kvartal: utfall mot prognos</h3><p>Vinsten slog prognosen {beats} av "
                     f"{len(hist)} gånger.</p><table class='mini'><thead><tr><th>Kvartal</th><th>Vinst/aktie</th>"
                     f"<th>Prognos</th><th>Avvikelse</th></tr></thead><tbody>{items}</tbody></table>")

    # 3) Läget inför: har aktien redan rört sig mycket?
    w = r["why"]
    base = w["sector"]["1 mån"] if w["sector"]["1 mån"] is not None else w["index"]["1 mån"]
    own1 = w["stock"]["1 mån"] - base if not pd.isna(w["stock"]["1 mån"]) else None
    if own1 is not None and abs(own1) > 0.05:
        txt = ("stigit" if own1 > 0 else "fallit") + f" {abs(own1):.0%} mer än sektorn senaste månaden"
        parts.append(f"<p>Aktien har {txt}. "
                     + ("En del goda nyheter kan redan vara inprisade." if own1 > 0
                        else "En del dåliga nyheter kan redan vara inprisade.") + "</p>")

    # 4) Vad man ska titta efter
    points, source = watch_points(r["ticker"], f.get("sector"))
    src = {"bolag": "för bolaget", "sektor": f"för sektorn {(f.get('sector') or '').lower()}",
           "allmänt": ""}[source]
    li = "".join(f"<li>{e(p)}</li>" for p in points + GENERAL)
    q = search_name(r["ticker"])
    di = "https://www.google.com/search?tbs=qdr:m&q=" + quote(f"site:di.se {q} inför rapport")
    parts.append(f"<h3>Att titta efter {src}</h3><ul class='bullets'>{li}</ul>"
                 f"<div class='pills'><a class='pill' href='{e(di)}' target='_blank' rel='noopener'>"
                 f"DI: inför rapporten ↗</a></div>"
                 "<p class='muted'>Med certifikat: en rapport kan ge ett gap förbi din stopp. "
                 "Överväg mindre storlek eller att inte ligga med hävstång över rapportdagen.</p>")

    soon = n is not None and 0 <= n <= 14
    return (f"<div class='card report{' soon' if soon else ''}' id='rapport'><h3>{title}</h3>"
            f"{''.join(parts)}</div>")


def sparkline(r, days: int = 63) -> str:
    """Liten kursgraf (SVG) för korten på startsidan, senaste ~3 månaderna."""
    c = r["df"]["Close"].iloc[-days:].to_numpy()
    if len(c) < 5:
        return ""
    w, h = 220, 40
    lo, hi = c.min(), c.max()
    ys = h - 2 - (c - lo) / (hi - lo or 1) * (h - 4)
    xs = np.linspace(1, w - 1, len(c))
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    color = "#15803d" if c[-1] >= c[0] else "#b91c1c"
    return (f'<svg class="spark" viewBox="0 0 {w} {h}" preserveAspectRatio="none">'
            f'<polyline fill="none" stroke="{color}" stroke-width="1.6" points="{pts}"/></svg>')


def market_panel(results, omx: pd.DataFrame) -> str:
    """Marknadsläget: OMXS30 och hur många aktier som är i upptrend (bredd)."""
    c = omx["Close"]
    ma50, ma200 = c.rolling(50).mean().iloc[-1], c.rolling(200).mean().iloc[-1]
    last, chg = c.iloc[-1], c.iloc[-1] / c.iloc[-2] - 1
    trend = ("Upptrend", "up") if last > ma50 and last > ma200 else \
        ("Nedtrend", "down") if last < ma50 and last < ma200 else ("Blandad", "")
    ret = returns(c)
    n = len(results)
    over50 = sum(r["close"] > r["ma50"] for r in results) / n
    over200 = sum(r["close"] > r["ma200"] for r in results) / n
    upday = sum(r["change"] > 0 for r in results) / n
    if over200 >= 0.6:
        mood = "Bred styrka: de flesta aktier är över sitt 200-dagarssnitt."
    elif over200 <= 0.4:
        mood = "Svag bredd: de flesta aktier är under sitt 200-dagarssnitt – motvind för köp."
    else:
        mood = "Splittrad marknad: ungefär hälften av aktierna är i upptrend."
    tiles = [
        ("OMXS30", f"{kr(last)}", f"<span class='{'up' if chg >= 0 else 'down'}'>{pct(chg)} idag</span>"),
        ("Trend OMXS30", f"<span class='{trend[1]}'>{trend[0]}</span>",
         f"1 mån {fmt_pct_signed(ret['1 mån'])} · 3 mån {fmt_pct_signed(ret['3 mån'])}"),
        ("Över MA50", f"{over50:.0%}", "av aktierna"),
        ("Över MA200", f"{over200:.0%}", "av aktierna"),
        ("Steg idag", f"{upday:.0%}", f"av {n} aktier"),
    ]
    t = "".join(f"<div><span class='muted'>{a}</span><b>{b}</b><span class='muted'>{c_}</span></div>"
                for a, b, c_ in tiles)
    return f"<div class='facts market'>{t}</div><p class='muted'>{mood}</p>"


def eps_txt(r) -> str:
    g = ((r["fund"].get("estimates") or {}).get("eps") or {}).get("growth")
    return f" · vinst väntas {pct(g)}" if g is not None else ""


def upcoming_reports(results, watchlist, days: int = 30, min_rows: int = 8) -> str:
    """Rapporter de närmaste `days` dagarna (minst `min_rows` st, även om de ligger längre fram)."""
    rows = []
    for r in results:
        d = r["fund"].get("next_report")
        n = days_until(d)
        if n is not None and n >= 0:
            star = " ★" if r["ticker"] in watchlist else ""
            rows.append((n, f'<li><span class="muted">{date_sv(d)[:-5]}</span> '
                            f'<a href="aktie/{slug(r["ticker"])}.html#rapport">{e(name(r["ticker"]))}</a>{star}'
                            f' <span class="muted">om {n} d{eps_txt(r)}</span></li>'))
    rows.sort(key=lambda x: x[0])
    keep = [x for n, x in rows if n <= days]
    if len(keep) < min_rows:
        keep = [x for _, x in rows[:min_rows]]
    return "".join(keep) or "<li class='muted'>Inga kända rapportdatum</li>"


def is_near(text: str) -> bool:
    """'Nära stöd/motstånd' är svagare än övriga händelser och visas bara på vissa ställen."""
    return text.startswith("Nära")


def stock_page(r, rs_row, n_rs: int) -> str:
    date = str(r["date"])
    trend, tcls = trend_text(r)
    sup = f"{kr(r['support'])} ({pct(r['support'] / r['close'] - 1)})" if r["support"] else "–"
    res = f"{kr(r['resistance'])} ({pct(r['resistance'] / r['close'] - 1)})" if r["resistance"] else "–"
    facts = [
        ("Stängning", f"{kr(r['close'])} kr", ""),
        ("Idag", pct(r["change"]), "up" if r["change"] >= 0 else "down"),
        ("Trend", f"{trend}", tcls),
        ("MA50 / MA200", f"{kr(r['ma50'])} / {kr(r['ma200'])}", ""),
        ("RSI14", f"{r['rsi']:.0f}", ""),
        ("MACD-histogram", f"{r['macd_hist']:+.2f}".replace(".", ","), "up" if r["macd_hist"] > 0 else "down"),
        ("Volym mot snitt", f"{dec1(r['volratio'])} x", ""),
        ("Dagsrörelse (ATR)", f"{r['atr_pct']:.1%}".replace(".", ","), ""),
        ("Närmaste stöd", sup, ""), ("Närmaste motstånd", res, ""),
        ("52 v högsta / lägsta", f"{kr(r['high52'])} / {kr(r['low52'])}", ""),
    ]
    if rs_row is not None:
        for m in (3, 6, 12):
            ret, rank = rs_row[f"{m}m"], rs_row[f"rang {m}m"]
            if pd.notna(ret) and pd.notna(rank):        # nyare bolag saknar lång historik
                facts.append((f"{m} mån (rang av {n_rs})", f"{pct(ret)} (#{int(rank)})",
                              "up" if ret >= 0 else "down"))
    facts_html = "".join(f'<div><span class="muted">{e(k)}</span><b class="{c}">{e(v)}</b></div>'
                         for k, v, c in facts)
    # Loggen visar bara riktiga händelser (inte "Nära ..."), de 10 senaste först
    # och resten bakom en "Visa fler"-knapp.
    li = [f'<li><span class="muted">{d}</span> <span class="badge {KIND_CSS[k]}">{e(t)}</span></li>'
          for d, k, t in r["log"] if not is_near(t)]
    log = "".join(li[:10]) or "<li class='muted'>Inga händelser senaste 30 handelsdagarna</li>"
    if len(li) > 10:
        log += (f'<li><details><summary>Visa {len(li) - 10} äldre</summary>'
                f'<ul class="log">{"".join(li[10:])}</ul></details></li>')
    nrep = days_until(r["fund"].get("next_report"))
    soon_report = nrep is not None and 0 <= nrep <= 30     # rapporten först på sidan när den närmar sig
    body = f"""<h2>{e(name(r['ticker']))} <span class="muted">{e(r['ticker'])}</span>
<span class="price">{kr(r['close'])} kr</span>
<span class="{'up' if r['change'] >= 0 else 'down'}">{pct(r['change'])}</span></h2>
<p>{report_badge(r['fund'])}{badges(r['events'])}</p>
<div class="card">{chart(r)}</div>
<p class="muted">Streckade linjer = automatiskt hittade stöd (grönt) och motstånd (rött);
siffran i parentes är hur många gånger kursen vänt där. R = rapport, U = utdelning (x-dag).
Se <a href="../om.html">hur det fungerar</a>.</p>
{report_card(r) if soon_report else ''}
<div class="cols"><div>{why_card(r)}</div><div>{fund_card(r)}</div></div>
{'' if soon_report else report_card(r)}
<div class="cols"><div><h2>Tekniska nyckeltal</h2><div class="facts">{facts_html}</div></div>
<div><h2>Händelser senaste 30 handelsdagarna</h2><div class="card"><ul class="log">{log}</ul></div></div></div>"""
    return page(f"{name(r['ticker'])} – Swingtool", body, depth=1, date=date)


def index_page(results, watchlist, rs, date, omx) -> str:
    by_t = {r["ticker"]: r for r in results}
    # Bevakningslistan som kort
    cards = []
    for t in watchlist:
        r = by_t.get(t)
        if not r:
            continue
        trend, tcls = trend_text(r)
        rank = (f"#{int(rs.loc[t, 'rang 12m'])}"
                if t in rs.index and pd.notna(rs.loc[t, "rang 12m"]) else "–")
        cards.append(f"""<div class="card"><a class="title" href="aktie/{slug(t)}.html">{e(name(t))}</a>
<span class="muted"> {e(t.replace('.ST', ''))}</span>
<div><span class="price">{kr(r['close'])}</span> <span class="{'up' if r['change'] >= 0 else 'down'}">{pct(r['change'])}</span></div>
<div class="muted"><span class="{tcls}">{trend}</span> · RSI {r['rsi']:.0f} · Vol {dec1(r['volratio'])}x · 1 år {rank}</div>
{sparkline(r)}
<div class="muted">Stöd {kr(r['support']) if r['support'] else '–'} · Motstånd {kr(r['resistance']) if r['resistance'] else '–'}</div>
<div>{report_badge(r['fund'])}{badges(r['events'])}</div></div>""")

    # Dagens händelser i övriga aktier
    # Bara riktiga händelser (brutna nivåer, MA-kors, RSI, hög volym). "Nära stöd/motstånd"
    # gäller nästan alla aktier varje dag – sortera på "Till stöd" i tabellen istället.
    others = [(r, [ev for ev in r["events"] if not is_near(ev[1])])
              for r in results if r["ticker"] not in watchlist]
    others = [(r, evs) for r, evs in others if evs]
    other_html = "".join(f'<li><a href="aktie/{slug(r["ticker"])}.html">{e(name(r["ticker"]))}</a> '
                         f'{kr(r["close"])} ({pct(r["change"])}) {badges(evs)}</li>'
                         for r, evs in others) or "<li class='muted'>Inga</li>"

    # Tabell över alla
    def num(v, fmt):
        return (f'<td data-v="{v:.6f}" class="{"up" if v >= 0 else "down"}">{fmt(v)}</td>'
                if pd.notna(v) else '<td data-v="NaN">–</td>')
    rows = []
    for r in results:
        t = r["ticker"]
        x = rs.loc[t] if t in rs.index else {}
        trend, tcls = trend_text(r)
        n_ev = sum(not is_near(t) for _, t in r["events"])     # riktiga händelser idag
        dsup = r["support"] / r["close"] - 1 if r["support"] else float("nan")
        dres = r["resistance"] / r["close"] - 1 if r["resistance"] else float("nan")
        f = r["fund"]
        target_up = f["target_mean"] / r["close"] - 1 if f.get("target_mean") else float("nan")
        nrep = days_until(f.get("next_report"))
        w = r["why"]
        base = w["sector"]["3 mån"] if w["sector"]["3 mån"] is not None else w["index"]["3 mån"]
        own3 = w["stock"]["3 mån"] - base if not pd.isna(w["stock"]["3 mån"]) else float("nan")
        rows.append(
            f'<tr><td><a href="aktie/{slug(t)}.html">{e(name(t))}</a>'
            f'{" ★" if t in watchlist else ""}</td>'
            f'<td data-v="{r["close"]}">{kr(r["close"])}</td>' + num(r["change"], pct)
            + "".join(num(x.get(f"{m}m", float("nan")), pct) for m in (1, 3, 6, 12))
            + f'<td class="{tcls}">{trend}</td><td data-v="{r["rsi"]:.2f}">{r["rsi"]:.0f}</td>'
            + f'<td data-v="{r["volratio"]:.3f}">{dec1(r["volratio"])}</td>'
            + num(dsup, pct) + num(dres, pct)
            + f'<td data-v="{n_ev}">{n_ev or ""}</td>'
            + num(own3, pct) + num(target_up, pct)
            + (f'<td data-v="{nrep}" class="{"warn" if nrep <= 7 else ""}">{nrep} d</td>'
               if nrep is not None and nrep >= 0 else '<td data-v="NaN">–</td>') + '</tr>')
    heads = ["Aktie", "Kurs", "Idag", "1 mån", "3 mån", "6 mån", "12 mån", "Trend", "RSI",
             "Vol x", "Till stöd", "Till motst.", "Händ.", "Egen 3 mån", "Riktkurs", "Rapport"]
    table = ('<div class="tablewrap"><table id="alla"><thead><tr>'
             + "".join(f'<th onclick="sortTable(this)">{h}</th>' for h in heads)
             + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")

    body = f"""<div class="cols top"><div><h2>Marknaden</h2>{market_panel(results, omx)}</div>
<div><h2>Kommande rapporter</h2><div class="card"><ul class="log">{upcoming_reports(results, watchlist)}</ul></div></div></div>
<h2>Bevakningslistan</h2><div class="grid">{''.join(cards)}</div>
<h2>Dagens händelser i övriga aktier ({len(others)})</h2>
<p class="muted">Brutna nivåer, korsade medelvärden, RSI och hög volym. Aktier nära en nivå hittar du
genom att sortera tabellen på "Till stöd" eller "Till motst.".</p><div class="card"><ul class="log">{other_html}</ul></div>
<h2>Alla aktier ({len(results)})</h2>
<input type="search" placeholder="Sök aktie ..." oninput="filterTable(this)">
<p class="muted">Klicka på en rubrik för att sortera. ★ = bevakningslistan. 1–12 mån inkl. utdelning.
"Egen 3 mån" = aktien minus sin sektor (bolagsspecifik rörelse). "Riktkurs" = analytikernas snitt mot kursen.
"Rapport" = dagar till nästa rapport.</p>
{table}
<div class="note">Analysstöd, inte köp- eller säljråd. Backtester 2013–2026 visade att tekniska köp/säljregler
på den här datan <b>inte</b> slog slumpen eller en indexfond efter kostnader – använd sidan som underlag och
väg in det fundamentala själv. <a href="om.html">Läs mer</a>.</div>"""
    return page("Swingtool – översikt", body, date=date)


ABOUT = """<h2>Hur sidan fungerar</h2>
<div class="card">
<p>Sidan byggs automatiskt varje vardagskväll efter börsens stängning, från dagsdata hos Yahoo Finance
(gratis och inofficiellt – kan innehålla fel). Kurserna är ojusterade, alltså samma som i din app.</p>
<h3>Indikatorer</h3>
<ul>
<li><b>MA50 / MA200</b> – snittet av stängningskursen senaste 50 / 200 dagarna.
 <i>Upptrend</i> = kursen över båda, <i>nedtrend</i> = under båda, annars <i>blandad</i>.</li>
<li><b>RSI14</b> – styrkan i senaste rörelserna, 0–100. Över 70 kallas ofta överköpt, under 30 översålt.</li>
<li><b>MACD-histogram</b> – positivt när den kortsiktiga trenden är starkare än den längre.</li>
<li><b>Volym mot snitt</b> – dagens volym delat med snittet senaste 20 dagarna. 2,0 = dubbelt så mycket.</li>
<li><b>ATR</b> – genomsnittlig dagsrörelse, ett mått på hur mycket aktien svänger.</li>
<li><b>Relativ styrka</b> – uppgång senaste 1/3/6/12 månaderna (inkl. utdelning) och rang bland alla aktier på sidan.</li>
</ul>
<h3>Stöd och motstånd</h3>
<p>Programmet letar upp lokala toppar och bottnar (högsta/lägsta kurs inom ±5 dagar) de senaste ~3 åren,
slår ihop dem som ligger inom 2 % från varandra till en nivå, och behåller nivåer där kursen vänt minst
två gånger. Nyare vändningar väger tyngre. I grafen visas de tre starkaste stöden och motstånden.</p>
<h3>Händelser</h3>
<ul>
<li><b>Bröt motstånd/stöd</b> – stängde förbi en nivå med minst 0,2 ATR marginal.</li>
<li><b>Nära stöd/motstånd</b> – stängde inom 0,5 ATR från en nivå.</li>
<li><b>Korsade MA50/MA200</b>, samt <b>golden/death cross</b> när MA50 korsar MA200.</li>
<li><b>RSI över 70 / under 30</b> och <b>hög volym</b> (minst 2 gånger snittet).</li>
</ul>
<h3>Varför står aktien här?</h3>
<p>Aktiens kursutveckling jämförs med OMXS30 och med medianen för de andra bolagen på sidan i samma
sektor (enligt Yahoo). <b>Bolagets egen</b> rörelse = aktien minus sektorn. Är den stor beror rörelsen
troligen på bolaget självt – rapport, nyhet, ändrade förväntningar – och då är det värt att läsa
nyheterna (länkarna till DI m.fl. öppnar en sökning på bolaget). Är den liten är det marknaden eller
branschen som styr. Utdelningar räknas inte här, så en x-dag kan ge ett skenbart fall.</p>
<h3>Analytiker, nyckeltal och rapporter</h3>
<p>Antal analytiker, riktkurs och snittbetyg, P/E, direktavkastning, tillväxt och rapportdatum kommer från
Yahoo Finance och kan vara ofullständiga. För bolag som redovisar i annan valuta (t.ex. AstraZeneca, EQT)
visas inte framåtblickande P/E, eftersom Yahoo blandar valutor. Riktkurser följer ofta efter kursen och
säger lite om de närmaste veckorna. <b>Rapportdagen</b> är viktigare för en swingaffär: då kan kursen hoppa
flera procent, och med hävstång (certifikat) mångdubbelt. Sidan varnar två veckor innan.
Yahoo ger bara nästa rapportdatum, så sidan sparar datumen varje kväll; med tiden visas tidigare
rapporter (R) i grafen och hur mycket aktien brukar röra sig på dem.</p>
<h3>Inför rapporten</h3>
<p>Analytikernas snittprognos för kvartalet som rapporteras härnäst (vinst per aktie och försäljning, från
Yahoo), spannet mellan lägsta och högsta prognos, samma kvartal förra året, hur prognosen ändrats de senaste
90 dagarna och hur utfallet stod sig mot prognosen tidigare kvartal. Punkterna under "Att titta efter" är
skriven text per bolag eller sektor (filen <code>swing/report_guide.py</code>) – allmänna nyckeltal som brukar
styra kursen, inte dagsaktuella förväntningar. DI:s förhandsartikel brukar ha analytikernas förväntningar
på de viktigaste raderna. Kursen reagerar på utfallet <i>mot förväntningarna</i> och på utsikterna, inte på
om kvartalet var bättre än förra året.</p>
<h3>Vad backtesterna visade</h3>
<p>Under arbetet testades många regler på ~95 svenska storbolag 2013–2026, med courtage, spread och
ärliga testmetoder (parametrar valda på tidigare år, jämförelse mot slumpvisa köp):
utbrott över motstånd, köp vid stöd, blankning vid nedbrott, släpande stop, starka nivåer,
marknadsfilter och relativ styrka. <b>Ingen regel gav en fördel som höll mot slumpen</b>, och
en indexfond var svår att slå. Därför visar sidan läget och händelserna – besluten är dina.</p>
</div>"""


def load_report_history() -> dict:
    """Tidigare sparade rapportdatum: från den publicerade sidan (på GitHub) eller lokalt."""
    url = os.environ.get("SITE_URL")
    if url:
        try:
            import requests
            resp = requests.get(url.rstrip("/") + "/rapporter.json", timeout=20)
            if resp.ok:
                return resp.json()
        except Exception as ex:                             # noqa: BLE001
            print(f"  kunde inte läsa tidigare rapporter.json: {ex}")
    local = SITE / "rapporter.json"
    return json.loads(local.read_text()) if local.exists() else {}


def main():
    cfg = tomllib.loads((ROOT / "config.toml").read_text())
    watchlist = cfg["watchlist"]
    tickers = list(dict.fromkeys(watchlist + get(cfg["rank_universe"])))
    print(f"Bygger sidan för {len(tickers)} aktier ...")
    results = []
    for n, t in enumerate(tickers, 1):
        try:
            r = analyse(t, cfg["alerts"])
        except Exception as ex:
            print(f"  hoppar över {t}: {ex}")
            continue
        try:
            r["fund"] = fetch_fundamentals(t)
        except Exception as ex:                             # noqa: BLE001
            print(f"  inga fundamentala uppgifter för {t}: {ex}")
            r["fund"] = {}
        results.append(r)
        print(f"  {n}/{len(tickers)} {t}     ", end="\r")
    print()

    n_fund = sum(bool(r["fund"]) for r in results)
    n_rep = sum(bool(r["fund"].get("next_report")) for r in results)
    print(f"Fundamentala uppgifter: {n_fund}/{len(results)} aktier, rapportdatum: {n_rep}")

    # Börsen (OMXS30) och sektorerna att jämföra med
    omx = fetch("^OMX", adjusted=False)
    omx_ret = returns(omx["Close"])
    for r in results:
        r["ret"] = returns(r["df"]["Close"])
    for r in results:
        sec = r["fund"].get("sector")
        peers = [p for p in results if p is not r and sec and p["fund"].get("sector") == sec]
        sec_ret = ({lab: float(np.nanmedian([p["ret"][lab] for p in peers])) for lab, _ in WINDOWS}
                   if len(peers) >= 3 else {lab: None for lab, _ in WINDOWS})
        r["why"] = {"stock": r["ret"], "index": omx_ret, "sector": sec_ret,
                    "text": [explain(r["ret"][lab], omx_ret[lab], sec_ret[lab], sec, lab)
                             for lab in ("1 mån", "3 mån")]}

    # Rapportdatum sparas över tid i rapporter.json på den publicerade sidan
    history = load_report_history()
    history = merge_report_history(history, {r["ticker"]: r["fund"] for r in results})
    print(f"Rapporthistorik: {sum(len(v) for v in history.values())} datum för {len(history)} aktier")
    for r in results:
        past = [d for d in history.get(r["ticker"], []) if d < TODAY.isoformat()]
        r["past_reports"] = past
        r["reactions"] = report_reactions(r["df"], omx["Close"], past)
    rs = relative_strength(tickers)
    # Vanligaste datumet = senaste handelsdag (en aktie utan handel idag ska inte styra)
    date = str(pd.Series([r["date"] for r in results]).mode()[0])

    if SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "aktie").mkdir(parents=True)
    (SITE / "index.html").write_text(index_page(results, watchlist, rs, date, omx))
    (SITE / "om.html").write_text(page("Hur det fungerar – Swingtool", ABOUT, date=date))
    (SITE / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    (SITE / ".nojekyll").write_text("")
    for r in results:
        row = rs.loc[r["ticker"]] if r["ticker"] in rs.index else None
        (SITE / "aktie" / f"{slug(r['ticker'])}.html").write_text(stock_page(r, row, len(rs)))
    (SITE / "rapporter.json").write_text(json.dumps(history, indent=0))
    (SITE / "data.json").write_text(json.dumps(
        {"date": date, "events": {r["ticker"]: [t for _, t in r["events"]] for r in results}},
        ensure_ascii=False, indent=1))
    print(f"Klar: {SITE / 'index.html'} ({len(results)} aktiesidor)")


if __name__ == "__main__":
    main()
