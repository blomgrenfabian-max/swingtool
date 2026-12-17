# Fas 3 – rapport (2026-12-15)

Plan enligt fas 2: **A)** leta efter en regel med verklig fördel genom trendföljning
(släpande stop och relativ styrka), och **B)** om A inte ger något, bygga verktyget som
analysstöd med kvällsrapport och Telegram-larm.

## Kort svar
- **A gav inget som går att bevisa.** Båda varianterna tjänade pengar och slog OMXS30.
  Men de slog **inte** jämförelsen som räknas: att äga alla aktier i samma lista, eller
  slumpvisa aktier med samma regler. Fördelen kom från att aktielistan består av dagens
  vinnare, inte från reglerna.
- **B är byggt:** en kvällsrapport för din bevakningslista med larm till Telegram, som kan
  köras automatiskt varje vardagskväll. Det som återstår är Telegram-boten och var det ska köras (se sist).

## Datafel som hittades och rättades
Datarensningen tog bort rader med volym 0. Yahoo anger volym 0 för index (^OMX) och ibland för
fonder, så riktiga handelsdagar försvann. Följderna var två:
- OMXS30-jämförelsen i fas 2 byggde på en fond med stora luckor.
- Marknadsfiltret, alltså "OMXS30 över MA200", byggde på ett index där halva datan saknades.

Nu tas en rad bort bara om volymen är 0 **och** kursen är oförändrad mot dagen före.
Jämförelsen är OMXS30 plus en uppskattad utdelning på 3,5 %/år. Alla tester är omkörda, även fas 2.

## A1. Trendföljning med släpande stop (`scripts/trend.py`)
- **Köp:** utbrott över motstånd (från fas 2), eller stängning på ny 50-dagarstopp i upptrend.
- **Sälj:** stoppen ligger X ATR under högsta stängningen sedan köpet och flyttas bara uppåt. Inget fast mål.
  Affären stängs senast efter 20, 40 eller 60 dagar.
- **Prioritet:** när det finns fler signaler än platser väljs de aktier som gått starkast senaste ~6 månaderna.
- **Utvärdering:** walk-forward precis som i fas 2. Inställningarna väljs på avkastning per dag i
  marknaden, så att längre innehav inte vinner automatiskt. Jämförelsen är slumpvisa köp i upptrend
  med samma utgång.

**Large Cap, testperioder 2013–2026, per affär à 10 000 kr (aktie, Avanza Mini):**

| Köpsignal | Affärer | Träff | Netto per affär (95 %) | Netto per dag | Slump per dag | Fördel mot slump per dag (95 %) |
|---|---|---|---|---|---|---|
| Utbrott + släpande stop | 3 447 | 43 % | **+1,18 %** (+0,80 … +1,57) | 0,036 % | 0,034 % | −0,010 … +0,013 |
| Ny 50-dagarstopp + släpande stop | 2 408 | 41 % | +0,88 % (+0,44 … +1,31) | 0,026 % | 0,034 % | −0,020 … +0,006 |

**Portfölj 2013–2026:** 50 000 kr, högst 5 positioner à 10 000 kr.

| | Per år | Max nedgång |
|---|---|---|
| OMXS30 inkl. utdelning | 11,8 % | −32 % |
| Alla aktier i listan, lika viktat | 18,2 % | −37 % |
| Utbrott + släpande stop, aktie | 5,7 % | −22 % |
| Utbrott + släpande stop, cert X2 | 10,7 % | −22 % |
| Slumpvisa köp i upptrend + släpande stop, aktie | 6,3 % | −21 % |

Tolkning:
- **Det släpande stoppet hjälper.** Affärerna blir klart positiva efter kostnader (+1,18 % mot +0,16 %
  med fasta mål i fas 2).
- **Köpsignalen hjälper inte.** Slumpvisa köp i upptrend med samma stop gav lika mycket.
  Vinsten kommer från att äga aktier i upptrend och låta vinnarna löpa.
- **Walk-forward valde alltid det längsta som provades:** stop 4 ATR och 60 dagar. Ju närmare
  "köp och behåll" reglerna kommer, desto bättre går det. Det pekar mot indexfonden.
- **OMXS30-listan såg bättre ut** (7,3 %/år med aktie, 12,2 %/år med cert X2, max nedgång −17 %).
  Fördelen mot slumpen var ändå inte statistiskt säker (−0,010 … +0,026 %/dag).

## A2. Relativ styrka (`scripts/momentum.py`)
- **Regel:** varje månad ägs de 5 aktier som gått bäst de senaste 3, 6 eller 12 månaderna, om de ligger över MA200.
  En aktie behålls så länge den är bland de 10 bästa. Valfritt går allt till kontanter när OMXS30 ligger under MA200.
- **Kostnader:** Avanzas billigaste courtageklass för respektive orderstorlek, plus spread.
- **Utvärdering:** walk-forward. Jämförelsen är 20 slumpportföljer med 5 aktier från samma lista,
  som behåller aktierna så länge de ligger över MA200, alltså med färre byten än strategin.

| 2013–2026, 50 000 kr | Large Cap: per år | Max nedgång | OMXS30-listan: per år | Max nedgång |
|---|---|---|---|---|
| OMXS30 inkl. utdelning | 11,8 % | −32 % | 11,8 % | −32 % |
| Alla aktier i listan, lika viktat | 18,2 % | −37 % | 17,4 % | −32 % |
| **Relativ styrka, top 5** | **18,8 %** | **−48 %** | **15,6 %** | −34 % |
| Slumpvisa 5 aktier, median (spann) | 18,3 % (12,6 … 23,7) | | 14,4 % (12,1 … 16,9) | |
| Relativ styrka slår slumpen | 11 av 20 | | 17 av 20 | |

Tolkning:
- På Large Cap är relativ styrka **lika bra som slumpen** (11 av 20), och lika bra som att äga hela listan,
  men med mycket större nedgång. Sämsta året var −43 % (2022).
- Sedan toppen 2021 har strategin stått still medan hela listan stigit. Åren 2023–2026 gav den
  +21, +6, −5 och +5 %, mot +24, +10, +9 och +12 % för hela listan.
- Att den slår OMXS30 beror på listan. Den består av bolag som är stora **idag**, alltså
  vinnarna. Bolag som rasat och försvunnit saknas. Det kallas survivorship bias och gör att alla
  köpstrategier på listan ser för bra ut. Det enda ärliga sättet att mäta relativ styrka är data
  som också innehåller bolag som försvunnit (till exempel Börsdata).

## A3. Starka nivåer och marknadsfilter (`scripts/variants.py`)
Två varianter av utbrottsregeln testades: bara nivåer där kursen vänt minst 4 gånger, och bara
köp när OMXS30 ligger över MA200. Testet gjordes med båda sortens utgång (fast mål och släpande stop).
Jämförelsen var slumpvisa köp i upptrend med **samma** filter och samma sätt att sätta stop och mål,
så att bara köpdagen skiljer. Affärerna gäller 2013–2026, aktie à 10 000 kr.

| Large Cap | Fast mål: netto/affär | Fördel mot slump/dag (95 %) | Släpande stop: netto/affär | Fördel mot slump/dag (95 %) |
|---|---|---|---|---|
| Bas (≥ 2 vändningar) | +0,23 % | −0,029 … +0,034 | +1,20 % | −0,009 … +0,014 |
| Starka nivåer (≥ 4) | +0,30 % | −0,023 … +0,037 | +1,22 % | −0,011 … +0,015 |
| Bas + marknadsfilter | +0,06 % | −0,038 … +0,026 | +0,89 % | −0,012 … +0,012 |
| Starka + marknadsfilter | +0,03 % | −0,042 … +0,023 | +0,73 % | −0,019 … +0,010 |

- **Starka nivåer** ger något bättre siffror, tydligast på OMXS30 med släpande stop: 0,043 %/dag mot
  0,027 %/dag för slumpen. Men intervallet går över noll i alla varianter, så det kan vara slump.
- **Marknadsfiltret gör det sämre.** Det håller en utanför i början av återhämtningar.
- Ett första test såg ut att visa en fördel för fast mål. Den försvann när slumpköpen fick stop och
  mål på samma sätt som regeln, så den berodde på olika stop och mål och inte på bättre köpdagar.

## Slutsats för A
Inget av det jag testat har en fördel som håller mot rättvisa jämförelser. Det mest robusta
resultatet över alla tre faserna är tråkigt men användbart: **köp och behåll i en bred, billig
indexfond har varit svårt att slå** med teknisk analys på daglig data, efter kostnader och
med 10 000 kr per affär.

## B. Analysstöd: kvällsrapport + Telegram (`scripts/evening.py`)
För varje aktie i `config.toml` (just nu BOL, INVE-B och VOLV-B) skrivs en rapport med:
- kurs, dagens förändring, läge mot MA50/MA200, RSI, volym mot snittet och dagsrörelse (ATR);
- närmaste stöd och motstånd med avstånd i %, och en graf med nivåerna;
- relativ styrka: rang på 3, 6 och 12 månader bland Large Cap, och de 10 starkaste aktierna, som information.

Larm skickas för de här händelserna:
- kursen bryter ett stöd eller motstånd (minst 0,2 ATR förbi nivån, så att brus inte ger larm);
- kursen stänger nära en nivå (inom 0,5 ATR);
- kursen korsar MA50 eller MA200, eller MA50 korsar MA200;
- RSI går över 70 eller under 30;
- volymen är minst dubbelt så hög som snittet.

Alla gränser ändras i `config.toml`. Telegram-meddelandet innehåller bara aktier med larm,
plus en graf för var och en. Inget skickas på helgdagar, så samma larm kommer inte två gånger.

Exempel från stängningen 14 december 2026:
```
Kvällsrapport 2026-12-14

BOL 442,00 (-2,6%), RSI 35
- Nära stöd 440,27 (-0,4%)

INVE-B 408,15 (+0,4%), RSI 39
- Nära stöd 407,69 (-0,1%)
```

### Köra automatiskt varje kväll – två alternativ
1. **GitHub Actions (rekommenderas):** färdig fil i `.github/workflows/kvallsrapport.yml`.
   Den körs 18:20 vintertid och 19:20 sommartid. Kräver ett (privat) GitHub-repo och att Telegram-token
   och chat-id läggs in som *secrets*. Datorn behöver inte vara på.
2. **Egen dator:** Schemaläggaren i Windows, eller cron på Mac/Linux. Datorn måste vara på vid körningen.
   Se README.

Telegram-larmen har inte kunnat provas på riktigt härifrån. Det kräver din bot-token, och
Telegrams server är inte öppen från den här miljön. Meddelandet har provats i torrkörning.

## Beslut jag behöver från dig
1. **Bevakningslista:** vilka aktier ska ingå? Just nu BOL, INVE-B och VOLV-B.
2. **Var ska det köras?** I GitHub Actions, där jag kan lägga upp repot åt dig, eller på din egen dator?
3. **Telegram:** skapa en bot via @BotFather (2 minuter, se `swing/notify.py`). Lägg sedan token och
   chat-id som secrets i GitHub eller som miljövariabler hos dig. Skicka dem aldrig i chatten.
