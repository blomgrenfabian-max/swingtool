# Fas 4 – olika regler för olika bolag?

**Frågan:** En teknisk regel som fungerar på alla bolag hittade vi inte. Kanske fungerar
olika regler på olika bolag – EQT trendar, andra studsar?

**Svaret:** Nej, inte på ett sätt som går att lita på. Regeln som var bäst för ett bolag
2013–2019 var i snitt inte bättre än slumpen 2020–2026.

## Så testades det

- 96 Large Cap-bolag, justerade kurser, bara långa affärer (aktie eller bull-certifikat).
- 7 regler per bolag:

  | Regel | Köp | Sälj |
  |---|---|---|
  | utbrott_trail | stänger över motstånd | släpande stopp 3 ATR |
  | utbrott_kort | stänger över motstånd | efter 10 dagar |
  | stöd_studs | studs på stöd i upptrend | efter 10 dagar |
  | topp50_trail | ny 50-dagarstopp i upptrend | släpande stopp 3 ATR |
  | ma50_kors | korsar upp över MA50 i upptrend | stänger under MA50 |
  | översåld | RSI under 30 | RSI över 50 (max 20 dagar) |
  | rekyl_upptrend | RSI under 40 i upptrend | RSI över 55 (max 20 dagar) |

- **Fördel** = avkastning per dag i positionen minus samma mått för *slumpvisa* köp
  på samma bolag med *samma* säljregel. Då jämförs bara själva köpsignalen.
  Siffrorna anges i %/år i marknaden.
- **Träning 2013–2019:** välj den regel som hade störst fördel för varje bolag
  (minst 8 affärer). **Test 2020–2026:** mät bara den valda regeln.
- Bolag med för kort historik (EQT, noterat 2019) kunde inte testas ärligt.

## Resultat

| | |
|---|---|
| Fördel för vald regel i **träning** | **+34 %/år** |
| Fördel för vald regel i **test** | **−1 %/år** (95 % KI −9 till +7) |
| Snitt av alla regler i test | −4 %/år |
| Vald regel minus snittregel i test | +3 %/år (95 % KI −4 till +10) |
| Valda regeln slog slumpen i test | 51 % av bolagen |
| Rangkorrelation träning → test, inom bolag | +0,06 (p = 0,12) |
| Valda regeln netto efter kostnader i test | −2,5 %/år (köp och behåll ≈ +10 %/år) |

Det mesta av "fördelen" i träningen var tur: när man väljer det bästa av 7 försök per bolag
hittar man nästan alltid något som ser bra ut. Ett svagt positivt samband (+0,06) finns
kanske, men det är för litet för att skilja från slumpen och för litet för att betala
kostnaderna.

De tio starkaste fallen i träningen (+70 till +110 %/år) gav allt från −20 till +140 %/år
i testet – ett i stort sett slumpmässigt utfall.

Ingen regel var heller bra i snitt över alla bolag i testet. Bara `ma50_kors` var positiv
(+3 %/år), men den var negativ i träningen och hade alltså inte valts.

![Träning mot test](output/fas4_perstock.png)

## En rättelse under arbetet

Första versionen mätte fördel **per affär**. Då såg regeln "översåld" ut att hålla
(+0,66 % per affär i test). Det var fel: slumpköp med säljregeln "RSI över 50" säljs ofta
direkt, eftersom RSI redan är över 50, medan regelns affärer låg kvar i ~13 dagar i en
stigande marknad. Mätt rättvist per dag i positionen försvann fördelen (+17 %/år i träning,
−4 %/år i test).

## Varför "tydliga rörelser" i grafen inte räcker

- **Få affärer:** 10–50 per bolag och period. Med så få avgör några enstaka affärer resultatet.
- **Många försök:** 87 bolag × 7 regler = 558 försök. Ett fyrtiotal ser starka ut av ren tur.
- **Efterhandsseende:** i grafen ser man de utbrott som höll. I realtid såg de som misslyckades
  likadana ut.

## Slutsats

Att välja regel per bolag efter historiken gav ingen fördel som håller. Sidan fortsätter som
**analysstöd**: den visar nivåer, trend och händelser, och bedömningen gör du själv,
gärna tillsammans med det fundamentala.

Kör testet själv: `python scripts/perstock.py` (~7 min). Resultat i `output/fas4_perstock_*`.
