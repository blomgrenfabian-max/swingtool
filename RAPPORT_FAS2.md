# Fas 2 – rapport (2026-12-15, siffror rättade i fas 3)

> **Rättelse (fas 3):** datarensningen tog bort riktiga handelsdagar för index och fonder,
> eftersom Yahoo anger volym 0 för dem. OMXS30-jämförelsen byggde därför på en fond med stora
> luckor och började i praktiken först i december 2013. Felet är rättat. Jämförelsen är nu
> OMXS30 (^OMX) plus en uppskattad utdelning på 3,5 %/år, och alla siffror nedan är omkörda.
> Slutsatserna är oförändrade.

## Kort svar
Med ~95 Large Cap-aktier och 1 000–3 400 affärer per regel är bilden tydlig.
**Ingen av de fyra reglerna har en säker fördel efter kostnader.** Ingen slår en
OMXS30-indexfond. Bäst är utbrottsregeln, och den är bara bättre än slumpen med
marginal som ryms inom osäkerheten. Den har dessutom gått sämre de senaste fyra åren.

Två saker är ändå användbara för dig:
1. **Kostnaden avgör mycket vid 10 000 kr per affär.** Courtage (Mini 0,25 % × 2) plus spread
   äter 0,6–0,75 % per tur och retur. Det är mer än hela bruttofördelen. Certifikat utan
   courtage är billigare per exponerad krona, men bara om spreaden på certifikatet är låg.
2. **De korta reglerna (bear) förlorade klart.** Det gällde båda reglerna, i alla perioder och även mot slumpen.

## Vad som byggdes
| Del | Fil |
|---|---|
| Aktielistor: OMXS30 (30) + Large Cap-urval (66) | `swing/universe.py` |
| 4 regler + slumpregel som jämförelse | `swing/signals.py` |
| Egen simulator: entré nästa öppning, stop/mål/20 dagar, gap hanteras | `swing/simulate.py` |
| Kostnader: aktie (Avanza Mini) och certifikat X2/X5 med daglig hävstång | `swing/costs.py` |
| Walk-forward + portfölj + jämförelse mot slump och OMXS30-fond | `scripts/walkforward.py` |
| Daglig skanner med rapport och graf per signal | `scripts/scan.py` |
| ~20 gånger snabbare nivåberäkning (hela listan på ~2 min) | `swing/levels.py` |

### Reglerna
- **Utbrott (lång):** stänger över närmaste motstånd, volym > 20-dagarssnitt, RSI 40–65, över MA200.
- **Rekyl (lång):** upptrend (över MA200, MA50 > MA200), dyker ned mot stöd men stänger över, RSI < 55.
- **Nedbrott (kort/bear):** stänger under närmaste stöd, volym > snitt, RSI 35–60, under MA200.
- **Studs (kort/bear):** nedtrend, når upp mot motstånd men stänger under, RSI > 45.

För alla regler gäller:
- **Stop:** k × ATR bakom nivån. k (0,5, 1 eller 1,5) väljs av walk-forward-testet.
- **Mål:** nästa nivå, eller 3R om ingen nivå finns. Affären tas bara om risk/reward ≥ min_rr.
- **Tidsstopp:** affären stängs efter högst 20 handelsdagar.

### Hur testet gick till
- **Walk-forward:** parametrarna väljs på 6 år och testas på de 2 följande. Det upprepas
  2013-14, 2015-16 … 2025-26. Alla siffror nedan är bara från testperioderna.
- **Nollhypotes:** samma stop, mål och tidsstopp på slumpvisa dagar (10 slumpfrön).
- **Kostnadsantaganden** (`swing/costs.py`, ändra om du vet bättre):
  - **Aktie:** courtage 0,25 % per köp och per sälj; spread 0,10 % (OMXS30) eller 0,25 % (övriga).
  - **Certifikat:** inget courtage. Spread 0,3 % (X2) eller 0,5 % (X5). Finansiering och avgift
    4 %/år (X2) eller 13 %/år (X5). Hävstången nollställs varje dag.
- **Data:** utdelningsjusterad data från 2007. HPOL-B före 2008 klipps bort (datafel).

## Resultat – Large Cap, testperioder 2013–2026, per affär à 10 000 kr

| Regel | Affärer | Träff | Snittvinst / snittförlust | Brutto | **Netto** (95 % intervall) | Cert X2 | Cert X5 | Slump, netto |
|---|---|---|---|---|---|---|---|---|
| Utbrott, lång | 1 045 | 44 % | +6,4 % / −4,8 % | +0,85 % | **+0,16 %** (−0,26 … +0,57) | +1,23 % | +3,59 % | −0,04 % |
| Rekyl, lång | 1 198 | 43 % | +6,4 % / −4,9 % | +0,66 % | **−0,03 %** (−0,41 … +0,35) | +0,85 % | +2,32 % | −0,04 % |
| Nedbrott, bear | 1 236 | 32 % | +7,5 % / −4,8 % | −0,23 % | **−0,86 %** (−1,27 … −0,45) | −0,86 % | −2,05 % | −0,82 % |
| Studs, bear | 3 429 | 35 % | +7,0 % / −4,7 % | −0,14 % | **−0,65 %** (−0,89 … −0,42) | −0,65 % | −1,47 % | −0,63 % |

Kolumnen Netto avser aktien för de långa reglerna och bear-certifikat X2 för de korta.
Snittvinst och snittförlust gäller samma instrument.

**Utbrott per tvåårsperiod** (netto per affär, aktie):

| 2013–14 | 2015–16 | 2017–18 | 2019–20 | 2021–22 | 2023–24 | 2025–26 |
|---|---|---|---|---|---|---|
| +0,69 % | +0,52 % | −0,10 % | +0,63 % | +0,29 % | −0,80 % | −0,79 % |

Walk-forward valde nästan alltid samma inställningar för utbrott (k = 1,5 och min R/R = 2). Det är
ett gott tecken på att inställningarna är stabila. Ändå har resultatet blivit sämre.

**Var vinsten kommer ifrån:** bara 109 av 1 045 utbrottsaffärer nådde målet, och 468 stoppades ut.
Pengarna kom främst från de 464 affärer som stängdes efter 20 dagar, med i snitt +3,3 %.
Det mesta av vinsten är alltså att man äger aktier i en stigande marknad, inte att nivåerna förutsäger något.
Det förklarar också varför slumpvisa köp kommer så nära.

### Portfölj: 50 000 kr, max 5 positioner à 10 000 kr (2013–2026)

![Kapitalkurvor](output/fas2_largecap_equity.png)

| | Total | Per år | Max nedgång |
|---|---|---|---|
| **OMXS30 inkl. ~3,5 % utdelning, köp och behåll** | **+373 %** | **11,8 %** | −32 % |
| Utbrott, aktie | −16 % | −1,2 % | −40 % |
| Utbrott, cert X2 | +111 % | 5,5 % | −25 % |
| Rekyl, aktie | −41 % | −3,7 % | −55 % |
| Rekyl, cert X2 | +61 % | 3,5 % | −42 % |
| Nedbrott och studs, bear X2 | kapitalet förbrukat | | |

Bara OMXS30 (30 aktier) gav samma mönster. Utbrott gav +0,8 %/år med aktie och +4,5 %/år med cert X2.

Utbrott med aktie gick från +15 % till −16 % totalt när datafelet rättades. Att ett så litet
datafel vänder resultatet visar hur svag och osäker regeln är.

Certifikatet X2 ser bättre ut än aktien av två skäl. Det ger dubbel exponering, och det saknar courtage.
Ungefär hälften av skillnaden är hävstång, alltså mer risk, inte bättre regler.
Utbrott med cert X2 toppade 2022 och har sedan dess fallit.

## Slutsatser
1. **Tekniskt fungerar allt.** Datan räcker, verktyget är snabbt, och skannern ger varje kväll en
   rapport med stop, mål, R/R och graf. Själva idén att handla på stöd och motstånd har däremot
   inte visat någon mätbar fördel i den här formen.
2. **Courtaget är en stor del av problemet vid 10 000 kr.** Bruttoresultatet på +0,85 % per utbrottsaffär
   krymper till +0,16 % netto med aktier. En regel behöver ge minst cirka 1 % brutto per affär för att
   vara intressant med aktie och Mini-courtage.
3. **Bear-reglerna förlorade.** Börsen steg under perioden, och certifikatens kostnader kommer ovanpå.
   Att blanka mot trenden har historiskt varit en dålig affär. Det stämmer med vad bear-certifikat
   brukar ge på sikt.
4. **Ärligt sagt:** att köpa en indexfond har varit bättre än alla varianter jag testat.

## Begränsningar
- **Survivorship bias:** listorna innehåller dagens bolag. Bolag som försvunnit (uppköpta,
  avnoterade, konkurs) saknas. Det gynnar alla långa regler, även slumpen och indexjämförelsen.
- **Certifikatmodellen är förenklad.** Spread och finansiering är antaganden. Den verkliga spreaden
  kan vara högre, särskilt utanför de största aktierna och i oroliga marknader. Det finns inte
  certifikat på alla Large Cap-aktier. Utgången sker på aktiens kurs, inte certifikatets.
- **Yahoo-data:** vissa utdelningar och inlösen saknas. ELUX-B:s fall på −46 % i maj 2026 kan
  vara en ojusterad nyemission. Det har inte verifierats.
- **Spread i aktierna** är ett schablonvärde, inte uppmätt.
- **Portföljen** tjänar ingen ränta på ledigt kapital, och idéer prioriteras efter planerad R/R.
- **Fler regler kan ge falska träffar.** Ju fler regler och parametrar vi provar, desto större är
  risken att något ser bra ut av ren slump. Walk-forward och slumpjämförelsen minskar risken, men tar inte bort den.

## Skannern
`python scripts/scan.py largecap` skriver `output/scan/<datum>_largecap/rapport.md` med:
- dagens signaler: stop, mål, måltyp, R/R, risk i kr på 10 000 kr och regelns historiska resultat;
- en graf per signal där signalnivån, stoppen och målet är inritade;
- en översikt över alla aktier: trend, RSI, volym och närmaste stöd och motstånd.

Senaste körningen (stängning 14 dec 2026) gav tre signaler: EPI-A (nedbrott, bear),
TEL2-B (studs, bear) och TREL-B (rekyl, lång). Alla tre kommer från regler som inte
visat någon fördel, och rapporten visar det i kolumnen *Hist. netto/affär*.

## Förslag: hur går vi vidare? (vi valde A och sedan B – se RAPPORT_FAS3.md)
Jag föreslår att vi **inte** bygger schemaläggning och Telegram-larm än. Det vore att automatisera
regler som inte fungerar. Det finns tre rimliga vägar:

- **A. Leta efter en regel med verklig fördel.** Det mest lovande är att följa trenden längre,
  i stället för att sikta på närmaste nivå. Exempel: släpande stopp (t.ex. 2–3 ATR) i stället för fasta mål,
  och relativ styrka (köpa de aktier som gått bäst senaste 3–6 månaderna). Testet visade att
  vinsten kom från att sitta kvar 20 dagar, inte från målen. Samma ramverk, walk-forward och
  slumpjämförelse används, så risken att lura oss själva hålls nere.
- **B. Använd verktyget som analysstöd, inte som signalgenerator.** En kvällsrapport med
  nivåer, trend, RSI och volym för dina aktier, plus ett Telegram-larm när en aktie du valt
  närmar sig en nivå. Du fattar besluten. Verktyget sparar tid men lovar ingen fördel.
- **C. Bättre data för att mäta riktigt.** Börsdata Pro+ har bland annat avnoterade bolag, vilket
  tar bort survivorship bias. Det är relevant först om A ger något lovande.

Min rekommendation är **A, och sedan B om A inte ger något**. Säg vilken väg du vill ta.

## Källor (kostnadsantaganden)
- Avanza courtageklasser (Mini 0,25 %, minst 1 kr): [isk-guiden.se](https://isk-guiden.se/guider/courtageklasser/)
- Courtagefritt på bull/bear över 1 000 kr: [Avanza pressmeddelande](https://investors.avanza.se/files/mfn/Main/350/9776298/381171.pdf),
  finansiering och spread i certifikat: [Nordnet Markets avgifter](https://www.nordnet.fi/sv/marknad/nordnet-markets/avgifter)
- OMXS30-sammansättning: [Nasdaq OMXS30](https://www.nasdaq.com/docs/global-indexes/OMXS30)
