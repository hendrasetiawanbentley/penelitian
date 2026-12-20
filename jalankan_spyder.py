# -*- coding: utf-8 -*-
"""
JALANKAN DARI SPYDER (Anaconda)
================================
1. Buka file ini di Spyder.
2. Ubah PENGATURAN di bawah sesuai kebutuhan.
3. Tekan F5 (Run file).

Skrip ini akan:
  (a) mengunduh laporan keuangan Excel/XBRL dari IDX  -> data/raw/
  (b) mengolahnya jadi dataset riset                    -> data/processed/
  (c) membuka dashboard di browser (opsional)

Setelah selesai, Anda juga bisa langsung memakai DataFrame berikut di
Variable Explorer Spyder:  inventaris, ringkasan, fakta_xbrl, fakta_excel, panel
"""

# ============================ PENGATURAN ===============================
TAHUN = "2020-2024"                    # "2024" atau "2019-2024"
PERIODE = ["tw1", "tw2", "tw3", "audit"]  # tw1=Q1, tw2=Q2, tw3=Q3, audit=tahunan
KELOMPOK = ["Bank", "Asuransi", "Pembiayaan"]
EMITEN = []                            # mis. ["BBCA", "BBRI"]; kosong = semua di config/emiten.csv
JENIS = ["xlsx", "xbrl"]               # tambahkan "pdf" bila perlu
JEDA_DETIK = 1.0                       # jeda antar-permintaan ke IDX

UNDUH = True                           # False = lewati pengunduhan, hanya olah ulang
OLAH = True
BUKA_DASHBOARD = True
PERBARUI_DAFTAR_EMITEN = False         # True = ambil ulang daftar emiten keuangan dari profil IDX

# variabel panel yang langsung dibuat di Variable Explorer (konsep XBRL)
VARIABEL_PANEL = ["Assets", "Liabilities", "Equity", "ProfitLoss"]
# =======================================================================

import importlib
import importlib.util
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "scripts"))


def pastikan_paket():
    """Pasang paket yang belum ada (streamlit biasanya belum ada di Anaconda)."""
    butuh = {"pandas": "pandas", "openpyxl": "openpyxl", "lxml": "lxml",
             "requests": "requests", "plotly": "plotly", "streamlit": "streamlit"}
    kurang = [pip for mod, pip in butuh.items() if importlib.util.find_spec(mod) is None]
    if kurang:
        print("Memasang paket:", kurang)
        subprocess.check_call([sys.executable, "-m", "pip", "install", *kurang])


def jalankan(modul, argumen):
    """Panggil main() dari skrip di folder scripts/ dengan argumen baris perintah."""
    mod = importlib.import_module(modul)
    importlib.reload(mod)
    lama = sys.argv
    sys.argv = [modul + ".py", *argumen]
    try:
        mod.main()
    except SystemExit as e:  # pesan error dari skrip (mis. diblokir IDX)
        if e.code not in (None, 0):
            print(e.code if isinstance(e.code, str) else f"Berhenti dengan kode {e.code}")
            return False
    finally:
        sys.argv = lama
    return True


pastikan_paket()

if UNDUH:
    print("=" * 60, "\nMENGUNDUH DARI IDX\n" + "=" * 60)
    args = ["--tahun", TAHUN, "--periode", *PERIODE, "--jenis", *JENIS, "--jeda", str(JEDA_DETIK)]
    args += ["--emiten", *EMITEN] if EMITEN else ["--kelompok", *KELOMPOK]
    if PERBARUI_DAFTAR_EMITEN:
        args.append("--perbarui-emiten")
    jalankan("download_idx", args)

if OLAH:
    print("=" * 60, "\nMENGOLAH DATA\n" + "=" * 60)
    jalankan("build_dataset", [])

# --- DataFrame untuk Variable Explorer -----------------------------------
import pandas as pd

P = ROOT / "data" / "processed"
def _baca(nama, **kw):
    f = P / nama
    return pd.read_csv(f, **kw) if f.exists() else pd.DataFrame()

inventaris = _baca("inventaris.csv")
ringkasan = _baca("ringkasan.csv")
fakta_xbrl = _baca("fakta_xbrl.csv.gz", dtype={"mulai": str, "akhir": str})
fakta_excel = _baca("fakta_excel.csv.gz")

panel = pd.DataFrame()
if not fakta_xbrl.empty:
    bulan = fakta_xbrl["periode"].map({"tw1": "03", "tw2": "06", "tw3": "09", "audit": "12"})
    cur = fakta_xbrl[fakta_xbrl["akhir"].str[:7] == fakta_xbrl["tahun"].astype(str) + "-" + bulan]
    cur = cur[cur["konsep"].isin(VARIABEL_PANEL)].drop_duplicates(["kode", "tahun", "periode", "konsep"])
    panel = cur.pivot_table(index=["kode", "kelompok", "tahun", "periode"], columns="konsep",
                            values="nilai", aggfunc="first").reset_index()
    panel.to_excel(P / "panel.xlsx", index=False)
    print(f"panel: {len(panel)} observasi -> data/processed/panel.xlsx")

# --- Dashboard ------------------------------------------------------------
if BUKA_DASHBOARD:
    port = 8501
    print(f"\nMembuka dashboard di http://localhost:{port}  (tutup dengan menghentikan proses streamlit)")
    subprocess.Popen([sys.executable, "-m", "streamlit", "run", str(ROOT / "dashboard" / "app.py"),
                      "--server.port", str(port), "--server.headless", "true"], cwd=ROOT)
    time.sleep(4)
    webbrowser.open(f"http://localhost:{port}")
