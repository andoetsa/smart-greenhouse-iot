// Salin file ini menjadi secrets.h lalu isi nilainya.
// JANGAN commit secrets.h ke Git (masukkan ke .gitignore).
#pragma once

#define WIFI_SSID     "Wokwi-GUEST"
#define WIFI_PASS     ""

#define MQTT_HOST     "xxxxxxxx.ala.asia-southeast1.emqxsl.com"  // alamat deployment EMQX Anda
#define MQTT_PORT     8883
#define MQTT_USER     "gh01"
#define MQTT_PASS     "ganti-dengan-password-gh01"

// Tempel isi file CA yang diunduh dari halaman deployment EMQX (termasuk baris BEGIN/END)
static const char EMQX_CA[] = R"EOF(
-----BEGIN CERTIFICATE-----
...isi sertifikat CA dari EMQX...
-----END CERTIFICATE-----
)EOF";
