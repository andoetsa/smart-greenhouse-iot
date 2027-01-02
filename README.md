# Smart Greenhouse Melon – Proyek Akhir Sistem Tertanam dan IoT

**Judul:** Evaluasi Kontrol Irigasi Hysteresis dan Keandalan Perintah MQTT QoS 0/1 pada Smart Greenhouse Tanaman Melon Berbasis ESP32

**Kelompok 2:** Aditya Naufal, Diva Hersa, Shalvas Andaldo
**Video demo:** https://youtu.be/H2jXUsBWbq8

Sistem IoT end-to-end (Topik 2, jalur simulator Wokwi): ESP32 membaca DHT22 dan model kelembapan tanah, menjalankan kontrol pompa on/off dengan hysteresis 40/60% dan filter moving average, lalu berkomunikasi lewat MQTT/TLS dengan broker EMQX Cloud. Node-RED menyediakan dashboard, rule peringatan dengan debounce, deteksi offline, dan pencatatan CSV.

## Struktur repositori

| Folder / file | Isi |
| --- | --- |
| `Program/firmware/sketch.ino` | Firmware ESP32 (versi akhir), termasuk model kelembapan tanah |
| `Program/firmware/diagram.json` | Rangkaian Wokwi |
| `Program/firmware/libraries.txt` | Library Arduino yang dipakai |
| `Program/firmware/secrets.example.h` | Contoh file kredensial; salin menjadi `secrets.h` (tidak di-commit) |
| `Program/broker/emqx-config.md` | Konfigurasi broker EMQX: TLS, akun, ACL, LWT, sesi persisten |
| `Program/nodered/flow-greenhouse.json` | Flow Node-RED (dashboard, rule, log CSV) |
| `Program/analysis/e1_kontrol.py` | Eksperimen E1: ambang tunggal vs hysteresis, dengan/tanpa filter (data sintetis) |
| `Program/analysis/e2_qos_uji.py` | Eksperimen E2: pengiriman perintah QoS 0/1 dan pengukuran latensi |
| `Program/analysis/e2_analisis.py` | Analisis E2: ringkasan dan grafik |
| `Program/data/e1/` | Data mentah E1 (hasil `e1_kontrol.py`, seed 1–5) |
| `Program/data/e2/` | Data mentah E2 (`e2_mentah.csv`) |
| `Program/data/*.csv` | Log Node-RED: telemetri, event, ack, peringatan |
| `Screenshoot/Data & Analysys/` | Grafik yang dipakai di paper (dihasilkan skrip) dan contoh CSV |
| `Screenshoot/MQTTX/`, `Screenshoot/Wireshark/`, `Screenshoot/Wokwi/` | Bukti uji keamanan K1–K3 dan skenario demo |
| `Screenshoot/EMQX/` | Tampilan konfigurasi autentikasi dan ACL broker |
| `Screenshoot/(Dashboard) Node-RED/` | Tampilan dashboard dan flow Node-RED |
| `AI_USAGE.md` | Catatan penggunaan alat bantu AI |

## Cara menjalankan

### 1. Broker EMQX Cloud
Ikuti `Program/broker/emqx-config.md`. Ringkasnya:
1. Buat deployment Serverless (TLS port 8883).
2. Access Control → Authentication: buat akun `gh01`, `operator`, `viewer` (password berbeda).
3. Access Control → Authorization: isi ACL per username, lalu All Users `#` Publish & Subscribe **Deny**.

### 2. Firmware (Wokwi)
1. Buat proyek ESP32 di wokwi.com; salin isi `Program/firmware/sketch.ino`, `diagram.json`, dan `libraries.txt`.
2. Salin `secrets.example.h` menjadi `secrets.h`, isi alamat broker, password `gh01`, dan sertifikat CA EMQX.
3. Play. Serial Monitor menampilkan `MQTT TLS... OK`.
4. `TELEMETRY_MS = 60000` (per menit). Untuk uji coba atau video boleh diubah ke `10000`.

### 3. Node-RED
1. `npm install -g --unsafe-perm node-red`, lalu `node-red`.
2. Manage palette → install `node-red-dashboard`.
3. Import `Program/nodered/flow-greenhouse.json`; isi username/password `operator` pada node broker; Deploy.
4. Dashboard: `http://127.0.0.1:1880/ui`. Log CSV: `C:/greenhouse-data/`.

### 4. Eksperimen
Jalankan dari dalam folder `Program/` supaya data tersimpan di `Program/data/`:
```
pip install -r requirements.txt
cd Program
python analysis/e1_kontrol.py
python analysis/e2_qos_uji.py --qos 0 --kondisi normal
python analysis/e2_qos_uji.py --qos 1 --kondisi normal
python analysis/e2_qos_uji.py --qos 0 --kondisi gangguan
python analysis/e2_qos_uji.py --qos 1 --kondisi gangguan
python analysis/e2_analisis.py
```
- E1 memakai data sintetis dengan seed tetap, sehingga hasilnya selalu sama (data di `data/e1/`, grafik di `figures/`).
- E2 membutuhkan Wokwi berjalan (tab terlihat) dan password akun `operator`. Kondisi "gangguan" menyalakan mode netsim di firmware (putus Wi-Fi acak 3–8 s setiap 10–20 s). Hasil ditambahkan ke `data/e2/e2_mentah.csv`.
- Grafik yang dipakai di paper disalin ke `Screenshoot/Data & Analysys/`.

## Topik MQTT

| Topik | Arah | QoS | Keterangan |
| --- | --- | --- | --- |
| `.../gh01/telemetry` | ESP32 → cloud | 0 (backlog 1) | Rata-rata per menit, `seq`, `ts` |
| `.../gh01/state` | ESP32 (LWT) | 1, retained | `online` / `offline` |
| `.../gh01/cmd` | cloud → ESP32 | 1 | `cmd_id` naik monoton (anti-replay) |
| `.../gh01/cmd/ack` | ESP32 → cloud | 1 | Status pompa aktual |
| `.../gh01/event` | ESP32 → cloud | 1 | Failsafe, replay ditolak, flush selesai |

## Keamanan
- TLS ke broker dan password unik per klien.
- ACL whitelist per username dengan default deny.
- Proteksi replay dengan `cmd_id` yang disimpan di NVS.
- Bukti uji ada di folder `Screenshoot/`.

## Catatan bukti
- `Screenshoot/Wireshark/uji-k1b-tls.pcapng` adalah rekaman ulang uji K1b (2 Januari 2027). Pada rekaman ini MQTTX dan broker menyepakati TLS 1.3, sedangkan pada rekaman pertama (`k1b-tls.png`) TLS 1.2. Pada keduanya payload MQTT terenkripsi dan string `cmd_id` tidak ditemukan pada isi paket.
- Berkas CSV dari Node-RED disimpan apa adanya. Baris judul yang muncul berulang terjadi karena Node-RED dijalankan ulang, dan diabaikan saat analisis.

## Keterbatasan simulator
Kelembapan tanah disimulasikan oleh model di firmware (potensiometer = laju pengeringan) dengan derau Gaussian dan lonjakan acak, karena Wokwi tidak menyediakan sensor kelembapan tanah. Kecepatan simulasi bergantung pada browser: tab Wokwi harus tetap terlihat.
