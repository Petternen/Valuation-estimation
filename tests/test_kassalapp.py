"""Tester utvalget av dagligvarer fra Kassalapp – uten nett."""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scraper"))
import bygg_data  # noqa: E402
import kassalapp  # noqa: E402
import prisjakt  # noqa: E402

NAA = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)


def vare(**felt):
    p = {"id": 1, "name": "Norvegia Skivet 300 g", "brand": "Norvegia", "ean": "1", "url": "https://meny.no/x", "image": "https://bilder.ngdata.no/1.jpg",
         "category": [{"name": "Ost"}, {"name": "Gulost"}], "is_medicine": False, "current_price": 56.9, "deposit": None,
         "store": {"name": "Meny", "code": "MENY_NO"}, "price_history": [{"price": 56.9, "date": "2026-12-26T08:00:00.000000Z"}] * 3}
    return {**p, **felt}


class Utvalg(unittest.TestCase):
    def til(self, slug="dagligvare-ost", **felt):
        return kassalapp.til_vare(vare(**felt), slug, NAA)

    def test_gyldig_vare(self):
        v = self.til()
        self.assertEqual((v["id"], v["kilde"], v["totalpris"], v["tilbud"]["frakt"]), ("k1", "kassalapp", 56.9, 0))
        self.assertEqual(v["hentet"], "2026-12-26T08:00:00+00:00")
        self.assertNotIn("price_history", json.dumps(v), "historikken skal ikke publiseres")

    def test_gammel_pris_og_prisfall_utelates(self):
        self.assertIsNone(self.til(price_history=[{"price": 56.9, "date": "2026-12-01T08:00:00.000000Z"}]))
        h = [{"price": p, "date": "2026-12-26T08:00:00.000000Z"} for p in (39.9, 56.9, 56.9)]
        self.assertIsNone(self.til(current_price=39.9, price_history=h))
        self.assertIsNone(self.til(price_history=[]))

    def test_uten_mengde_losvekt_og_kampanje_utelates(self):
        for navn in ("Hollandsk Edamer", "Jarlsberg ca. 500 g", "Brie 150 g pr kg", "Castello Maks 10 per kunde, 150 g"):
            self.assertIsNone(self.til(name=navn), navn)

    def test_legemidler_alkohol_og_tobakk_utelates(self):
        self.assertIsNone(self.til(is_medicine=True))
        for slug, navn, ledd in (("dagligvare-drikke", "Hansa Pils 0,5 l", ("Drikke", "Brus")), ("dagligvare-drikke", "Noe 0,5 l", ("Drikke", "Øl")),
                                 ("dagligvare-snacks", "Nikotinpose 20 stk", ("Snacks & godteri", "Godteri"))):
            self.assertIsNone(self.til(slug, name=navn, category=[{"name": n} for n in ledd]), navn)

    def test_feil_gren_og_manglende_felt(self):
        self.assertIsNone(self.til(category=[{"name": "Middag"}, {"name": "Ost"}]))
        for felt in ("category", "image", "store", "current_price", "name"):
            self.assertIsNone(self.til(**{felt: None}), felt)

    def test_merke_og_pant(self):
        v = self.til("dagligvare-drikke", name="Pærebrus 0,5l", brand="Oskar Sylte", deposit=2, category=[{"name": "Drikke"}, {"name": "Brus"}])
        self.assertEqual((v["navn"], v["tilbud"]["pant"], v["totalpris"]), ("Oskar Sylte Pærebrus 0,5l", 2, 56.9))

    def test_ett_avvist_sok_feller_ikke_kategorien_og_pausen_varierer(self):
        def hent(category, **_):
            if category == "Bleier":
                raise urllib.error.HTTPError("https://x", 422, "Unprocessable", {}, io.BytesIO())
            return [vare(id=category, ean=category, name="Grøt 200 g", category=[{"name": "Barneprodukter"}],
                         price_history=[{"price": 56.9, "date": datetime.now(timezone.utc).isoformat()}])]
        with mock.patch.object(kassalapp, "_hent", side_effect=hent), mock.patch.object(kassalapp.time, "sleep") as sov, \
                mock.patch.object(kassalapp, "MAKS_KALL", 99), redirect_stderr(io.StringIO()):
            self.assertEqual(len(kassalapp.hent_kategori("dagligvare-barn", 25)), 3)
        pauser = [k.args[0] for k in sov.call_args_list]
        self.assertTrue(all(1.1 <= p <= 2.5 for p in pauser))
        self.assertGreater(len(set(pauser)), 1)

    def test_feil_nokkel_stopper_med_en_gang(self):
        feil = urllib.error.HTTPError("https://x", 401, "Unauthorized", {}, io.BytesIO())
        with mock.patch("urllib.request.urlopen", side_effect=feil) as apne, self.assertRaises(kassalapp.FeilNokkel):
            kassalapp.hent_alle(list(kassalapp.KATEGORIER), 10)
        self.assertEqual(apne.call_count, 1)


class ToKilder(unittest.TestCase):
    """Svikter én kilde, skal den andre fornyes, og alderen på hver av dem være riktig."""
    GAMMEL = "2026-12-22T12:00:00+00:00"

    def kjor(self, nokkel="n", dagligvarer=True, prisjakt_ok=False, forrige_dagligvarer=False, sist=GAMMEL):
        def pj(slug, antall, forsok, pause):
            return slug, [{"id": i, "kategori": slug, "bilder": []} for i in range(antall)] if prisjakt_ok else []
        with tempfile.TemporaryDirectory() as mappe:
            ut, gho = os.path.join(mappe, "p.json"), os.path.join(mappe, "gho")
            gamle = [{"id": 99, "kategori": "lego"}] + ([{"id": "k9", "kategori": "dagligvare-ost"}] if forrige_dagligvarer else [])
            with open(ut, "w", encoding="utf-8") as f:
                json.dump({"generert": sist, "produkter": gamle}, f)
            svar = {s: [{"id": "k%d" % i, "kategori": s, "bilder": []} for i in range(10 if dagligvarer else 0)] for s in kassalapp.KATEGORIER}
            with mock.patch.dict(os.environ, {"KASSALAPP_NOKKEL": nokkel, "GITHUB_OUTPUT": gho}), \
                    mock.patch.object(bygg_data, "hent_kategori", side_effect=pj), mock.patch.object(kassalapp, "hent_alle", return_value=svar), \
                    mock.patch.object(prisjakt, "er_avvist", return_value=not prisjakt_ok), \
                    mock.patch.object(sys, "argv", ["bygg_data.py", "--ut", ut, "--uten-bildefilter"]), redirect_stderr(io.StringIO()):
                kode = bygg_data.main()
            arsak = ""
            if os.path.exists(gho):
                with open(gho, encoding="utf-8") as f:
                    arsak = f.read().strip()
            with open(ut, encoding="utf-8") as f:
                return kode, arsak, json.load(f)

    def test_prisjakt_nede_dagligvarer_oppe(self):
        kode, arsak, d = self.kjor()
        self.assertEqual((kode, arsak), (0, "arsak=avvist"))
        self.assertEqual(d["kilder"]["prisjakt"], self.GAMMEL)
        self.assertGreater(d["kilder"]["kassalapp"], self.GAMMEL)
        self.assertEqual([p["id"] for p in d["produkter"] if p["kategori"] == "lego"], [99])

    def test_nylig_hentet_uten_nokkel_er_ingen_feil(self):
        nylig = datetime.now(timezone.utc).isoformat()
        kode, arsak, d = self.kjor(nokkel="", sist=nylig)
        self.assertEqual((kode, arsak, d["generert"]), (0, "", nylig))

    def test_begge_nede_skriver_ikke(self):
        kode, arsak, d = self.kjor(dagligvarer=False)
        self.assertEqual((kode, arsak, d["generert"]), (2, "arsak=avvist,kassalapp", self.GAMMEL))

    def test_uten_nokkel_er_ingen_feil_for_man_har_hatt_dagligvarer(self):
        self.assertEqual(self.kjor(nokkel="", prisjakt_ok=True)[:2], (0, ""))
        self.assertEqual(self.kjor(nokkel="", prisjakt_ok=True, forrige_dagligvarer=True)[1], "arsak=kassalapp")


if __name__ == "__main__":
    unittest.main()
