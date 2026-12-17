"""Aktielistor (Yahoo-tickers).

OBS: Indexsammansättningar ändras (OMXS30 ses över två gånger per år).
Listorna nedan är ett ungefärligt urval – kontrollera mot Nasdaqs sida
(https://www.nasdaq.com/docs/global-indexes/OMXS30) och uppdatera vid behov.
Tickers som inte går att hämta hoppas över automatiskt.
"""

OMXS30 = [
    "ABB.ST", "ADDT-B.ST", "ALFA.ST", "ASSA-B.ST", "ATCO-A.ST", "ATCO-B.ST",
    "AZN.ST", "BOL.ST", "EPI-A.ST", "EQT.ST", "ERIC-B.ST", "ESSITY-B.ST",
    "EVO.ST", "GETI-B.ST", "HEXA-B.ST", "HM-B.ST", "INVE-B.ST", "LIFCO-B.ST",
    "NDA-SE.ST", "NIBE-B.ST", "SAAB-B.ST", "SAND.ST", "SCA-B.ST", "SEB-A.ST",
    "SHB-A.ST", "SKF-B.ST", "SWED-A.ST", "TEL2-B.ST", "TELIA.ST", "VOLV-B.ST",
]

# Övriga Large Cap-bolag (urval, ej komplett och ej exakt aktuell indelning)
LARGE_CAP_EXTRA = [
    "AAK.ST", "AFRY.ST", "ALIF-B.ST", "ALIV-SDB.ST", "ALLEI.ST", "ARJO-B.ST",
    "ATRLJ-B.ST", "AXFO.ST", "AZA.ST", "BALD-B.ST", "BEIJ-B.ST", "BETS-B.ST",
    "BILL.ST", "BRAV.ST", "BUFAB.ST", "CAMX.ST", "CAST.ST", "CATE.ST",
    "DOM.ST", "EKTA-B.ST", "ELUX-B.ST", "EMBRAC-B.ST", "FABG.ST",
    "HMS.ST", "HOLM-B.ST", "HPOL-B.ST", "HUFV-A.ST", "HUSQ-B.ST", "INDT.ST",
    "INDU-C.ST", "INSTAL.ST", "INTRUM.ST", "JM.ST", "KINV-B.ST", "LAGR-B.ST",
    "LATO-B.ST", "LOOMIS.ST", "LUND-B.ST", "MCOV-B.ST", "MTRS.ST", "MYCR.ST",
    "NCC-B.ST", "NOLA-B.ST", "PEAB-B.ST", "PNDX-B.ST", "SAGA-B.ST",
    "SAVE.ST", "SDIP-B.ST", "SECT-B.ST", "SECU-B.ST", "SINCH.ST", "SKA-B.ST",
    "SOBI.ST", "SSAB-A.ST", "STE-R.ST", "STOR-B.ST", "SWEC-B.ST", "SYSR.ST",
    "THULE.ST", "TREL-B.ST", "TRUE-B.ST", "VIMIAN.ST", "VITR.ST",
    "VOLCAR-B.ST", "WALL-B.ST", "WIHL.ST",
]

LARGE_CAP = OMXS30 + LARGE_CAP_EXTRA

# Jämförelseindex. ^OMX = OMXS30 kursindex (utan utdelningar).
BENCHMARK = "^OMX"


def get(name: str) -> list[str]:
    """Hämta en lista med namn: 'omxs30' eller 'largecap'."""
    return {"omxs30": OMXS30, "largecap": LARGE_CAP}[name.lower()]


# Företagsnamn för visning på webbsidan
NAMES = {
    "ABB.ST": "ABB", "ADDT-B.ST": "Addtech", "ALFA.ST": "Alfa Laval", "ASSA-B.ST": "Assa Abloy",
    "ATCO-A.ST": "Atlas Copco A", "ATCO-B.ST": "Atlas Copco B", "AZN.ST": "AstraZeneca",
    "BOL.ST": "Boliden", "EPI-A.ST": "Epiroc", "EQT.ST": "EQT", "ERIC-B.ST": "Ericsson",
    "ESSITY-B.ST": "Essity", "EVO.ST": "Evolution", "GETI-B.ST": "Getinge", "HEXA-B.ST": "Hexagon",
    "HM-B.ST": "H&M", "INVE-B.ST": "Investor", "LIFCO-B.ST": "Lifco", "NDA-SE.ST": "Nordea",
    "NIBE-B.ST": "Nibe", "SAAB-B.ST": "Saab", "SAND.ST": "Sandvik", "SCA-B.ST": "SCA",
    "SEB-A.ST": "SEB", "SHB-A.ST": "Handelsbanken", "SKF-B.ST": "SKF", "SWED-A.ST": "Swedbank",
    "TEL2-B.ST": "Tele2", "TELIA.ST": "Telia", "VOLV-B.ST": "Volvo",
    "AAK.ST": "AAK", "AFRY.ST": "AFRY", "ALIF-B.ST": "AddLife", "ALIV-SDB.ST": "Autoliv",
    "ALLEI.ST": "Alleima", "ARJO-B.ST": "Arjo", "ATRLJ-B.ST": "Atrium Ljungberg", "AXFO.ST": "Axfood",
    "AZA.ST": "Avanza", "BALD-B.ST": "Balder", "BEIJ-B.ST": "Beijer Ref", "BETS-B.ST": "Betsson",
    "BILL.ST": "Billerud", "BRAV.ST": "Bravida", "BUFAB.ST": "Bufab", "CAMX.ST": "Camurus",
    "CAST.ST": "Castellum", "CATE.ST": "Catena", "DOM.ST": "Dometic", "EKTA-B.ST": "Elekta",
    "ELUX-B.ST": "Electrolux", "EMBRAC-B.ST": "Embracer", "FABG.ST": "Fabege",
    "HMS.ST": "HMS Networks", "HOLM-B.ST": "Holmen", "HPOL-B.ST": "Hexpol",
    "HUFV-A.ST": "Hufvudstaden", "HUSQ-B.ST": "Husqvarna", "INDT.ST": "Indutrade",
    "INDU-C.ST": "Industrivärden", "INSTAL.ST": "Instalco", "INTRUM.ST": "Intrum", "JM.ST": "JM",
    "KINV-B.ST": "Kinnevik", "LAGR-B.ST": "Lagercrantz", "LATO-B.ST": "Latour", "LOOMIS.ST": "Loomis",
    "LUND-B.ST": "Lundbergföretagen", "MCOV-B.ST": "Medicover", "MTRS.ST": "Munters",
    "MYCR.ST": "Mycronic", "NCC-B.ST": "NCC", "NOLA-B.ST": "Nolato", "PEAB-B.ST": "Peab",
    "PNDX-B.ST": "Pandox", "SAGA-B.ST": "Sagax", "SAVE.ST": "Nordnet", "SDIP-B.ST": "Sdiptech",
    "SECT-B.ST": "Sectra", "SECU-B.ST": "Securitas", "SINCH.ST": "Sinch", "SKA-B.ST": "Skanska",
    "SOBI.ST": "Sobi", "SSAB-A.ST": "SSAB", "STE-R.ST": "Stora Enso", "STOR-B.ST": "Storskogen",
    "SWEC-B.ST": "Sweco", "SYSR.ST": "Systemair", "THULE.ST": "Thule", "TREL-B.ST": "Trelleborg",
    "TRUE-B.ST": "Truecaller", "VIMIAN.ST": "Vimian", "VITR.ST": "Vitrolife",
    "VOLCAR-B.ST": "Volvo Cars", "WALL-B.ST": "Wallenstam", "WIHL.ST": "Wihlborgs",
}


def name(ticker: str) -> str:
    return NAMES.get(ticker, ticker.replace(".ST", ""))
