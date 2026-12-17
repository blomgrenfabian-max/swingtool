# Fas 1 – rapport (2026-12-15)

## Kort svar
**Ja, verktyget går att bygga.** Datahämtning, indikatorer, nivåer, grafer och backtest
fungerar och koden är liten (~400 rader). **Men testregeln tjänar inte pengar.**
Efter courtage förlorar den både i utvecklings- och testperioden, och köp-och-behåll
var mycket bättre. Det är ett viktigt och ärligt resultat, inte ett tekniskt misslyckande.

## 1. Datakällor

**yfinance (Yahoo) – testat, fungerar.** Gratis. Historik från 2000 (BOL från dec 2001).
Kontroll mot Stockholmsbörsens handelskalender (`scripts/check_data.py`):

| | Resultat |
|---|---|
| Saknade handelsdagar | 4 st totalt (2013, 2019), **0 de senaste 5 åren** |
| Extra rader på stängda dagar / volym 0 | ~60–120 per aktie, nästan alla före 2007. Rensas bort automatiskt. |
| Trasiga staplar | Volvo före 2006: Open/High/Low ej splitjusterade (Close är). **Använd inte data före ~2007.** |
| Utdelningar | Bolidens 2025-utdelning saknas hos Yahoo (kan ha gått ut som inlösen, som Yahoo inte hanterar). Behöver verifieras. |
| Dagens rad | Yahoo ger löpande kurs under dagen – koden tar bort dagens rad före 18:00. |

Slutsats: tillräckligt bra för prototyp och kvällsanalys de senaste ~15 åren. Men den är
inofficiell (inget avtal, kan sluta fungera, rate-limits/429 förekommer).

**Alternativ** (priser enligt webbsökning dec 2026 – kontrollera själv före köp):

| Källa | För | Emot | Kostnad |
|---|---|---|---|
| **Börsdata API** | Svensk, bra nordisk täckning, kurser + nyckeltal, officiellt API | REST-API kräver numera Pro+; ej kommersiellt bruk | Pro+ ca 59/mån enligt prislistan (valuta ej tydlig i sökresultatet) |
| **EODHD** | Billigt, global EOD-data, ~från 2000, 100 000 anrop/dag | Utländsk aggregator, kvaliteten på .ST okänd för mig | ca 20 USD/mån ("All World") |
| **Nordnet External API** | Officiellt, från mäklaren | Tar för närvarande **inte emot nya kunder**; från 1 290 kr/mån; knutet till konto | – |
| Nasdaq Nordic webb | Officiell källa | Bara manuell CSV-nedladdning, inget gratis-API | Gratis (manuellt) |
| Avanza | – | Inget officiellt API. Föreslås inte. | – |

**Rekommendation:** yfinance för fortsatt utveckling; Börsdata Pro+ om/när verktyget ska
användas på riktigt (stabilare, svensk källa). Koden är byggd så att datakällan byts i en fil (`swing/data.py`).

## 2. Proof of concept, Boliden (stängning 2026-12-14)

`python scripts/poc_bol.py` → `output/BOL_ST_chart.png`

- Kurs 442,00 kr – **under** MA50 (497) och MA200 (528), MA50 under MA200 = nedtrend.
- RSI14 34,5 (nära översålt), MACD negativ, ATR 3,7 % per dag (volatil aktie).
- Nivåer:
  - Motstånd: **507,7**, **528,4** (4 vändningar), **548,2**
  - Stöd: **440,3** (testas just nu), **404,3**, 319,1 (8 vändningar, men långt bort)

Nivåerna ser rimliga ut i grafen. Algoritmen: lokala toppar/bottnar (±5 dagar) →
klustras inom 2 % → poäng efter antal vändningar och hur nyligen (detaljer i README).

## 3. Backtest av testregeln

Regel: köp nästa morgon om stängning bryter närmaste motstånd, volym > 20-dagarssnitt,
RSI 40–65. Stop under stöd, mål vid nästa motstånd, max 30 dagar.
Kostnader: 0,15 % courtage per affär + 0,10 % spread (≈ 0,4 % per tur-och-retur).
Utdelningsjusterade priser. Nivåer räknas bara med data som fanns den dagen (ingen framtidsdata).

Utvecklingsperiod 2007–2018: 12 varianter provades (stop-typ, min risk/reward, MA200-filter).
Vald: stop strax under den brutna nivån, R/R ≥ 2, bara över MA200.

**Boliden:**

| | Affärer | Träff % | Snittvinst | Snittförlust | Avkastning | Max DD | Tid i marknaden |
|---|---|---|---|---|---|---|---|
| Regel, utveckling 2007–18 | 22 | 32 % | +5,2 % | −2,4 % | −1,7 % | −20,5 % | 4 % |
| Köp & behåll 2007–18 | – | – | – | – | +63 % | −86 % | 100 % |
| **Regel, TEST 2019–2026** | **8** | **13 %** | +2,3 % | −2,7 % | **−14,5 %** | −20,3 % | 2 % |
| Grundregel (ej optimerad), TEST | 52 | 35 % | +2,1 % | −2,1 % | −28,4 % | −34,6 % | 7 % |
| **Köp & behåll, TEST** | – | – | – | – | **+222 %** | −47 % | 100 % |

Samma regel på sex andra storbolag (2019–2026, utan omjustering): 7–12 affärer var,
resultat mellan −4 % och +7 %. Köp och behåll gav +74 % till +389 % på samma aktier.

**Tolkning:**
- Regeln har ingen påvisbar fördel. Med 8–50 affärer är skillnaden mot slumpen ändå inte mätbar.
- Huvudproblemet: stop under den brutna nivån ligger 2–3 % bort, men BOL rör sig i snitt
  3,7 % per dag. Stoppen ligger alltså i det vanliga bruset. Varianten med stop vid nästa stöd
  såg bättre ut (positiv), men gav bara 2–11 affärer på 12 år – för få för att lita på.
- Regeln ligger i marknaden bara 2–7 % av tiden. Den kan aldrig konkurrera med en
  stigande aktie i absoluta tal. Jämförelsen bör därför också göras per riskenhet och över många aktier.

## 4. Lätt / svårt
- **Lätt:** datahämtning, indikatorer, grafer, backtest-ramverket.
- **Svårt:** stöd/motstånd har inget facit – resultatet beror helt på parametrar
  (fönster, tolerans, lookback). Att undvika framtidsdata i nivåerna kräver omsorg
  (pivoter blir kända först 5 dagar senare). Backtesten är också långsam (~30 s per aktie) eftersom nivåer räknas om varje dag.
  Det går att optimera.

## 5. Största begränsningar och risker
1. **Överanpassning:** med få affärer per aktie är det lätt att "hitta" en regel som bara passar historiken.
2. **Datakvalitet:** Yahoo är inofficiell. Vissa utdelningar och inlösen saknas, och äldre data har fel.
3. **Survivorship bias:** vi testar bolag som finns och är stora idag.
4. **Verklighetens exekvering:** gap förbi stop, minimicourtage (0,15 % gäller bara över viss
   ordersumma hos Nordnet/Avanza), likviditet i mindre bolag.
5. **Falsk trygghet:** ett verktyg med snygga signaler kan få dåliga regler att kännas säkra.

## 6. Förslag på fas 2
1. **Testa på bredd:** backtesta på 30–50 Large/Mid Cap-aktier samtidigt (portfölj),
   så att antalet affärer blir hundratals och slutsatserna statistiskt meningsfulla.
2. **ATR-baserad risk:** stop = nivå − 1–2 × ATR, och positionsstorlek så att varje affär riskerar t.ex. 1 % av kapitalet.
   Mät i R-multiplar och jämför mot index (OMXS30) per riskenhet, inte bara mot köp och behåll.
3. **Fler regeltyper att jämföra:** pullback till stöd i upptrend (köp nära stöd, mål vid motstånd)
   är ofta bättre lämpad för nivåer än utbrott.
4. **Walk-forward:** flera rullande utvecklings-/testfönster i stället för en enda delning.
5. **Snabbare nivåberäkning** (inkrementell) och en enkel daglig skanner som skriver en rapport.
6. Först när något håller out-of-sample: schemaläggning varje kväll och Telegram-larm.

Frågor till dig inför fas 2:
- Vilken aktielista? (t.ex. OMXS30, hela Large Cap)
- Vill du stanna på gratisdata (yfinance) eller betala för Börsdata Pro+?
- Ungefärlig kontostorlek per affär? Det avgör courtagenivån som ska modelleras.

## Källor
- [Börsdata prislista](https://borsdata.se/en/pricetable), [Börsdata API](https://borsdata.se/en/info/api/api_page), [Börsdata API på GitHub](https://github.com/Borsdata-Sweden/API)
- [EODHD priser](https://eodhd.com/pricing)
- [Nordnet External API – kom igång](https://www.nordnet.se/externalapi/docs/getting_started), [Nordnet FAQ](https://www.nordnet.se/faq/handel-vardepapper/handelsapplikationer/kan-jag-automatisera-min-handel-via-nordnet-external-api)
