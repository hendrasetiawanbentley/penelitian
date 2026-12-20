#!/usr/bin/env bash
# Unduh laporan terbaru, bangun dataset, lalu kirim ke GitHub (Mac/Linux)
set -e
python3 scripts/download_idx.py "$@"
python3 scripts/build_dataset.py
git add -A
git commit -m "Perbarui data laporan keuangan IDX" || true
git push
