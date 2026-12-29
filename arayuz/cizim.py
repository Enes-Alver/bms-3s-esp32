"""Zaman grafigi ve gerilim cubugu. Ek kutuphane gerekmesin diye QPainter ile cizildi."""
import math
from bisect import bisect_left

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QSizePolicy, QStyledItemDelegate, QWidget

from tema import R, renk

HUCRE_RENK = ("@h0", "@h1", "@h2")      # tema.py'deki renk adlari


def sayi(x, n=1):
    """Ondalik virgullu, eksi isaretli sayi. None ve nan icin tire."""
    if x is None or not math.isfinite(x):
        return "–"
    s = f"{x:.{n}f}"
    if float(s) == 0:
        s = s.lstrip("-")
    return s.replace(".", ",").replace("-", "\u2212")


def sure_yaz(s):
    s = int(s)
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} dk {s % 60:02d} s"
    return f"{s // 3600} sa {s % 3600 // 60:02d} dk"


def _adim(aralik, n):
    ham = aralik / max(1, n)
    us = 10 ** math.floor(math.log10(ham))
    return next(k * us for k in (1, 2, 5, 10) if k * us >= ham * 0.999)


class Grafik(QWidget):
    def __init__(self, baslik, birim, seriler, hane=2, en_az=0.0, sinirlar=(), x_eksen=None, parent=None):
        """seriler: [(ad, renk)], en_az: dikey eksenin en dar acikligi
        sinirlar: [(deger, yazi)] yatay kesikli cizgi, datasheet sinirlari icin
        x_eksen: (ad, birim, hane) verilirse yatay eksen zaman degil o buyukluktur"""
        super().__init__(parent)
        self.baslik, self.birim, self.seriler = baslik, birim, seriler
        self.hane, self.en_az, self.sinirlar, self.x_eksen = hane, en_az, sinirlar, x_eksen
        self.noktali = False
        self.t, self.y, self.isaret = [], [[] for _ in seriler], []
        self._fare = None
        self.setMouseTracking(True)
        self.setMinimumHeight(130)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def ver(self, t, y, isaret=()):
        self.t, self.y, self.isaret = t, y, isaret
        self.update()

    def mouseMoveEvent(self, e):
        self._fare = e.position()
        self.update()

    def leaveEvent(self, e):
        self._fare = None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(R.zemin))
        p.setPen(QColor(R.kenar))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        fm = QFontMetricsF(self.font())
        h = fm.height()
        kutu = QRectF(fm.horizontalAdvance("\u22120000,0") + 12, h + 14, 0, 0)
        kutu.setRight(self.width() - 14)
        kutu.setBottom(self.height() - h - 10)

        kalin = self.font()
        kalin.setBold(True)
        p.setFont(kalin)
        p.setPen(QColor(R.yazi))
        p.drawText(QPointF(10, h + 2), f"{self.baslik} ({self.birim})")
        p.setFont(self.font())
        if len(self.seriler) > 1:
            x = self.width() - 14.0
            for ad, rk in reversed(self.seriler):
                x -= fm.horizontalAdvance(ad)
                p.setPen(QColor(R.yazi))
                p.drawText(QPointF(x, h + 2), ad)
                x -= 22
                p.setPen(QPen(QColor(renk(rk)), 2.5))
                p.drawLine(QPointF(x, h * 0.7 + 2), QPointF(x + 16, h * 0.7 + 2))
                x -= 14

        degerler = [v for s in self.y for v in s if math.isfinite(v)]
        if len(self.t) < 2 or not degerler or kutu.height() < 20 or self.t[-1] <= self.t[0]:
            p.setPen(QColor(R.soluk))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Veri bekleniyor")
            return

        lo, hi = min(degerler), max(degerler)
        for v, _ in self.sinirlar:
            lo, hi = min(lo, v), max(hi, v)
        if hi - lo < self.en_az:
            orta = (hi + lo) / 2
            lo, hi = orta - self.en_az / 2, orta + self.en_az / 2
        pay = (hi - lo) * 0.08 or 1
        lo, hi = lo - pay, hi + pay
        t0, t1 = self.t[0], self.t[-1]
        X = lambda t: kutu.left() + (t - t0) / (t1 - t0) * kutu.width()
        Y = lambda v: kutu.bottom() - (v - lo) / (hi - lo) * kutu.height()

        dy = _adim(hi - lo, max(2, int(kutu.height() // 34)))
        hane = 0 if dy >= 1 else -math.floor(math.log10(dy) + 1e-9)
        v = math.ceil(lo / dy) * dy
        while v <= hi:
            y = Y(v)
            p.setPen(QPen(QColor(R.sifir if abs(v) < dy * 1e-6 else R.izgara), 1))
            p.drawLine(QPointF(kutu.left(), y), QPointF(kutu.right(), y))
            p.setPen(QColor(R.soluk))
            p.drawText(QRectF(0, y - h / 2, kutu.left() - 6, h),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, sayi(v, hane))
            v += dy

        if self.x_eksen:
            dt = _adim(t1 - t0, max(2, int(kutu.width() // 80)))
        else:
            adimlar = (5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 14400, 43200, 86400)
            dt = next((a for a in adimlar if (t1 - t0) / a <= max(2, kutu.width() // 95)), 86400)
        t = math.ceil(t0 / dt) * dt
        while t <= t1 + dt * 1e-6:
            x = X(t)
            p.setPen(QPen(QColor(R.izgara), 1))
            p.drawLine(QPointF(x, kutu.top()), QPointF(x, kutu.bottom()))
            s = int(t)
            if self.x_eksen:
                yazi = sayi(t, 0 if dt >= 1 else 1)
                yazi = "%" + yazi if self.x_eksen[1] == "%" else f"{yazi} {self.x_eksen[1]}"
            else:
                yazi = f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if t1 >= 3600 else f"{s // 60}:{s % 60:02d}"
            p.setPen(QColor(R.soluk))
            p.drawText(QRectF(x - 45, kutu.bottom() + 3, 90, h), Qt.AlignmentFlag.AlignCenter, yazi)
            t += dt

        for v, yazi in self.sinirlar:
            y = Y(v)
            p.setPen(QPen(QColor(R.sinir), 1.2, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(kutu.left(), y), QPointF(kutu.right(), y))
            p.setPen(QColor(R.sinir))
            ust = y - 3 if Y(lo) - y > h + 4 else y + h
            p.drawText(QPointF(kutu.left() + 6, ust), yazi)

        for t in self.isaret:
            if t0 <= t <= t1:
                p.setPen(QPen(QColor(R.isaret), 1.4, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(X(t), kutu.top()), QPointF(X(t), kutu.bottom()))

        p.setClipRect(kutu.adjusted(-1, -1, 1, 1))
        for (ad, rk), s in zip(self.seriler, self.y):
            p.setPen(QPen(QColor(renk(rk)), 1.6))
            cizgi = QPolygonF()
            for t, v in zip(self.t, s):
                if math.isfinite(v):
                    cizgi.append(QPointF(X(t), Y(v)))
            p.drawPolyline(cizgi)
            if self.noktali:
                p.setBrush(QColor(renk(rk)))
                for q in cizgi:
                    p.drawEllipse(q, 3, 3)
        p.setClipping(False)

        if self._fare and kutu.contains(self._fare):
            t = t0 + (self._fare.x() - kutu.left()) / kutu.width() * (t1 - t0)
            i = min(len(self.t) - 1, bisect_left(self.t, t))
            x = X(self.t[i])
            p.setPen(QPen(QColor(R.yazi), 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(x, kutu.top()), QPointF(x, kutu.bottom()))
            satir = [f"{self.x_eksen[0]} = {sayi(self.t[i], self.x_eksen[2])} {self.x_eksen[1]}" if self.x_eksen
                     else f"t = {sure_yaz(self.t[i])}"]
            satir += [f"{ad}: {sayi(s[i], self.hane)} {self.birim}" for (ad, _), s in zip(self.seriler, self.y)]
            gen = max(fm.horizontalAdvance(z) for z in satir) + 14
            r = QRectF(x + 8 if x + 8 + gen < kutu.right() else x - 8 - gen, kutu.top() + 4, gen, h * len(satir) + 8)
            p.setPen(QPen(QColor(R.kenar), 1))
            arka = QColor(R.zemin)
            arka.setAlpha(240)
            p.setBrush(arka)
            p.drawRect(r)
            p.setPen(QColor(R.yazi))
            for n, z in enumerate(satir):
                p.drawText(QPointF(r.left() + 7, r.top() + 4 + h * (n + 0.8)), z)


class CubukDelegesi(QStyledItemDelegate):
    """Hucre gerilimini UV-OV araliginda cubukla gosterir. UserRole: (deger, alt, ust, renk)"""

    def paint(self, p, opt, idx):
        d = idx.data(Qt.ItemDataRole.UserRole)
        if not d:
            return
        v, alt, ust, rk = d
        r = QRectF(opt.rect).adjusted(10, 0, -10, 0)
        r = QRectF(r.left(), r.center().y() - 6, r.width(), 12)
        p.save()
        p.setPen(QPen(QColor(R.kenar), 1))
        p.setBrush(QColor(R.zemin))
        p.drawRect(r)
        oran = max(0.0, min(1.0, (v - alt) / (ust - alt)))
        p.fillRect(QRectF(r.left() + 1, r.top() + 1, (r.width() - 1) * oran, r.height() - 1), QColor(renk(rk)))
        p.restore()
