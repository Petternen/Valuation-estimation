# Avtalt tilgang til prisdata

## Status (26. desember 2026)
- Siden 23. desember 2026 svarer Prisjakt `403 Forbidden` på den første forespørselen i hver kjøring. 22. desember ga hentingen 753 varer uten én avvisning.
- Navnet på skriptet er ikke årsaken. 23. desember utga det seg fortsatt for å være Chrome og ble avvist. Nå oppgir det at det er et skript, og blir også avvist.
- Vi prøver ikke å komme rundt sperren (annet navn, proxy, annen maskin). Løsningen er avtalt tilgang.
- Den publiserte appen viser prisene fra 22. desember. Reserven i repoet (`app/data/produkter.json`) har de samme prisene og brukes hvis den publiserte filen ikke kan leses.

## Avtalte kilder
| Kilde | Dekker | Pris og grenser | Status |
|---|---|---|---|
| [Prisjakt Partner Search API](https://vend.com/api-portal/73a598fc-e854-4cb7-bea6-a4c899c8cb73/prisjakt-partner-search-api) | Tilbud fra butikker, på tvers av kategorier | Ukjent | **Førstevalg.** Krever klient-ID og hemmelighet. [Vilkårene](https://vend.com/api-portal/73a598fc-e854-4cb7-bea6-a4c899c8cb73/prisjakt-partner-search-api/minor/0.15/pages/.terms/) viser til egne regler for mellomlagring og oppdatering |
| [Kassalapp](https://kassal.app/api) | Bare norske dagligvarer | [Hobby](https://kassal.app/api/faq): gratis, 60 kall/min, 10 000 kall/md., ikke kommersiell bruk. Business: 750 kr/md. ekskl. mva | **I bruk** for gruppen «Dagligvarer» (`scraper/kassalapp.py`). Erstatter ikke de andre kategoriene |
| [Adtraction](https://help.adtraction.com/en/articles/13398866-product-feeds-via-adtraction) | Produktlister (XML) fra butikkene i nettverket | Ukjent | Reserve hvis Prisjakt sier nei. Annonsenettverk, så appen kan bli regnet som kommersiell |

Kassalapp er kontrollert mot API-et og vilkårene. For Prisjakt og Adtraction er opplysningene bare lest gjennom søketreff, så kontroller dem først. Felter for frakt, lagerstatus og bilder er ikke bekreftet for dem.

En tredje vei er å spørre butikkene direkte, se [nettbutikker-foresporsel.md](nettbutikker-foresporsel.md).

## Neste steg
1. Send søknaden under til Prisjakt.
2. Når dere får nøkkel og dokumentasjon: legg nøkkelen som **Settings → Secrets → Actions** i repoet, aldri i koden.
3. Skriv en ny kilde i `scraper/` som gir varene samme form som `prisjakt.hent_produkt()`. Appen, bildefilteret og varslingen trenger ingen endring.

## Søknad (utkast)
> **Emne:** Tilgang til Partner Search API for et prisspill
>
> Hei,
>
> Vi har laget Prisgjett, et gratis spill der man gjetter prisen på ekte varer fra norske nettbutikker: https://petternen.github.io/Valuation-estimation/
>
> Prisene er hentet fra produktsidene deres én gang i døgnet. Det ser ut til at dere nå avviser slik henting, og vi vil gjerne ha en avtalt løsning i stedet.
>
> - **Behov:** ca. 750 varer i 76 kategorier, én oppdatering i døgnet. For hver vare: navn, bilder, pris, frakt, lagerstatus, tilstand og butikk.
> - **Visning:** «Priser fra Prisjakt.no» på forsiden, og lenke til varen hos dere etter hver runde.
> - **Kommersielt:** Spillet er gratis og har ingen annonser.
>
> Vi lurer på:
> 1. Kan vi få klient-ID og hemmelighet til Partner Search API, og dekker det Norge med frakt, lagerstatus og bilder?
> 2. Er det lov å lagre og vise navn, pris og bilder i et døgn?
> 3. Hva koster det, og hvilke krav har dere til kreditering?
>
> Vennlig hilsen
> [navn og kontaktinformasjon]
