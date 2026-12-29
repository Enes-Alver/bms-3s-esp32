import csv
import math

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame,
    QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPlainTextEdit,
    QPushButton, QScrollArea, QSplitter, QTableView, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from cizim import HUCRE_RENK, CubukDelegesi, Grafik, sayi, sure_yaz
from tema import R, renk
from foy import foy
from hesap import (DATASHEET, DS_DESARJ_MA, DS_DESARJ_V, DS_NOMINAL_V, DS_SARJ_MA, DS_SARJ_V, DS_T_UST, HUCRE,
                   Ayarlar)

KIRMIZI, SARI, YESIL, SOLUK = "@kirmizi", "@sari", "@yesil", "@soluk"


def tablo(basliklar, satir):
    t = QTableWidget(satir, len(basliklar))
    t.setHorizontalHeaderLabels(basliklar)
    t.verticalHeader().hide()
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    t.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    for i in range(satir):
        for j in range(len(basliklar)):
            t.setItem(i, j, QTableWidgetItem(""))
    return t


def boya(hucre, metin, rk=None, kalin=False):
    hucre.setText(metin)
    hucre.setForeground(QColor(renk(rk or "@yazi")))
    f = hucre.font()
    f.setBold(kalin)
    hucre.setFont(f)


def boy_sabitle(t, satir_boyu):
    for i in range(t.rowCount()):
        t.setRowHeight(i, satir_boyu)
    t.setFixedHeight(satir_boyu * t.rowCount() + t.horizontalHeader().sizeHint().height() + 4)


def not_yazisi(metin):
    e = QLabel(metin)
    e.setWordWrap(True)
    e.setObjectName("soluk")
    return e


class Izleme(QWidget):
    def __init__(self, ayar):
        super().__init__()
        self.ayar = ayar
        d = QVBoxLayout(self)
        ust = QHBoxLayout()
        ust.setSpacing(0)
        self.g = {}
        for i, (ad, baslik) in enumerate((("v", "Paket gerilimi"), ("i", "Akım"), ("p", "Güç"), ("soc", "Paket SOC"),
                                          ("q", "Kalan kapasite"), ("t", "Kalan süre"))):
            if i:
                c = QFrame()
                c.setFrameShape(QFrame.Shape.VLine)
                c.setObjectName("ayrac")
                ust.addWidget(c)
            k = QVBoxLayout()
            k.setContentsMargins(14, 2, 14, 2)
            k.setSpacing(0)
            b, v, n = QLabel(baslik), QLabel("–"), QLabel(" ")
            b.setObjectName("soluk")
            n.setObjectName("soluk")
            f = QFont(self.font())
            f.setPointSize(19)
            v.setFont(f)
            for w in (b, v, n):
                k.addWidget(w)
            self.g[ad] = (b, v, n)
            ust.addLayout(k, 1)
        d.addLayout(ust)

        self.t = tablo(["Hücre", "Gerilim (V)", "UV – OV aralığı", "SOC (%)", "En düşüğe fark (mV)", "Sıcaklık (°C)",
                        "Dengeleme", "Durum"], HUCRE)
        self.t.setItemDelegateForColumn(2, CubukDelegesi(self.t))
        boy_sabitle(self.t, 34)
        d.addWidget(self.t)

        satir = QHBoxLayout()
        satir.addWidget(QLabel("Grafik aralığı:"))
        self.aralik = QComboBox()
        for ad, s in (("Son 5 dakika", 300), ("Son 30 dakika", 1800), ("Son 2 saat", 7200), ("Tüm kayıt", None)):
            self.aralik.addItem(ad, s)
        self.aralik.setCurrentIndex(1)
        satir.addWidget(self.aralik)
        satir.addSpacing(12)
        satir.addWidget(not_yazisi("Kesikli mor çizgiler gerilimle SOC düzeltmesi yapılan anlardır."), 1)
        d.addLayout(satir)
        hucreler = [(f"Hücre {i + 1}", HUCRE_RENK[i]) for i in range(HUCRE)]
        self.ds = QCheckBox("Datasheet sınırlarını göster")
        self.ds.setChecked(True)
        self.ds.toggled.connect(lambda _: self._sinir())
        satir.insertWidget(2, self.ds)
        self.gv = Grafik("Hücre gerilimleri", "V", hucreler, 3, 0.05)
        self.gi = Grafik("Akım, artı deşarj, eksi şarj", "mA", [("Akım", "@yazi")], 0, 20)
        self.gt = Grafik("Sıcaklık", "°C", hucreler, 1, 4)
        self._sinir()
        d.addWidget(self.gv, 3)
        alt = QHBoxLayout()
        alt.addWidget(self.gi)
        alt.addWidget(self.gt)
        d.addLayout(alt, 2)

    def _sinir(self):
        ac = self.ds.isChecked()
        self.gv.sinirlar = [(DS_SARJ_V, "Şarj sonu 4,20 V"), (DS_DESARJ_V, "Deşarj sonu 3,00 V")] if ac else []
        self.gi.sinirlar = [(DS_DESARJ_MA, "En fazla sürekli deşarj 6,6 A (3C)"),
                            (-DS_SARJ_MA, "En fazla şarj 2,2 A (1C)")] if ac else []
        self.gt.sinirlar = [(DS_T_UST, "Çalışma üst sınırı 60 °C")] if ac else []
        for g in (self.gv, self.gi, self.gt):
            g.update()

    def _yaz(self, ad, deger, alt=" ", baslik=None):
        b, v, n = self.g[ad]
        v.setText(deger)
        n.setText(alt)
        if baslik:
            b.setText(baslik)

    def yenile(self, k):
        if not k.ornekler:
            for ad in self.g:
                self._yaz(ad, "–")
            for i in range(HUCRE):
                for j in range(self.t.columnCount()):
                    self.t.item(i, j).setText("")
                self.t.item(i, 2).setData(Qt.ItemDataRole.UserRole, None)
            for g in (self.gv, self.gi, self.gt):
                g.ver([], [[] for _ in g.seriler])
            return
        o, x, a = k.ornekler[-1], k.adimlar[-1], self.ayar
        v = sum(o.v)
        yon = "deşarj" if o.akim > a.dinlenme_akimi_ma else "şarj" if o.akim < -a.dinlenme_akimi_ma else "dinlenme"
        self._yaz("v", f"{sayi(v, 2)} V", f"en büyük hücre farkı {sayi((max(o.v) - min(o.v)) * 1000, 0)} mV")
        self._yaz("i", f"{sayi(abs(o.akim), 0)} mA", f"{yon}, {sayi(abs(o.akim) / x.q_et, 2)} C")
        self._yaz("p", f"{sayi(abs(v * o.akim) / 1000, 2)} W")
        self._yaz("soc", f"%{sayi(x.paket_soc, 1)}", f"tahmini hata ±%{sayi(x.hata, 2)}")
        self._yaz("q", f"{sayi(x.kalan, 0)} mAh", f"etkin kapasite {sayi(x.q_et, 0)} mAh")
        dolum = x.i_uzun < 0 and x.sure_h is not None
        self._yaz("t", sure_yaz(x.sure_h * 3600) if x.sure_h is not None else "–", "son 60 s ortalamasıyla",
                  "Dolmaya kalan süre" if dolum else "Boşalmaya kalan süre")

        for i in range(HUCRE):
            h = lambda j: self.t.item(i, j)
            sorun = [ad for ad in ("OV", "UV", "OT") if k.koruma.aktif.get(f"{ad}{i + 1}")]
            boya(h(0), f"Hücre {i + 1}", kalin=True)
            boya(h(1), sayi(o.v[i], 3), KIRMIZI if {"OV", "UV"} & set(sorun) else None, True)
            h(2).setData(Qt.ItemDataRole.UserRole, (o.v[i], a.uv, a.ov, KIRMIZI if sorun else HUCRE_RENK[i]))
            boya(h(3), sayi(x.soc[i], 1))
            boya(h(4), sayi(k.dengeleme.fark[i], 0))
            boya(h(5), sayi(o.sicaklik[i], 1), KIRMIZI if "OT" in sorun else None)
            if o.esp and "DENGE" in o.esp:
                ac = bool(o.esp["DENGE"] >> i & 1)
                boya(h(6), "Açık (ESP32)" if ac else "Kapalı (ESP32)", SARI if ac else SOLUK)
            else:
                boya(h(6), "Gerekli" if k.dengeleme.acik[i] else "Yok", SARI if k.dengeleme.acik[i] else SOLUK)
            boya(h(7), ", ".join(sorun) or "Normal", KIRMIZI if sorun else YESIL)

        orn = k.dilim(self.aralik.currentData())
        t = [q.t for q in orn]
        isaret = [q.t for q in k.duzeltmeler]
        self.gv.ver(t, [[q.v[i] for q in orn] for i in range(HUCRE)], isaret)
        self.gi.ver(t, [[q.akim for q in orn]], isaret)
        self.gt.ver(t, [[q.sicaklik[i] for q in orn] for i in range(HUCRE)])


def _not(x):
    if x.duzeltme:
        return "Gerilimle düzeltildi"
    if x.bosluk:
        return "Veri kesilmiş"
    return "Referans" if x.k == x.ref.adim else ""


class AdimModeli(QAbstractTableModel):
    KOLON = (
        ("Adım", lambda x: str(x.k)), ("t (s)", lambda x: sayi(x.t, 2)), ("Δt (s)", lambda x: sayi(x.dt, 3)),
        ("Iₖ₋₁ (mA)", lambda x: sayi(x.i_onceki, 1)), ("Iₖ (mA)", lambda x: sayi(x.i, 1)),
        ("I ort (mA)", lambda x: sayi(x.i_ort, 2)), ("ΔQ (A·s)", lambda x: sayi(x.dq_as, 5)),
        ("ΔQ (mAh)", lambda x: sayi(x.dq, 5)), ("η", lambda x: sayi(x.verim, 3)),
        ("ΣQ (mAh)", lambda x: sayi(x.q, 4)), ("SOC 1 (%)", lambda x: sayi(x.soc[0], 3)),
        ("SOC 2 (%)", lambda x: sayi(x.soc[1], 3)), ("SOC 3 (%)", lambda x: sayi(x.soc[2], 3)),
        ("Not", _not),
    )

    def __init__(self):
        super().__init__()
        self.s = []

    def esitle(self, adimlar):
        n = len(adimlar)
        if n < len(self.s) or (self.s and adimlar and self.s[0] is not adimlar[0]):
            self.beginResetModel()
            self.s = list(adimlar)
            self.endResetModel()
        elif n > len(self.s):
            self.beginInsertRows(QModelIndex(), len(self.s), n - 1)
            self.s.extend(adimlar[len(self.s):])
            self.endInsertRows()

    def rowCount(self, _=QModelIndex()):
        return len(self.s)

    def columnCount(self, _=QModelIndex()):
        return len(self.KOLON)

    def data(self, i, rol=Qt.ItemDataRole.DisplayRole):
        x = self.s[i.row()]
        if rol == Qt.ItemDataRole.DisplayRole:
            return self.KOLON[i.column()][1](x)
        if rol == Qt.ItemDataRole.TextAlignmentRole and i.column() < len(self.KOLON) - 1:
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if rol == Qt.ItemDataRole.BackgroundRole and (x.duzeltme or x.bosluk):
            return QColor(R.duzeltme if x.duzeltme else R.bosluk)

    def headerData(self, n, yon, rol=Qt.ItemDataRole.DisplayRole):
        if rol == Qt.ItemDataRole.DisplayRole and yon == Qt.Orientation.Horizontal:
            return self.KOLON[n][0]


class CoulombSekmesi(QWidget):
    yeniden = pyqtSignal()

    def __init__(self, ayar):
        super().__init__()
        self.ayar, self.secili, self.k, self._bicim = ayar, None, None, None
        d = QVBoxLayout(self)

        ust = QHBoxLayout()
        ust.addWidget(QLabel("Hesabı gösterilen hücre:"))
        self.hucre = QComboBox()
        self.hucre.addItems([f"Hücre {i + 1}" for i in range(HUCRE)])
        self.hucre.currentIndexChanged.connect(self._ciz)
        self.izle = QCheckBox("Son adımı izle")
        self.izle.setChecked(True)
        self.izle.toggled.connect(self._izle_degisti)
        self.ozet = QLabel()
        self.ozet.setObjectName("soluk")
        b1 = QPushButton("Gerilimden yeniden başlat")
        b1.setToolTip("Toplanan yükü sıfırlar, başlangıç SOC'sini bir sonraki ölçümde gerilimden bulur")
        b1.clicked.connect(self.yeniden)
        b2 = QPushButton("Adımları CSV kaydet…")
        b2.clicked.connect(self._csv)
        ust.addWidget(self.hucre)
        ust.addWidget(self.izle)
        ust.addSpacing(12)
        ust.addWidget(self.ozet, 1)
        ust.addWidget(b1)
        ust.addWidget(b2)
        d.addLayout(ust)

        self.fg = QWidget()
        self.fg.setObjectName("foy")
        self.gr = QGridLayout(self.fg)
        self.gr.setContentsMargins(0, 0, 0, 0)
        self.gr.setSpacing(0)
        for j, s in enumerate((19, 34, 33, 14)):
            self.gr.setColumnStretch(j, s)
        self.satirlar = []
        kaydir = QScrollArea()
        kaydir.setWidgetResizable(True)
        kaydir.setWidget(self.fg)

        self.grafik = Grafik("Hücre 1 SOC", "%", [("Hibrit", "@h0"), ("Yalnız gerilimden", "@h1")], 1, 2)
        self.model = AdimModeli()
        self.liste = QTableView()
        self.liste.setModel(self.model)
        self.liste.verticalHeader().hide()
        self.liste.verticalHeader().setDefaultSectionSize(22)
        self.liste.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.liste.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        fm = self.liste.fontMetrics()
        for j, (bas, _) in enumerate(AdimModeli.KOLON[:-1]):
            self.liste.setColumnWidth(j, max(fm.horizontalAdvance(bas), fm.horizontalAdvance("\u22120000,00000")) + 18)
        self.liste.horizontalHeader().setStretchLastSection(True)
        self.liste.clicked.connect(self._secildi)
        self.liste.selectionModel().currentRowChanged.connect(self._klavye)

        alt = QSplitter(Qt.Orientation.Horizontal)
        alt.addWidget(self.liste)
        alt.addWidget(self.grafik)
        alt.setSizes([860, 380])
        b = QSplitter(Qt.Orientation.Vertical)
        b.addWidget(kaydir)
        b.addWidget(alt)
        b.setSizes([520, 230])
        d.addWidget(b, 1)

    def _secildi(self, i):
        self.secili = self.model.s[i.row()]
        self.izle.setChecked(False)
        self._ciz()

    def _klavye(self, yeni, _):
        if self.liste.hasFocus() and yeni.isValid():
            self.izle.setChecked(False)
            self.secili = self.model.s[yeni.row()]
            self._ciz()

    def _izle_degisti(self, acik):
        if acik and self.k:
            self.yenile(self.k)

    def yenile(self, k):
        self.k = k
        self.model.esitle(k.adimlar)
        if self.izle.isChecked() or not k.adimlar or self.secili not in self.model.s:
            self.secili = k.adimlar[-1] if k.adimlar else None
            if k.adimlar:
                self.liste.selectionModel().blockSignals(True)
                self.liste.selectRow(len(k.adimlar) - 1)
                self.liste.selectionModel().blockSignals(False)
                self.liste.scrollToBottom()
        s = k.sayac
        self.ozet.setText(f"Çekilen {sayi(s.cekilen, 2)} mAh, verilen {sayi(s.verilen, 2)} mAh, "
                          f"{s.duzeltme_sayisi} gerilim düzeltmesi, {s.bosluk_sayisi} veri boşluğu")
        self._ciz()

    def _etiketler(self, n):
        while len(self.satirlar) < n:
            s = []
            for c in range(4):
                e = QLabel()
                e.setTextFormat(Qt.TextFormat.RichText)
                e.setMargin(5)
                e.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                e.hide()
                s.append(e)
            self.satirlar.append(s)

    def _ciz(self):
        n = self.hucre.currentIndex()
        f = foy(self.secili, n, self.ayar) if self.secili else [("Hesap adımları ilk ölçümle birlikte görünecek.",)]
        bicim = tuple(len(s) == 1 for s in f)
        self._etiketler(len(f))
        if self._bicim != bicim:
            self._bicim = bicim
            for i, s in enumerate(self.satirlar):
                for e in s:
                    self.gr.removeWidget(e)
                    e.hide()
                if i >= len(f):
                    continue
                if bicim[i]:
                    self.gr.addWidget(s[0], i, 0, 1, 4)
                    s[0].setObjectName("foyBaslik")
                    s[0].setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                    s[0].show()
                    continue
                for j, e in enumerate(s):
                    self.gr.addWidget(e, i, j)
                    e.setObjectName("foySonuc" if j == 3 else "foyHucre")
                    e.setAlignment((Qt.AlignmentFlag.AlignRight if j == 3 else Qt.AlignmentFlag.AlignLeft)
                                   | Qt.AlignmentFlag.AlignVCenter)
                    e.show()
            for i in range(len(self.satirlar) + 2):
                self.gr.setRowStretch(i, 0)
            self.gr.setRowStretch(len(f), 1)
        for i, s in enumerate(f):
            for j, m in enumerate(s):
                if self.satirlar[i][j].text() != m:
                    self.satirlar[i][j].setText(m)
        if self.k:
            ad = self.k.dilim(None, self.k.adimlar)
            self.grafik.baslik = f"Hücre {n + 1} SOC"
            self.grafik.ver([x.t for x in ad], [[x.soc[n] for x in ad], [x.soc_v[n] for x in ad]],
                            [x.t for x in self.k.duzeltmeler])

    def _csv(self):
        if not self.model.s:
            QMessageBox.information(self, "CSV", "Henüz kaydedilecek adım yok.")
            return
        yol, _ = QFileDialog.getSaveFileName(self, "Adımları kaydet", "coulomb_counting.csv", "CSV (*.csv)")
        if not yol:
            return
        try:
            with open(yol, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow([b for b, _ in AdimModeli.KOLON])
                for x in self.model.s:
                    w.writerow([g(x).replace("\u2212", "-") for _, g in AdimModeli.KOLON])
        except OSError as e:
            QMessageBox.warning(self, "CSV", f"Dosya yazılamadı: {e}")


class KorumaSekmesi(QWidget):
    ADLAR = {"OV": "Aşırı gerilim", "UV": "Düşük gerilim", "OT": "Aşırı sıcaklık",
             "OCD": "Aşırı deşarj akımı", "OCC": "Aşırı şarj akımı"}

    def __init__(self, ayar):
        super().__init__()
        self.ayar = ayar
        d = QVBoxLayout(self)
        d.addWidget(QLabel("<b>Koruma eşikleri</b>"))
        self.t = tablo(["Koruma", "Eşik", "Bırakma", "Ölçülen", "Eşiğe kalan", "Durum", "Kaç kez girdi"], 5)
        boy_sabitle(self.t, 28)
        d.addWidget(self.t)
        self.mos = QLabel()
        d.addWidget(self.mos)
        d.addSpacing(10)
        d.addWidget(QLabel("<b>Pasif dengeleme</b>"))
        self.db = tablo(["Hücre", "Gerilim (V)", "En düşüğe fark (mV)", "Koşul", "Direnç akımı V/R (mA)",
                         "Direnç gücü V²/R (W)", "Sonuç"], HUCRE)
        boy_sabitle(self.db, 28)
        d.addWidget(self.db)
        d.addSpacing(10)
        d.addWidget(QLabel("<b>Olaylar</b>"))
        self.olay = QPlainTextEdit()
        self.olay.setReadOnly(True)
        self.olay.setMaximumBlockCount(1000)
        d.addWidget(self.olay, 1)
        d.addWidget(not_yazisi("Eşik kararlarını arayüz gelen ölçümlerden kendisi de hesaplar. MOSFET'leri ESP32 "
                               "sürer, arayüz karta komut göndermez. ESP32 durumunu gönderiyorsa yanında gösterilir. Gerilim ve sıcaklıkta eşik ile bırakma arasında "
                               "histerezis var. Akımda bırakma, eşiğin %90'ıdır."))

    def olay_ekle(self, t, ad, aktif):
        kim = self.ADLAR[ad if ad.startswith("OC") else ad[:2]]
        if not ad.startswith("OC"):
            kim += f", hücre {ad[2:]}"
        self.olay.appendPlainText(f"{sure_yaz(t):>12}   {kim}: {'eşik aşıldı' if aktif else 'normale döndü'}")

    def yenile(self, k):
        a = self.ayar
        o = k.ornekler[-1] if k.ornekler else None
        nan = math.nan
        sic = [s for s in o.sicaklik if math.isfinite(s)] if o else []
        vmax, vmin, i = (max(o.v), min(o.v), o.akim) if o else (nan, nan, nan)
        satir = (
            ("OV", a.ov, a.ov_birak, vmax, a.ov - vmax, "V", 3),
            ("UV", a.uv, a.uv_birak, vmin, vmin - a.uv, "V", 3),
            ("OCD", a.oc_desarj_ma, .9 * a.oc_desarj_ma, max(i, 0) if o else nan,
             a.oc_desarj_ma - max(i, 0) if o else nan, "mA", 0),
            ("OCC", a.oc_sarj_ma, .9 * a.oc_sarj_ma, max(-i, 0) if o else nan,
             a.oc_sarj_ma - max(-i, 0) if o else nan, "mA", 0),
            ("OT", a.ot, a.ot_birak, max(sic) if sic else nan, a.ot - max(sic) if sic else nan, "°C", 1),
        )
        for r, (ad, esik, birak, olc, kalan, br, n) in enumerate(satir):
            aktif = any(v for q, v in k.koruma.aktif.items() if q.startswith(ad))
            adet = sum(v for q, v in k.koruma.sayac.items() if q.startswith(ad))
            kisa = {"OCD": "OC deşarj", "OCC": "OC şarj"}.get(ad, ad)
            for j, m in enumerate((f"{self.ADLAR[ad]} ({kisa})", f"{sayi(esik, n)} {br}", f"{sayi(birak, n)} {br}",
                                   f"{sayi(olc, n)} {br}", f"{sayi(kalan, n)} {br}")):
                boya(self.t.item(r, j), m)
            boya(self.t.item(r, 5), "Aktif" if aktif else "Normal" if o else "–",
                 KIRMIZI if aktif else YESIL if o else None, aktif)
            boya(self.t.item(r, 6), str(adet))
        if o:
            izin = lambda x: (f"<b style='color:{R.yesil}'>açık kalabilir</b>" if x
                              else f"<b style='color:{R.kirmizi}'>kesilmeli</b>")
            metin = (f"Arayüzün hesabına göre yük MOSFET'i (Q4): {izin(k.koruma.yuk_izni())} &nbsp;&nbsp;&nbsp; "
                     f"şarj MOSFET'i (Q5): {izin(k.koruma.sarj_izni())}")
            e = o.esp
            if e and "YUK" in e:
                durum = lambda x: f"<b style='color:{R.yesil if x else R.kirmizi}'>{'açık' if x else 'kapalı'}</b>"
                metin += f"<br>ESP32'nin bildirdiği: Q4 {durum(e['YUK'])}, Q5 {durum(e.get('SARJ', 0))}"
                kod = e.get("KORUMA", 0)
                adlar = [a for b, a in ((1, "OV"), (2, "UV"), (4, "OC deşarj"), (8, "OC şarj"), (16, "OT"),
                                        (32, "sensör okunamıyor")) if kod & b]
                metin += f", koruma: {', '.join(adlar) if adlar else 'yok'}"
            self.mos.setText(metin)
        else:
            self.mos.setText("Yük MOSFET'i (Q4): –     Şarj MOSFET'i (Q5): –")
        for r in range(HUCRE):
            if not o:
                for j in range(7):
                    boya(self.db.item(r, j), f"Hücre {r + 1}" if j == 0 else "–")
                continue
            v, f, acik = o.v[r], k.dengeleme.fark[r], k.dengeleme.acik[r]
            esik = a.denge_birak_mv if acik else a.denge_fark_mv
            if v < a.denge_min_v:
                kosul = f"{sayi(v, 2)} < {sayi(a.denge_min_v, 2)} V, çok düşük"
            else:
                kosul = f"{sayi(f, 0)} {'>' if f > esik else '≤'} {sayi(esik, 0)} mV"
            for j, m in enumerate((f"Hücre {r + 1}", sayi(v, 3), sayi(f, 1), kosul,
                                   sayi(v / a.denge_direnci * 1000, 0), sayi(v * v / a.denge_direnci, 2))):
                boya(self.db.item(r, j), m)
            sonuc = "Boşaltılmalı" if acik else "Kapalı"
            if o.esp and "DENGE" in o.esp:
                sonuc += ", ESP32: " + ("açık" if o.esp["DENGE"] >> r & 1 else "kapalı")
            boya(self.db.item(r, 6), sonuc, SARI if acik else SOLUK, acik)


class KayitSekmesi(QWidget):
    def __init__(self):
        super().__init__()
        self.k = None
        d = QVBoxLayout(self)
        self.metin = QPlainTextEdit()
        self.metin.setReadOnly(True)
        self.metin.setMaximumBlockCount(5000)
        self.metin.setFont(QFont("Consolas", 10))
        self.metin.setPlaceholderText("Seri porttan gelen satırlar")
        d.addWidget(self.metin)
        s = QHBoxLayout()
        self.dur = QCheckBox("Akışı durdur")
        s.addWidget(self.dur)
        s.addStretch()
        t = QPushButton("Temizle")
        t.clicked.connect(self.metin.clear)
        b = QPushButton("Ölçümleri CSV kaydet…")
        b.clicked.connect(self._csv)
        s.addWidget(t)
        s.addWidget(b)
        d.addLayout(s)

    def ekle(self, m):
        if not self.dur.isChecked():
            self.metin.appendPlainText(m)

    def _csv(self):
        if not self.k or not self.k.ornekler:
            QMessageBox.information(self, "CSV", "Henüz kaydedilecek ölçüm yok.")
            return
        yol, _ = QFileDialog.getSaveFileName(self, "Ölçümleri kaydet", "bms_olcum.csv", "CSV (*.csv)")
        if not yol:
            return
        y = lambda x: f"{x:.3f}".replace(".", ",") if math.isfinite(x) else ""
        try:
            with open(yol, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["t (s)", "Akım (mA)", "V1 (V)", "V2 (V)", "V3 (V)", "T1 (°C)", "T2 (°C)", "T3 (°C)"])
                for o in self.k.ornekler:
                    w.writerow([y(x) for x in (o.t, o.akim, *o.v, *o.sicaklik)])
        except OSError as e:
            QMessageBox.warning(self, "CSV", f"Dosya yazılamadı: {e}")


class PilSekmesi(QWidget):
    """Datasheet degerleri ve arayuzun kullandigi dinlenme gerilimi egrisi."""

    def __init__(self, ayar):
        super().__init__()
        self.ayar = ayar
        d = QHBoxLayout(self)
        sol = QVBoxLayout()
        sol.addWidget(QLabel("<b>ORION 18650/22 datasheet değerleri</b>"))
        t = tablo(["Özellik", "Değer"], len(DATASHEET))
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for i, (ad, deger) in enumerate(DATASHEET):
            boya(t.item(i, 0), ad)
            boya(t.item(i, 1), deger)
        boy_sabitle(t, 28)
        sol.addWidget(t)
        sol.addWidget(not_yazisi(
            "Arayüzde kullanılan karşılıkları: kapasite 2200 mAh, iç direnç 35 mΩ, UV 3,00 V, şarj akımı sınırı "
            "2200 mA, OT 55 °C (60 °C çalışma sınırının altında pay bırakıldı). Deşarj akımı sınırı 2500 mA "
            "kaldı: pil 6,6 A verebilir ama kartta 3 A sigorta ve en fazla 3,2 A ölçen INA219 var."))
        sol.addWidget(not_yazisi(
            "Datasheet'te deşarj eğrisi verilmemiş. Sağdaki eğrinin uç noktaları (%0 = 3,00 V, %100 = 4,20 V) "
            "datasheet'ten, aradaki noktalar tipik Li-ion dinlenme eğrisinden alındı. Pil 1 saat dinlendirilip "
            "farklı doluluklarda ölçülürse tablo Ayarlar sekmesinden düzeltilebilir."))
        sol.addStretch()
        d.addLayout(sol, 2)
        self.g = Grafik("Dinlenme gerilimi, yatay eksen SOC", "V", [("OCV tablosu", "@h0")], 2, 0.5,
                        [(DS_SARJ_V, "Şarj sonu 4,20 V"), (DS_NOMINAL_V, "Nominal 3,7 V"),
                         (DS_DESARJ_V, "Deşarj sonu 3,00 V")], ("SOC", "%", 1))
        self.g.noktali = True
        d.addWidget(self.g, 3)

    def yenile(self, _):
        o = self.ayar.ocv
        self.g.ver([s for s, _ in o], [[v for _, v in o]])


class AyarSekmesi(QWidget):
    kaydedildi = pyqtSignal()
    ALAN = (
        ("Pil", (("kapasite_mah", "Nominal kapasite Qnom", "mAh", 0, 1, 100000),
                 ("soh", "Sağlık durumu SoH", "%", 1, 1, 100),
                 ("ic_direnc_mohm", "Hücre iç direnci Riç", "mΩ", 1, 0, 1000),
                 ("sarj_verimi", "Şarj verimi η", "%", 1, 50, 100))),
        ("Coulomb counting", (("dinlenme_akimi_ma", "Dinlenme akımı Id", "mA", 0, 1, 1000),
                              ("dinlenme_suresi_s", "Dinlenme süresi Td", "s", 0, 5, 36000),
                              ("alfa", "Gerilim ağırlığı α", "", 2, 0, 1),
                              ("max_adim_s", "Veri boşluğu sınırı", "s", 1, 0.5, 600),
                              ("akim_ofset_ma", "Akım ofset hatası Iofs", "mA", 1, 0, 100),
                              ("akim_kazanc_hatasi", "Akım kazanç hatası g", "%", 1, 0, 20))),
        ("Koruma", (("ov", "OV eşiği", "V", 2, 3, 5), ("ov_birak", "OV bırakma", "V", 2, 3, 5),
                    ("uv", "UV eşiği", "V", 2, 1, 4), ("uv_birak", "UV bırakma", "V", 2, 1, 4),
                    ("oc_desarj_ma", "OC deşarj", "mA", 0, 1, 3200), ("oc_sarj_ma", "OC şarj", "mA", 0, 1, 3200),
                    ("ot", "OT eşiği", "°C", 1, 0, 100), ("ot_birak", "OT bırakma", "°C", 1, 0, 100))),
        ("Dengeleme", (("denge_fark_mv", "Başlama farkı", "mV", 0, 1, 500),
                       ("denge_birak_mv", "Durma farkı", "mV", 0, 0, 500),
                       ("denge_min_v", "En düşük hücre gerilimi", "V", 2, 2, 4.2),
                       ("denge_direnci", "Boşaltma direnci R", "Ω", 1, 1, 1000))),
    )

    def __init__(self, ayar, yol):
        super().__init__()
        self.ayar, self.yol, self.kutu = ayar, yol, {}
        d = QVBoxLayout(self)
        s = QHBoxLayout()
        sutun = [QVBoxLayout(), QVBoxLayout()]
        for n, (ad, alanlar) in enumerate(self.ALAN):
            g = QGroupBox(ad)
            f = QFormLayout(g)
            for a, etiket, birim, hane, lo, hi in alanlar:
                k = QDoubleSpinBox()
                k.setDecimals(hane)
                k.setRange(lo, hi)
                k.setSingleStep(10 ** -hane if hane else 10)
                k.setSuffix(f" {birim}" if birim else "")
                k.setMinimumWidth(130)
                f.addRow(etiket, k)
                self.kutu[a] = k
            sutun[n // 2].addWidget(g)
        for x in sutun:
            x.addStretch()
            s.addLayout(x, 1)
        g = QGroupBox("Açık devre gerilimi (OCV) tablosu")
        f = QVBoxLayout(g)
        self.ocv = QTableWidget(12, 2)
        self.ocv.setHorizontalHeaderLabels(["SOC (%)", "Gerilim (V)"])
        self.ocv.verticalHeader().hide()
        self.ocv.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        f.addWidget(self.ocv)
        f.addWidget(not_yazisi("Uç noktalar ORION 18650/22 datasheet'inden, aradakiler tipik Li-ion eğrisinden. "
                               "Satırlar küçükten büyüğe sıralı olmalı."))
        s.addWidget(g, 1)
        d.addLayout(s, 1)
        alt = QHBoxLayout()
        self.mesaj = QLabel("Kaydedince coulomb counting baştan başlar.")
        alt.addWidget(self.mesaj, 1)
        b1 = QPushButton("Varsayılanlar")
        b1.clicked.connect(lambda: self.doldur(Ayarlar()))
        b2 = QPushButton("Kaydet ve uygula")
        b2.clicked.connect(self._kaydet)
        alt.addWidget(b1)
        alt.addWidget(b2)
        d.addLayout(alt)
        self.doldur(ayar)

    def doldur(self, a):
        for ad, k in self.kutu.items():
            k.setValue(getattr(a, ad))
        self.ocv.setRowCount(max(12, len(a.ocv) + 2))
        for i in range(self.ocv.rowCount()):
            for j in (0, 1):
                m = f"{a.ocv[i][j]:.{2 if j else 0}f}".replace(".", ",") if i < len(a.ocv) else ""
                self.ocv.setItem(i, j, QTableWidgetItem(m))

    def _kaydet(self):
        yeni = Ayarlar(**{ad: k.value() for ad, k in self.kutu.items()})
        try:
            yeni.ocv = []
            for i in range(self.ocv.rowCount()):
                m = [(self.ocv.item(i, j).text() if self.ocv.item(i, j) else "").strip().replace(",", ".")
                     for j in (0, 1)]
                if any(m):
                    yeni.ocv.append([float(m[0]), float(m[1])])
        except ValueError:
            QMessageBox.warning(self, "Ayarlar", "OCV tablosunda sayı olmayan ya da yarım kalan bir satır var.")
            return
        h = yeni.hata()
        if h:
            QMessageBox.warning(self, "Ayarlar", h)
            return
        yeni.koyu_tema = self.ayar.koyu_tema
        self.ayar.__dict__.update(yeni.__dict__)
        try:
            self.ayar.kaydet(self.yol)
            self.mesaj.setText("Kaydedildi, coulomb counting baştan başladı.")
        except OSError as e:
            self.mesaj.setText(f"Uygulandı ama dosyaya yazılamadı: {e}")
        self.kaydedildi.emit()
