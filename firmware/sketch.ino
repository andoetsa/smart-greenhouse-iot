/*
 * Smart Greenhouse - Langkah 5: mode gangguan jaringan untuk eksperimen E2
 * ESP32 (Wokwi) -> Wi-Fi Wokwi-GUEST -> EMQX Cloud (MQTT over TLS :8883)
 *
 * Baru di Langkah 5:
 *  - Mode gangguan (netsim) untuk E2: dinyalakan lewat perintah {"cmd_id":...,"netsim":true}.
 *    ESP32 bergantian online 10-20 s lalu memutus Wi-Fi mendadak 3-8 s (acak), sampai
 *    dimatikan dengan {"netsim":false}. Ringkasan gangguan dikirim sebagai event "netsim_summary".
 *  - Ack perintah ikut disimpan di buffer saat offline (tidak hilang), agar E2 mengukur QoS
 *    di jalur perintah, bukan kehilangan ack.
 *
 * Dari Langkah 3:
 *  - Slide switch = saklar "internet": digeser = Wi-Fi diputus mendadak (simulasi gangguan)
 *  - Store-and-forward: telemetri dan event saat offline disimpan di buffer (maks 180),
 *    lalu dikirim berurutan dengan QoS 1 setelah pulih. Entri dihapus hanya setelah PUBACK.
 *  - Data lama membawa seq dan ts aslinya, jadi tampil di waktu yang benar dan duplikat bisa dibuang.
 *
 * Dari Langkah 2:
 *  - Filter moving average 10 sampel (20 detik)
 *  - Pompa otomatis dengan hysteresis (ON < 40%, OFF > 60%)
 *  - Failsafe: pompa dipaksa OFF bila menyala > 120 s, lalu jeda 60 s
 *  - Mode AUTO / MANUAL (tombol biru MODE atau perintah MQTT)
 *  - Perintah JSON di topik .../cmd, balasan di .../cmd/ack, kejadian di .../event
 *  - cmd_id wajib naik terus (dasar proteksi replay, diuji di Langkah 3)
 *  - Ambang, mode, dan cmd_id terakhir disimpan di NVS (bertahan setelah restart)
 *  - Koneksi tidak memblokir: kontrol pompa tetap jalan saat Wi-Fi/MQTT putus
 */
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <MQTT.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <time.h>
#include "DHTesp.h"
#include "secrets.h"

// ---------- Pin ----------
const int PIN_DHT   = 15;
const int PIN_POT   = 34;
const int PIN_RELAY = 26;
const int PIN_NETSW = 14;   // slide switch (dipakai di Langkah 3)
const int PIN_BTN   = 13;   // tombol MODE

// ---------- Topik MQTT ----------
#define DEV_ID "gh01"
#define TOPIC_BASE "greenhouse/v1/kebun1/" DEV_ID
const char* T_TELEMETRY = TOPIC_BASE "/telemetry";
const char* T_STATE     = TOPIC_BASE "/state";
const char* T_CMD       = TOPIC_BASE "/cmd";
const char* T_ACK       = TOPIC_BASE "/cmd/ack";
const char* T_EVENT     = TOPIC_BASE "/event";

// ---------- Parameter (laporkan di paper) ----------
const uint32_t SAMPLE_MS       = 2000;    // baca sensor tiap 2 s
const uint32_t TELEMETRY_MS    = 60000;   // per menit sesuai panduan (10000 = 10 s untuk uji coba/video)
const int      MA_WINDOW       = 10;      // moving average 10 sampel = 20 s
const uint32_t PUMP_MAX_ON_MS  = 120000;  // failsafe: maksimal pompa ON 120 s
const uint32_t PUMP_LOCKOUT_MS = 60000;   // jeda setelah failsafe
// model tanah dan derau (syarat jalur Wokwi)
const float DRY_MIN = 0.02, DRY_MAX = 0.60;   // %/s laju kering (potensiometer kiri..kanan)
const float PUMP_RATE = 1.00;                 // %/s kenaikan saat pompa ON
const float NOISE_SOIL_SD = 1.5, NOISE_TEMP_SD = 0.3, NOISE_HUM_SD = 1.0;
const float SPIKE_PROB = 0.02, SPIKE_AMP = 15.0;

// ---------- Objek ----------
DHTesp dht;
WiFiClientSecure net;
MQTTClient mqtt(1024);
Preferences prefs;

// ---------- Status ----------
float soilTrue = 55.0;
float maBuf[MA_WINDOW]; int maIdx = 0; bool maFull = false;
float soilFilt = 55.0;
bool  pumpOn = false;
bool  autoMode = true;
float lowTh = 40.0, highTh = 60.0;
uint32_t pumpOnSince = 0, lockoutUntil = 0;
uint32_t switchCount = 0;           // jumlah relay berganti status pada periode telemetri
uint64_t lastCmdId = 0;
uint32_t seq = 0;

// rata-rata per periode telemetri
float sumRaw = 0, sumFilt = 0, sumTemp = 0, sumHum = 0; int nSamp = 0;
uint32_t lastSample = 0, lastTelemetry = 0, lastWifiTry = 0, lastMqttTry = 0;

// ---------- Store-and-forward ----------
const int BUF_MAX = 180;                 // 180 entri = 3 jam telemetri per menit
const int FLUSH_PER_LOOP = 5;            // kirim maks 5 entri per putaran loop agar kontrol tetap lancar
struct Pending { const char* topic; String payload; };
Pending sfBuf[BUF_MAX];
int sfHead = 0, sfCount = 0;             // antrian melingkar (FIFO)
uint32_t sfDropped = 0;                  // entri terlama yang terpaksa dibuang saat buffer penuh

bool netEnabled = true;                  // status saklar jaringan

// ---------- Mode gangguan jaringan (E2) ----------
bool netsimOn = false, netsimDown = false;
uint32_t netsimNext = 0;                 // kapan fase berikutnya dimulai (millis)
uint32_t netsimOutages = 0, netsimDownMs = 0, netsimDownSince = 0;
int  netSwBoot = HIGH;                   // posisi saklar saat boot dianggap "ON"

// perintah diterima di callback, diproses di loop() (jangan publish dari callback)
volatile bool cmdPending = false;
String cmdPayload;

void sendEvent(const char* type, const char* detail);   // deklarasi awal

// ---------- Utilitas ----------
float randUniform() { return (esp_random() + 1.0) / 4294967297.0; }
float randGauss(float sd) {
  float u1 = randUniform(), u2 = randUniform();
  return sd * sqrtf(-2.0f * logf(u1)) * cosf(2.0f * PI * u2);
}
float addNoise(float v, float sd, bool spikes) {
  v += randGauss(sd);
  if (spikes && randUniform() < SPIKE_PROB) v += (randUniform() < 0.5 ? -SPIKE_AMP : SPIKE_AMP);
  return v;
}
uint64_t nowMs() {
  struct timeval tv; gettimeofday(&tv, nullptr);
  return (uint64_t)tv.tv_sec * 1000ULL + tv.tv_usec / 1000;
}

void sfPush(const char* topic, const String& payload) {
  if (sfCount == BUF_MAX) {              // penuh: buang yang paling lama
    sfHead = (sfHead + 1) % BUF_MAX; sfCount--; sfDropped++;
  }
  sfBuf[(sfHead + sfCount) % BUF_MAX] = { topic, payload };
  sfCount++;
}

bool online() { return netEnabled && !netsimDown && mqtt.connected(); }

// bufferable = true untuk telemetri dan event (disimpan saat offline)
void publishJson(const char* topic, JsonDocument& doc, int qos, bool bufferable = false) {
  String out; serializeJson(doc, out);
  if (online() && sfCount == 0) {        // jalur normal (buffer kosong agar urutan terjaga)
    if (mqtt.publish(topic, out.c_str(), out.length(), false, qos)) return;
  }
  if (bufferable) {
    sfPush(topic, out);
    Serial.printf("BUFFER +1 (isi %d)\n", sfCount);
  }
}

void sfFlush() {
  if (!online() || sfCount == 0) return;
  for (int i = 0; i < FLUSH_PER_LOOP && sfCount > 0; i++) {
    Pending& p = sfBuf[sfHead];
    if (!mqtt.publish(p.topic, p.payload.c_str(), p.payload.length(), false, 1)) {
      Serial.println("FLUSH gagal, dicoba lagi nanti");
      return;                            // tidak ada PUBACK: entri tetap di buffer
    }
    p.payload = "";                      // bebaskan memori
    sfHead = (sfHead + 1) % BUF_MAX; sfCount--;
    Serial.printf("FLUSH 1 terkirim (sisa %d)\n", sfCount);
  }
  if (sfCount == 0) {
    char d[64]; snprintf(d, sizeof(d), "buffer kosong, dibuang karena penuh: %lu", (unsigned long)sfDropped);
    sendEvent("flush_done", d);
  }
}

void sendEvent(const char* type, const char* detail) {
  JsonDocument ev;
  ev["ts"] = nowMs(); ev["type"] = type; ev["detail"] = detail;
  publishJson(T_EVENT, ev, 1, true);
  Serial.printf("EVENT %s: %s\n", type, detail);
}

// ---------- Aktuator ----------
void setPump(bool on, const char* reason) {
  if (on == pumpOn) return;
  if (on && millis() < lockoutUntil) return;      // masih jeda failsafe
  pumpOn = on;
  digitalWrite(PIN_RELAY, on ? HIGH : LOW);
  switchCount++;
  if (on) pumpOnSince = millis();
  Serial.printf("POMPA %s (%s)\n", on ? "ON" : "OFF", reason);
}

void checkFailsafe() {
  if (pumpOn && millis() - pumpOnSince > PUMP_MAX_ON_MS) {
    setPump(false, "failsafe");
    lockoutUntil = millis() + PUMP_LOCKOUT_MS;
    sendEvent("failsafe", "pompa ON melebihi batas, dimatikan paksa");
  }
}

// ---------- Sensor + kontrol lokal ----------
float readSoilRaw(float dt) {
  float pot = analogRead(PIN_POT) / 4095.0f;
  float dryRate = DRY_MIN + pot * (DRY_MAX - DRY_MIN);
  soilTrue += (pumpOn ? PUMP_RATE : 0) * dt - dryRate * dt;
  soilTrue = constrain(soilTrue, 0, 100);
  return constrain(addNoise(soilTrue, NOISE_SOIL_SD, true), 0, 100);
}

float movingAverage(float x) {
  maBuf[maIdx] = x; maIdx = (maIdx + 1) % MA_WINDOW;
  if (maIdx == 0) maFull = true;
  int n = maFull ? MA_WINDOW : maIdx;
  float s = 0; for (int i = 0; i < n; i++) s += maBuf[i];
  return s / n;
}

void controlStep() {
  if (!autoMode) return;                 // mode manual: pompa diatur perintah
  if (soilFilt < lowTh)  setPump(true,  "hysteresis: tanah kering");
  if (soilFilt > highTh) setPump(false, "hysteresis: tanah cukup basah");
}

void sampleSensors() {
  uint32_t now = millis();
  float dt = (now - lastSample) / 1000.0f;
  lastSample = now;
  TempAndHumidity th = dht.getTempAndHumidity();
  float raw  = readSoilRaw(dt);
  soilFilt   = movingAverage(raw);
  float temp = addNoise(th.temperature, NOISE_TEMP_SD, false);
  float hum  = constrain(addNoise(th.humidity, NOISE_HUM_SD, false), 0, 100);
  controlStep();
  sumRaw += raw; sumFilt += soilFilt; sumTemp += temp; sumHum += hum; nSamp++;
  Serial.printf("raw=%.1f filt=%.1f (true %.1f) pompa=%s mode=%s\n",
                raw, soilFilt, soilTrue, pumpOn ? "ON" : "off", autoMode ? "AUTO" : "MANUAL");
}

// ---------- Tombol MODE ----------
void checkButton() {
  static bool lastLevel = HIGH; static uint32_t lastChange = 0;
  bool level = digitalRead(PIN_BTN);
  if (level != lastLevel && millis() - lastChange > 50) {
    lastChange = millis(); lastLevel = level;
    if (level == LOW) {                         // ditekan
      autoMode = !autoMode;
      prefs.putBool("auto", autoMode);
      sendEvent("mode", autoMode ? "AUTO (tombol)" : "MANUAL (tombol)");
    }
  }
}

// ---------- Perintah ----------
void onMessage(String& topic, String& payload) {
  if (topic == T_CMD && !cmdPending) { cmdPayload = payload; cmdPending = true; }
}

void handleCommand() {
  if (!cmdPending) return;
  String p = cmdPayload; cmdPending = false;

  JsonDocument cmd, ack;
  const char* result = "ok";
  DeserializationError err = deserializeJson(cmd, p);
  uint64_t id = cmd["cmd_id"] | 0ULL;
  ack["cmd_id"] = id;

  if (err)                    result = "json_error";
  else if (id == 0)           result = "no_cmd_id";
  else if (id <= lastCmdId) { result = "replay_rejected";
                              char d[80]; snprintf(d, sizeof(d), "cmd_id %llu <= terakhir %llu", id, lastCmdId);
                              sendEvent("replay_rejected", d); }
  else {
    lastCmdId = id; prefs.putULong64("lastcmd", lastCmdId);
    if (cmd["mode"].is<const char*>()) {
      String m = cmd["mode"].as<String>();
      if (m == "auto" || m == "manual") { autoMode = (m == "auto"); prefs.putBool("auto", autoMode); }
      else result = "bad_mode";
    }
    if (cmd["low"].is<float>() || cmd["high"].is<float>()) {
      float lo = cmd["low"] | lowTh, hi = cmd["high"] | highTh;
      if (lo > 0 && hi < 100 && lo + 5 <= hi) { lowTh = lo; highTh = hi; prefs.putFloat("low", lo); prefs.putFloat("high", hi); }
      else result = "bad_threshold";
    }
    if (cmd["netsim"].is<bool>()) {
      bool want = cmd["netsim"];
      if (want && !netsimOn) {
        netsimOn = true; netsimDown = false; netsimOutages = 0; netsimDownMs = 0;
        netsimNext = millis() + 10000 + (esp_random() % 10001);
        Serial.println("=== NETSIM ON: gangguan jaringan acak aktif ===");
      } else if (!want && netsimOn) {
        netsimOn = false;
        char d[80]; snprintf(d, sizeof(d), "gangguan=%lu total_putus_ms=%lu", (unsigned long)netsimOutages, (unsigned long)netsimDownMs);
        sendEvent("netsim_summary", d);
        Serial.println("=== NETSIM OFF ===");
      }
    }
    if (cmd["pump"].is<bool>()) {
      if (autoMode) result = "ignored_auto_mode";
      else {
        bool want = cmd["pump"];
        setPump(want, "perintah jarak jauh");
        if (want && !pumpOn) result = "failsafe_lockout";
      }
    }
  }

  ack["result"] = result;
  ack["pump"]   = pumpOn;
  ack["mode"]   = autoMode ? "auto" : "manual";
  ack["low"]    = lowTh;
  ack["high"]   = highTh;
  ack["ts"]     = nowMs();
  publishJson(T_ACK, ack, 1, true);       // ack ikut store-and-forward
  Serial.printf("CMD %s -> %s\n", p.c_str(), result);
}

// ---------- Telemetri ----------
void sendTelemetry() {
  if (nSamp == 0) return;
  JsonDocument doc;
  doc["seq"]      = ++seq;
  doc["ts"]       = nowMs();
  doc["soil"]     = roundf(sumFilt / nSamp * 10) / 10;   // setelah filter
  doc["soil_raw"] = roundf(sumRaw  / nSamp * 10) / 10;   // sebelum filter
  doc["temp"]     = roundf(sumTemp / nSamp * 10) / 10;
  doc["hum"]      = roundf(sumHum  / nSamp * 10) / 10;
  doc["pump"]     = pumpOn;
  doc["mode"]     = autoMode ? "auto" : "manual";
  doc["sw"]       = switchCount;                          // jumlah switching periode ini
  doc["n"]        = nSamp;
  bool wasOnline = online() && sfCount == 0;
  publishJson(T_TELEMETRY, doc, 0, true);                 // QoS 0 sesuai panduan; disimpan bila offline
  Serial.printf("TX telemetri seq=%lu %s\n", (unsigned long)seq, wasOnline ? "OK" : "-> buffer");
  sumRaw = sumFilt = sumTemp = sumHum = 0; nSamp = 0; switchCount = 0;
}

// ---------- Saklar jaringan (simulasi internet putus) ----------
void checkNetSwitch() {
  static uint32_t lastChange = 0;
  bool en = (digitalRead(PIN_NETSW) == netSwBoot);
  if (en == netEnabled || millis() - lastChange < 200) return;
  lastChange = millis();
  netEnabled = en;
  if (!en) {
    Serial.println("=== SAKLAR: internet DIPUTUS (mendadak, tanpa pamit ke broker) ===");
    WiFi.disconnect(true);               // putus mendadak: broker akan mengirim LWT 'offline'
  } else {
    Serial.println("=== SAKLAR: internet DISAMBUNG lagi ===");
    lastWifiTry = 0;                     // langsung coba sambung
  }
}

// ---------- Gangguan jaringan terjadwal (E2) ----------
void netsimStep() {
  if (!netsimOn && !netsimDown) return;
  if (!netsimOn && netsimDown) {                // dimatikan saat sedang putus: sambung lagi
    netsimDown = false; netsimDownMs += millis() - netsimDownSince; lastWifiTry = 0; return;
  }
  if ((int32_t)(millis() - netsimNext) < 0) return;
  if (!netsimDown) {
    netsimDown = true; netsimOutages++; netsimDownSince = millis();
    uint32_t dur = 3000 + (esp_random() % 5001);          // putus 3-8 s
    netsimNext = millis() + dur;
    Serial.printf("NETSIM: putus %lu ms (gangguan ke-%lu)\n", (unsigned long)dur, (unsigned long)netsimOutages);
    WiFi.disconnect(true);
  } else {
    netsimDown = false; netsimDownMs += millis() - netsimDownSince;
    netsimNext = millis() + 10000 + (esp_random() % 10001); // online 10-20 s (setelah tersambung)
    Serial.println("NETSIM: sambung lagi");
    lastWifiTry = 0;
  }
}

// ---------- Koneksi (tidak memblokir) ----------
void onMqttConnected() {
  Serial.println("MQTT TLS... OK");
  mqtt.publish(T_STATE, "online", true, 1);
  mqtt.subscribe(T_CMD, 1);
  if (sfCount > 0) Serial.printf("Mengirim %d data tertunda...\n", sfCount);
}

void maintainConnection() {
  if (!netEnabled || netsimDown) return; // saklar OFF / gangguan: jangan menyambung
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - lastWifiTry > 10000) {
      lastWifiTry = millis();
      Serial.println("WiFi putus, mencoba lagi...");
      WiFi.disconnect(); WiFi.begin(WIFI_SSID, WIFI_PASS);
    }
    return;
  }
  if (!mqtt.connected() && millis() - lastMqttTry > 5000) {
    lastMqttTry = millis();
    Serial.print("MQTT TLS...");
    if (mqtt.connect(DEV_ID, MQTT_USER, MQTT_PASS)) onMqttConnected();
    else Serial.printf(" gagal (err=%d, rc=%d)\n", mqtt.lastError(), mqtt.returnCode());
  }
}

// ---------- Setup & loop ----------
void setup() {
  Serial.begin(115200);
  pinMode(PIN_RELAY, OUTPUT); digitalWrite(PIN_RELAY, LOW);
  pinMode(PIN_NETSW, INPUT_PULLUP);
  pinMode(PIN_BTN, INPUT_PULLUP);
  delay(20);
  netSwBoot = digitalRead(PIN_NETSW);    // posisi saklar saat ini = "internet ON"
  dht.setup(PIN_DHT, DHTesp::DHT22);

  prefs.begin("gh", false);
  autoMode  = prefs.getBool("auto", true);
  lowTh     = prefs.getFloat("low", 40.0);
  highTh    = prefs.getFloat("high", 60.0);
  lastCmdId = prefs.getULong64("lastcmd", 0);
  Serial.printf("Mode=%s ambang=%.0f/%.0f cmd_id terakhir=%llu\n",
                autoMode ? "AUTO" : "MANUAL", lowTh, highTh, lastCmdId);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("WiFi");
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) { delay(500); Serial.print("."); }
  Serial.println(WiFi.status() == WL_CONNECTED ? " OK" : " belum (dicoba lagi di loop)");

  configTime(7 * 3600, 0, "pool.ntp.org");
  net.setCACert(EMQX_CA);
  mqtt.begin(MQTT_HOST, MQTT_PORT, net);
  mqtt.setKeepAlive(60);
  mqtt.setCleanSession(false);                 // sesi persisten: perintah QoS 1 tertahan saat putus
  mqtt.setWill(T_STATE, "offline", true, 1);
  mqtt.onMessage(onMessage);
  lastSample = lastTelemetry = millis();
}

void loop() {
  checkNetSwitch();
  netsimStep();
  maintainConnection();
  if (netEnabled && !netsimDown) mqtt.loop();
  sfFlush();
  handleCommand();
  checkButton();
  checkFailsafe();
  if (millis() - lastSample >= SAMPLE_MS) sampleSensors();
  if (millis() - lastTelemetry >= TELEMETRY_MS) { lastTelemetry = millis(); sendTelemetry(); }
  delay(10);
}
