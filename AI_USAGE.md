# Penggunaan Alat Bantu AI

Berkas ini memenuhi daftar singkat penggunaan AI berisi tanggal, alat, keperluan, dan berkas yang terdampak. Prompt lengkap tidak disimpan.

Alat yang dipakai: **Claude Opus 5.5 (Anthropic), versi Desember 2026**, melalui aplikasi Claude.

| Tanggal | Alat | Keperluan | Berkas terdampak |
| --- | --- | --- | --- |
| 2026-12-21 | Claude Opus 5.5 | Menjelaskan konsep (MQTT, broker, TLS, ACL, hysteresis, QoS), memilih platform simulasi, dan merancang struktur topik MQTT | docs (rencana proyek) |
| 2026-12-21 | Claude Opus 5.5 | Membantu menulis firmware Langkah 1–3 dan rangkaian Wokwi | firmware/sketch.ino, firmware/diagram.json, firmware/libraries.txt, firmware/secrets.example.h |
| 2026-12-21 s.d. 2026-12-23 | Claude Opus 5.5 | Membantu men-debug kesalahan kompilasi, koneksi Wi-Fi Wokwi, koneksi TLS ke EMQX, dan pengaturan keepalive | firmware/sketch.ino |
| 2026-12-22 | Claude Opus 5.5 | Membantu menyusun konfigurasi akun dan ACL EMQX serta skenario uji keamanan K1–K3 | Konfigurasi broker EMQX (bukan berkas di repo) |
| 2026-12-23 | Claude Opus 5.5 | Membantu menyusun flow Node-RED dan merapikan tata letak dashboard | nodered/flow-greenhouse.json |
| 2026-12-23 | Claude Opus 5.5 | Membantu menulis skrip eksperimen dan analisis E1/E2 serta mode gangguan jaringan pada firmware | analysis/e1_kontrol.py, analysis/e2_qos_uji.py, analysis/e2_analisis.py, firmware/sketch.ino |
| 2026-12-24 | Claude Opus 5.5 | Menjelaskan cara membaca grafik hasil E1/E2 (grafik dibuat oleh skrip dari data milik tim) | figures/*.png |
| 2026-12-26 | Claude Opus 5.5 | Draf naskah video demo, slide presentasi, dan README | README.md, slide presentasi, naskah video |
| 2026-12-27 | Claude Opus 5.5 | Penamaan dan pemotongan screenshot bukti (tanpa mengubah isi data) | docs/bukti/*.png |

## Pernyataan tim

- Semua data hasil ukur, hasil eksperimen (folder `data/`), dan kesimpulan berasal dari tim. AI tidak dipakai untuk mengarang, mengubah, atau merapikan data.
- Referensi paper dicari, dibuka, dan dibaca sendiri oleh tim.
- Kredensial (`secrets.h`, kata sandi broker, sertifikat) tidak disimpan di repositori dan tidak diunggah ke layanan AI.
- Seluruh anggota tim telah memeriksa dan memahami kode serta tulisan yang dibantu AI, dan dapat menjelaskannya saat demo.
