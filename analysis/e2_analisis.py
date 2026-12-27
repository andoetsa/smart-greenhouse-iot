"""
E2 - Analisis: median, persentil ke-95, dan persentase perintah hilang per kondisi.
Jalankan setelah keempat kondisi selesai:
    python analysis/e2_analisis.py
Hasil: data/e2/e2_ringkasan.csv, figures/e2_latensi.png, figures/e2_hilang.png
"""
import csv, os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

FILE = os.path.join("data", "e2", "e2_mentah.csv")
rows = list(csv.DictReader(open(FILE)))
KONDISI = [("normal", 0), ("normal", 1), ("gangguan", 0), ("gangguan", 1)]
LABEL = {("normal", 0): "Normal\nQoS 0", ("normal", 1): "Normal\nQoS 1",
         ("gangguan", 0): "Gangguan\nQoS 0", ("gangguan", 1): "Gangguan\nQoS 1"}

ringkas, data_rtt = [], {}
for k, q in KONDISI:
    r = [x for x in rows if x["kondisi"] == k and int(x["qos"]) == q]
    if not r: continue
    rtt = np.array([float(x["rtt_ms"]) for x in r if x["hilang"] == "0"])
    hil = sum(int(x["hilang"]) for x in r)
    data_rtt[(k, q)] = rtt
    ringkas.append({"kondisi": k, "qos": q, "n": len(r), "diterima": rtt.size, "hilang": hil,
                    "hilang_persen": round(100 * hil / len(r), 1),
                    "median_ms": round(float(np.median(rtt)), 1) if rtt.size else "",
                    "p95_ms": round(float(np.percentile(rtt, 95)), 1) if rtt.size else "",
                    "min_ms": round(float(rtt.min()), 1) if rtt.size else "",
                    "maks_ms": round(float(rtt.max()), 1) if rtt.size else ""})

with open(os.path.join("data", "e2", "e2_ringkasan.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(ringkas[0].keys())); w.writeheader(); w.writerows(ringkas)

BIRU, ORANYE = "#257de0", "#f47230"
TEKS, TEKS2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": TEKS2, "xtick.color": TEKS2, "ytick.color": TEKS2,
                     "axes.spines.top": False, "axes.spines.right": False})
os.makedirs("figures", exist_ok=True)

keys = [k for k in KONDISI if k in data_rtt]
fig, ax = plt.subplots(figsize=(6.6, 3.6))
for i, k in enumerate(keys):
    v = data_rtt[k] / 1000.0
    warna = BIRU if k[1] == 0 else ORANYE
    if v.size:
        ax.boxplot(v, positions=[i], widths=0.5, showfliers=False, patch_artist=True,
                   boxprops=dict(facecolor="white", edgecolor=warna, lw=1.4),
                   medianprops=dict(color=warna, lw=2), whiskerprops=dict(color=TEKS2), capprops=dict(color=TEKS2))
        jit = (np.random.default_rng(i).random(v.size) - 0.5) * 0.25
        ax.scatter(i + jit, v, s=10, color=warna, alpha=0.6, zorder=3)
        p95 = np.percentile(v, 95)
        ax.text(i + 0.3, np.median(v), "med %.1f s\np95 %.1f s" % (np.median(v), p95), fontsize=7.5, color=TEKS, va="center")
ax.set_xticks(range(len(keys))); ax.set_xticklabels([LABEL[k] for k in keys])
ax.set_ylabel("Latensi pulang-pergi (detik)")
ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.set_xlim(-0.6, len(keys) - 0.2)
ax.set_title("Latensi perintah sampai ack (perintah yang diterima saja)", loc="left", fontsize=10, color=TEKS)
fig.tight_layout(); fig.savefig(os.path.join("figures", "e2_latensi.png"), dpi=200); plt.close(fig)

fig, ax = plt.subplots(figsize=(6.6, 2.8))
y = np.arange(len(ringkas))[::-1]
vals = [r["hilang_persen"] for r in ringkas]
warna = [BIRU if r["qos"] == 0 else ORANYE for r in ringkas]
ax.barh(y, vals, color=warna, height=0.55)
ax.set_yticks(y); ax.set_yticklabels([LABEL[(r["kondisi"], r["qos"])].replace("\n", " ") for r in ringkas])
for yi, r in zip(y, ringkas):
    ax.text(r["hilang_persen"] + 1, yi, "%.0f%% (%d/%d)" % (r["hilang_persen"], r["hilang"], r["n"]), va="center", fontsize=8, color=TEKS)
ax.set_xlim(0, max(100, max(vals) + 15)); ax.set_xlabel("Perintah hilang (%)")
ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.set_title("Persentase perintah tanpa ack", loc="left", fontsize=10, color=TEKS)
fig.tight_layout(); fig.savefig(os.path.join("figures", "e2_hilang.png"), dpi=200); plt.close(fig)

print("%-9s %-4s %4s %9s %9s %8s" % ("kondisi", "QoS", "n", "median", "p95", "hilang"))
for r in ringkas:
    print("%-9s %-4s %4d %7s ms %7s ms %6.1f%%" % (r["kondisi"], r["qos"], r["n"], r["median_ms"], r["p95_ms"], r["hilang_persen"]))
print("Tersimpan: data/e2/e2_ringkasan.csv, figures/e2_latensi.png, figures/e2_hilang.png")
