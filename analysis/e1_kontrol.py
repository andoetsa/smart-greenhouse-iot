"""
E1 - Stabilitas kontrol: ambang tunggal vs hysteresis, dengan/tanpa moving average.

Membuat profil kelembapan tanah sintetis 2 jam (sampel tiap 2 detik), menambahkan derau
yang sama dengan firmware (Gaussian + lonjakan acak), lalu MEMUTAR ULANG data yang sama
ke empat varian kontroler. Logika filter dan hysteresis identik dengan firmware ESP32.

Jalankan dari folder repositori:
    python analysis/e1_kontrol.py
Hasil:
    data/e1/e1_profil_seed1.csv   data mentah seed 1 (true, raw, filtered, keputusan pompa tiap varian)
    data/e1/e1_hasil.csv          switching per varian per seed
    data/e1/e1_ringkasan.csv      rata-rata, simpangan baku, min, maks per varian
    data/e1/e1_derau.csv          simpangan baku pembacaan sebelum/sesudah filter
    figures/e1_deret_waktu.png    profil + keputusan pompa (seed 1)
    figures/e1_switching.png      switching per jam per varian
"""
import csv, os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ---------------- Parameter (samakan dengan firmware) ----------------
DT_S         = 2.0          # SAMPLE_MS = 2000
DURASI_MENIT = 120
MA_WINDOW    = 10           # MA_WINDOW
LOW, HIGH    = 40.0, 60.0   # hysteresis
SINGLE_TH    = 50.0         # ambang tunggal pembanding (titik tengah 40/60)
NOISE_SD     = 1.5          # NOISE_SOIL_SD
SPIKE_PROB   = 0.02         # SPIKE_PROB
SPIKE_AMP    = 15.0         # SPIKE_AMP
SEEDS        = [1, 2, 3, 4, 5]

OUT_DATA = os.path.join("data", "e1")
OUT_FIG  = "figures"
os.makedirs(OUT_DATA, exist_ok=True)
os.makedirs(OUT_FIG, exist_ok=True)

# ---------------- Profil kelembapan "sebenarnya" (deterministik) ----------------
# Segmen (menit_mulai, menit_selesai, jenis, parameter). Dirancang agar kelembapan sering
# berada di sekitar 50% (zona chattering ambang tunggal) dan di sekitar 40% / 60%.
SEGMEN = [
    (0,   15,  "linier", (62, 48)),        # mengering
    (15,  35,  "datar",  (50, 1.5, 6)),    # berkisar di 50 +- 1.5, periode 6 menit
    (35,  50,  "linier", (50, 38)),        # mengering
    (50,  55,  "linier", (38, 62)),        # disiram
    (55,  75,  "linier", (62, 52)),        # mengering pelan
    (75,  80,  "linier", (52, 41)),        # mengering lebih cepat (siang terik)
    (80,  95,  "datar",  (41, 1.5, 5)),    # berkisar di dekat ambang bawah
    (95,  100, "linier", (41, 63)),        # disiram
    (100, 120, "datar",  (59, 1.5, 7)),    # berkisar di dekat ambang atas
]

def profil_sebenarnya():
    n = int(DURASI_MENIT * 60 / DT_S)
    t_menit = np.arange(n) * DT_S / 60.0
    y = np.zeros(n)
    for (a, b, jenis, p) in SEGMEN:
        m = (t_menit >= a) & (t_menit < b)
        if jenis == "linier":
            y[m] = p[0] + (p[1] - p[0]) * (t_menit[m] - a) / (b - a)
        else:
            pusat, amp, periode = p
            y[m] = pusat + amp * np.sin(2 * np.pi * (t_menit[m] - a) / periode)
    return t_menit, y

def tambah_derau(y, seed):
    rng = np.random.default_rng(seed)
    raw = y + rng.normal(0, NOISE_SD, size=y.size)
    spike = rng.random(y.size) < SPIKE_PROB
    tanda = np.where(rng.random(y.size) < 0.5, -1.0, 1.0)
    raw = raw + spike * tanda * SPIKE_AMP
    return np.clip(raw, 0, 100), int(spike.sum())

# ---------------- Logika identik dengan firmware ----------------
def moving_average(x):
    buf = []
    out = np.empty_like(x)
    for i, v in enumerate(x):
        buf.append(v)
        if len(buf) > MA_WINDOW:
            buf.pop(0)
        out[i] = sum(buf) / len(buf)       # awal: rata-rata sampel yang ada
    return out

def ambang_tunggal(x):
    pompa, out = False, np.zeros(x.size, dtype=bool)
    for i, v in enumerate(x):
        pompa = v < SINGLE_TH
        out[i] = pompa
    return out

def hysteresis(x):
    pompa, out = False, np.zeros(x.size, dtype=bool)
    for i, v in enumerate(x):
        if v < LOW:  pompa = True
        if v > HIGH: pompa = False
        out[i] = pompa
    return out

def jumlah_switching(keputusan, awal=False):
    s = np.concatenate([[awal], keputusan]).astype(int)
    return int(np.abs(np.diff(s)).sum())

VARIAN = [
    ("A", "Ambang tunggal",        lambda raw, filt: ambang_tunggal(raw)),
    ("B", "Ambang tunggal + filter", lambda raw, filt: ambang_tunggal(filt)),
    ("C", "Hysteresis",            lambda raw, filt: hysteresis(raw)),
    ("D", "Hysteresis + filter",   lambda raw, filt: hysteresis(filt)),
]

# ---------------- Jalankan ----------------
t_menit, sebenarnya = profil_sebenarnya()
jam = DURASI_MENIT / 60.0
hasil, derau = [], []
for seed in SEEDS:
    raw, n_spike = tambah_derau(sebenarnya, seed)
    filt = moving_average(raw)
    keputusan = {}
    for kode, nama, f in VARIAN:
        k = f(raw, filt)
        keputusan[kode] = k
        sw = jumlah_switching(k)
        hasil.append({"seed": seed, "varian": kode, "nama": nama, "switching": sw,
                      "switching_per_jam": round(sw / jam, 2),
                      "pompa_on_persen": round(100 * k.mean(), 1)})
    m = (t_menit >= 15) & (t_menit < 35)    # segmen datar sekitar 50% untuk simpangan baku
    derau.append({"seed": seed, "jumlah_lonjakan": n_spike,
                  "sd_galat_mentah": round(float(np.std(raw - sebenarnya)), 3),
                  "sd_galat_filter": round(float(np.std(filt - sebenarnya)), 3),
                  "sd_mentah_segmen_datar": round(float(np.std(raw[m])), 3),
                  "sd_filter_segmen_datar": round(float(np.std(filt[m])), 3)})
    if seed == SEEDS[0]:
        with open(os.path.join(OUT_DATA, "e1_profil_seed1.csv"), "w", newline="") as fcsv:
            w = csv.writer(fcsv)
            w.writerow(["t_detik", "sebenarnya", "mentah", "filter", "pompa_A", "pompa_B", "pompa_C", "pompa_D"])
            for i in range(t_menit.size):
                w.writerow([round(t_menit[i] * 60, 1), round(sebenarnya[i], 3), round(raw[i], 3), round(filt[i], 3),
                            int(keputusan["A"][i]), int(keputusan["B"][i]), int(keputusan["C"][i]), int(keputusan["D"][i])])
        contoh = (raw, filt, keputusan)

def tulis_csv(nama, baris):
    with open(os.path.join(OUT_DATA, nama), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(baris[0].keys()))
        w.writeheader(); w.writerows(baris)

tulis_csv("e1_hasil.csv", hasil)
tulis_csv("e1_derau.csv", derau)

ringkasan = []
for kode, nama, _ in VARIAN:
    v = np.array([h["switching_per_jam"] for h in hasil if h["varian"] == kode])
    ringkasan.append({"varian": kode, "nama": nama, "n_seed": v.size,
                      "rata2_switching_per_jam": round(float(v.mean()), 2),
                      "sd": round(float(v.std(ddof=1)), 2) if v.size > 1 else 0,
                      "min": float(v.min()), "maks": float(v.max())})
tulis_csv("e1_ringkasan.csv", ringkasan)
a = ringkasan[0]["rata2_switching_per_jam"]; d = ringkasan[3]["rata2_switching_per_jam"]
pengurangan = 100 * (1 - d / a) if a > 0 else 0

# ---------------- Gambar ----------------
BIRU, ORANYE, AQUA = "#257de0", "#f47230", "#00b894"
TEKS, TEKS2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": TEKS2, "axes.labelcolor": TEKS,
                     "xtick.color": TEKS2, "ytick.color": TEKS2, "axes.spines.top": False,
                     "axes.spines.right": False})

raw, filt, kep = contoh
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7.2, 4.6), sharex=True,
                               gridspec_kw={"height_ratios": [3, 1.2]})
ax1.plot(t_menit, raw, color="#b9d5f5", lw=0.8, label="mentah (dengan derau)")
ax1.plot(t_menit, filt, color=BIRU, lw=1.6, label="setelah moving average")
ax1.plot(t_menit, sebenarnya, color=TEKS, lw=1.0, ls="--", label="nilai sebenarnya")
for yv, lab in [(LOW, "40%"), (HIGH, "60%"), (SINGLE_TH, "50%")]:
    ax1.axhline(yv, color=TEKS2, lw=0.6, ls=":")
    ax1.text(DURASI_MENIT + 1, yv, lab, va="center", fontsize=8, color=TEKS2)
ax1.set_ylabel("Kelembapan tanah (%)")
ax1.set_ylim(15, 85); ax1.grid(axis="y", color=GRID, lw=0.6)
ax1.legend(loc="upper right", frameon=False, fontsize=8, ncol=3)
ax2.step(t_menit, kep["A"] + 1.3, where="post", color=ORANYE, lw=1.0)
ax2.step(t_menit, kep["D"] + 0.0, where="post", color=AQUA, lw=1.4)
ax2.set_yticks([0.5, 1.8]); ax2.set_yticklabels(["Hysteresis\n+ filter", "Ambang\ntunggal"])
ax2.set_ylim(-0.2, 2.5); ax2.set_xlabel("Waktu (menit)")
ax2.text(DURASI_MENIT + 1, 1.8, "%d kali" % jumlah_switching(kep["A"]), va="center", fontsize=8, color=TEKS)
ax2.text(DURASI_MENIT + 1, 0.5, "%d kali" % jumlah_switching(kep["D"]), va="center", fontsize=8, color=TEKS)
ax1.set_title("Profil sintetis 2 jam (seed %d) dan keputusan pompa" % SEEDS[0], loc="left", fontsize=10, color=TEKS)
fig.tight_layout(); fig.savefig(os.path.join(OUT_FIG, "e1_deret_waktu.png"), dpi=200); plt.close(fig)

fig, ax = plt.subplots(figsize=(6.6, 3.2))
nama = [r["nama"] for r in ringkasan]
rata = [r["rata2_switching_per_jam"] for r in ringkasan]
sd = [r["sd"] for r in ringkasan]
y = np.arange(len(nama))[::-1]
ax.barh(y, rata, xerr=sd, color=BIRU, height=0.55, error_kw={"ecolor": TEKS2, "lw": 1, "capsize": 3})
ax.set_yticks(y); ax.set_yticklabels(nama)
for yi, v, s in zip(y, rata, sd):
    ax.text(v + s + max(rata) * 0.02, yi, "%.1f" % v, va="center", fontsize=8, color=TEKS)
ax.set_xlabel("Switching pompa per jam (rata-rata %d seed, garis = simpangan baku)" % len(SEEDS))
ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.set_xlim(0, max(r + s for r, s in zip(rata, sd)) * 1.18)
ax.set_title("Hysteresis + filter: switching turun %.0f%% dari ambang tunggal" % pengurangan,
             loc="left", fontsize=10, color=TEKS)
fig.tight_layout(); fig.savefig(os.path.join(OUT_FIG, "e1_switching.png"), dpi=200); plt.close(fig)

print("Ringkasan switching per jam:")
for r in ringkasan:
    print("  %-26s %7.2f  (sd %.2f, min %.1f, maks %.1f)" % (r["nama"], r["rata2_switching_per_jam"], r["sd"], r["min"], r["maks"]))
print("Pengurangan hysteresis+filter vs ambang tunggal: %.1f%%" % pengurangan)
print("Simpangan baku galat mentah vs filter (seed 1): %.2f vs %.2f" % (derau[0]["sd_galat_mentah"], derau[0]["sd_galat_filter"]))
print("File tersimpan di data/e1/ dan figures/")
