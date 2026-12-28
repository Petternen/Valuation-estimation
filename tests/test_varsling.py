"""Tester at en sviktende prishenting stopper tidlig og blir varslet – uten nett."""
import io
import os
import sys
import unittest
import urllib.error
from contextlib import redirect_stdout
from datetime import datetime, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scraper"))
import bygg_data  # noqa: E402
import prisjakt  # noqa: E402
import varsle  # noqa: E402


class Avvisning(unittest.TestCase):
    def setUp(self):
        prisjakt._avvist_paa_rad = 0
        prisjakt._cache.clear()
        prisjakt._har_svart = True
        self.addCleanup(setattr, prisjakt, "_har_svart", False)
        self.addCleanup(setattr, prisjakt, "_avvist_paa_rad", 0)

    def test_slutter_aa_sporre_etter_tre_403(self):
        feil = urllib.error.HTTPError("https://x", 403, "Forbidden", {}, io.BytesIO())
        with mock.patch("urllib.request.urlopen", side_effect=feil) as apne:
            for i in range(20):
                with self.assertRaises(prisjakt.Avvist):
                    prisjakt._get("https://x/%d" % i)
        self.assertEqual(apne.call_count, prisjakt.MAKS_AVVIST)
        self.assertTrue(prisjakt.er_avvist())

    def test_ett_nei_holder_naar_de_ikke_har_svart_foer(self):
        prisjakt._har_svart = False
        feil = urllib.error.HTTPError("https://x", 403, "Forbidden", {}, io.BytesIO())
        with mock.patch("urllib.request.urlopen", side_effect=feil) as apne:
            for i in range(5):
                with self.assertRaises(prisjakt.Avvist):
                    prisjakt._get("https://x/%d" % i)
        self.assertEqual(apne.call_count, 1)

    def test_andre_feil_teller_ikke_som_avvisning(self):
        feil = urllib.error.HTTPError("https://x", 404, "Not Found", {}, io.BytesIO())
        with mock.patch("urllib.request.urlopen", side_effect=feil):
            for i in range(5):
                with self.assertRaises(urllib.error.HTTPError):
                    prisjakt._get("https://x/%d" % i)
        self.assertFalse(prisjakt.er_avvist())

    def test_avvist_midt_i_en_kategori_beholder_gaarsdagens(self):
        def produkt(pid):
            if pid > 0:
                prisjakt._avvist_paa_rad = prisjakt.MAKS_AVVIST
                raise prisjakt.Avvist("HTTP 403")
            return {"id": pid, "navn": "Vare", "tilbud": {}}
        with mock.patch.object(prisjakt, "hent_produktliste", return_value=[{"id": 0, "navn": "a"}, {"id": 1, "navn": "b"}]), \
                mock.patch.object(prisjakt, "hent_produkt", side_effect=produkt), mock.patch.object(bygg_data.random, "shuffle"):
            self.assertEqual(bygg_data.hent_kategori("lego", 10, 20, 0), ("lego", []))


class SkaansomHenting(unittest.TestCase):
    NAA = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)

    def test_halvparten_med_de_eldste_foerst(self):
        forrige = {"a": [{"hentet": "2026-12-27T10:00:00"}], "b": [{"hentet": "2026-12-22T10:00:00"}], "c": [{"hentet": "2026-12-26T10:00:00"}]}
        self.assertEqual(bygg_data.skaansomt_utvalg(["a", "b", "c", "d"], forrige, "2026-12-27T11:00:00+00:00", self.NAA), ["d", "b"])

    def test_ingen_ny_henting_samme_dag(self):
        self.assertEqual(bygg_data.skaansomt_utvalg(["a"], {}, "2026-12-28T06:00:00+00:00", self.NAA), [])
        self.assertEqual(bygg_data.skaansomt_utvalg(["a"], {}, None, self.NAA), ["a"])


class Varsel(unittest.TestCase):
    def kjor(self, feilet, apne, arsak=""):
        kall = []

        def gh(*args, **felt):
            kall.append((args, felt))
            return apne if len(args) == 1 else {}
        miljo = {"GITHUB_REPOSITORY": "o/r", "FEILET": feilet, "ARSAK": arsak, "KJORING": "https://kjoring"}
        with mock.patch.dict(os.environ, miljo), redirect_stdout(io.StringIO()):
            return varsle.main(gh), kall[1:]

    def test_ny_sak_og_roed_kjoring(self):
        kode, kall = self.kjor("true", [], "avvist")
        self.assertEqual(kode, 1)
        self.assertEqual(kall[0][0], ("-X", "POST", "repos/o/r/issues"))
        self.assertIn("403", kall[0][1]["body"])

    def test_aapen_sak_oppdateres_i_stedet_for_ny(self):
        kode, kall = self.kjor("true", [{"number": 7, "title": varsle.TITTEL}])
        self.assertEqual((kode, len(kall), kall[0][0]), (1, 1, ("-X", "PATCH", "repos/o/r/issues/7")))

    def sak(self, *arsaker):
        return [{"number": 7, "title": varsle.TITTEL, "body": varsle.tekst(",".join(arsaker), "før", "https://gammel")}]

    def test_kjent_arsak_gir_groenn_kjoring_men_saken_oppdateres(self):
        kode, kall = self.kjor("true", self.sak("avvist"), "avvist")
        self.assertEqual((kode, kall[0][0]), (0, ("-X", "PATCH", "repos/o/r/issues/7")))
        self.assertIn("https://kjoring", kall[0][1]["body"])
        self.assertEqual(self.kjor("true", self.sak("avvist", "kassalapp"), "avvist")[0], 0)

    def test_ny_arsak_i_tillegg_til_en_kjent_gir_roed_kjoring(self):
        self.assertEqual(self.kjor("true", self.sak("avvist"), "avvist,kassalapp")[0], 1)
        self.assertEqual(self.kjor("true", self.sak("avvist"), "for-faa")[0], 1)

    def test_ukjent_feil_er_alltid_roed(self):
        self.assertEqual(self.kjor("true", self.sak(""), "")[0], 1)

    def test_roed_naar_saken_ikke_kan_leses(self):
        def gh(*args, **felt):
            raise varsle.subprocess.CalledProcessError(1, "gh", stderr="HTTP 500")
        miljo = {"GITHUB_REPOSITORY": "o/r", "FEILET": "true", "ARSAK": "avvist"}
        with mock.patch.dict(os.environ, miljo), redirect_stdout(io.StringIO()):
            self.assertEqual(varsle.main(gh), 1)

    def test_lukkes_naar_prisene_er_tilbake(self):
        kode, kall = self.kjor("false", [{"number": 7, "title": varsle.TITTEL}])
        self.assertEqual((kode, kall[0][1]), (0, {"state": "closed"}))
        self.assertEqual(self.kjor("false", []), (0, []))


if __name__ == "__main__":
    unittest.main()
