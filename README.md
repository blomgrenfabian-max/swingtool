# Swingtool – teknisk analys av svenska aktier (fas 1–3)

Teknisk analys av svenska aktier (Stockholmsbörsen) för swing-trades.
**Bara analys** – inga kopplingar till något mäklarkonto, inga riktiga affärer.

## Mappstruktur

```
swingtool/
├── requirements.txt      beroenden
├── README.md             den här filen
├── RAPPORT.md            fas 1-rapporten
├── RAPPORT_FAS2.md       fas 2-rapporten (många aktier, walk-forward, certifikat)
├── RAPPORT_FAS3.md       fas 3-rapporten (trendföljning, relativ styrka, kvällsrapport)
├── RAPPORT_FAS4.md       fas 4-rapporten (olika regler för olika bolag?)
├── config.toml           bevakningslista och larmgränser för kvällsrapporten
├── .github/workflows/    automatisk körning varje vardagskväll (GitHub Actions)
├── swing/                själva biblioteket
│   ├── data.py           hämta kursdata (yfinance), rensa, kvalitetskontroll
│   ├── indicators.py     MA50/MA200, RSI14, MACD, volym/snitt, ATR
│   ├── levels.py         stöd/motstånd: pivoter -> kluster -> poäng
│   ├── plot.py           graf med kurs, MA och nivåer (PNG)
│   ├── strategy.py       fas 1: testregeln för backtesting.py
│   ├── universe.py       fas 2: aktielistor (OMXS30, Large Cap-urval)
│   ├── signals.py        fas 2: fyra regler (utbrott, rekyl, nedbrott, studs) + slump
│   ├── simulate.py       fas 2: egen affärssimulator (stop, mål, tidsstopp)
│   ├── costs.py          fas 2: kostnader för aktie (Avanza) och bull/bear-certifikat
│   ├── evaluate.py       portfölj, nyckeltal, jämförelsekurvor, grafer
│   ├── momentum.py       fas 3: relativ styrka (top 5, byte varje månad)
│   ├── notify.py         fas 3: skicka till Telegram
│   └── analysis.py       läge och händelser per aktie (används av sidan och larmen)
├── scripts/
│   ├── check_data.py     steg 1: hur bra är datan?
│   ├── poc_bol.py        steg 2: indikatorer + nivåer + graf för en aktie
│   ├── fas1_backtest.py  fas 1: backtest av en regel på en aktie
│   ├── walkforward.py    fas 2: walk-forward på många aktier, slump, portfölj
│   ├── scan.py           fas 2: daglig skanner -> rapport + grafer för dagens signaler
│   ├── trend.py          fas 3: trendföljning med släpande stop
│   ├── momentum.py       fas 3: relativ styrka
│   ├── perstock.py       fas 4: bästa regel per bolag – håller den?
│   ├── evening.py        KVÄLLSRAPPORT för bevakningslistan + Telegram-larm
│   └── build_site.py     WEBBSIDAN: översikt + en sida per aktie (-> mappen site/)
├── data/                 cache av nedladdad data (skapas automatiskt)
└── output/               grafer och affärslistor
```

## Kom igång

Kräver Python 3.11 eller senare (testat med 3.13).

```bash
cd swingtool
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python scripts/check_data.py       # datakvalitet för några tickers
python scripts/poc_bol.py          # Boliden: indikatorer, nivåer, graf -> output/BOL_ST_chart.png
python scripts/poc_bol.py VOLV-B.ST   # valfri annan aktie
python scripts/fas1_backtest.py    # fas 1-backtesten (några minuter)

# Fas 2
python scripts/walkforward.py omxs30     # ~30 s
python scripts/walkforward.py largecap   # ~2 min (laddar ner ~100 aktier första gången)
python scripts/scan.py largecap          # dagens signaler -> output/scan/<datum>_largecap/rapport.md
```

# Fas 3
python scripts/trend.py largecap         # ~3 min
python scripts/momentum.py largecap      # ~1 min

# Fas 4
python scripts/perstock.py               # ~7 min, --reuse räknar om statistiken snabbt
python scripts/build_site.py             # webbsidan -> öppna site/index.html
python scripts/evening.py                # kvällsrapporten (det du kör varje kväll)
python scripts/evening.py --no-send      # ... utan att skicka till Telegram
python scripts/evening.py --force        # ... även om börsen inte handlats idag
```

Kör `walkforward.py` före `scan.py`; den skriver parametrarna (`output/params_<lista>.json`)
och den historiska statistiken som skannern visar bredvid varje signal.

Antaganden om kostnader (courtage, spread, certifikatens finansiering) står överst i
`swing/costs.py` och kan ändras där.

## Webbsidan, kvällsrapport och Telegram

Varje vardagskväll (18:20 vintertid) kör GitHub Actions `.github/workflows/kvallsrapport.yml`:
1. bygger webbsidan (`scripts/build_site.py`) och publicerar den med GitHub Pages på
   `https://<ditt-github-namn>.github.io/<repo-namn>/`
2. skickar Telegram-larm för bevakningslistan med länkar till sidan (`scripts/evening.py`).

Sidan innehåller: bevakningslistan som kort, dagens händelser i övriga aktier, en sökbar och
sorterbar tabell över alla ~95 aktier, och en sida per aktie med interaktiv graf
(candlesticks, MA50/MA200, stöd/motstånd, volym, RSI), nyckeltal och händelselogg.

**OBS:** en GitHub Pages-sida är öppen för alla som har adressen (den är dold för sökmotorer).
Med ett gratis GitHub-konto måste repot vara publikt för att Pages ska fungera. Repot innehåller
inga hemligheter – Telegram-nyckeln ligger som *secret* och syns aldrig.

### Engångsinställning på github.com
1. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
2. **Settings → Secrets and variables → Actions → New repository secret:**
   `TELEGRAM_BOT_TOKEN` och `TELEGRAM_CHAT_ID` (se nedan). Utan dem byggs sidan ändå.
3. **Actions → Kvällsrapport → Run workflow** för att testa direkt.

### Telegram och lokal körning

1. Ändra bevakningslistan och larmgränserna i `config.toml`.
2. Skapa en Telegram-bot (instruktioner överst i `swing/notify.py`) och sätt miljövariablerna
   `TELEGRAM_BOT_TOKEN` och `TELEGRAM_CHAT_ID`. Lägg dem aldrig i kod eller i config-filen.
   Utan dem skrivs meddelandet bara ut i terminalen.
3. Kör automatiskt varje vardag efter 18:00:
   - **GitHub Actions:** se ovan (rekommenderas).
   - **Windows:** Schemaläggaren → Skapa enkel aktivitet → Varje vecka (mån–fre) 18:30 →
     Starta program: `C:\sökväg\swingtool\.venv\Scripts\python.exe`,
     argument `scripts\evening.py`, starta i `C:\sökväg\swingtool`.
     Miljövariablerna sätts under Systemegenskaper → Miljövariabler.
   - **Mac/Linux (cron):** `crontab -e` och lägg till
     `30 18 * * 1-5 cd ~/swingtool && TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... .venv/bin/python scripts/evening.py`

Tickers följer Yahoos format: `BOL.ST`, `INVE-B.ST`, `VOLV-B.ST`, `ERIC-B.ST`, `SEB-A.ST` …
(B-aktier skrivs med bindestreck.)

## Hur det fungerar, kort

1. **Data** (`swing/data.py`): yfinance hämtar dagsdata. Rader på dagar då börsen var
   stängd, och rader med volym 0, tas bort. Dagens rad tas bort om börsen inte stängt än.
   Ojusterade priser används för "nivåer just nu" (samma siffror som i din app);
   utdelningsjusterade priser används i backtesten.
2. **Indikatorer** (`swing/indicators.py`): egen pandas-kod, några rader per indikator.
3. **Stöd/motstånd** (`swing/levels.py`):
   - en *pivot* är en dag vars högsta (eller lägsta) kurs är den högsta (lägsta) på 5 dagar åt båda håll;
   - pivoter inom 2 % från varandra slås ihop till en *nivå*;
   - nivåer med minst 2 vändningar behålls och får poäng (nyare vändningar väger mer, halveringstid 1 år);
   - de 3 starkaste stöden under och de 3 starkaste motstånden över kursen visas.
4. **Testregel** (`swing/strategy.py`): köp nästa morgon om stängningen bröt över närmaste
   motstånd med volym över 20-dagarssnittet och RSI 40–65. Stop under stöd, mål vid nästa
   motstånd, tidsstopp efter 30 dagar.
5. **Backtest fas 1** (`scripts/fas1_backtest.py`): backtesting.py, en aktie.
6. **Fas 2** (`scripts/walkforward.py`): fyra regler på ~95 aktier. Parametrar väljs på 6 år,
   testas på nästa 2 år, fönstret flyttas fram (2013–2026). Jämförs med slumpvisa affärer
   och med en OMXS30-fond. Kostnader för både aktie (Avanza Mini, 10 000 kr per affär)
   och bull/bear-certifikat (X2, X5) med daglig hävstång.

## Viktigt

- **Resultat i korthet:** inga av de testade köp- och säljreglerna har gett en säker fördel
  efter kostnader jämfört med slumpen eller en indexfond (se rapporterna). Verktyget är därför
  byggt som **analysstöd**: det visar läge och händelser, och du fattar besluten.
- Historiska resultat säger lite om framtiden. Läs `RAPPORT.md` för begränsningarna.
- Datan från Yahoo är gratis och inofficiell: den kan ändras eller försvinna utan förvarning.
