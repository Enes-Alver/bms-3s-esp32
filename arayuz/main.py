# -*- coding: utf-8 -*-
"""3S BMS izleme arayuzu

Kurulum:   pip install PyQt6 pyserial
Calistir:  python main.py

Baglanti:  USB (COM portu) ya da WiFi. WiFi icin once bilgisayari ESP32'nin actigi
           BMS_3S agina bagla, sonra kaynak listesinden WiFi'yi sec.
           Simulasyon icin kaynak listesinden Proteus simulasyonunu sec, Proteus'ta play'e bas.

ESP32'nin gonderdigi satir:
    AKIM:1250,V1:3.72,V2:3.68,V3:3.71,T1:28.5,T2:30.1,T3:27.8
AKIM mA, deşarjda arti, sarjda eksi. Istege bagli ZAMAN:<ms> alani eklenirse
adim suresi ESP32'nin saatinden alinir.
"""
import os
import sys
import time

from PyQt6.QtCore import QLocale, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QTabWidget,
    QVBoxLayout, QWidget,
)

import tema
import veri
from cizim import sayi
from hesap import Ayarlar, CoulombSayaci, Dengeleme, Koruma
from sekmeler import AyarSekmesi, CoulombSekmesi, Izleme, KayitSekmesi, KorumaSekmesi, PilSekmesi

AYAR_DOSYASI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ayarlar.json")
SAKLA = 20000



class Kayit:
    """Oturum boyunca gelen olcumler ve hesaplar."""

    def __init__(self, ayar):
        self.sayac = CoulombSayaci(ayar)
        self.koruma = Koruma(ayar)
        self.dengeleme = Dengeleme(ayar)
        self.sifirla()

    def sifirla(self):
        self.ornekler, self.adimlar, self.duzeltmeler = [], [], []
        for x in (self.sayac, self.koruma, self.dengeleme):
            x.sifirla()

    def ekle(self, o):
        """Durumu degisen korumalari dondurur."""
        x = self.sayac.ekle(o)
        self.ornekler.append(o)
        self.adimlar.append(x)
        if x.duzeltme:
            self.duzeltmeler.append(x)
        self.dengeleme.ekle(o)
        if len(self.ornekler) > SAKLA:
            del self.ornekler[:SAKLA // 4]
            del self.adimlar[:SAKLA // 4]
        return self.koruma.ekle(o)

    def dilim(self, sure, liste=None):
        """Grafik icin son `sure` saniye, en fazla ~1000 noktaya seyreltilmis."""
        s = self.ornekler if liste is None else liste
        if not s:
            return []
        lo, hi = 0, len(s)
        if sure is not None:
            sinir = s[-1].t - sure
            while lo < hi:
                m = (lo + hi) // 2
                if s[m].t < sinir:
                    lo = m + 1
                else:
                    hi = m
        adim = max(1, (len(s) - lo) // 1000)
        parca = s[lo::adim]
        if parca and parca[-1] is not s[-1]:
            parca.append(s[-1])
        return parca


class Pencere(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("3S BMS İzleme")
        self.resize(1320, 860)
        try:
            self.ayar = Ayarlar.yukle(AYAR_DOSYASI)
            if self.ayar.hata():
                raise ValueError(self.ayar.hata())
        except (ValueError, TypeError, IndexError, OSError) as e:
            QMessageBox.warning(self, "Ayarlar", f"ayarlar.json okunamadı, varsayılanlar kullanılıyor.\n{e}")
            self.ayar = Ayarlar()
        self.k = Kayit(self.ayar)
        self.okuyucu = None
        self.benzetim = None
        self.son_veri = None
        self.yeni = True
        self.artan = 0.0

        m = QWidget()
        self.setCentralWidget(m)
        d = QVBoxLayout(m)
        d.addLayout(self._baglanti())
        self.izleme = Izleme(self.ayar)
        self.cc = CoulombSekmesi(self.ayar)
        self.kor = KorumaSekmesi(self.ayar)
        self.pil = PilSekmesi(self.ayar)
        self.kayit = KayitSekmesi()
        self.kayit.k = self.k
        self.ayarlar = AyarSekmesi(self.ayar, AYAR_DOSYASI)
        self.sekme = QTabWidget()
        for ad, w in (("İzleme", self.izleme), ("Coulomb Counting", self.cc), ("Koruma ve Dengeleme", self.kor),
                      ("Pil (Datasheet)", self.pil), ("Seri Kayıt", self.kayit), ("Ayarlar", self.ayarlar)):
            self.sekme.addTab(w, ad)
        d.addWidget(self.sekme)
        self.izleme.aralik.currentIndexChanged.connect(self._tazele)
        self.sekme.currentChanged.connect(self._tazele)
        self.cc.yeniden.connect(self.k.sayac.yeniden_referansla)
        self.ayarlar.kaydedildi.connect(self._bastan)

        temayi_uygula(QApplication.instance(), self.ayar.koyu_tema)
        self._tema_yazisi()

        self.saat = QTimer(self)
        self.saat.timeout.connect(self._tik)
        self.saat.start(250)
        self._portlari_tara()
        self._tazele()

    def _baglanti(self):
        d = QHBoxLayout()
        self.kaynak = QComboBox()
        self.kaynak.setMinimumWidth(300)
        self.kaynak.currentIndexChanged.connect(self._kaynak_degisti)
        self.tara = QPushButton("Portları yenile")
        self.tara.clicked.connect(self._portlari_tara)
        self.hiz_yazi = QLabel("Baud:")
        self.baud = QComboBox()
        self.baud.addItems(["9600", "19200", "38400", "57600", "115200"])
        self.carpan = QComboBox()
        for x in (1, 10, 60):
            self.carpan.addItem(f"{x}×", x)
        self.carpan.setCurrentIndex(2)
        self.carpan.setToolTip("Benzetimde 1 saniyede kaç saniyelik pil zamanı geçeceği")
        self.dugme = QPushButton("Bağlan")
        self.dugme.setMinimumWidth(120)
        self.dugme.clicked.connect(self._dugme)
        self.durum = QLabel("Bağlı değil")
        self.durum.setObjectName("durum")
        for w in (QLabel("Kaynak:"), self.kaynak, self.tara, self.hiz_yazi, self.baud, self.carpan, self.dugme):
            d.addWidget(w)
        d.addSpacing(16)
        d.addWidget(self.durum, 1)
        self.tema_dugmesi = QPushButton()
        self.tema_dugmesi.setObjectName("temaDugmesi")
        self.tema_dugmesi.clicked.connect(self._tema_degistir)
        d.addWidget(self.tema_dugmesi)
        return d

    def _durum(self, metin, seviye=""):
        self.durum.setText(metin)
        if self.durum.property("seviye") != seviye:
            self.durum.setProperty("seviye", seviye)
            self.durum.style().unpolish(self.durum)
            self.durum.style().polish(self.durum)

    def _tema_degistir(self):
        self.ayar.koyu_tema = not tema.koyu
        temayi_uygula(QApplication.instance(), self.ayar.koyu_tema)
        self._tema_yazisi()
        try:
            self.ayar.kaydet(AYAR_DOSYASI)
        except OSError:
            pass
        self.cc.model.layoutChanged.emit()
        for i in range(self.sekme.count()):
            w = self.sekme.widget(i)
            if hasattr(w, "yenile"):
                w.yenile(self.k)
        self.update()

    def _tema_yazisi(self):
        self.tema_dugmesi.setText("Açık tema" if tema.koyu else "Koyu tema")
        self.tema_dugmesi.setToolTip("Açık temaya geç" if tema.koyu else "Koyu temaya geç")

    def _portlari_tara(self):
        eski = self.kaynak.currentData()
        self.kaynak.blockSignals(True)
        self.kaynak.clear()
        for ad, aciklama in veri.portlar():
            self.kaynak.addItem(aciklama if ad in aciklama else f"{ad}, {aciklama}", ad)
        self.kaynak.addItem("Benzetim (kart olmadan, pil modeli)", None)
        self.kaynak.addItem(f"WiFi ({veri.WIFI_AD} ağı)", veri.WIFI)
        self.kaynak.addItem("Proteus simülasyonu (WiFi)", veri.SIMU)
        i = self.kaynak.findData(eski) if eski else 0
        self.kaynak.setCurrentIndex(max(0, i))
        self.kaynak.blockSignals(False)
        self._kaynak_degisti()

    def _kaynak_degisti(self):
        sim = self.kaynak.currentData() is None
        self.hiz_yazi.setText("Zaman hızı:" if sim else "Baud:")
        wifi = self.kaynak.currentData() in (veri.WIFI, veri.SIMU)
        self.hiz_yazi.setVisible(not wifi)
        self.baud.setVisible(not sim and not wifi)
        self.carpan.setVisible(sim)
        if not self.calisiyor():
            self.dugme.setText("Başlat" if sim else "Bağlan")

    def calisiyor(self):
        return self.okuyucu is not None or self.benzetim is not None

    def _dugme(self):
        if self.calisiyor():
            self._durdur("Bağlantı kesildi" if self.okuyucu else "Benzetim durduruldu")
            return
        self._bastan()
        self.son_veri = None
        port = self.kaynak.currentData()
        if port is None:
            self.benzetim = veri.Benzetim(self.ayar)
            self.artan = 0.0
            self._durum("BENZETİM: değerler karttan gelmiyor", "uyari")
        else:
            if port == veri.WIFI:
                self.okuyucu = veri.WifiOkuyucu(parent=self)
            elif port == veri.SIMU:
                self.okuyucu = veri.SimuOkuyucu(parent=self)
                self.kayit.ekle(f"Proteus'taki ESP32'de WIFI=YES, WIFIPORT={veri.SIMU_ADRES[1]} olmalı")
            else:
                self.okuyucu = veri.SeriOkuyucu(port, int(self.baud.currentText()), self)
            self.okuyucu.ornek.connect(self._ornek)
            self.okuyucu.satir.connect(self.kayit.ekle)
            self.okuyucu.koptu.connect(self._koptu)
            self.okuyucu.start()
            self._durum(f"{port} açılıyor")
        self.dugme.setText("Durdur" if port is None else "Bağlantıyı kes")
        for w in (self.kaynak, self.tara, self.baud):
            w.setEnabled(False)

    def _durdur(self, mesaj):
        if self.okuyucu:
            self.okuyucu.durdur()
            self.okuyucu.deleteLater()
        self.okuyucu = self.benzetim = None
        for w in (self.kaynak, self.tara, self.baud):
            w.setEnabled(True)
        self._kaynak_degisti()
        self._durum(mesaj)

    def _koptu(self, hata):
        self.kayit.ekle(f"Bağlantı hatası: {hata}")
        if self.okuyucu and self.okuyucu.port == veri.WIFI:
            mesaj = f"Bağlanılamadı, bilgisayar {veri.WIFI_AD} ağına bağlı mı?"
        else:
            mesaj = "Bağlantı koptu, ayrıntı Seri Kayıt sekmesinde"
        self._durdur(mesaj)
        self._durum(self.durum.text(), "hata")

    def _bastan(self):
        self.k.sifirla()
        self.kor.olay.clear()
        self.cc.izle.setChecked(True)
        self.yeni = True
        self._tazele()

    def _ornek(self, o):
        if self.okuyucu and self.okuyucu.port == veri.SIMU and self.k.ornekler and o.t < self.k.ornekler[-1].t:
            self._bastan()      # simulasyon yeniden baslatildi
        for ad, aktif in self.k.ekle(o):
            self.kor.olay_ekle(o.t, ad, aktif)
        self.son_veri = time.monotonic()
        self.yeni = True

    def _tik(self):
        if self.benzetim:
            c = self.carpan.currentData()
            adim = 0.5 if c == 1 else 1.0
            self.artan += 0.25 * c
            while self.artan >= adim:
                self.artan -= adim
                self._ornek(self.benzetim.adim(adim))
            if self.k.ornekler:
                o = self.k.ornekler[-1]
                self.kayit.ekle("[benzetim] AKIM:%.1f,%s,%s" % (
                    o.akim, ",".join(f"V{i + 1}:{v:.3f}" for i, v in enumerate(o.v)),
                    ",".join(f"T{i + 1}:{s:.1f}" for i, s in enumerate(o.sicaklik))))
        elif self.okuyucu:
            bos = time.monotonic() - self.son_veri if self.son_veri else None
            if self.okuyucu.port == veri.SIMU and not self.okuyucu.bagli:
                self.son_veri = None
                self._durum("Proteus açık, veri bekleniyor" if self.okuyucu.acik
                            else "Proteus bekleniyor, simülasyonu başlat", "uyari")
            elif bos is None:
                self._durum(f"{self.okuyucu.port} açık, veri bekleniyor")
            elif bos > 3:
                self._durum(f"{self.okuyucu.port}: {sayi(bos, 0)} saniyedir veri gelmiyor", "hata")
            else:
                self._durum(f"{self.okuyucu.port} bağlı, {len(self.k.ornekler)} ölçüm", "iyi")
        if self.yeni:
            self._tazele()

    def _tazele(self, *_):
        self.yeni = False
        w = self.sekme.currentWidget() if hasattr(self, "sekme") else None
        if hasattr(w, "yenile"):
            w.yenile(self.k)

    def closeEvent(self, e):
        self.saat.stop()
        if self.okuyucu:
            self.okuyucu.durdur()
        e.accept()


def baslat(app):
    """Windows'un kendi temasindan bagimsiz, ayni gorunsun diye Fusion ve sabit renkler."""
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    temayi_uygula(app, False)


def temayi_uygula(app, koyu):
    tema.sec(koyu)
    app.setPalette(tema.palet())
    app.setStyleSheet(tema.qss())


def main():
    QLocale.setDefault(QLocale(QLocale.Language.Turkish, QLocale.Country.Turkey))
    app = QApplication(sys.argv)
    baslat(app)
    p = Pencere()
    p.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
