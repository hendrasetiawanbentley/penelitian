# Data Penelitian: Laporan Keuangan IDX Sektor Keuangan

Kumpulan laporan keuangan **perbankan, asuransi, dan perusahaan pembiayaan** dari
[IDX – Laporan Keuangan dan Tahunan](https://www.idx.co.id/id/perusahaan-tercatat/laporan-keuangan-dan-tahunan),
dalam format **Excel** dan **XBRL**, plus **dashboard** untuk melihat data apa saja yang sudah Anda miliki
dan menyusun panel data penelitian.

```
config/emiten.csv        daftar emiten (kode, kelompok Bank/Asuransi/Pembiayaan, nama) — bisa diedit
config/indikator.csv     pemetaan indikator ringkasan -> konsep XBRL — bisa diedit
scripts/download_idx.py  pengunduh dari IDX
scripts/build_dataset.py ubah file mentah -> tabel riset
dashboard/app.py         dashboard Streamlit
data/raw/<KODE>/<TAHUN>_<PERIODE>/   file asli dari IDX (xlsx, instance.zip)
data/processed/          hasil olahan (lihat di bawah)
```

## Kenapa XBRL dan Excel dua-duanya?

| | XBRL (`instance.zip`) | Excel (`.xlsx`) |
|---|---|---|
| Nama akun | **Seragam** antar emiten (mis. `Assets`, `ProfitLoss`) | Label teks, bisa berbeda tiap emiten |
| Cocok untuk | **Data panel / regresi** | Membaca laporan seperti aslinya, cek silang |
| Di repo ini | `fakta_xbrl.csv.gz`, `ringkasan.csv`, tab *Bangun panel riset* | `fakta_excel.csv.gz`, tab *Penjelajah Excel* |

Untuk penelitian, **gunakan XBRL sebagai sumber utama**; Excel sebagai pembanding.

## Cara tercepat: Spyder (Anaconda)

1. Unduh repo ini: tombol hijau **Code → Download ZIP** di GitHub lalu ekstrak, atau `git clone`.
2. Buka `jalankan_spyder.py` di Spyder.
3. Ubah bagian **PENGATURAN** (tahun, periode, kelompok, emiten) bila perlu.
4. Tekan **F5**.

Skrip memasang paket yang kurang, mengunduh dari IDX, mengolah data, menyimpan `data/processed/panel.xlsx`,
dan membuka dashboard di browser. DataFrame `inventaris`, `ringkasan`, `fakta_xbrl`, `fakta_excel`, dan
`panel` langsung muncul di Variable Explorer. Untuk mengolah ulang tanpa mengunduh, set `UNDUH = False`.

## 1. Pasang (sekali saja, jika memakai terminal)

```bash
git clone https://github.com/hendrasetiawanbentley/penelitian
cd penelitian
pip install -r requirements.txt
```

## 2. Unduh laporan dari IDX

> ⚠️ Situs IDX dilindungi Cloudflare yang **menolak server cloud**. Jalankan dari **komputer Anda sendiri**
> (koneksi rumah/kampus).

```bash
# semua bank, asuransi, pembiayaan · 2020–2024 · Q1, Q2, Q3, tahunan · Excel + XBRL
python scripts/download_idx.py --tahun 2020-2024

# contoh lain
python scripts/download_idx.py --tahun 2024 --kelompok Bank
python scripts/download_idx.py --tahun 2019-2024 --periode audit --jenis xbrl
python scripts/download_idx.py --tahun 2023 --emiten BBCA BBRI BMRI
python scripts/download_idx.py --perbarui-emiten --tahun 2024   # perbarui daftar emiten dari profil IDX
```

File yang sudah ada dilewati, jadi aman dijalankan berulang. Daftar setiap unduhan tercatat di `data/raw/_manifest.csv`.

**Cara manual (jika skrip tetap ditolak):** buka halaman IDX di browser, unduh file Excel atau
`instance.zip`, lalu taruh di `data/raw/_inbox/`. `build_dataset.py` akan memindahkannya otomatis ke
folder emiten/periode yang benar (dikenali dari nama file IDX atau isi XBRL).

## 3. Olah jadi dataset

```bash
python scripts/build_dataset.py
```

Menghasilkan di `data/processed/`:

| File | Isi |
|---|---|
| `inventaris.csv` | satu baris per file: emiten, kelompok, tahun, periode, jenis, jumlah angka |
| `fakta_xbrl.csv.gz` | **semua angka XBRL** (format panjang): emiten, tahun, periode, konsep, tanggal mulai/akhir, nilai |
| `fakta_excel.csv.gz` | semua angka Excel: sheet, label ID/EN, kolom, nilai |
| `ringkasan.csv` | panel lebar indikator utama + ROA, ROE, Liabilitas/Ekuitas, LDR (bank) |

Catatan: angka laba di XBRL bersifat **kumulatif sejak awal tahun (YTD)**; ROA/ROE di ringkasan sudah
disetahunkan. Konsep XBRL untuk indikator ringkasan diatur di `config/indikator.csv` — jika suatu indikator
kosong, cari nama konsep yang tepat di tab *Penjelajah XBRL* lalu tambahkan ke kolom `konsep_kandidat`.

## 4. Buka dashboard

```bash
streamlit run dashboard/app.py
```

| Tab | Gunanya |
|---|---|
| 🗂️ **Data yang saya miliki** | peta kelengkapan emiten × periode (Excel saja / XBRL saja / keduanya / belum ada), daftar yang belum ada |
| 📈 **Ringkasan & tren** | tren indikator per emiten dan median per kelompok |
| 🔎 **Penjelajah XBRL** | cari konsep apa pun (mis. `Loans`, `Premium`), lihat nilainya semua emiten × periode |
| 📄 **Penjelajah Excel** | cari label akun (mis. "Jumlah aset") dari file Excel |
| 🧱 **Bangun panel riset** | pilih variabel → unduh panel CSV/Excel siap Stata/R/EViews |

Dashboard juga bisa dibuka online gratis lewat [Streamlit Community Cloud](https://streamlit.io/cloud):
hubungkan repo ini, file utama `dashboard/app.py`.

## Sekali jalan: unduh + olah + kirim ke GitHub

```bash
./perbarui_data.sh --tahun 2024        # Mac/Linux
perbarui_data.bat --tahun 2024         # Windows
```

## Uji tanpa internet

`python tests/make_sample.py <salinan_repo>` membuat data **contoh sintetis** (angka acak, bukan data asli)
untuk mencoba pipeline dan dashboard.
