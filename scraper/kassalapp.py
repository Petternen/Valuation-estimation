"""Henter dagligvarer fra Kassalapp sitt API (https://kassal.app/api). Kun stdlib.

Nøkkelen leses fra miljøvariabelen KASSALAPP_NOKKEL og skal aldri ligge i koden.
Vilkår vi følger (https://kassal.app/api/faq, lest 26. desember 2026):
- Hobby er gratis for tjenester uten inntekter: 60 kall i minuttet og 10 000 i måneden.
- Rå-uttrekk og prishistorikk skal ikke legges ut. Bare de få varene spillet bruker lagres, uten historikk.
- Legemidler krever egne regler for bilde og omtale, så de er utelatt. Det er også alkohol og tobakk.
"""
import json
import os
import random
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import prisjakt

API = "https://kassal.app/api/v1/products"
KILDE = "kassalapp"
GRUPPENAVN = "Dagligvarer"
BUTIKKER = ("MENY_NO", "SPAR_NO", "ODA_NO")
MAKS_ALDER = timedelta(days=3)   # varer som går ut av sortimentet blir liggende med siste kjente pris
MIN_PRIS = 15
MAKS_KALL = 8                    # per kategori
PAUSE = (1.1, 2.5)               # tilfeldig antall sekunder mellom kall. Minst 1,1 holder oss under 60 i minuttet

# slug: (visningsnavn, søk mot Kassalapps kategorinavn, øverste kategori varen må ligge i)
KATEGORIER_API = {
    "dagligvare-ost": ("Ost", ("Gulost", "Hvitmuggost", "Brunost", "Smøreoster"), {"Ost"}),
    "dagligvare-kjott": ("Kjøtt og kylling", ("Kjøttdeig", "Pølser", "Storfekjøtt", "Kylling"), {"Kjøtt", "Kylling og fjærkre"}),
    "dagligvare-fisk": ("Fisk og skalldyr", ("Fisk", "Skalldyr"), {"Fisk & skalldyr", "Fisk/Skalldyr"}),
    "dagligvare-palegg": ("Pålegg og frokost", ("Frokostblandinger", "Søtpålegg", "Spekemat", "Syltetøy"), {"Pålegg & frokost", "Frokost/Pålegg"}),
    "dagligvare-meieri": ("Meieri og egg", ("Yoghurt", "Smør", "Egg", "Melk"), {"Meieri & egg", "Meieriprodukter"}),
    "dagligvare-bakervarer": ("Brød og bakst", ("Brød", "Knekkebrød", "Kaker"), {"Bakeri", "Bakerivarer"}),
    "dagligvare-middag": ("Middag", ("Pizza", "Taco", "Ferdigmåltider", "Pasta"), {"Middag"}),
    "dagligvare-kaffe": ("Kaffe", ("Filtermalt kaffe", "Hele kaffebønner", "Kaffekapsler", "Instant kaffe"), {"Drikke", "Drikkevarer"}),
    "dagligvare-drikke": ("Brus og juice", ("Brus", "Juice", "Saft"), {"Drikke", "Drikkevarer"}),
    "dagligvare-snacks": ("Snacks og godteri", ("Sjokolade", "Godteri", "Snacks", "Nøtter"), {"Snacks & godteri", "Snacks/Godteri"}),
    "dagligvare-is": ("Is og dessert", ("Dessertis", "Småis", "Smådesserter", "Dessertsauser"), {"Dessert"}),
    "dagligvare-frukt-gront": ("Frukt og grønt", ("Frukt", "Grønnsaker", "Bær", "Poteter"), {"Frukt & grønt", "Frukt/Grønt"}),
    "dagligvare-barn": ("Barneprodukter", ("Bleier", "Barnemat", "Barnegrøt", "Babypleie"), {"Barneprodukter", "Barn"}),
    "dagligvare-dyr": ("Dyremat", ("Kattemat", "Hundemat", "Fuglemat"), {"Dyr", "Dyreprodukter"}),
    "dagligvare-renhold": ("Vask og renhold", ("Klesvask", "Renhold", "Poser"), {"Hus & hjem", "Hus/Hjem Artikler"}),
}
KATEGORIER = {s: v[0] for s, v in KATEGORIER_API.items()}
# Kategorier i samme gren som ikke hører hjemme i spillkategorien
BARE_LEDD = {
    "dagligvare-kaffe": re.compile(r"kaffe(?!filter)", re.I),
    "dagligvare-drikke": re.compile(r"brus|juice|saft|leskedrikk|iste", re.I),
}
UTELAT = re.compile(r"\b(øl|pils|cider|\w*vin|drinkmix|ferdigdrink|toddy|sprit|snus|tobakk|sigaretter|nikotin\w*|energidrikk|apotekvarer|morsmelk\w*)\b", re.I)
# Uten mengde i navnet er prisen umulig å gjette, og er ofte en kilopris
MENGDE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:g|gr|kg|ml|cl|dl|l|ltr|liter|stk|pk|kapsler|poser|ruller|vask)\b", re.I)
# Løsvekt har ikke én pris, og «maks 10 per kunde» tyder på kampanje
UTELAT_NAVN = re.compile(r"\bca\b|\bpr\.?\s*kg\b|\bper\s*kg\b|løsvekt|per kunde|filterpose|kaffefilter", re.I)


class FeilNokkel(Exception):
    """Kassalapp godtar ikke nøkkelen (HTTP 401/403)."""


def nokkel():
    return os.environ.get("KASSALAPP_NOKKEL", "").strip()


def _hent(**param):
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(param), headers={
        "Authorization": "Bearer " + nokkel(), "Accept": "application/json", "User-Agent": prisjakt.UA})
    for forsok in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r).get("data") or []
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise FeilNokkel("HTTP %d" % e.code) from e
            if e.code != 429 or forsok == 2:
                raise
            try:
                vent = int(e.headers.get("Retry-After") or 60)
            except ValueError:
                vent = 60
            time.sleep(min(vent, 90))
    return []


def _tid(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def til_vare(p, slug, naa=None):
    """Gjør en vare fra API-et om til samme form som prisjakt.hent_produkt(), eller None hvis den ikke passer."""
    naa = naa or datetime.now(timezone.utc)
    try:
        ledd = [c["name"] for c in p.get("category") or []]
        navn = re.sub(r"\s+", " ", p.get("name") or "").strip()
        pris, historikk = p.get("current_price"), p.get("price_history") or []
        if not ledd or ledd[0] not in KATEGORIER_API[slug][2]:
            return None
        if slug in BARE_LEDD and not any(BARE_LEDD[slug].search(x) for x in ledd[1:]):
            return None
        if p.get("is_medicine") or any(UTELAT.search(x) for x in [navn, *ledd]):
            return None
        if not MENGDE.search(navn) or UTELAT_NAVN.search(navn):
            return None
        if not p.get("image") or not (p.get("store") or {}).get("name") or not historikk:
            return None
        if not pris or pris < MIN_PRIS:
            return None
        # Hver kontroll av prisen gir en ny rad, så første rad sier når den sist ble bekreftet
        sjekket = _tid(historikk[0]["date"])
        if naa - sjekket > MAKS_ALDER:
            return None
        # Ordinær pris: lik det varen vanligvis koster, ikke et kortvarig prisfall
        if abs(pris - statistics.median(h["price"] for h in historikk)) > 0.01:
            return None
    except (KeyError, TypeError, ValueError, AttributeError):
        return None  # én ufullstendig vare skal ikke felle hele kategorien
    merke = (p.get("brand") or "").strip()
    if merke and merke.lower() not in navn.lower():
        navn = "%s %s" % (merke, navn)  # Oda har merket i et eget felt
    tilbud = {"butikk": p["store"]["name"], "pris": pris, "frakt": 0, "url": p.get("url"), "tilbudsnavn": navn}
    if p.get("deposit"):
        tilbud["pant"] = p["deposit"]
    return {
        "id": "k%s" % p["id"], "kilde": KILDE, "navn": prisjakt._uten_pris(navn), "bilder": [p["image"]],
        "tilbud": tilbud, "totalpris": pris, "hentet": sjekket.isoformat(timespec="seconds"),
        "inkl_mva": True, "valuta": "NOK", "kategori": slug,
    }


def hent_kategori(slug, antall, pause=PAUSE):
    """Henter opptil `antall` varer, spredt på butikker og underkategorier."""
    kall = [(sok, butikk) for sok in KATEGORIER_API[slug][1] for butikk in BUTIKKER]
    random.shuffle(kall)
    funnet, bolker = set(), []
    for sok, butikk in kall[:MAKS_KALL]:
        try:
            rader = _hent(category=sok, store=butikk, size=100, unique=1, exclude_without_ean=1)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise
            print("  %s: søket «%s» feilet (HTTP %d)" % (slug, sok, e.code), file=sys.stderr, flush=True)
            rader = []  # ett dårlig søk skal ikke felle hele kategorien
        time.sleep(random.uniform(*pause))
        bolk = []
        for p in rader:
            vare = til_vare(p, slug)
            n = p.get("ean") or p.get("id")
            if vare and n not in funnet:
                funnet.add(n)
                bolk.append(vare)
        random.shuffle(bolk)
        if bolk:
            bolker.append(bolk)
        if len(bolker) >= 4 and len(funnet) >= antall * 2:
            break
    ut = []
    while bolker and len(ut) < antall:   # én fra hver bolk om gangen
        for b in bolker:
            if len(ut) < antall:
                ut.append(b.pop())
        bolker = [b for b in bolker if b]
    print("  %s: %d varer (av %d som passet)" % (slug, len(ut), len(funnet)), file=sys.stderr, flush=True)
    return ut


def hent_alle(slugs, antall):
    """slug -> varer. Feiler én kategori, fortsetter vi med resten. Feil nøkkel stopper alt."""
    ut = {}
    for slug in slugs:
        try:
            ut[slug] = hent_kategori(slug, antall)
        except FeilNokkel:
            raise
        except (OSError, ValueError) as e:
            print("  %s: feilet (%s)" % (slug, e), file=sys.stderr, flush=True)
            ut[slug] = []
    return ut
