"""Attaques contre collecte.py, sans reseau : python nuage/essai_collecte.py"""
import base64, io, os, sys, tempfile, unittest, urllib.error
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import collecte as C
os.environ["BANC_CLE"] = base64.urlsafe_b64encode(b"k" * 32).decode()
A, B = "https://www.tiktok.com/@streamnuked/video/1", "https://www.youtube.com/shorts/VR9IauO2F48"
def casse(*a, **k): raise C.Refus("refus 429")
def lect(**k):
    d = dict(tiktok_compte=lambda n: dict(abo=5, aime=9, nb=1), tiktok_liste=lambda n: [dict(u=A, x="a", t=1000, v=100, l=3)] if n == "streamnuked" else [], tiktok_video=casse,
             youtube_compte=lambda n: dict(id="UC" + "x" * 22, abo=0, nb=1), youtube_flux=lambda i: [], youtube_video=lambda u: dict(v=689, l=8), instagram=casse)
    d.update(k); return d
class T(unittest.TestCase):
    def test_nombres(self):
        for s, v in (("1.2K", 1200), ("20.4K", 20400), ("3M", 3000000), ("1,234", 1234), ("No", 0), ("", None), ("abc", None)): self.assertEqual(C.nombre(s), v)
    def test_normal(self):
        d = C.tour({}, [(B, "streamnuked")], {}, 2000, lect()); self.assertEqual(d["v"]["tiktok:1"]["v"], 100); self.assertEqual(d["v"]["youtube:VR9IauO2F48"]["v"], 689); self.assertEqual(d["sante"]["lues"], 2)
    def test_panne_garde_les_anciens(self):
        d = C.tour({}, [(B, "streamnuked")], {}, 2000, lect()); d = C.tour(d, [], {}, 3000, lect(**{k: casse for k in lect()}))
        v = d["v"]["youtube:VR9IauO2F48"]; self.assertEqual((v["v"], v["lu"], v["err"]), (689, 2000, "refus 429")); self.assertEqual(d["comptes"]["streamnuked"]["tiktok"]["abo"], 5); self.assertEqual(d["comptes"]["streamnuked"]["tiktok"]["lu"], 2000); self.assertEqual(d["sante"]["rates"], 1)
    def test_liste_vide_passe_par_la_page(self):
        d = C.tour({}, [(A, "streamnuked")], {}, 2000, lect(tiktok_liste=lambda n: [], tiktok_video=lambda u: dict(v=7, l=0))); self.assertEqual(d["v"]["tiktok:1"]["v"], 7)
    def test_flux_en_retard(self):
        f = lambda i: [dict(u=B, x="t", t=1000, v=10)]; d = C.tour({}, [(B, "streamnuked")], {}, 2000, lect()); d = C.tour(d, [], {}, 3000, lect(youtube_flux=f, youtube_video=casse)); self.assertEqual(d["v"]["youtube:VR9IauO2F48"]["v"], 689)
    def test_rejeu_meme_seconde(self):
        d = C.tour({}, [], {}, 2000, lect()); d = C.tour(d, [], {}, 2000, lect()); self.assertEqual(len(d["v"]["tiktok:1"]["h"]), 1); self.assertEqual(len(d["comptes"]["streamnuked"]["tiktok"]["h"]), 1)
    def test_lien_pourri_ou_compte_inconnu(self):
        d = C.tour({}, [("", "streamnuked"), ("javascript:1", "x"), (A, "inconnu"), (None, None)], {}, 2000, lect(tiktok_liste=lambda n: [])); self.assertEqual(d["v"], {})
    def test_historique_borne(self):
        h = C.mince([[t, 1, 1] for t in range(0, 200 * C.J, 1200)], 200 * C.J); self.assertLess(len(h), 560); self.assertEqual(h, sorted(h)); self.assertEqual(h[-1][0], 200 * C.J - 1200)
    def test_instagram(self):
        self.assertIn("autorisation", C.tour({}, [], {}, 2000, lect())["comptes"]["streamnuked"]["instagram"]["err"])
        u = "https://www.instagram.com/reel/AbC/"; d = C.tour({}, [], {"streamnuked": "x"}, 2000, lect(instagram=lambda j: (dict(abo=2, nb=1), [dict(u=u, v=165, l=1, t=1500)]))); self.assertEqual(d["v"]["instagram:AbC"]["v"], 165)
    def test_coffre(self):
        with tempfile.TemporaryDirectory() as D:
            p = Path(D) / "c.bin"; p.write_bytes(C.chiffrer({"a": "é"})); self.assertEqual(C.ouvrir(p, {}), {"a": "é"}); self.assertNotIn("é".encode(), p.read_bytes()); p.write_bytes(p.read_bytes()[:-3])
            with self.assertRaises(Exception): C.ouvrir(p, {})     # abime : jamais repartir de zero
            self.assertEqual(C.ouvrir(Path(D) / "absent", {}), {})
    def test_refus_pas_insiste(self):
        n = []
        def o(*a, **k): n.append(1); raise urllib.error.HTTPError("u", 429, "", {}, io.BytesIO())
        with self.assertRaises(C.Refus): C.page("https://x", ouvre=o, dormir=lambda s: 0)
        self.assertEqual(len(n), 1)
    def test_coupure_reessaie(self):
        n = []
        def o(*a, **k):
            n.append(1)
            if len(n) < 3: raise TimeoutError()
            return io.BytesIO("ok".encode())
        self.assertEqual(C.page("https://x", ouvre=o, dormir=lambda s: 0), "ok")
    def test_page_youtube_d_une_autre_video(self):
        with self.assertRaises(C.Refus): C.youtube_video(B, lire=lambda u: '"videoDetails":{"videoId":"AAAAAAAAAAA","viewCount":"5"')
        with self.assertRaises(C.Refus): C.youtube_compte("x", lire=lambda u: "<html>consent</html>")
        with self.assertRaises(C.Refus): C.tiktok_compte("x", lire=lambda u: "<html></html>")
if __name__ == "__main__": unittest.main()
