"""Secilen adimin hesap foyu: her asamanin formulu, sayilar yerine konmus hali ve sonucu."""
from cizim import sayi, sure_yaz

S = sayi
EKSI = "\u2212"


def P(x, n):
    """Eksi sayiyi parantez icinde yazar."""
    return f"({S(x, n)})" if x < 0 else S(x, n)


def _soc_ocv(h):
    return (f"{S(h.s0, 0)} + ({S(h.v_ocv, 4)} {EKSI} {S(h.v0, 2)}) / ({S(h.v1, 2)} {EKSI} {S(h.v0, 2)})"
            f" · ({S(h.s1, 0)} {EKSI} {S(h.s0, 0)})")


OCV_FORMUL = (f"SOC<sub>OCV</sub> = S<sub>1</sub> + (V<sub>OCV</sub> {EKSI} V<sub>1</sub>) / "
              f"(V<sub>2</sub> {EKSI} V<sub>1</sub>) · (S<sub>2</sub> {EKSI} S<sub>1</sub>)")


def foy(x, n, a):
    """x: Adim, n: hucre indisi, a: Ayarlar.

    Donen her satir ya (asama, formul, sayilar, sonuc) ya da tek elemanli bolum basligidir.
    """
    ref, h, c = x.ref, x.ref.ocv[n], n + 1
    out = []
    ekle = lambda *s: out.append(s)

    ekle(f"A. Referans: adım {ref.adim}, t = {S(ref.t, 1)} s. {ref.sebep}")
    ekle("1. Etkin kapasite", "Q<sub>et</sub> = Q<sub>nom</sub> · SoH / 100",
         f"{S(a.kapasite_mah, 0)} · {S(a.soh, 1)} / 100", f"{S(x.q_et, 1)} mAh")
    ekle("2. Açık devre gerilimi", "V<sub>OCV</sub> = V + I · R<sub>iç</sub>",
         f"{S(h.v, 3)} + {P(h.akim / 1000, 4)} · {S(h.r, 3)}", f"{S(h.v_ocv, 4)} V")
    ekle("3. Gerilimden SOC", OCV_FORMUL,
         "Tablo dışında, uca sabitlendi" if h.sinirda else _soc_ocv(h), f"%{S(h.soc, 3)}")
    if ref.soc_cc is None:
        ekle("4. Başlangıç SOC", "SOC<sub>0</sub> = SOC<sub>OCV</sub>", S(h.soc, 3), f"%{S(ref.soc[n], 3)}")
    else:
        ekle("4. Başlangıç SOC", f"SOC<sub>0</sub> = (1 {EKSI} α) · SOC<sub>CC</sub> + α · SOC<sub>OCV</sub>",
             f"{S(1 - a.alfa, 2)} · {S(ref.soc_cc[n], 3)} + {S(a.alfa, 2)} · {S(h.soc, 3)}", f"%{S(ref.soc[n], 3)}")

    ekle(f"B. Adım {x.k}: akımın zamanla toplanması")
    ekle("5. Geçen süre", f"Δt = t<sub>k</sub> {EKSI} t<sub>k{EKSI}1</sub>",
         f"{S(x.t, 3)} {EKSI} {S(x.t - x.dt, 3)}", f"{S(x.dt, 3)} s")
    ekle("6. Ortalama akım", f"I<sub>ort</sub> = (I<sub>k{EKSI}1</sub> + I<sub>k</sub>) / 2",
         f"({P(x.i_onceki, 1)} + {P(x.i, 1)}) / 2", f"{S(x.i_ort, 2)} mA")
    if x.bosluk:
        ekle("7. Geçen yük", "ΔQ = I<sub>ort</sub> · Δt / 1000",
             f"Δt &gt; {S(a.max_adim_s, 1)} s: veri kesilmiş, bu aralık toplanmadı", "0 A·s")
    else:
        ekle("7. Geçen yük", "ΔQ = I<sub>ort</sub> · Δt / 1000",
             f"{P(x.i_ort, 2)} · {S(x.dt, 3)} / 1000", f"{S(x.dq_as, 5)} A·s")
    ekle("8. mAh karşılığı", "1 mAh = 3,6 A·s", f"{P(x.dq_as, 5)} / 3,6", f"{S(x.dq, 5)} mAh")
    ekle("9. Şarj verimi", "ΔQ<sub>net</sub> = ΔQ · η &nbsp; (deşarjda η = 1)",
         f"{P(x.dq, 5)} · {S(x.verim, 3)}", f"{S(x.dq_net, 5)} mAh")
    ekle("10. Toplam yük", f"ΣQ<sub>k</sub> = ΣQ<sub>k{EKSI}1</sub> + ΔQ<sub>net</sub>",
         f"{S(x.q_onceki, 5)} + {P(x.dq_net, 5)}", f"{S(x.q, 5)} mAh")
    ekle(f"11. Coulomb counting SOC, hücre {c}",
         f"SOC<sub>CC</sub> = SOC<sub>0</sub> {EKSI} 100 · ΣQ<sub>k</sub> / Q<sub>et</sub>",
         f"{S(ref.soc[n], 3)} {EKSI} 100 · {P(x.q, 5)} / {S(x.q_et, 1)}", f"%{S(x.soc_cc[n], 3)}")

    ekle("C. Gerilimle düzeltme (hibrit)")
    kucuk = abs(x.i) <= a.dinlenme_akimi_ma
    ekle("12. Dinlenme koşulu", "|I| \u2264 I<sub>d</sub> &nbsp;ve&nbsp; t<sub>d</sub> \u2265 T<sub>d</sub>",
         f"{S(abs(x.i), 1)} {'&le;' if kucuk else '&gt;'} {S(a.dinlenme_akimi_ma, 0)} mA, "
         f"{S(x.dinlenme, 0)} / {S(a.dinlenme_suresi_s, 0)} s",
         "Sağlandı" if x.dinlendi else ("Süre doluyor" if kucuk else "Sağlanmadı"))
    if x.duzeltme:
        d = x.duzeltme[n]
        ekle("13. Gerilimden SOC", OCV_FORMUL, "Tablo dışında, uca sabitlendi" if d.sinirda else _soc_ocv(d),
             f"%{S(d.soc, 3)}")
        ekle("14. Hibrit SOC", f"SOC = (1 {EKSI} α) · SOC<sub>CC</sub> + α · SOC<sub>OCV</sub>",
             f"{S(1 - a.alfa, 2)} · {S(x.soc_cc[n], 3)} + {S(a.alfa, 2)} · {S(d.soc, 3)}", f"%{S(x.soc_ham[n], 3)}")
    else:
        neden = "Bu dinlenmede bir kez uygulandı" if x.dinlendi else "Koşul sağlanınca uygulanır"
        ekle("13. Gerilimden SOC", OCV_FORMUL, neden, "Uygulanmadı")
        ekle("14. Hibrit SOC", "Düzeltme yoksa SOC = SOC<sub>CC</sub>", S(x.soc_cc[n], 3), f"%{S(x.soc_ham[n], 3)}")

    ekle("D. Sonuç")
    if x.soc_ham[n] != x.soc[n]:
        ekle(f"Hücre {c} sınırlama", "0 \u2264 SOC \u2264 100", S(x.soc_ham[n], 3), f"%{S(x.soc[n], 3)}")
    ekle("15. Paket SOC", "SOC<sub>paket</sub> = min(SOC<sub>1</sub>, SOC<sub>2</sub>, SOC<sub>3</sub>)",
         "min(" + "; ".join(S(s, 3) for s in x.soc) + ")", f"%{S(x.paket_soc, 3)}")
    ekle("16. Kalan kapasite", "Q<sub>kalan</sub> = SOC<sub>paket</sub> / 100 · Q<sub>et</sub>",
         f"{S(x.paket_soc, 3)} / 100 · {S(x.q_et, 1)}", f"{S(x.kalan, 1)} mAh")
    if x.sure_h is None:
        ekle("17. Kalan süre", "t = Q<sub>kalan</sub> / I<sub>60s</sub>",
             f"|I<sub>60s</sub>| = {S(abs(x.i_uzun), 1)} mA, dinlenme sınırının altında", "–")
    elif x.i_uzun > 0:
        ekle("17. Boşalmaya kalan süre", "t = Q<sub>kalan</sub> / I<sub>60s</sub>",
             f"{S(x.kalan, 1)} / {S(x.i_uzun, 1)}", f"{S(x.sure_h, 3)} sa ({sure_yaz(x.sure_h * 3600)})")
    else:
        ekle("17. Dolmaya kalan süre",
             f"t = (100 {EKSI} SOC<sub>maks</sub>) / 100 · Q<sub>et</sub> / (|I<sub>60s</sub>| · η)",
             f"{S(100 - max(x.soc), 3)} / 100 · {S(x.q_et, 1)} / ({S(-x.i_uzun, 1)} · {S(a.sarj_verimi / 100, 3)})",
             f"{S(x.sure_h, 3)} sa ({sure_yaz(x.sure_h * 3600)})")
    ekle("18. Birikmiş hata tahmini", "ε = 100 · (I<sub>ofs</sub> · t + g · Σ|ΔQ|) / Q<sub>et</sub>",
         f"100 · ({S(a.akim_ofset_ma, 1)} · {S((x.t - ref.t) / 3600, 4)} + {S(a.akim_kazanc_hatasi / 100, 3)}"
         f" · {S(x.q_mutlak, 3)}) / {S(x.q_et, 1)}", f"±%{S(x.hata, 3)}")
    return out
