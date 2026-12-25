"""Vad marknaden brukar titta på i en rapport – per sektor och för bolagen i bevakningslistan.

Det här är skriven text, inte data: allmänna nyckeltal som brukar styra kursen
på rapportdagen. Kontrollera gärna mot bolagets senaste rapport och DI:s
förhandsartiklar ("inför rapporten"), där analytikernas förväntningar på de
viktigaste raderna brukar stå.

Lägg till eller ändra fritt: nyckeln är Yahoo-tickern (t.ex. "BOL.ST").
"""

GENERAL = [
    "Utsikterna och vd:ns kommentar om efterfrågan – flyttar ofta kursen mer än själva kvartalssiffran.",
    "Siffrorna mot förväntningarna, inte mot förra året: ett \"bra\" kvartal kan ge kursfall om "
    "marknaden väntat sig mer.",
    "Valutaeffekter: en stark krona minskar exportbolagens intäkter i kronor.",
]

SECTOR = {
    "Industri": ["Orderingång (framtida försäljning) och organisk tillväxt",
                 "Rörelsemarginal", "Kommentarer om efterfrågan per region och kundsegment"],
    "Finans": ["Räntenetto och provisionsnetto", "Kreditförluster", "Kostnader",
               "Kapitalbuffert och utdelningsutrymme"],
    "Fastigheter": ["Förvaltningsresultat", "Värdeförändringar på fastigheterna",
                    "Uthyrningsgrad", "Belåningsgrad och räntekostnader"],
    "Råvaror": ["Priser på bolagets råvaror under kvartalet", "Produktionsvolymer",
                "Kostnadsläge", "Investeringsplaner"],
    "Hälsovård": ["Organisk försäljningstillväxt", "Marginal",
                  "Nya produkter, studieresultat och myndighetsbeslut", "Prognos för året"],
    "Teknik": ["Organisk tillväxt", "Marginal", "Orderingång eller återkommande intäkter"],
    "Sällanköp": ["Försäljningstillväxt (jämförbara enheter / lokala valutor)", "Bruttomarginal",
                  "Lagernivåer", "Hur nästa kvartal har börjat"],
    "Dagligvaror": ["Volymtillväxt kontra prishöjningar", "Bruttomarginal", "Råvarukostnader"],
    "Telekom & media": ["Tjänsteintäkter och kundtillväxt", "EBITDA-marginal", "Kassaflöde"],
    "Energi": ["Energipriser och volymer", "Marginal"],
    "Kraftförsörjning": ["Elpriser och produktion", "Marginal"],
}

COMPANY = {
    "BOL.ST": ["Metallpriser (koppar, zink, guld m.fl.) och kronkursen under kvartalet",
               "Produktion och halter i gruvorna, volymer i smältverken",
               "Kostnader och investeringsnivå"],
    "INVE-B.ST": ["Substansvärdet (värdet av innehaven) och substansrabatten",
                  "Utvecklingen i de onoterade bolagen (Patricia Industries)",
                  "Köp och försäljningar av innehav"],
    "VOLV-B.ST": ["Orderingång och leveranser av lastbilar, särskilt Europa och Nordamerika",
                  "Rörelsemarginal", "Bolagets syn på marknadens storlek kommande år"],
    "AZN.ST": ["Försäljning per terapiområde och för de största läkemedlen",
               "Nyheter från forskningsportföljen (studieresultat, godkännanden)",
               "Prognosen för helåret (bolaget redovisar i USD)"],
    "ABB.ST": ["Orderingång och organisk tillväxt", "Rörelsemarginal",
               "Efterfrågan inom elektrifiering och automation, t.ex. datacenter"],
    "ATCO-A.ST": ["Orderingång, särskilt kompressorer och vakuumteknik (halvledare)",
                  "Rörelsemarginal", "Kommentarer om efterfrågan framåt"],
    "SAAB-B.ST": ["Orderingång och orderstock", "Organisk försäljningstillväxt",
                  "Rörelsemarginal och kassaflöde"],
    "ERIC-B.ST": ["Försäljning per region, särskilt Nordamerika", "Bruttomarginal",
                  "Kassaflöde och syn på operatörernas investeringar"],
    "HEXA-B.ST": ["Organisk tillväxt", "Marginal", "Andel återkommande intäkter (mjukvara)"],
    "EVO.ST": ["Intäktstillväxt per region", "EBITDA-marginal",
               "Regleringsfrågor och spelmarknader"],
    "HM-B.ST": ["Försäljningstillväxt i lokala valutor", "Bruttomarginal", "Kostnadskontroll",
                "Försäljningen i början av nästa kvartal"],
    "EQT.ST": ["Avgiftsgenererande kapital och kapitalanskaffning till nya fonder",
               "Försäljningar av bolag (exits) och carried interest",
               "Marginal på förvaltningsavgifterna (bolaget redovisar i EUR)"],
    "SEB-A.ST": ["Räntenetto (påverkas av räntenivån)", "Provisionsnetto",
                 "Kreditförluster", "Kapital och utdelning/återköp"],
    "SAND.ST": ["Orderingång, uppdelad på gruvor och verkstadsindustri",
                "Organisk tillväxt", "Rörelsemarginal"],
    "NIBE-B.ST": ["Efterfrågan på värmepumpar i Europa", "Lagernivåer hos återförsäljare",
                  "Rörelsemarginal"],
    "SINCH.ST": ["Bruttovinst och organisk tillväxt", "Justerad EBITDA", "Kassaflöde"],
}


def watch_points(ticker: str, sector: str | None) -> tuple[list[str], str]:
    """Returnerar (punkter, källa) där källa är 'bolag', 'sektor' eller 'allmänt'."""
    if ticker in COMPANY:
        return COMPANY[ticker], "bolag"
    if sector in SECTOR:
        return SECTOR[sector], "sektor"
    return [], "allmänt"
