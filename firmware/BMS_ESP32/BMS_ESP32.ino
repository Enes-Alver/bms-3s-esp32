// 3S BMS karti - ESP32 DevKitC
// Enes Alver
//
// Olcer:  INA219 ile paket akimi, CD4051 + ADS1115 ile 3 hucre gerilimi ve 3 NTC
// Korur:  OV, UV, OC (sarj ve desarj), OT -> sarj (Q5) ve yuk (Q4) MOSFET'lerini keser
// Dengeler: en dusuk hucreden fazla dolu olan hucreyi 22R tas direncten bosaltir (Q1..Q3)
// Yollar: her 500 ms'de bir satiri seri porttan ve WiFi'den arayuze (main.py) gonderir
// WiFi:   ESP32 kendi agini acar, bilgisayar bu aga baglanir (192.168.4.1, port 3333)
//
// Ek kutuphane gerekmez: INA219 ve ADS1115'e Wire ile dogrudan register uzerinden erisilir.
// Kart: Arduino IDE > ESP32 Dev Module

#include <Wire.h>
#include <WiFi.h>
#include <math.h>

// ---------------- pinler (BMS_Karti.kicad_sch) ----------------
const int PIN_SDA = 21;
const int PIN_SCL = 22;
const int PIN_MUX_A = 25, PIN_MUX_B = 26, PIN_MUX_C = 27;   // CD4051 A, B, C
const int PIN_YUK = 4;                    // U8 optokuplor -> Q4 (yuk MOSFET'i), HIGH = acik
const int PIN_SARJ = 13;                  // R30 -> Q6 -> Q5 (sarj MOSFET'i), HIGH = acik
const int PIN_DENGE[3] = {17, 19, 18};    // hucre 1, 2, 3 -> U1, U6, U7 -> Q1, Q2, Q3

// CD4051 kanallari
const int KANAL_B3 = 0, KANAL_B2 = 1, KANAL_B1 = 2, KANAL_SIFIR = 3;   // X3 GND'ye bagli
// Kablo kisa olsun diye NTC 1 ile 3 yer degistirdi: ESP'ye en yakin klemens (J4) 3. pilde
const int KANAL_NTC[3] = {7, 6, 4};                                  // hucre 1, 2, 3 -> J6, J5, J4

// ---------------- olcum sabitleri ----------------
const float BOLUCU_B3 = (33.0 + 10.0) / 10.0;   // R9 / R10
const float BOLUCU_B2 = (22.0 + 10.0) / 10.0;   // R7 / R8
const float BOLUCU_B1 = (10.0 + 10.0) / 10.0;   // R5 / R6
// %1'lik direnclerin gercek orani olculup buradan duzeltilebilir (multimetre / ADC degeri)
float KAL_B3 = 1.000, KAL_B2 = 1.000, KAL_B1 = 1.000;

const float SONT_OHM = 0.1;          // INA219 modulundeki R100
float AKIM_OFSET_MA = 0.0;           // yuksuzken okunan akim buraya yazilir

const float NTC_R25 = 10000.0, NTC_BETA = 3950.0, NTC_SERI = 10000.0, BESLEME = 3.30;

// ---------------- esikler (arayuzdeki varsayilanlarla ayni, ORION 18650/22) ----------------
const float OV = 4.25, OV_BIRAK = 4.15;
const float UV = 3.00, UV_BIRAK = 3.20;
const float OC_DESARJ = 2500.0, OC_SARJ = 2200.0;   // mA, kartta 3 A sigorta var
const unsigned long OC_BEKLE_MS = 5000;             // asiri akimdan sonra bu kadar kapali kalir
const float OT = 55.0, OT_BIRAK = 50.0;
const float DENGE_FARK = 0.015, DENGE_BIRAK = 0.005, DENGE_MIN_V = 3.60;
const float DENGE_MAKS_AKIM = 100.0;                // desarjda dengeleme yapma

// ---------------- WiFi ----------------
const char *WIFI_AD = "BMS_3S";
const char *WIFI_SIFRE = "degistir123";      // karta yuklemeden once degistir, en az 8 karakter
const uint16_t WIFI_PORT = 3333;             // veri.py'deki ile ayni

const unsigned long PERIYOT_MS = 500;
const uint8_t INA_ADR = 0x40, ADS_ADR = 0x48;

enum { K_OV = 1, K_UV = 2, K_OCD = 4, K_OCC = 8, K_OT = 16, K_SENSOR = 32 };

float hucre[3], sicaklik[3], akim;
bool denge[3] = {false, false, false};
uint8_t koruma = 0;
unsigned long ocZamani = 0;
float akimToplam = 0;
int akimSayi = 0;

// ---------------- I2C ----------------
bool yaz16(uint8_t adr, uint8_t reg, uint16_t v) {
  Wire.beginTransmission(adr);
  Wire.write(reg);
  Wire.write(v >> 8);
  Wire.write(v & 0xFF);
  return Wire.endTransmission() == 0;
}

bool oku16(uint8_t adr, uint8_t reg, int16_t &v) {
  Wire.beginTransmission(adr);
  Wire.write(reg);
  if (Wire.endTransmission() != 0) return false;
  if (Wire.requestFrom(adr, (uint8_t)2) != 2) return false;
  v = (int16_t)((Wire.read() << 8) | Wire.read());
  return true;
}

// ---------------- INA219 ----------------
// Config: 32 V aralik, PGA /8 (+-320 mV = +-3,2 A), sont olcumu 32 ornek ortalama (17 ms), surekli
bool inaBaslat() {
  if (!yaz16(INA_ADR, 0x00, 0x8000)) return false;   // reset
  delay(2);
  return yaz16(INA_ADR, 0x00, 0x39E7);
}

// Sont gerilimi register'i: 1 LSB = 10 uV. VIN+ pil tarafinda, desarj pozitif.
bool inaAkim(float &mA) {
  int16_t ham;
  if (!oku16(INA_ADR, 0x01, ham)) return false;
  mA = ham * 0.010 / SONT_OHM - AKIM_OFSET_MA;
  return true;
}

void akimOrnekle() {
  float i;
  if (inaAkim(i)) {
    akimToplam += i;
    akimSayi++;
  }
}

// ---------------- CD4051 + ADS1115 ----------------
void muxSec(int k) {
  digitalWrite(PIN_MUX_A, k & 1);
  digitalWrite(PIN_MUX_B, (k >> 1) & 1);
  digitalWrite(PIN_MUX_C, (k >> 2) & 1);
  delay(3);   // anahtar ve giris kondansatoru otursun
}

// AIN0, tek uclu, +-4,096 V (1 LSB = 125 uV), 128 ornek/s, tek seferlik donusum
bool adsOku(float &v) {
  if (!yaz16(ADS_ADR, 0x01, 0xC383)) return false;
  unsigned long t = millis();
  int16_t c;
  do {
    delay(1);
    if (!oku16(ADS_ADR, 0x01, c)) return false;
  } while (!(c & 0x8000) && millis() - t < 20);
  int16_t ham;
  if (!oku16(ADS_ADR, 0x00, ham)) return false;
  v = ham * 0.000125;
  return true;
}

// Bir kanali 4 kez okuyup ortalar, arada akimi da orneklenir
bool kanalOku(int k, float &v) {
  muxSec(k);
  float top = 0, x;
  for (int n = 0; n < 4; n++) {
    if (!adsOku(x)) return false;
    top += x;
  }
  akimOrnekle();
  v = top / 4;
  return true;
}

float ntcSicaklik(float v) {
  if (v <= 0.02 || v >= BESLEME - 0.02) return NAN;   // sensor takili degil ya da kisa devre
  float r = NTC_SERI * v / (BESLEME - v);
  return 1.0 / (log(r / NTC_R25) / NTC_BETA + 1.0 / 298.15) - 273.15;
}

// ---------------- olcum ----------------
bool olc() {
  // dengeleme akimi hucre gerilimini dusurur, olcerken kapat
  for (int i = 0; i < 3; i++) digitalWrite(PIN_DENGE[i], LOW);
  delay(20);
  float b1, b2, b3, sifir, n;
  bool ok = kanalOku(KANAL_B1, b1) && kanalOku(KANAL_B2, b2) && kanalOku(KANAL_B3, b3) && kanalOku(KANAL_SIFIR, sifir);
  for (int i = 0; i < 3; i++) digitalWrite(PIN_DENGE[i], denge[i]);
  if (!ok) return false;
  b1 = (b1 - sifir) * BOLUCU_B1 * KAL_B1;
  b2 = (b2 - sifir) * BOLUCU_B2 * KAL_B2;
  b3 = (b3 - sifir) * BOLUCU_B3 * KAL_B3;
  hucre[0] = b1;
  hucre[1] = b2 - b1;
  hucre[2] = b3 - b2;
  for (int i = 0; i < 3; i++) {
    if (!kanalOku(KANAL_NTC[i], n)) return false;
    sicaklik[i] = ntcSicaklik(n);
  }
  return true;
}

// ---------------- koruma ----------------
void esik(uint8_t bit, bool tetik, bool birak) {
  if (koruma & bit) {
    if (birak) koruma &= ~bit;
  } else if (tetik) {
    koruma |= bit;
  }
}

void korumaGuncelle(bool sensorOk) {
  if (!sensorOk) {
    koruma |= K_SENSOR;
    return;
  }
  koruma &= ~K_SENSOR;
  float vmax = max(hucre[0], max(hucre[1], hucre[2]));
  float vmin = min(hucre[0], min(hucre[1], hucre[2]));
  esik(K_OV, vmax >= OV, vmax <= OV_BIRAK);
  esik(K_UV, vmin <= UV, vmin >= UV_BIRAK);
  float tmax = -100;
  for (int i = 0; i < 3; i++)
    if (!isnan(sicaklik[i])) tmax = max(tmax, sicaklik[i]);
  esik(K_OT, tmax >= OT, tmax <= OT_BIRAK);
  // akim kesilince sifira dusecegi icin histerezis yerine bekleme suresi
  if (akim >= OC_DESARJ && !(koruma & K_OCD)) { koruma |= K_OCD; ocZamani = millis(); }
  if (-akim >= OC_SARJ && !(koruma & K_OCC)) { koruma |= K_OCC; ocZamani = millis(); }
  if ((koruma & (K_OCD | K_OCC)) && millis() - ocZamani >= OC_BEKLE_MS) koruma &= ~(K_OCD | K_OCC);
}

bool yukIzni() { return !(koruma & (K_UV | K_OCD | K_OT | K_SENSOR)); }
bool sarjIzni() { return !(koruma & (K_OV | K_OCC | K_OT | K_SENSOR)); }

// ---------------- dengeleme ----------------
void dengelemeGuncelle() {
  float vmin = min(hucre[0], min(hucre[1], hucre[2]));
  bool uygun = !(koruma & (K_OT | K_SENSOR)) && akim < DENGE_MAKS_AKIM;
  for (int i = 0; i < 3; i++) {
    float fark = hucre[i] - vmin;
    float e = denge[i] ? DENGE_BIRAK : DENGE_FARK;
    denge[i] = uygun && hucre[i] >= DENGE_MIN_V && fark > e;
    digitalWrite(PIN_DENGE[i], denge[i]);
  }
}

// ---------------- gonderme ----------------
const size_t SATIR_BOY = 160;
WiFiServer sunucu(WIFI_PORT);
QueueHandle_t wifiKuyruk = NULL;

// Ayri gorevde (cekirdek 0) calisir: bilgisayar kapsama disina cikinca yazma saniyelerce
// bekleyebilir, olcum ve koruma dongusu (cekirdek 1) bundan etkilenmez.
void wifiGorevi(void *) {
  WiFiClient istemci;
  char satir[SATIR_BOY];
  for (;;) {
    WiFiClient yeni = sunucu.accept();
    if (yeni) {                 // tek baglanti: yeni gelen eskisinin yerine gecer
      istemci.stop();
      istemci = yeni;
      istemci.setNoDelay(true);
    }
    if (xQueueReceive(wifiKuyruk, satir, pdMS_TO_TICKS(50)) == pdTRUE && istemci.connected())
      istemci.print(satir);
  }
}

bool wifiBaslat() {
  WiFi.persistent(false);
  WiFi.mode(WIFI_AP);
  if (!WiFi.softAP(WIFI_AD, WIFI_SIFRE)) return false;
  sunucu.begin();
  QueueHandle_t k = xQueueCreate(4, SATIR_BOY);
  if (!k) return false;
  wifiKuyruk = k;
  return xTaskCreatePinnedToCore(wifiGorevi, "wifi", 4096, NULL, 1, NULL, 0) == pdPASS;
}

void gonder() {
  char t[3][12], satir[SATIR_BOY];
  for (int i = 0; i < 3; i++) {
    if (isnan(sicaklik[i])) strcpy(t[i], "nan");
    else snprintf(t[i], sizeof t[i], "%.1f", sicaklik[i]);
  }
  snprintf(satir, sizeof satir,
           "AKIM:%.1f,V1:%.3f,V2:%.3f,V3:%.3f,T1:%s,T2:%s,T3:%s,ZAMAN:%lu,DENGE:%d,SARJ:%d,YUK:%d,KORUMA:%d\r\n",
           akim, hucre[0], hucre[1], hucre[2], t[0], t[1], t[2], millis(),
           denge[0] | (denge[1] << 1) | (denge[2] << 2),
           digitalRead(PIN_SARJ), digitalRead(PIN_YUK), koruma);
  Serial.print(satir);
  if (wifiKuyruk) xQueueSend(wifiKuyruk, satir, 0);   // kuyruk doluysa beklemeden atla
}

void setup() {
  // MOSFET'ler acilista kapali; ilk olcum temiz gelirse acilir
  pinMode(PIN_YUK, OUTPUT);
  pinMode(PIN_SARJ, OUTPUT);
  digitalWrite(PIN_YUK, LOW);
  digitalWrite(PIN_SARJ, LOW);
  for (int i = 0; i < 3; i++) {
    pinMode(PIN_DENGE[i], OUTPUT);
    digitalWrite(PIN_DENGE[i], LOW);
  }
  pinMode(PIN_MUX_A, OUTPUT);
  pinMode(PIN_MUX_B, OUTPUT);
  pinMode(PIN_MUX_C, OUTPUT);

  Serial.begin(9600);
  Wire.begin(PIN_SDA, PIN_SCL);
  Wire.setClock(400000);
  delay(100);
  if (!inaBaslat()) Serial.println("HATA: INA219 (0x40) cevap vermiyor");
  float v;
  if (!adsOku(v)) Serial.println("HATA: ADS1115 (0x48) cevap vermiyor");
  // WiFi acilmazsa BMS yine calisir, veri USB'den gelir
  if (wifiBaslat()) {
    Serial.print("WiFi agi: "); Serial.print(WIFI_AD);
    Serial.print("  adres: "); Serial.println(WiFi.softAPIP());
  } else {
    Serial.println("HATA: WiFi agi acilamadi");
  }
  Serial.println("BMS basladi");
}

void loop() {
  static unsigned long son = 0;
  if (millis() - son < PERIYOT_MS) {
    akimOrnekle();
    delay(20);
    return;
  }
  son += PERIYOT_MS;
  if (millis() - son > PERIYOT_MS) son = millis();   // geride kaldiysa yakala

  bool ok = olc();
  akimOrnekle();
  ok = ok && akimSayi > 0;
  // gonderilen akim, son periyottaki orneklerin ortalamasi; arayuz bunu zamanla topluyor
  akim = akimSayi ? akimToplam / akimSayi : 0;
  akimToplam = 0;
  akimSayi = 0;

  korumaGuncelle(ok);
  digitalWrite(PIN_YUK, yukIzni());
  digitalWrite(PIN_SARJ, sarjIzni());
  if (ok) {
    dengelemeGuncelle();
  } else {
    for (int i = 0; i < 3; i++) { denge[i] = false; digitalWrite(PIN_DENGE[i], LOW); }
  }
  gonder();
}
