"""Acik ve koyu tema renkleri. Bilesenler rengi cizim aninda buradan okur, tema degisince hepsi degisir."""
from types import SimpleNamespace

from PyQt6.QtGui import QColor, QPalette

ACIK = dict(
    arka="#F6F7F8", zemin="#FFFFFF", zemin2="#F1F3F5", dugme="#ECEFF1", yazi="#20262C", soluk="#5C6670",
    pasif="#8A939B", kenar="#C9CED3", izgara="#D5D9DD", ince="#E6E9EC", baslik="#E4E9ED", secim="#D3E4F0",
    vurgu="#1F5F8B", vurgu_yazi="#FFFFFF", sifir="#8A939B", isaret="#6B5B95", sinir="#B3261E",
    kirmizi="#B3261E", sari="#9A5B00", yesil="#1E6B3A", duzeltme="#E9E4F2", bosluk="#FBE9D5",
    h0="#0072B2", h1="#C2500A", h2="#00805A", ipucu="#FFFFFF",
)
KOYU = dict(
    arka="#1B1F23", zemin="#22272C", zemin2="#262C31", dugme="#2B3136", yazi="#E3E7EA", soluk="#9AA4AD",
    pasif="#6B747C", kenar="#3A4148", izgara="#323940", ince="#2D3339", baslik="#2B3136", secim="#2F4A61",
    vurgu="#4A8EC4", vurgu_yazi="#FFFFFF", sifir="#6B747C", isaret="#A99BD1", sinir="#EE7B72",
    kirmizi="#F2867E", sari="#E3B256", yesil="#6CC48A", duzeltme="#3A3450", bosluk="#4A3A26",
    h0="#56B4E9", h1="#F0954A", h2="#3FC79A", ipucu="#2B3136",
)

R = SimpleNamespace(**ACIK)
koyu = False


def sec(k):
    global koyu
    koyu = bool(k)
    R.__dict__.update(KOYU if koyu else ACIK)


def renk(x):
    """'@kirmizi' gibi adlari o anki temanin rengine cevirir, duz renkleri oldugu gibi birakir."""
    return getattr(R, x[1:]) if isinstance(x, str) and x.startswith("@") else x


def palet():
    p, C = QPalette(), QPalette.ColorRole
    for rol, ad in ((C.Window, "arka"), (C.WindowText, "yazi"), (C.Base, "zemin"), (C.AlternateBase, "zemin2"),
                    (C.Text, "yazi"), (C.Button, "dugme"), (C.ButtonText, "yazi"), (C.Highlight, "vurgu"),
                    (C.HighlightedText, "vurgu_yazi"), (C.ToolTipBase, "ipucu"), (C.ToolTipText, "yazi"),
                    (C.PlaceholderText, "soluk"), (C.Light, "kenar"), (C.Midlight, "kenar"), (C.Mid, "kenar"),
                    (C.Dark, "arka"), (C.Shadow, "arka")):
        p.setColor(rol, QColor(getattr(R, ad)))
    for rol in (C.Text, C.ButtonText, C.WindowText):
        p.setColor(QPalette.ColorGroup.Disabled, rol, QColor(R.pasif))
    p.setColor(QPalette.ColorGroup.Disabled, C.Button, QColor(R.arka))
    return p


def qss():
    r = R
    return f"""
QTabWidget::pane {{ border: 1px solid {r.kenar}; background: {r.arka}; }}
QTableView, QPlainTextEdit, QScrollArea {{ border: 1px solid {r.kenar}; }}
QTableView {{ gridline-color: {r.ince}; selection-background-color: {r.secim}; selection-color: {r.yazi}; }}
QHeaderView::section {{ background: {r.baslik}; color: {r.yazi}; border: none; border-right: 1px solid {r.kenar};
                       border-bottom: 1px solid {r.kenar}; padding: 4px; }}
QTableCornerButton::section {{ background: {r.baslik}; border: none; }}
QWidget#foy {{ background: {r.zemin}; }}
QLabel#foyBaslik {{ background: {r.baslik}; font-weight: 600; border-bottom: 1px solid {r.kenar}; }}
QLabel#foyHucre {{ background: {r.zemin}; border-bottom: 1px solid {r.ince}; }}
QLabel#foySonuc {{ background: {r.zemin}; border-bottom: 1px solid {r.ince}; font-weight: 600; }}
QLabel#soluk {{ color: {r.soluk}; }}
QFrame#ayrac {{ color: {r.kenar}; }}
QLabel#durum[seviye="uyari"] {{ color: {r.sari}; font-weight: 600; }}
QLabel#durum[seviye="hata"] {{ color: {r.kirmizi}; }}
QLabel#durum[seviye="iyi"] {{ color: {r.yesil}; }}
QPushButton#temaDugmesi {{ padding: 3px 12px; }}
"""
