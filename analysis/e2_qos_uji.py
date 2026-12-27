"""
E2 - Perintah jarak jauh: QoS 0 vs QoS 1 pada jaringan normal dan jaringan terganggu.

Skrip ini mengirim perintah pompa ON/OFF bergantian ke ESP32 (Wokwi) lewat broker EMQX,
lalu mencatat kapan ack datang. Latensi = waktu ack diterima - waktu kirim (jam laptop yang sama).
Perintah tanpa ack dalam BATAS_TUNGGU detik dihitung HILANG.

Kondisi "gangguan": skrip menyalakan mode netsim di ESP32 (putus Wi-Fi acak 3-8 s, online 10-20 s)
sebelum percobaan, dan mematikannya setelah selesai.

Persiapan (sekali):  pip install paho-mqtt
Jalankan (4 kali, satu per kondisi), dari folder repositori:
    python analysis/e2_qos_uji.py --qos 0 --kondisi normal
    python analysis/e2_qos_uji.py --qos 1 --kondisi normal
    python analysis/e2_qos_uji.py --qos 0 --kondisi gangguan
    python analysis/e2_qos_uji.py --qos 1 --kondisi gangguan
Password diminta saat skrip berjalan (tidak disimpan di file).
Hasil ditambahkan ke data/e2/e2_mentah.csv.
"""
import argparse, csv, getpass, json, os, threading, time
from datetime import datetime, timezone
import paho.mqtt.client as mqtt

BROKER   = "wf8f21de.aka.us-east-1.emqxsl.com"
PORT     = 8883
USERNAME = "operator"
DEV      = "gh01"
T_CMD    = f"greenhouse/v1/kebun1/{DEV}/cmd"
T_ACK    = f"greenhouse/v1/kebun1/{DEV}/cmd/ack"

ap = argparse.ArgumentParser()
ap.add_argument("--qos", type=int, choices=[0, 1], required=True)
ap.add_argument("--kondisi", choices=["normal", "gangguan"], required=True)
ap.add_argument("--n", type=int, default=30, help="jumlah percobaan (panduan: 30)")
ap.add_argument("--batas", type=float, default=30.0, help="batas tunggu ack (detik) sebelum dianggap hilang")
ap.add_argument("--jeda", type=float, default=2.0, help="jeda antar percobaan (detik)")
args = ap.parse_args()

os.makedirs(os.path.join("data", "e2"), exist_ok=True)
FILE = os.path.join("data", "e2", "e2_mentah.csv")
baru = not os.path.exists(FILE)

acks = {}                     # cmd_id -> (waktu terima ms, payload)
lock = threading.Lock()
siap = threading.Event()

def on_connect(c, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print("Gagal tersambung:", reason_code); return
    c.subscribe(T_ACK, qos=1)
    siap.set()

def on_message(c, userdata, msg):
    t = time.time() * 1000
    try:
        a = json.loads(msg.payload)
        with lock:
            acks.setdefault(int(a.get("cmd_id", 0)), (t, a))
    except Exception:
        pass

cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"e2-penguji-{int(time.time())}", protocol=mqtt.MQTTv311)
cli.username_pw_set(USERNAME, getpass.getpass(f"Password akun {USERNAME}: "))
cli.tls_set()                 # verifikasi sertifikat broker dengan CA sistem
cli.on_connect, cli.on_message = on_connect, on_message
cli.connect(BROKER, PORT, keepalive=60)
cli.loop_start()
if not siap.wait(20):
    raise SystemExit("Tidak bisa tersambung ke broker. Cek internet, password, dan alamat broker.")

last_id = [0]
def kirim(cmd, qos):
    cid = int(time.time() * 1000)
    if cid <= last_id[0]: cid = last_id[0] + 1
    last_id[0] = cid
    cmd = dict(cmd, cmd_id=cid)
    t0 = time.time() * 1000
    cli.publish(T_CMD, json.dumps(cmd), qos=qos)
    return cid, t0

def tunggu_ack(cid, batas_s):
    akhir = time.time() + batas_s
    while time.time() < akhir:
        with lock:
            if cid in acks: return acks[cid]
        time.sleep(0.02)
    return None

def perintah_kontrol(cmd, keterangan):
    cid, _ = kirim(cmd, 1)
    if tunggu_ack(cid, 40) is None:
        print(f"Peringatan: ack '{keterangan}' tidak diterima. Pastikan Wokwi sedang Play.")
    else:
        print(f"OK: {keterangan}")

print(f"\nE2: QoS {args.qos}, kondisi {args.kondisi}, {args.n} percobaan")
perintah_kontrol({"mode": "manual"}, "mode manual")
if args.kondisi == "gangguan":
    perintah_kontrol({"netsim": True}, "gangguan jaringan dinyalakan")
    time.sleep(5)

hasil = []
for i in range(1, args.n + 1):
    pompa = (i % 2 == 1)
    cid, t0 = kirim({"pump": pompa}, args.qos)
    r = tunggu_ack(cid, args.batas)
    if r is None:
        row = dict(rtt_ms="", hasil="", hilang=1)
        print(f"  {i:2d}/{args.n}  pompa={'ON ' if pompa else 'OFF'}  HILANG (tidak ada ack dalam {args.batas:.0f} s)")
    else:
        t1, a = r
        row = dict(rtt_ms=round(t1 - t0, 1), hasil=a.get("result", ""), hilang=0)
        print(f"  {i:2d}/{args.n}  pompa={'ON ' if pompa else 'OFF'}  {row['rtt_ms']:8.1f} ms  {row['hasil']}")
    hasil.append(dict(waktu=datetime.now(timezone.utc).isoformat(), qos=args.qos, kondisi=args.kondisi,
                      percobaan=i, cmd_id=cid, pompa=int(pompa), **row))
    time.sleep(args.jeda)

if args.kondisi == "gangguan":
    perintah_kontrol({"netsim": False}, "gangguan jaringan dimatikan")
perintah_kontrol({"pump": False}, "pompa dimatikan")
perintah_kontrol({"mode": "auto"}, "kembali ke mode auto")

# ack yang datang terlambat (setelah batas) tetap dicatat agar bisa dianalisis
time.sleep(2)
with lock:
    for h in hasil:
        if h["hilang"] == 1 and h["cmd_id"] in acks:
            h["ack_terlambat_ms"] = round(acks[h["cmd_id"]][0] - (h["cmd_id"]), 1)
cli.loop_stop(); cli.disconnect()

kolom = ["waktu", "qos", "kondisi", "percobaan", "cmd_id", "pompa", "rtt_ms", "hasil", "hilang", "ack_terlambat_ms"]
with open(FILE, "a", newline="") as f:
    w = csv.DictWriter(f, fieldnames=kolom)
    if baru: w.writeheader()
    for h in hasil: w.writerow({k: h.get(k, "") for k in kolom})

ok = [h["rtt_ms"] for h in hasil if h["hilang"] == 0]
ok.sort()
hilang = sum(h["hilang"] for h in hasil)
if ok:
    med = ok[len(ok) // 2] if len(ok) % 2 else (ok[len(ok)//2 - 1] + ok[len(ok)//2]) / 2
    print(f"\nRingkas: median {med:.0f} ms, terbesar {ok[-1]:.0f} ms, hilang {hilang}/{len(hasil)}")
else:
    print(f"\nRingkas: semua perintah hilang ({hilang}/{len(hasil)})")
print("Tersimpan di", FILE)
