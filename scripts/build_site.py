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
import tomllib
import warnings
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from swing.analysis import analyse, kr, pct, relative_strength  # noqa: E402
from swing.universe import get, name  # noqa: E402

warnings.filterwarnings("ignore")
SITE = ROOT / "site"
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
    body = f"""<h2>{e(name(r['ticker']))} <span class="muted">{e(r['ticker'])}</span>
<span class="price">{kr(r['close'])} kr</span>
<span class="{'up' if r['change'] >= 0 else 'down'}">{pct(r['change'])}</span></h2>
<p>{badges(r['events'])}</p>
<div class="card">{chart(r)}</div>
<div class="cols"><div><h2>Nyckeltal</h2><div class="facts">{facts_html}</div></div>
<div><h2>Händelser senaste 30 handelsdagarna</h2><div class="card"><ul class="log">{log}</ul></div></div></div>
<p class="muted">Streckade linjer = automatiskt hittade stöd (grönt) och motstånd (rött);
siffran i parentes är hur många gånger kursen vänt där. Se <a href="../om.html">hur det fungerar</a>.</p>"""
    return page(f"{name(r['ticker'])} – Swingtool", body, depth=1, date=date)


def index_page(results, watchlist, rs, date) -> str:
    by_t = {r["ticker"]: r for r in results}
    # Bevakningslistan som kort
    cards = []
    for t in watchlist:
        r = by_t.get(t)
        if not r:
            continue
        trend, tcls = trend_text(r)
        rank = (f"#{int(rs.loc[t, 'rang 12m'])} av {len(rs)}"
                if t in rs.index and pd.notna(rs.loc[t, "rang 12m"]) else "–")
        cards.append(f"""<div class="card"><a class="title" href="aktie/{slug(t)}.html">{e(name(t))}</a>
<span class="muted"> {e(t.replace('.ST', ''))}</span>
<div><span class="price">{kr(r['close'])}</span> <span class="{'up' if r['change'] >= 0 else 'down'}">{pct(r['change'])}</span></div>
<div class="muted"><span class="{tcls}">{trend}</span> · RSI {r['rsi']:.0f} · Vol {dec1(r['volratio'])}x · 12 mån {rank}</div>
<div class="muted">Stöd {kr(r['support']) if r['support'] else '–'} · Motstånd {kr(r['resistance']) if r['resistance'] else '–'}</div>
<div>{badges(r['events'])}</div></div>""")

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
        rows.append(
            f'<tr><td><a href="aktie/{slug(t)}.html">{e(name(t))}</a>'
            f'{" ★" if t in watchlist else ""}</td>'
            f'<td data-v="{r["close"]}">{kr(r["close"])}</td>' + num(r["change"], pct)
            + "".join(num(x.get(f"{m}m", float("nan")), pct) for m in (1, 3, 6, 12))
            + f'<td class="{tcls}">{trend}</td><td data-v="{r["rsi"]:.2f}">{r["rsi"]:.0f}</td>'
            + f'<td data-v="{r["volratio"]:.3f}">{dec1(r["volratio"])}</td>'
            + num(dsup, pct) + num(dres, pct)
            + f'<td data-v="{n_ev}">{n_ev or ""}</td></tr>')
    heads = ["Aktie", "Kurs", "Idag", "1 mån", "3 mån", "6 mån", "12 mån", "Trend", "RSI",
             "Vol x", "Till stöd", "Till motst.", "Händ."]
    table = ('<div class="tablewrap"><table id="alla"><thead><tr>'
             + "".join(f'<th onclick="sortTable(this)">{h}</th>' for h in heads)
             + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")

    body = f"""<div class="note">Analysstöd, inte köp- eller säljråd. Backtester 2013–2026 visade att
tekniska köp/säljregler på den här datan <b>inte</b> slog slumpen eller en indexfond efter kostnader –
använd händelserna som anledning att titta närmare, och väg in det fundamentala själv.
<a href="om.html">Läs mer</a>.</div>
<h2>Bevakningslistan</h2><div class="grid">{''.join(cards)}</div>
<h2>Dagens händelser i övriga aktier ({len(others)})</h2>
<p class="muted">Brutna nivåer, korsade medelvärden, RSI och hög volym. Aktier nära en nivå hittar du
genom att sortera tabellen på "Till stöd" eller "Till motst.".</p><div class="card"><ul class="log">{other_html}</ul></div>
<h2>Alla aktier ({len(results)})</h2>
<input type="search" placeholder="Sök aktie ..." oninput="filterTable(this)">
<p class="muted">Klicka på en rubrik för att sortera. ★ = bevakningslistan. 1–12 mån inkl. utdelning.</p>
{table}"""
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
<h3>Vad backtesterna visade</h3>
<p>Under arbetet testades många regler på ~95 svenska storbolag 2013–2026, med courtage, spread och
ärliga testmetoder (parametrar valda på tidigare år, jämförelse mot slumpvisa köp):
utbrott över motstånd, köp vid stöd, blankning vid nedbrott, släpande stop, starka nivåer,
marknadsfilter och relativ styrka. <b>Ingen regel gav en fördel som höll mot slumpen</b>, och
en indexfond var svår att slå. Därför visar sidan läget och händelserna – besluten är dina.</p>
</div>"""


def main():
    cfg = tomllib.loads((ROOT / "config.toml").read_text())
    watchlist = cfg["watchlist"]
    tickers = list(dict.fromkeys(watchlist + get(cfg["rank_universe"])))
    print(f"Bygger sidan för {len(tickers)} aktier ...")
    results = []
    for n, t in enumerate(tickers, 1):
        try:
            results.append(analyse(t, cfg["alerts"]))
        except Exception as ex:
            print(f"  hoppar över {t}: {ex}")
        print(f"  {n}/{len(tickers)} {t}     ", end="\r")
    print()
    rs = relative_strength(tickers)
    # Vanligaste datumet = senaste handelsdag (en aktie utan handel idag ska inte styra)
    date = str(pd.Series([r["date"] for r in results]).mode()[0])

    if SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "aktie").mkdir(parents=True)
    (SITE / "index.html").write_text(index_page(results, watchlist, rs, date))
    (SITE / "om.html").write_text(page("Hur det fungerar – Swingtool", ABOUT, date=date))
    (SITE / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    (SITE / ".nojekyll").write_text("")
    for r in results:
        row = rs.loc[r["ticker"]] if r["ticker"] in rs.index else None
        (SITE / "aktie" / f"{slug(r['ticker'])}.html").write_text(stock_page(r, row, len(rs)))
    (SITE / "data.json").write_text(json.dumps(
        {"date": date, "events": {r["ticker"]: [t for _, t in r["events"]] for r in results}},
        ensure_ascii=False, indent=1))
    print(f"Klar: {SITE / 'index.html'} ({len(results)} aktiesidor)")


if __name__ == "__main__":
    main()
