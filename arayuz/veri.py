"""Seri port ve WiFi okuma, kart yokken kullanilan pil benzetimi."""
import math
import random
import socket
import time

from PyQt6.QtCore import QThread, pyqtSignal

from hesap import HUCRE, Ornek

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    serial = None

# BMS_ESP32.ino'daki WiFi ayarlariyla ayni
WIFI_AD = "BMS_3S"
WIFI_ADRES = ("192.168.4.1", 3333)
WIFI = "WiFi"           # kaynak listesindeki adi
# Proteus'taki ESP32'nin WiFi'si bilgisayara bu adresten acilir (ESP32 ayarlari: WIFI=YES, WIFIPORT=3333)
SIMU_ADRES = ("127.0.0.1", 3333)
SIMU = "Proteus"


def portlar():
    if serial is None:
        return []
    return sorted((p.device, p.description) for p in serial.tools.list_ports.comports())


class Ayristirici:
    """AKIM:1250,V1:3.72,V2:3.68,V3:3.71,T1:28.5,T2:30.1,T3:27.8

    ZAMAN:<ms> alani varsa adim suresi ESP32'nin saatinden, yoksa PC saatinden alinir.
    Sicaklik gelmezse son bilinen deger kullanilir. BMS_ESP32 ayrica DENGE (bit 0-2: hucre 1-3),
    SARJ, YUK (MOSFET durumlari) ve KORUMA (1 OV, 2 UV, 4 OCD, 8 OCC, 16 OT, 32 sensor) gonderir.
    """
    DURUM = ("DENGE", "SARJ", "YUK", "KORUMA")
    GEREKLI = ("AKIM", "V1", "V2", "V3")

    def __init__(self):
        self.sicaklik = [math.nan] * HUCRE
        self.t0 = time.monotonic()

    def satir(self, metin):
        """(Ornek ya da None, eksik alanlar)"""
        alan = {}
        for parca in metin.split(","):
            ad, ayrac, deger = parca.partition(":")
            if not ayrac:
                continue
            try:
                x = float(deger)
            except ValueError:
                continue
            ad = ad.strip().upper()
            if math.isfinite(x):
                alan[ad] = x
            elif ad.startswith("T"):
                alan[ad] = math.nan      # sensor takili degil
        if not any(a in alan for a in self.GEREKLI):
            return None, []
        eksik = [a for a in self.GEREKLI if a not in alan]
        if eksik:
            return None, eksik
        for i in range(HUCRE):
            self.sicaklik[i] = alan.get(f"T{i + 1}", self.sicaklik[i])
        t = alan["ZAMAN"] / 1000.0 if "ZAMAN" in alan else time.monotonic() - self.t0
        esp = {a: int(alan[a]) for a in self.DURUM if a in alan} or None
        return Ornek(t, alan["AKIM"], [alan[f"V{i}"] for i in (1, 2, 3)], list(self.sicaklik), esp), []


class SeriOkuyucu(QThread):
    ornek = pyqtSignal(object)
    satir = pyqtSignal(str)
    koptu = pyqtSignal(str)

    def __init__(self, port, baud, parent=None):
        super().__init__(parent)
        self.port, self.baud = port, baud
        self._dur = False

    def _parcalar(self):
        """Porttan gelen ham baytlar."""
        with serial.Serial(self.port, self.baud, timeout=0.3) as s:
            self.msleep(500)        # port acilinca ESP32 resetleniyor
            s.reset_input_buffer()
            while not self._dur:
                yield s.read(s.in_waiting or 1)

    def run(self):
        ayr = Ayristirici()
        tampon = b""
        try:
            for parca in self._parcalar():
                tampon += parca
                *satirlar, tampon = tampon.split(b"\n")
                for ham in satirlar:
                    metin = ham.decode("utf-8", "replace").strip()
                    if not metin:
                        continue
                    self.satir.emit(metin)
                    o, eksik = ayr.satir(metin)
                    if o:
                        self.ornek.emit(o)
                    elif eksik:
                        self.satir.emit("  (kullanılmadı, eksik alan: " + ", ".join(eksik) + ")")
        except Exception as e:
            if not self._dur:
                self.koptu.emit(str(e))

    def durdur(self):
        self._dur = True
        self.wait(2000)


class WifiOkuyucu(SeriOkuyucu):
    """ESP32'nin kendi agindan (TCP) ayni satirlari okur.

    Ilk baglanti kurulamazsa hata verir. Sonradan kesilirse sayim bozulmasin diye
    durdurulana kadar yeniden baglanmayi dener.
    """
    AD, ADRES = WIFI, WIFI_ADRES
    BAGLANTI_S = 1.5        # durdur()'daki 2 saniyelik beklemeden kisa olmali
    ILK_S = SESSIZ_S = 4.0  # ilk veri / sonraki veriler bu kadar gelmezse baglanti olmus sayilir
    BEKLE = False           # ilk baglanti kurulamazsa hata vermek yerine bekle

    def __init__(self, adres=None, parent=None):
        super().__init__(self.AD, None, parent)
        self.adres = adres or self.ADRES
        self.acik = False       # karsi taraf baglantiyi kabul ediyor
        self.bagli = False      # veri geliyor

    def _parcalar(self):
        baglandi = False
        while not self._dur:
            try:
                self.acik = False
                with socket.create_connection(self.adres, timeout=self.BAGLANTI_S) as s:
                    baglandi = self.acik = True
                    yield from self._oku(s)
            except OSError as e:
                if self._dur:
                    return
                if not baglandi and not self.BEKLE:
                    raise ConnectionError(
                        f"{self.adres[0]} adresine ulaşılamadı. Bilgisayar {WIFI_AD} ağına bağlı mı? ({e})") from e
                if self.bagli:
                    self.satir.emit(f"{self.AD} kesildi, yeniden bağlanılıyor ({e})")
                self.bagli = False
                self.msleep(300)

    def _oku(self, s):
        s.settimeout(0.3)
        son = time.monotonic()
        while not self._dur:
            try:
                parca = s.recv(4096)
            except socket.timeout:
                if time.monotonic() - son > (self.SESSIZ_S if self.bagli else self.ILK_S):
                    raise ConnectionError("veri gelmiyor")
                continue
            if not parca:
                raise ConnectionError("ESP32 bağlantıyı kapattı")
            if not self.bagli:
                self.bagli = True
                self.satir.emit(f"{self.AD} bağlandı: {self.adres[0]}:{self.adres[1]}")
            son = time.monotonic()
            yield parca


class SimuOkuyucu(WifiOkuyucu):
    """Proteus'taki ESP32'ye baglanir, simulasyon baslamadiysa baslamasini bekler.

    Proteus baglantiyi ESP32'nin agi acilmadan once de kabul eder, bu yuzden ilk veri icin kisa beklenir.
    Sonraki sure uzundur: simulasyon gercek zamandan yavastir, duraklatilabilir de.
    """
    AD, ADRES = SIMU, SIMU_ADRES
    BAGLANTI_S = 0.5
    ILK_S, SESSIZ_S = 1.5, 10.0
    BEKLE = True


class Benzetim:
    """Uc hucreli paket: OCV tablosu + ic direnc + olcum gurultusu.

    Cevrim: kisa dinlenme, degisken yukle desarj, uzun dinlenme, sabit akimla sarj, uzun dinlenme.
    Hucrelerin SOC ve kapasiteleri bilerek farkli, dengeleme ve paket SOC'si gorulsun diye.
    """
    CEVRIM = ((60, "bekle"), (1500, "desarj"), (2400, "bekle"), (1200, "sarj"), (2400, "bekle"))

    def __init__(self, ayar, tohum=None):
        self.ayar = ayar
        self.r = random.Random(tohum)
        self.t = 0.0
        self.soc = [79.0, 77.5, 80.5]
        self.kap = [ayar.kapasite_mah * x for x in (0.99, 0.97, 1.0)]
        self.sicaklik = [24.6, 25.1, 24.3]
        self.i = 0.0

    def _ocv(self, soc):
        tablo = self.ayar.ocv
        soc = max(tablo[0][0], min(tablo[-1][0], soc))
        for (s0, v0), (s1, v1) in zip(tablo, tablo[1:]):
            if soc <= s1:
                return v0 + (soc - s0) / (s1 - s0) * (v1 - v0)

    def _hedef(self):
        x = self.t % sum(s for s, _ in self.CEVRIM)
        for sure, ad in self.CEVRIM:
            if x < sure:
                break
            x -= sure
        if ad == "desarj":
            return (1300, 1900, 700, 1600)[int(x // 90) % 4]
        return -1000 if ad == "sarj" else 0

    def adim(self, dt=1.0):
        self.t += dt
        self.i += (self._hedef() - self.i) * min(1.0, dt / 2.0)
        if abs(self.i) < 1:
            self.i = 0.0
        r = self.ayar.ic_direnc_mohm / 1000.0
        v = []
        for n in range(HUCRE):
            self.soc[n] -= self.i * dt / 3600.0 / self.kap[n] * 100.0
            hedef = 25 + 4.5 * (self.i / 1000.0) ** 2 + n * 0.4
            self.sicaklik[n] += dt / 400.0 * (hedef - self.sicaklik[n])
            v.append(round(self._ocv(self.soc[n]) - self.i / 1000.0 * r + self.r.gauss(0, 0.0008), 3))
        return Ornek(self.t, round(self.i + self.r.gauss(0, 0.6), 1), v,
                     [round(s + self.r.gauss(0, 0.05), 1) for s in self.sicaklik])
