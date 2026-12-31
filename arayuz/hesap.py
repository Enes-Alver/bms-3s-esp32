"""Coulomb counting, hibrit SOC, koruma ve dengeleme hesaplari.

Arayuzden bagimsizdir, test_hesap.py ile tek basina denenir.
Isaret kurali: akim > 0 desarj, akim < 0 sarj (INA219 VIN+ pil tarafinda).
"""
import json
import os
from collections import deque
from dataclasses import dataclass, field, asdict

HUCRE = 3

# ORION 18650/22 datasheet'i (2200 mAh, 3,7 V, sarj 4,2 V CC-CV, desarj sonu 3,00 V, Ri < 35 mohm).
# Datasheet'te desarj egrisi yok: uc noktalar (3,00 V ve 4,20 V) datasheet'ten, aradakiler tipik
# Li-ion (NMC) dinlenme egrisinden. Olcum yapilirsa Ayarlar'dan guncellenir.
DATASHEET = (
    ("Pil", "ORION 18650/22, Li-ion"), ("Kapasite (0,5C)", "2200 mAh"), ("Nominal gerilim", "3,7 V"),
    ("Şarj", "440 mA (0,2C) önerilen, en fazla 2200 mA (1C), 4,2 V CC-CV"),
    ("Deşarj sonu gerilimi", "3,00 V"), ("En fazla sürekli deşarj", "6600 mA (3C)"),
    ("En fazla darbe deşarj", "11000 mA (5C)"), ("İç direnç (23 ± 2 °C)", "< 35 mΩ"),
    ("Enerji", "8,14 Wh"), ("Çevrim ömrü (%80 DoD)", "500"), ("Çalışma sıcaklığı", "−20 … 60 °C"),
    ("Depolama sıcaklığı", "0 … 35 °C"), ("Boyut, ağırlık", "18,5 × 65 mm, 45,5 g"),
)
DS_SARJ_V, DS_DESARJ_V, DS_NOMINAL_V = 4.20, 3.00, 3.7
DS_DESARJ_MA, DS_SARJ_MA, DS_T_UST = 6600.0, 2200.0, 60.0
OCV_TABLOSU = [
    [0, 3.00], [5, 3.30], [10, 3.45], [20, 3.55], [30, 3.61], [40, 3.65],
    [50, 3.71], [60, 3.79], [70, 3.88], [80, 3.97], [90, 4.07], [100, 4.20],
]


@dataclass
class Ayarlar:
    # pil
    kapasite_mah: float = 2200.0
    soh: float = 100.0
    ic_direnc_mohm: float = 35.0
    sarj_verimi: float = 99.0
    # coulomb counting
    dinlenme_akimi_ma: float = 50.0
    dinlenme_suresi_s: float = 1800.0
    alfa: float = 0.80
    max_adim_s: float = 5.0
    akim_ofset_ma: float = 1.0
    akim_kazanc_hatasi: float = 1.0
    # koruma
    ov: float = 4.25
    ov_birak: float = 4.15
    uv: float = 3.00
    uv_birak: float = 3.20
    oc_desarj_ma: float = 2500.0
    oc_sarj_ma: float = 2200.0
    ot: float = 55.0
    ot_birak: float = 50.0
    # dengeleme
    denge_fark_mv: float = 15.0
    denge_birak_mv: float = 5.0
    denge_min_v: float = 3.60
    denge_direnci: float = 22.0
    ocv: list = field(default_factory=lambda: [list(s) for s in OCV_TABLOSU])
    koyu_tema: bool = False

    def kaydet(self, yol):
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2, ensure_ascii=False)

    @classmethod
    def yukle(cls, yol):
        a = cls()
        if os.path.exists(yol):
            with open(yol, encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    if hasattr(a, k):
                        setattr(a, k, v)
        return a

    def hata(self):
        """Ayarlar mantikli degilse sebebini dondurur."""
        if self.kapasite_mah <= 0 or self.soh <= 0:
            return "Kapasite ve SoH sıfırdan büyük olmalı."
        if not self.ov_birak < self.ov:
            return "OV bırakma gerilimi, OV eşiğinden küçük olmalı."
        if not self.uv < self.uv_birak:
            return "UV bırakma gerilimi, UV eşiğinden büyük olmalı."
        if not self.ot_birak < self.ot:
            return "OT bırakma sıcaklığı, OT eşiğinden küçük olmalı."
        if not self.denge_birak_mv < self.denge_fark_mv:
            return "Dengeleme durma farkı, başlama farkından küçük olmalı."
        if len(self.ocv) < 2:
            return "OCV tablosunda en az iki nokta olmalı."
        for (s0, v0), (s1, v1) in zip(self.ocv, self.ocv[1:]):
            if s1 <= s0 or v1 <= v0:
                return "OCV tablosunda SOC ve gerilim yukarıdan aşağıya artmalı."
        return None


@dataclass
class Ornek:
    """Seri porttan gelen bir satir."""
    t: float                # saniye
    akim: float             # mA
    v: list                 # V
    sicaklik: list          # C
    esp: dict = None        # ESP32'nin bildirdigi durum: DENGE, SARJ, YUK, KORUMA


@dataclass
class OcvHesap:
    """Gerilimden SOC bulurken kullanilan ara degerler."""
    v: float
    akim: float
    r: float                # ohm
    v_ocv: float
    s0: float
    v0: float
    s1: float
    v1: float
    soc: float
    sinirda: bool           # tablo disinda kaldi, uca sabitlendi


@dataclass
class Referans:
    """Coulomb counting'in sayima basladigi nokta."""
    adim: int
    t: float
    sebep: str
    ocv: list               # OcvHesap x3
    soc: list               # baslangic SOC'leri (%)
    soc_cc: list = None     # duzeltmeden onceki coulomb counting sonucu


@dataclass
class Adim:
    k: int
    t: float
    dt: float
    i_onceki: float
    i: float
    i_ort: float
    dq_as: float            # amper-saniye (coulomb)
    dq: float               # mAh
    verim: float
    dq_net: float           # mAh, verim uygulanmis
    q_onceki: float
    q: float                # referanstan beri net cekilen, mAh
    soc_cc: list
    dinlenme: float         # s
    dinlendi: bool
    duzeltme: list          # OcvHesap x3 ya da None
    soc: list
    soc_ham: list           # 0-100 sinirina sokulmadan
    paket_soc: float
    kalan: float            # mAh
    i_uzun: float           # son 60 s ortalamasi
    sure_h: float           # kalan sure, None olabilir
    hata: float             # tahmini SOC hatasi (%)
    bosluk: bool            # veri kesilmis, integral alinmadi
    ref: Referans
    v: list
    q_et: float
    soc_v: list             # yalniz gerilimden bulunan SOC, karsilastirma icin
    q_mutlak: float         # referanstan beri isaretsiz toplam yuk, mAh


def ocv_soc(tablo, v, akim, r_mohm):
    """Olculen gerilimden IR dusumunu geri ekler, tablodan dogrusal ara deger bulur."""
    # Coulomb counting sadece degisimi sayar, pilin bastaki dolulugunu bilemez.
    # Baslangic dolulugu burada gerilimden bulunur.
    #
    # (2) Pil akim verirken ic direncinde I * R kadar gerilim kaybolur, olculen deger dusuk cikar.
    #     Kayip geri eklenince pilin bostaki (acik devre) gerilimi bulunur.
    r = r_mohm / 1000.0
    v_ocv = v + (akim / 1000.0) * r
    if v_ocv <= tablo[0][1]:
        (s0, v0), (s1, v1) = tablo[0], tablo[1]
        return OcvHesap(v, akim, r, v_ocv, s0, v0, s1, v1, float(s0), True)
    if v_ocv >= tablo[-1][1]:
        (s0, v0), (s1, v1) = tablo[-2], tablo[-1]
        return OcvHesap(v, akim, r, v_ocv, s0, v0, s1, v1, float(s1), True)
    # (3) Gerilim tabloda hangi iki nokta arasindaysa orantiyla doluluk bulunur.
    #     Ornek: 3,832 V, tabloda 3,79 V = %60 ve 3,88 V = %70
    #     60 + (3,832 - 3,79) / (3,88 - 3,79) * (70 - 60) = %64,67
    for (s0, v0), (s1, v1) in zip(tablo, tablo[1:]):
        if v0 <= v_ocv <= v1:
            soc = s0 + (v_ocv - v0) / (v1 - v0) * (s1 - s0)
            return OcvHesap(v, akim, r, v_ocv, s0, v0, s1, v1, soc, False)


def sinirla(x, a=0.0, b=100.0):
    return max(a, min(b, x))


class CoulombSayaci:
    SAKLA = 20000           # bellekte tutulan adim sayisi

    def __init__(self, ayar):
        self.ayar = ayar
        self.sifirla()

    def sifirla(self):
        self.adimlar = deque(maxlen=self.SAKLA)
        self.ref = None
        self.k = 0
        self.q = 0.0
        self.q_mutlak = 0.0     # hata tahmini icin, isaretsiz toplam
        self.cekilen = 0.0
        self.verilen = 0.0
        self.dinlenme = 0.0
        self.duzeltildi = False
        self.duzeltme_sayisi = 0
        self.bosluk_sayisi = 0
        self._son = None
        self._pencere = deque()

    @property
    def q_et(self):
        return self.ayar.kapasite_mah * self.ayar.soh / 100.0

    def _ocv(self, o):
        a = self.ayar
        return [ocv_soc(a.ocv, v, o.akim, a.ic_direnc_mohm) for v in o.v]

    def _yeni_referans(self, k, t, sebep, ocv, soc, soc_cc=None):
        self.ref = Referans(k, t, sebep, ocv, list(soc), soc_cc)
        self.q = 0.0
        self.q_mutlak = 0.0

    def yeniden_referansla(self):
        """Bir sonraki ornekte SOC'yi gerilimden yeniden baslat."""
        self.ref = None

    def ekle(self, o):
        a = self.ayar
        if self._son is not None and o.t < self._son.t:
            # ESP32 resetlendi, zaman basa dondu
            self._son = None
            self._pencere.clear()

        # (1-4) BASLANGIC: ilk olcumde doluluk gerilimden okunur, sayac sifirdan baslar.
        ocv = self._ocv(o)
        if self.ref is None:
            self._yeni_referans(self.k, o.t, "Başlangıç: gerilimden okundu", ocv, [h.soc for h in ocv])

        # ===================== COULOMB COUNTING =====================
        # Pilden cikan ve pile giren yuk sayilir: yuk = akim * sure.
        # Bu fonksiyon her yeni olcumde bir kez calisir (gercek kartta yarim saniyede bir).
        # Parantez icindeki numaralar arayuzdeki Coulomb Counting sekmesinin satirlaridir.
        # Ornek: onceki akim 1300,4 mA, simdiki akim 1301,3 mA, arada 1 saniye var.

        # (5) Gecen sure: iki olcumun zamani arasindaki fark.
        #     5 saniyeden uzunsa veri kesilmis demektir (bosluk).
        onceki = self._son
        dt = o.t - onceki.t if onceki else 0.0
        i0 = onceki.akim if onceki else o.akim
        bosluk = dt > a.max_adim_s
        if bosluk:
            self.bosluk_sayisi += 1

        # (6) Ortalama akim: iki olcum arasinda akim degismis olabilir, o yuzden ikisinin
        #     ortalamasi alinir. Buna yamuk kurali ile integral denir.
        #     (1300,4 + 1301,3) / 2 = 1300,85 mA
        i_ort = (i0 + o.akim) / 2.0

        # (7) Gecen yuk = akim * sure. mA, 1000'e bolunup ampere cevrilir.
        #     Amper * saniye = coulomb, yontemin adi buradan gelir.
        #     1300,85 / 1000 * 1 = 1,30085 coulomb
        #     Veri kesildiyse o aralik sayilmaz, deger uydurulmaz.
        dq_as = 0.0 if bosluk else i_ort / 1000.0 * dt

        # (8) mAh'e cevirme: pilin kapasitesi mAh oldugu icin gerekir.
        #     1 mAh = 0,001 A * 3600 s = 3,6 coulomb
        #     1,30085 / 3,6 = 0,36135 mAh
        dq = dq_as / 3.6

        # (9) Sarj verimi: akim eksiyse pil sarj oluyordur. Verilen yukun hepsi
        #     depolanmaz, %99'u sayilir. Desarjda carpan 1'dir.
        verim = a.sarj_verimi / 100.0 if dq < 0 else 1.0
        dq_net = dq * verim

        # (10) SAYAC: bu adimin yuku oncekilerin ustune eklenir.
        #      Desarjda toplam artar, sarjda dq_net eksi oldugu icin azalir.
        #      166,20483 + 0,36135 = 166,56618 mAh
        q_onceki = self.q
        self.q += dq_net
        self.q_mutlak += abs(dq)        # yonune bakmadan toplar, yalniz hata tahmini icin
        if dq_net > 0:
            self.cekilen += dq_net
        else:
            self.verilen -= dq_net

        # (11) DOLULUK: cikan yukun kapasiteye orani baslangic dolulugundan dusulur.
        #      ref.soc = baslangic dolulugu, q_et = etkin kapasite (2200 mAh)
        #      78,999 - 100 * 166,56618 / 2200 = %71,428
        #      Hucreler seri, uclerinden de ayni akim gecer. Bu yuzden tek sayac yeter,
        #      her hucre kendi baslangic dolulugundan dusulur.
        ref = self.ref
        soc_cc = [s - 100.0 * self.q / self.q_et for s in ref.soc]

        # ================ GERILIMLE DUZELTME (HIBRIT) ================
        # Akim olcumundeki kucuk hata da toplandigi icin zamanla buyur.
        # Pil dinlenince gerilim guvenilir hale gelir, sayac onunla duzeltilir.

        # (12) Akim 50 mA'i gecmiyorsa dinlenme suresi isler, gecerse sifirlanir.
        #      1800 saniye (30 dakika) dolunca pil dinlenmis sayilir.
        if abs(o.akim) <= a.dinlenme_akimi_ma and not bosluk:
            self.dinlenme += dt
        else:
            self.dinlenme = 0.0
            self.duzeltildi = False
        dinlendi = self.dinlenme >= a.dinlenme_suresi_s

        # (13, 14) Her dinlenmede bir kez: sonuc = %20 sayac + %80 gerilim (alfa = 0,80)
        #      Ornek: 0,20 * 53,125 + 0,80 * 52,875 = %52,925
        #      Sayac bundan sonra bu degerden yeniden baslar.
        duzeltme = None
        ham = list(soc_cc)
        if dinlendi and not self.duzeltildi:
            duzeltme = ocv
            ham = [(1 - a.alfa) * c + a.alfa * h.soc for c, h in zip(soc_cc, duzeltme)]
            self.duzeltildi = True
            self.duzeltme_sayisi += 1
        soc = [sinirla(x) for x in ham]

        # kalan sure icin 60 s'lik ortalama akim
        self._pencere.append((o.t, o.akim))
        while self._pencere and self._pencere[0][0] < o.t - 60:
            self._pencere.popleft()
        i_uzun = sum(x[1] for x in self._pencere) / len(self._pencere)

        # (15-17) SONUC: hucreler seri oldugu icin paketin dolulugu en dusuk hucreninkidir,
        #      once o biter. Kalan mAh ve kalan sure bundan hesaplanir.
        paket = min(soc)
        kalan = paket / 100.0 * self.q_et
        sure = None
        if i_uzun > a.dinlenme_akimi_ma:
            sure = kalan / i_uzun
        elif i_uzun < -a.dinlenme_akimi_ma:
            sure = (100.0 - max(soc)) / 100.0 * self.q_et / (-i_uzun * a.sarj_verimi / 100.0)

        gecen_h = (o.t - ref.t) / 3600.0
        hata = 100.0 * (a.akim_ofset_ma * gecen_h + a.akim_kazanc_hatasi / 100.0 * self.q_mutlak) / self.q_et

        adim = Adim(self.k, o.t, dt, i0, o.akim, i_ort, dq_as, dq, verim, dq_net, q_onceki, self.q,
                    soc_cc, self.dinlenme, dinlendi, duzeltme, soc, ham, paket, kalan, i_uzun, sure,
                    hata, bosluk, ref, list(o.v), self.q_et, [h.soc for h in ocv], self.q_mutlak)
        self.adimlar.append(adim)
        if duzeltme:
            self._yeni_referans(self.k, o.t, "Dinlenme sonrası gerilim düzeltmesi", duzeltme, soc, soc_cc)
        self._son = o
        self.k += 1
        return adim

    def bul(self, k):
        if not self.adimlar:
            return None
        i = k - self.adimlar[0].k
        return self.adimlar[i] if 0 <= i < len(self.adimlar) else None


class Koruma:
    """OV, UV, OC, OT esikleri. Gerilim ve sicaklikta histerezis var."""

    def __init__(self, ayar):
        self.ayar = ayar
        self.sifirla()

    def sifirla(self):
        self.aktif = {}
        self.sayac = {}

    def _isle(self, ad, tetik, birak):
        eski = self.aktif.get(ad, False)
        yeni = (not birak) if eski else tetik
        self.aktif[ad] = yeni
        if yeni and not eski:
            self.sayac[ad] = self.sayac.get(ad, 0) + 1
        return None if yeni == eski else (ad, yeni)

    def ekle(self, o):
        """Durumu degisen korumalari [(ad, aktif_mi)] olarak dondurur."""
        a, d = self.ayar, []
        for i, v in enumerate(o.v, 1):
            d.append(self._isle(f"OV{i}", v >= a.ov, v <= a.ov_birak))
            d.append(self._isle(f"UV{i}", v <= a.uv, v >= a.uv_birak))
        for i, t in enumerate(o.sicaklik, 1):
            d.append(self._isle(f"OT{i}", t >= a.ot, t <= a.ot_birak))
        d.append(self._isle("OCD", o.akim >= a.oc_desarj_ma, o.akim < 0.9 * a.oc_desarj_ma))
        d.append(self._isle("OCC", -o.akim >= a.oc_sarj_ma, -o.akim < 0.9 * a.oc_sarj_ma))
        return [x for x in d if x]

    def yuk_izni(self):
        return not any(v for k, v in self.aktif.items() if k[:2] in ("UV", "OT") or k == "OCD")

    def sarj_izni(self):
        return not any(v for k, v in self.aktif.items() if k[:2] in ("OV", "OT") or k == "OCC")


class Dengeleme:
    """En dusuk hucreden fazla olan hucreler direncten bosaltilir."""

    def __init__(self, ayar):
        self.ayar = ayar
        self.sifirla()

    def sifirla(self):
        self.acik = [False] * HUCRE
        self.fark = [0.0] * HUCRE

    def ekle(self, o):
        a = self.ayar
        en_dusuk = min(o.v)
        self.fark = [(v - en_dusuk) * 1000.0 for v in o.v]
        for i, v in enumerate(o.v):
            esik = a.denge_birak_mv if self.acik[i] else a.denge_fark_mv
            self.acik[i] = v >= a.denge_min_v and self.fark[i] > esik
        return self.acik
