# 3S Batarya Yönetim Sistemi (ESP32)

Seri bağlı üç 18650 hücreyi ölçen, koruyan ve dengeleyen bir BMS. Şemasını ve PCB'sini KiCad'de çizdim, kartları toner transfer ve asitle kendim ürettim. ESP32 ölçümleri WiFi ya da USB üzerinden Python ile yazdığım arayüze gönderiyor.

![Tamamlanan BMS kartı](gorseller/bms-karti.jpg)

## Özellikler

- Hücre başına gerilim ve sıcaklık, paket akımı (deşarj ve şarj yönünde)
- Aşırı gerilim, düşük gerilim, aşırı akım ve aşırı sıcaklık koruması
- 22 Ω dirençlerle pasif hücre dengeleme
- Coulomb counting ile doluluk (SOC) hesabı, pil dinlenince gerilimle düzeltme
- Canlı grafikler, olay listesi ve CSV kaydı olan bilgisayar arayüzü
- Aynı arayüze WiFi ile bağlanan Proteus simülasyonu

Koruma kararını ESP32 verir. Arayüz karta komut göndermez, yani kart bilgisayar bağlı değilken de pilleri korur.

## Nasıl çalışıyor

```
hücre uçları (gerilim bölücü) ──┐
NTC'ler (sıcaklık) ─────────────┴─► CD4051 ─► ADS1115 ─┐
paket akımı (0,1 Ω şönt) ───────────► INA219 ──────────┴─► ESP32 ─► WiFi veya USB ─► arayüz
                                                             │
                                                             ├─► yük MOSFET'i
                                                             ├─► şarj MOSFET'i
                                                             └─► dengeleme MOSFET'leri
```

ESP32 yarım saniyede bir bütün değerleri okur. Altı sinyal, CD4051 çoklayıcı ile tek bir 16 bit ADC girişinden geçer. Bir hücrenin gerilimi, iki ucunun toprağa göre gerilimleri arasındaki farktır. WiFi haberleşmesi işlemcinin diğer çekirdeğinde çalıştığı için bağlantının kopması korumayı geciktirmez.

| Koruma | Sınır | Bırakma | Kesilen |
|---|---|---|---|
| Aşırı gerilim (OV) | 4,25 V | 4,15 V | Şarj |
| Düşük gerilim (UV) | 3,00 V | 3,20 V | Yük |
| Aşırı deşarj akımı (OC) | 2,5 A | 5 saniye sonra | Yük |
| Aşırı şarj akımı (OC) | 2,2 A | 5 saniye sonra | Şarj |
| Aşırı sıcaklık (OT) | 55 °C | 50 °C | Yük ve şarj |
| Sensör okunamıyor | | Okuma düzelince | Yük ve şarj |

En düşük hücreden 15 mV'tan fazla yüksek olan hücre dengelenir, fark 5 mV'a inince dengeleme durur. Hücre 3,60 V'un altındaysa ya da pilden 100 mA'den fazla akım çekiliyorsa dengeleme yapılmaz.

## Donanım

| BMS kartı (KiCad) | Pil kartı |
|---|---|
| ![BMS kartının üç boyutlu görünümü](gorseller/bms-karti-3b.png) | ![Üç 18650 hücreli pil kartı](gorseller/pil-karti.jpg) |

İki kart da 180 × 130 mm ve tek katmanlı. Pil kartı ile BMS kartı, aralarında 15 mm kalacak şekilde distanslarla sırt sırta duruyor, sistem tek parça bir modül oluyor. Elde üretilebilsin diye bütün yollar alt katmanda, köprü kullanmadan çizildi.

| Görev | Eleman |
|---|---|
| Denetleyici | ESP32 DevKitC (38 bacak) |
| Gerilim ve sıcaklık | ADS1115, CD4051, 3 adet 10 kΩ NTC |
| Akım | INA219 (0,1 Ω şönt) |
| Şarj ve yük anahtarı | IRF9540N, IRFZ46N |
| Dengeleme | 3 adet IRLZ44N, 22 Ω 5 W direnç, PC817 |
| Besleme | MP1584 (5 V) |

Şemalar: [BMS kartı](donanim/BMS/BMS_Karti_sema.pdf), [pil kartı](donanim/Pil/Pil_Karti_sema.pdf)

<details>
<summary>Devre şeması ve üretim aşaması</summary>

![BMS kartının devre şeması](gorseller/sema.png)

Toner bakıra geçirildikten sonra, asit banyosundan önce:

![Toner transferi yapılmış BMS kartı](gorseller/pcb-toner-transfer.jpg)

</details>

## Arayüz

![İzleme sekmesi, Proteus simülasyonuna bağlı](gorseller/arayuz-izleme.png)

Coulomb Counting sekmesi hesabın her adımını formülü ve sayılarıyla gösterir. Aşağıdaki kayıt gerçek karttan, WiFi üzerinden alındı:

![Coulomb Counting sekmesi, gerçek karta bağlı](gorseller/arayuz-gercek-kart.png)

## Test sonuçları

Gerçek hücrelerde koruma sınırlarını zorlamak güvenli olmadığı için sayısal testler Proteus 8.17 simülasyonunda yapıldı.

| Test | Uygulanan | Ölçülen | Sonuç |
|---|---|---|---|
| Hücre gerilimi | 2,9 V ile 4,3 V arası | En fazla 10 mV fark | |
| Düşük gerilim | Hücre 1 = 2,9 V | 2,896 V | Yük kesildi, şarj açık kaldı |
| Aşırı gerilim | Hücre 1 = 4,3 V | 4,294 V | Şarj kesildi, yük açık kaldı |
| Aşırı akım | 4 Ω yük | 2,796 A | Yük kesildi, 5 saniye sonra yeniden denendi |
| Aşırı sıcaklık | NTC 1 = 60 °C | 61,1 °C | Yük ve şarj kesildi |
| Dengeleme | Hücre 1 = 4,24 V, diğerleri 4,20 V | 44 mV fark | Yalnız hücre 1 dengelendi |

Düşük gerilim testinde Koruma ve Dengeleme sekmesi. ESP32 yükü kesmiş, şarjı açık bırakmış:

![Düşük gerilim testinde Koruma ve Dengeleme sekmesi](gorseller/arayuz-koruma.png)

**Gerçek kart:** Üç hücreyle çalıştırıldı ve WiFi üzerinden 492 ölçüm kesintisiz alındı. Yük bağlı değilken sayılan yük (0,0818 mAh) elle hesapla aynı çıktı.

**Henüz denenmedi:** Gerçek kartta yük altında uzun süreli ölçüm ve aşırı şarj akımı koruması.

## Çalıştırma

### Arayüz

Python 3.10 veya üstü gerekir.

```
cd arayuz
pip install -r requirements.txt
python main.py
```

Kart olmadan denemek için **Kaynak** listesinden "Benzetim"i seçip **Başlat**'a basmak yeterli. Değerler pil modelinden üretilir.

| Kaynak | Yapılacak |
|---|---|
| Benzetim | **Başlat**'a basılır |
| WiFi (BMS_3S ağı) | Bilgisayar kartın açtığı `BMS_3S` ağına bağlanır, **Bağlan**'a basılır |
| COM portu | Kart USB ile takılır, portu ve 9600 baud seçilir, **Bağlan**'a basılır |
| Proteus simülasyonu (WiFi) | Simülasyon başlatılır, **Bağlan**'a basılır |

Hesapların testleri: `python -m unittest test_hesap`

### Kartın yazılımı

`firmware/BMS_ESP32/BMS_ESP32.ino`, Arduino IDE'de "esp32 by Espressif Systems" paketi ve **ESP32 Dev Module** kartıyla yüklenir. Ek kütüphane gerekmez. Yüklemeden önce dosyanın başındaki `WIFI_SIFRE` değiştirilmelidir.

### Proteus simülasyonu

Proteus 8.17 ve ElectronicsTree'nin ücretsiz [ESP32 modeli](https://electronicstree.com/esp32-library-for-proteus/) gerekir. Model kurulduktan sonra `simulasyon/Batarya_Simulasyon.pdsprj` açılıp simülasyon başlatılır. ESP32'nin programı olan `.bin` dosyası aynı klasörde durmalıdır.

Model, ESP32'nin WiFi ağını bilgisayarın `127.0.0.1:3333` adresine bağlar. Bu yüzden Proteus ve arayüz aynı bilgisayarda çalışmalıdır. İlk ölçüm yaklaşık 10-15 saniye sonra gelir.

## Klasörler

| Klasör | İçerik |
|---|---|
| `arayuz/` | Python arayüzü, SOC, koruma ve dengeleme hesapları, testler |
| `firmware/` | Karttaki ve simülasyondaki ESP32 yazılımı |
| `donanim/` | BMS ve pil kartının KiCad 10 dosyaları |
| `simulasyon/` | Proteus simülasyonu ve ESP32 programı |

## Uyarı

Lityum iyon hücreler yanlış kullanımda yangına yol açabilir. Bu bir öğrenci projesidir, sertifikalı bir koruma devresinin yerine geçmez.

---

Enes Alver · [LinkedIn](https://www.linkedin.com/in/enesalver)
