# Konfigurasi Broker EMQX Cloud

Dokumen ini mencatat seluruh konfigurasi broker yang dipakai pada proyek, supaya broker dapat dibuat ulang. Kata sandi dan sertifikat sengaja **tidak** dicantumkan. Bukti tampilan konfigurasi ada di folder `Screenshoot/EMQX/`.

## 1. Deployment

| Pengaturan | Nilai |
| --- | --- |
| Layanan | EMQX Cloud Serverless |
| Region | AWS us-east-1 (US East) |
| Protokol | MQTT 3.1.1 |
| Port | 8883 (MQTT over TLS) |
| Versi TLS | TLS 1.2 atau 1.3 (disepakati otomatis antara klien dan broker) |
| Sertifikat server | Sertifikat CA EMQX (diunduh dari halaman Overview deployment, dipasang di `secrets.h` firmware) |
| Port tanpa TLS (1883) | Tidak dipakai |

## 2. Autentikasi (Access Control → Authentication)

Setiap klien memiliki akun sendiri dengan kata sandi berbeda.

| Username | Dipakai oleh | Peran |
| --- | --- | --- |
| `gh01` | ESP32 (Wokwi) | Perangkat greenhouse 1 |
| `operator` | Node-RED, MQTTX, skrip E2 | Memantau dan mengirim perintah |
| `viewer` | MQTTX (uji K2a) | Hanya memantau |

## 3. Otorisasi / ACL (Access Control → Authorization)

### Per username (whitelist)

| Username | Topik | Aksi | Izin |
| --- | --- | --- | --- |
| `gh01` | `greenhouse/v1/kebun1/gh01/telemetry` | Publish | Allow |
| `gh01` | `greenhouse/v1/kebun1/gh01/state` | Publish | Allow |
| `gh01` | `greenhouse/v1/kebun1/gh01/event` | Publish | Allow |
| `gh01` | `greenhouse/v1/kebun1/gh01/cmd/ack` | Publish | Allow |
| `gh01` | `greenhouse/v1/kebun1/gh01/cmd` | Subscribe | Allow |
| `operator` | `greenhouse/v1/kebun1/+/cmd` | Publish | Allow |
| `operator` | `greenhouse/v1/#` | Subscribe | Allow |
| `viewer` | `greenhouse/v1/#` | Subscribe | Allow |

### Semua pengguna (All Users)

| Topik | Aksi | Izin |
| --- | --- | --- |
| `#` | Publish & Subscribe | **Deny** |

Aturan ini membuat broker bekerja dengan prinsip *default deny*: semua akses yang tidak tercantum di tabel per username ditolak.

## 4. Pengaturan koneksi klien

| Pengaturan | ESP32 (`gh01`) | Node-RED / MQTTX / skrip E2 (`operator`) |
| --- | --- | --- |
| Client ID | `gh01` | bebas, unik per klien |
| Keepalive | 60 s | 60 s |
| Clean session | `false` (sesi persisten, agar perintah QoS 1 tertahan saat perangkat putus) | `true` |
| Last Will (LWT) | topik `greenhouse/v1/kebun1/gh01/state`, payload `offline`, QoS 1, retained | – |
| Pesan saat tersambung | `online` ke topik `state`, QoS 1, retained | – |

Broker menerbitkan LWT `offline` bila tidak menerima paket dari perangkat selama 1,5 × keepalive (90 s), atau segera bila koneksi TCP ditutup tidak normal.

## 5. Penyimpanan data

Broker tidak dipakai sebagai penyimpanan data. Satu-satunya pesan yang ditahan broker adalah status *retained* pada topik `state`, serta pesan QoS 1 yang menunggu dikirim ke sesi persisten `gh01`. Data telemetri dicatat oleh Node-RED ke berkas CSV (lihat `Program/data/`).

## 6. Rahasia

Kata sandi ketiga akun, alamat Wi-Fi, dan sertifikat CA disimpan di `Program/firmware/secrets.h` (firmware) dan di node broker Node-RED. Berkas `secrets.h` dikecualikan dari repositori melalui `.gitignore`; yang tersedia hanya contoh `secrets.example.h`.
