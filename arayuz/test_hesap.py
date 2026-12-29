"""python -m unittest test_hesap"""
import unittest
from hesap import Ayarlar, CoulombSayaci, Dengeleme, Koruma, Ornek, ocv_soc


def ornek(t, i, v=(3.71, 3.71, 3.71), s=(25, 25, 25)):
    return Ornek(t, i, list(v), list(s))


class CoulombTest(unittest.TestCase):
    def setUp(self):
        self.a = Ayarlar(kapasite_mah=2000, ic_direnc_mohm=0, sarj_verimi=100, dinlenme_akimi_ma=5)
        self.c = CoulombSayaci(self.a)

    def calistir(self, akimlar, dt=1.0, v=(3.71, 3.71, 3.71)):
        for n, i in enumerate(akimlar):
            s = self.c.ekle(ornek(n * dt, i, v))
        return s

    def test_sabit_akim_bir_saat(self):
        # 1000 mA x 1 saat = 1000 mAh, 2000 mAh pilin yarisi: %50 -> %0
        s = self.calistir([1000] * 3601)
        self.assertAlmostEqual(s.q, 1000, places=6)
        self.assertAlmostEqual(s.soc[0], 0, places=6)

    def test_yamuk_kurali(self):
        # 0'dan 1000 mA'e 10 s'de dogrusal artis: 0.5 A x 10 s = 5 As
        s = self.calistir([i * 100 for i in range(11)])
        self.assertAlmostEqual(sum(x.dq_as for x in self.c.adimlar), 5.0)
        self.assertAlmostEqual(s.q, 5 / 3.6)

    def test_sarjda_verim(self):
        self.a.sarj_verimi = 90
        s = self.calistir([-1000] * 361)          # 0.1 saat
        self.assertAlmostEqual(s.q, -90)
        self.assertAlmostEqual(s.soc[0], 54.5)
        self.assertAlmostEqual(self.c.verilen, 90)

    def test_ocv_ara_deger_ve_ir(self):
        h = ocv_soc(self.a.ocv, 3.70, 1000, 50)     # 3.70 + 1 A x 50 mohm = 3.75 V
        self.assertAlmostEqual(h.v_ocv, 3.75)
        self.assertAlmostEqual(h.soc, 55)
        self.assertTrue(ocv_soc(self.a.ocv, 2.5, 0, 50).sinirda)
        self.assertEqual(ocv_soc(self.a.ocv, 4.3, 0, 50).soc, 100)

    def test_dinlenince_bir_kez_duzeltir(self):
        self.a.dinlenme_suresi_s, self.a.alfa = 10, 0.8
        self.calistir([0])
        for t in range(1, 30):
            self.c.ekle(ornek(t, 0, (3.79,) * 3))   # tablo: %60
        d = [s for s in self.c.adimlar if s.duzeltme]
        self.assertEqual(len(d), 1)
        self.assertEqual(d[0].k, 10)
        self.assertAlmostEqual(d[0].soc[0], 0.2 * 50 + 0.8 * 60)
        self.assertAlmostEqual(self.c.adimlar[-1].soc[0], 58)
        self.assertEqual(self.c.ref.adim, 10)

    def test_bosluk_integrale_girmez(self):
        self.c.ekle(ornek(0, 1000))
        s = self.c.ekle(ornek(600, 1000))
        self.assertTrue(s.bosluk)
        self.assertEqual(s.q, 0)

    def test_esp_reset(self):
        self.c.ekle(ornek(100, 1000))
        s = self.c.ekle(ornek(1, 1000))
        self.assertEqual((s.dt, s.q), (0, 0))

    def test_paket_en_dusuk_hucre(self):
        s = self.calistir([0], v=(3.71, 3.65, 3.79))
        self.assertAlmostEqual(s.paket_soc, 40)


class KorumaTest(unittest.TestCase):
    def test_uv_histerezis(self):
        k = Koruma(Ayarlar())
        self.assertEqual(k.ekle(ornek(0, 0, (2.79, 3.7, 3.7))), [("UV1", True)])
        self.assertFalse(k.yuk_izni())
        self.assertEqual(k.ekle(ornek(1, 0, (2.95, 3.7, 3.7))), [])
        self.assertEqual(k.ekle(ornek(2, 0, (3.21, 3.7, 3.7))), [("UV1", False)])
        self.assertTrue(k.yuk_izni())

    def test_oc_yonleri(self):
        k = Koruma(Ayarlar())
        k.ekle(ornek(0, -2300))
        self.assertTrue(k.yuk_izni())
        self.assertFalse(k.sarj_izni())

    def test_dengeleme(self):
        d = Dengeleme(Ayarlar())
        self.assertEqual(d.ekle(ornek(0, 0, (3.80, 3.79, 3.82))), [False, False, True])
        self.assertEqual(d.ekle(ornek(1, 0, (3.80, 3.79, 3.80))), [False, False, True])
        self.assertEqual(d.ekle(ornek(2, 0, (3.79, 3.79, 3.794))), [False, False, False])


if __name__ == "__main__":
    unittest.main()
