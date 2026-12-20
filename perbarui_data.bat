@echo off
REM Unduh laporan terbaru, bangun dataset, lalu kirim ke GitHub (Windows)
python scripts\download_idx.py %*
python scripts\build_dataset.py
git add -A
git commit -m "Perbarui data laporan keuangan IDX"
git push
