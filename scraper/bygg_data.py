"""Bygger app/data/produkter.json: et ferskt utvalg varer med priser fra Prisjakt.no og Kassalapp.

Appen på mobil og nettbrett kan ikke hente fra Prisjakt direkte (nettleseren blokkerer det),
så dette skriptet kjøres jevnlig av GitHub Actions og legger resultatet ved siden av appen.

  python3 scraper/bygg_data.py                      # alle kategorier, 10 varer i hver
  python3 scraper/bygg_data.py --kategorier tv,lego --per-kategori 2 --ut /tmp/test.json

Kategorier som ikke gir noe denne gangen, beholder varene fra forrige datasett (med sitt
opprinnelige «hentet»-tidspunkt), så appen aldri mister en kategori på grunn av et midlertidig brudd.
Kildene er uavhengige: svikter Prisjakt, fornyes dagligvarene likevel, og omvendt.
Dagligvarene krever en API-nøkkel i miljøvariabelen KASSALAPP_NOKKEL. Uten den hoppes de over.
"""
import argparse
import json
import os
import random
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bildefilter  # noqa: E402
import kassalapp  # noqa: E402
import prisjakt  # noqa: E402

ROT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _grupper():
    """Prisjakts grupper med dagligvarene rett før elektronikken, som er av som standard og ligger sist."""
    ut = {}
    for navn, kategorier in prisjakt.GRUPPER.items():
        if navn == "Elektronikk og teknikk":
            ut[kassalapp.GRUPPENAVN] = kassalapp.KATEGORIER
        ut[navn] = kategorier
    return ut


GRUPPER = _grupper()
KATEGORIER = {s: n for g in GRUPPER.values() for s, n in g.items()}
HVILETID = timedelta(hours=18)  # minste tid mellom to hentinger fra Prisjakt
STANDARD_UT = os.path.join(ROT, "app", "data", "produkter.json")


def logg(*a):
    print(*a, file=sys.stderr, flush=True)


def meld_arsak(arsak):
    """Forteller GitHub Actions hvorfor prisene ikke ble fornyet, så varselet kan si det rett ut."""
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"arsak={arsak}\n")


def hent_kategori(slug, antall, forsok, pause):
    """Henter opptil `antall` gyldige varer fra én kategori."""
    try:
        liste = prisjakt.hent_produktliste(slug)
    except Exception as e:  # nettverk, 404 osv.
        logg(f"  {slug}: produktlisten feilet ({e})")
        return slug, []
    time.sleep(pause)
    random.shuffle(liste)
    ut = []
    for p in liste[:forsok]:
        if len(ut) >= antall:
            break
        try:
            res = prisjakt.hent_produkt(p["id"])
        except Exception as e:
            logg(f"  {slug}: {p['id']} feilet ({e})")
            res = None
            if prisjakt.er_avvist():
                return slug, []  # heller hele gårsdagens kategori enn noen få varer
        time.sleep(pause)
        if res:
            ut.append(prisjakt.ferdig(res, slug, p["navn"]))
    logg(f"  {slug}: {len(ut)} varer (av {len(liste)} i listen)")
    return slug, ut


def skaansomt_utvalg(slugs, forrige, sist, naa=None):
    """Kategoriene vi spør Prisjakt om nå: halvparten, de eldste først. Ingen hvis vi nettopp har hentet.

    Hver kategori fornyes da annenhver dag, og en publisering av ny kode gir ikke en ekstra henting."""
    try:
        if (naa or datetime.now(timezone.utc)) - datetime.fromisoformat(sist) < HVILETID:
            return []
    except (TypeError, ValueError):
        pass  # aldri hentet
    alder = {s: min((p.get("hentet") or "" for p in forrige.get(s, [])), default="") for s in slugs}
    return sorted(slugs, key=alder.get)[:(len(slugs) + 1) // 2]


def rydd_bilder(produkter, trader=8):
    """Fjerner reklame, infografikk, tegninger, utmerkelser, dårlige og doble bilder fra galleriene."""
    if bildefilter.Image is None:
        logg("Bildefilter: Pillow mangler – bildene beholdes som de er.")
        return
    start = time.time()
    filt = bildefilter.Bildefilter()
    for_, etter, grunner = 0, 0, {}
    with ThreadPoolExecutor(max_workers=trader) as ex:
        for i, p in enumerate(produkter):
            urls = p["bilder"]
            lastet = dict(zip(urls, ex.map(lambda u: bildefilter.hent_bilde(u, prisjakt.UA), urls)))
            try:
                beholdt, rapport = filt.rydd(urls, p["kategori"], lastet.get)
            except Exception as e:  # én vare som feiler skal ikke stoppe hele hentingen
                logg(f"  bilder for {p['id']} feilet ({e}) – beholder dem som de er")
                beholdt, rapport = [], []
            if beholdt:  # tomt betyr at ingen bilder lot seg laste – behold da det vi hadde
                p["bilder"] = beholdt
            else:
                p["bilder"] = urls[:bildefilter.MAKS_BILDER]
            for_ += len(urls)
            etter += len(p["bilder"])
            for _, grunn in rapport:
                if grunn:
                    k = grunn.split(" (")[0]
                    grunner[k] = grunner.get(k, 0) + 1
            if (i + 1) % 50 == 0:
                logg(f"  bilder: {i + 1}/{len(produkter)} varer")
    logg(f"Bildefilter ({'modell' if filt.aktiv else 'bare oppløsning'}) på {time.time() - start:.0f} s: "
         f"{for_} bilder inn, {etter} beholdt")
    for k, n in sorted(grunner.items(), key=lambda x: -x[1]):
        logg(f"  fjernet {n:4d}: {k}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ut", default=STANDARD_UT)
    ap.add_argument("--kategorier", help="kommaseparert liste med slugs (standard: alle)")
    ap.add_argument("--per-kategori", type=int, default=10)
    ap.add_argument("--per-dagligvare", type=int, default=25, help="varer per dagligvarekategori")
    ap.add_argument("--forsok", type=int, default=20, help="maks varer å prøve per kategori")
    ap.add_argument("--trader", type=int, default=1, help="parallelle kategorier hos Prisjakt")
    ap.add_argument("--pause", type=float, default=1.5, help="sekunder mellom forespørsler per tråd")
    ap.add_argument("--min-varer", type=int, default=50, help="avbryt uten å skrive hvis færre totalt")
    ap.add_argument("--behold-fra", default=None, help="forrige datasett (standard: --ut hvis den finnes)")
    ap.add_argument("--uten-bildefilter", action="store_true", help="hopp over bildemodellen (bare for rask testing)")
    a = ap.parse_args()

    slugs = a.kategorier.split(",") if a.kategorier else list(KATEGORIER)
    ukjent = [s for s in slugs if s not in KATEGORIER]
    if ukjent:
        ap.error("ukjente kategorier: " + ", ".join(ukjent))

    forrige, forrige_kilder = {}, {}
    kilde = a.behold_fra or a.ut
    if os.path.exists(kilde):
        try:
            with open(kilde, encoding="utf-8") as f:
                gammel = json.load(f)
            for p in gammel.get("produkter", []):
                forrige.setdefault(p["kategori"], []).append(p)
            forrige_kilder = gammel.get("kilder") or {"prisjakt": gammel.get("generert")}
        except (ValueError, OSError, KeyError) as e:
            logg(f"Kunne ikke lese forrige datasett ({e}) – fortsetter uten")

    logg(f"Henter {len(slugs)} kategorier, {a.per_kategori} varer i hver ({a.per_dagligvare} for dagligvarer) …")
    start = time.time()
    naa = datetime.now(timezone.utc).isoformat(timespec="seconds")
    kilder, arsaker, resultat = dict(forrige_kilder), [], {}

    fra_prisjakt = [s for s in slugs if s in prisjakt.KATEGORIER]
    if fra_prisjakt and not a.kategorier:
        fra_prisjakt = skaansomt_utvalg(fra_prisjakt, forrige, forrige_kilder.get("prisjakt"))
        logg(f"Prisjakt: henter {len(fra_prisjakt)} kategorier i denne kjøringen.")
    if fra_prisjakt:
        with ThreadPoolExecutor(max_workers=max(1, a.trader)) as ex:
            svar = dict(ex.map(lambda s: hent_kategori(s, a.per_kategori, a.forsok, a.pause), fra_prisjakt))
        ferske = sum(map(len, svar.values()))
        if ferske < min(a.min_varer, a.per_kategori * len(fra_prisjakt)):
            logg(f"For få ferske varer fra Prisjakt ({ferske}) – beholder de forrige.")
            arsaker.append("avvist" if prisjakt.er_avvist() else "for-faa")
        else:
            resultat.update(svar)
            kilder["prisjakt"] = naa
            if sum(not v for v in svar.values()) > len(fra_prisjakt) / 2:
                arsaker.append("avvist" if prisjakt.er_avvist() else "delvis")

    fra_kassalapp = [s for s in slugs if s in kassalapp.KATEGORIER]
    if fra_kassalapp and not kassalapp.nokkel():
        logg("Dagligvarer: KASSALAPP_NOKKEL mangler – hopper over.")
        if any(forrige.get(s) for s in fra_kassalapp):
            arsaker.append("kassalapp")  # vi har hatt dagligvarer, så nøkkelen er blitt borte
    elif fra_kassalapp:
        try:
            svar = kassalapp.hent_alle(fra_kassalapp, a.per_dagligvare)
        except kassalapp.FeilNokkel as e:
            logg(f"Dagligvarer: nøkkelen ble ikke godtatt ({e}).")
            svar = {}
        if sum(map(len, svar.values())) < a.per_dagligvare * len(fra_kassalapp) / 3:  # små kategorier har ikke 25 som passer
            logg("For få ferske dagligvarer – beholder de forrige.")
            arsaker.append("kassalapp")
        else:
            resultat.update(svar)
            kilder["kassalapp"] = naa

    if not a.uten_bildefilter:
        # Ett bilde beholdes uansett, så det er ingenting å velge mellom (gjelder alle dagligvarene)
        rydd_bilder([p for liste in resultat.values() for p in liste if len(p["bilder"]) > 1])

    produkter, ferske, beholdt = [], 0, []
    for slug in KATEGORIER:  # fast rekkefølge
        if slug in resultat and resultat[slug]:
            produkter += resultat[slug]
            ferske += len(resultat[slug])
        elif forrige.get(slug):
            produkter += forrige[slug]
            beholdt.append(slug)

    logg(f"Ferdig på {time.time() - start:.0f} s: {ferske} ferske varer, beholdt {len(beholdt)} kategorier fra forrige datasett"
         + (f" ({', '.join(beholdt)})" if beholdt else ""))
    if not ferske:
        if not arsaker and forrige:
            logg("Ingen kilder skulle fornyes nå – beholder datasettet.")
            return 0
        meld_arsak(",".join(arsaker))
        logg("Ingen ferske varer – skriver ikke nytt datasett.")
        return 2

    data = {
        "versjon": 1,
        "generert": naa,
        "kilder": kilder,  # når hver kilde sist ga nye priser
        "regler": "Ny vare, på lager, ordinær pris uten rabatt eller kampanje. Totalpris = varepris + billigste frakt, inkl. mva. Dagligvarer: vanlig pris uten medlemsrabatt og pant.",
        "grupper": GRUPPER,
        "standard_av": sorted(prisjakt.STANDARD_AV),
        "produkter": produkter,
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.ut)), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(a.ut)), suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, a.ut)
    os.chmod(a.ut, 0o644)
    logg(f"Skrev {len(produkter)} varer til {a.ut}")
    # Meldes sist: krasjer noe før dette, er årsaken ukjent, og varselet blir rødt
    if arsaker:
        meld_arsak(",".join(arsaker))
    return 0


if __name__ == "__main__":
    sys.exit(main())
