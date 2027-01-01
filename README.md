# Smart Greenhouse Melon – Proyek Akhir Sistem Tertanam dan IoT

**Judul:** Evaluasi Kontrol Irigasi Hysteresis dan Keandalan Perintah MQTT QoS 0/1 pada Smart Greenhouse Tanaman Melon Berbasis ESP32

**Kelompok:** 2 — Aditya Naufal, Diva Hersa, Shalvas Andaldo
**Video demo:** https://github.com/andoetsa/smart-greenhouse-iot

Sistem IoT end-to-end (Topik 2, jalur simulator Wokwi): ESP32 membaca DHT22 dan model kelembapan tanah, menjalankan kontrol pompa on/off dengan hysteresis 40/60% dan filter moving average, lalu berkomunikasi lewat MQTT/TLS dengan broker EMQX Cloud. Node-RED menyediakan dashboard, rule peringatan dengan debounce, deteksi offline, dan pencatatan CSV.

## Struktur repositori

| Folder / file | Isi |
| --- | --- |
| `firmware/sketch.ino` | Firmware ESP32 (versi akhir) |
| `firmware/diagram.json` | Rangkaian Wokwi |
| `firmware/libraries.txt` | Library Arduino yang dipakai |
| `firmware/secrets.example.h` | Contoh file kredensial; salin menjadi `secrets.h` (tidak di-commit) |
| `nodered/flow-greenhouse.json` | Flow Node-RED (dashboard, rule, log CSV) |
| `analysis/e1_kontrol.py` | Eksperimen E1: ambang tunggal vs hysteresis, dengan/tanpa filter |
| `analysis/e2_qos_uji.py` | Eksperimen E2: pengiriman perintah QoS 0/1 dan pengukuran latensi |
| `analysis/e2_analisis.py` | Analisis E2: ringkasan dan grafik |
| `data/` | Data mentah eksperimen dan log Node-RED |
| `figures/` | Grafik yang dipakai di paper (dihasilkan skrip) |
| `docs/bukti/` | Screenshot dan log uji keamanan |
| `AI_USAGE.md` | Catatan penggunaan alat bantu AI |

## Cara menjalankan

### 1. Broker EMQX Cloud
1. Buat deployment Serverless (TLS port 8883).
2. Access Control → Authentication: buat akun `gh01`, `operator`, `viewer` (password berbeda).
3. Access Control → Authorization (Username):

| Username | Topik | Aksi |
| --- | --- | --- |
| gh01 | `greenhouse/v1/kebun1/gh01/telemetry`, `/state`, `/cmd/ack`, `/event` | Publish |
| gh01 | `greenhouse/v1/kebun1/gh01/cmd` | Subscribe |
| operator | `greenhouse/v1/kebun1/+/cmd` | Publish |
| operator | `greenhouse/v1/#` | Subscribe |
| viewer | `greenhouse/v1/#` | Subscribe |

4. All Users: `#` Publish & Subscribe **Deny** (mode whitelist).

### 2. Firmware (Wokwi)
1. Buat proyek ESP32 di wokwi.com; salin `sketch.ino`, `diagram.json`, `libraries.txt`.
2. Salin `secrets.example.h` menjadi `secrets.h`, isi alamat broker, password `gh01`, dan sertifikat CA EMQX.
3. Play. Serial Monitor menampilkan `MQTT TLS... OK`.
4. `TELEMETRY_MS = 60000` (per menit). Untuk uji coba atau video boleh diubah ke `10000`.

### 3. Node-RED
1. `npm install -g --unsafe-perm node-red`, lalu `node-red`.
2. Manage palette → install `node-red-dashboard`.
3. Import `nodered/flow-greenhouse.json`; isi username/password `operator` pada node broker; Deploy.
4. Dashboard: `http://127.0.0.1:1880/ui`. Log CSV: `C:/greenhouse-data/`.

### 4. Eksperimen
```
pip install -r requirements.txt
python analysis/e1_kontrol.py
python analysis/e2_qos_uji.py --qos 0 --kondisi normal
python analysis/e2_qos_uji.py --qos 1 --kondisi normal
python analysis/e2_qos_uji.py --qos 0 --kondisi gangguan
python analysis/e2_qos_uji.py --qos 1 --kondisi gangguan
python analysis/e2_analisis.py
```
E2 membutuhkan Wokwi berjalan (tab terlihat) dan password akun `operator`. Kondisi "gangguan" menyalakan mode netsim di firmware (putus Wi-Fi acak 3–8 s setiap 10–20 s).

## Topik MQTT

| Topik | Arah | QoS | Keterangan |
| --- | --- | --- | --- |
| `.../gh01/telemetry` | ESP32 → cloud | 0 (backlog 1) | Rata-rata per menit, `seq`, `ts` |
| `.../gh01/state` | ESP32 (LWT) | 1, retained | `online` / `offline` |
| `.../gh01/cmd` | cloud → ESP32 | 1 | `cmd_id` naik monoton (anti-replay) |
| `.../gh01/cmd/ack` | ESP32 → cloud | 1 | Status pompa aktual |
| `.../gh01/event` | ESP32 → cloud | 1 | Failsafe, replay ditolak, flush selesai |

## Keamanan
- TLS 1.2+ ke broker dan password unik per klien.
- ACL whitelist per username.
- Proteksi replay dengan `cmd_id` yang disimpan di NVS.
- Bukti uji ada di `docs/bukti/`.

## Keterbatasan simulator
Kelembapan tanah disimulasikan oleh model di firmware (potensiometer = laju pengeringan) dengan derau Gaussian dan lonjakan acak, karena Wokwi tidak menyediakan sensor kelembapan tanah. Kecepatan simulasi bergantung pada browser: tab Wokwi harus tetap terlihat.
