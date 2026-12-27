"""Varsler når den daglige prishentingen svikter. Kjøres av .github/workflows/pages.yml etter publisering.

Feilet hentingen: oppretter (eller oppdaterer) én GitHub-sak. Kjøringen blir rød første gang en årsak dukker opp.
Står alle årsakene allerede i den åpne saken, blir den grønn med en advarsel, så nye feil ikke drukner i kjente.
Ukjente feil gir alltid rød kjøring.
Virket den: lukker saken hvis den er åpen.
"""
import json
import os
import subprocess
import sys

ROT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TITTEL = "Prisene oppdateres ikke"
ARSAKER = {
    "avvist": "Prisjakt avviser automatiske forespørsler (HTTP 403/429). Neste steg er en avtale med dem, se `docs/prisjakt-tilgang.md`.",
    "for-faa": "Hentingen ga for få gyldige varer. Prisjakt kan ha endret sidene sine.",
    "delvis": "Mer enn halvparten av kategoriene ga ingen nye varer og viser gamle priser.",
    "kassalapp": "Dagligvarene fra Kassalapp ble ikke fornyet. Sjekk at nøkkelen i Settings → Secrets → Actions (`KASSALAPP_NOKKEL`) finnes og virker.",
}
UKJENT = "Hentingen stoppet med en uventet feil. Se loggen."


def gh(*args, **felt):
    cmd = ["gh", "api", *args]
    for k, v in felt.items():
        cmd += ["-f", f"{k}={v}"]
    r = subprocess.run(cmd, check=True, capture_output=True, text=True)
    return json.loads(r.stdout or "null")


def tekst(arsak, generert, kjoring):
    grunner = "\n\n".join(ARSAKER.get(a, UKJENT) for a in arsak.split(","))
    return (f"{grunner}\n\n"
            f"- Siste nye priser: **{generert}**\n"
            f"- Siste kjøring som feilet: {kjoring}\n\n"
            "Appen virker som før, men med gamle priser. Saken oppdateres ved hver feil og lukkes av seg selv når prisene kommer tilbake.")


def er_kjent(arsak, sak):
    """Sant hvis alle årsakene allerede er meldt i den åpne saken."""
    return bool(sak) and all(a in ARSAKER and ARSAKER[a] in (sak.get("body") or "") for a in arsak.split(","))


def main(kall=gh):
    repo = os.environ["GITHUB_REPOSITORY"]
    feilet = os.environ.get("FEILET") == "true"
    with open(os.path.join(ROT, "app", "data", "produkter.json"), encoding="utf-8") as f:
        data = json.load(f)
    kilder = data.get("kilder") or {"prisjakt": data.get("generert", "ukjent")}
    generert = ", ".join(f"{k} {v}" for k, v in kilder.items())
    arsak, kjent = os.environ.get("ARSAK", ""), False
    try:
        apne = kall(f"repos/{repo}/issues?state=open&creator=github-actions%5Bbot%5D&per_page=100") or []
        sak = next((s for s in apne if s["title"] == TITTEL and "pull_request" not in s), None)
        if feilet:
            kjent = er_kjent(arsak, sak)
            body = tekst(arsak, generert, os.environ.get("KJORING", ""))
            if sak:
                kall("-X", "PATCH", f"repos/{repo}/issues/{sak['number']}", body=body)
            else:
                kall("-X", "POST", f"repos/{repo}/issues", title=TITTEL, body=body)
        elif sak:
            kall("-X", "PATCH", f"repos/{repo}/issues/{sak['number']}", state="closed")
    except (subprocess.CalledProcessError, ValueError) as e:
        print(f"::warning::Fikk ikke oppdatert GitHub-saken: {getattr(e, 'stderr', '') or e}")
    if feilet and kjent:
        print(f"::warning::Fortsatt ingen nye priser, av samme grunn som i saken «{TITTEL}». Siste nye priser i appen: {generert}.")
    elif feilet:
        print(f"::error::Fikk ikke nye priser. Siste nye priser i appen: {generert}.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
