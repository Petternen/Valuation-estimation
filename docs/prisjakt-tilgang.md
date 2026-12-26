# Avtalt tilgang til prisdata

## Status
- Siden 23. desember 2026 svarer Prisjakt `403 Forbidden` på hentingen, både fra GitHub og på en forespørsel som oppgir at den er et skript.
- Appen viser prisene fra 22. desember 2026 til dette er løst.
- Prisjakt har hatt et «Partner Search API» på Schibsteds utviklerportal (nå Vend). Det dukker opp i søk, men sidene ga 404 den 26. desember 2026. Schibsted avtalte i mai 2025 å selge Prisjakt til eEquity, så portalen kan være flyttet. **Endepunkter, felter og vilkår er derfor ikke bekreftet, og det er ikke skrevet noen API-klient ennå.**

## Neste steg
1. Send søknaden under via kontaktsiden til Prisjakt.
2. Når dere får nøkkel og dokumentasjon: legg nøkkelen som **Settings → Secrets → Actions** i repoet, aldri i koden.
3. Skriv en ny kilde i `scraper/` som gir varene samme form som `prisjakt.hent_produkt()`. Appen, bildefilteret og varslingen trenger ingen endring.

Sier de nei, må varene komme fra en annen avtalt kilde, for eksempel produktlister fra nettbutikker eller annonsenettverk.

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
> 1. Finnes Partner Search API fortsatt, og kan vi få tilgang for Norge?
> 2. Er det lov å lagre og vise navn, pris og bilder i et døgn?
> 3. Hva koster det, og hvilke krav har dere til kreditering?
>
> Vennlig hilsen
> [navn og kontaktinformasjon]
