#!/usr/bin/env python3
"""
Unduh laporan keuangan (Excel dan/atau XBRL) dari IDX untuk emiten
perbankan, asuransi, dan pembiayaan.

Sumber: https://www.idx.co.id/id/perusahaan-tercatat/laporan-keuangan-dan-tahunan
(API yang dipakai halaman itu: /primary/ListedCompany/GetFinancialReport)

PENTING: situs IDX dilindungi Cloudflare dan biasanya menolak server cloud /
data center. Jalankan skrip ini dari komputer Anda sendiri (koneksi rumah atau
kampus). Jika tetap ditolak, lihat "Cara manual" di README.

Contoh:
    python scripts/download_idx.py --tahun 2020-2024
    python scripts/download_idx.py --tahun 2024 --periode tw1 tw2 tw3 audit --jenis xbrl
    python scripts/download_idx.py --tahun 2023 --emiten BBCA BBRI BMRI
    python scripts/download_idx.py --tahun 2024 --kelompok Bank --jenis xlsx xbrl pdf
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
EMITEN_CSV = ROOT / "config" / "emiten.csv"
MANIFEST = RAW / "_manifest.csv"

BASE = "https://www.idx.co.id"
PAGE = BASE + "/id/perusahaan-tercatat/laporan-keuangan-dan-tahunan"
API = BASE + "/primary/ListedCompany/GetFinancialReport"
PROFILE_API = BASE + "/primary/ListedCompany/GetCompanyProfiles"

PERIODE = ["tw1", "tw2", "tw3", "audit"]  # audit = laporan tahunan
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    "Referer": PAGE,
}


# ---------------------------------------------------------------- helpers
def parse_years(spec: list[str]) -> list[int]:
    years: set[int] = set()
    for s in spec:
        if "-" in s:
            a, b = s.split("-", 1)
            years.update(range(int(a), int(b) + 1))
        else:
            years.add(int(s))
    return sorted(years)


def load_emiten(groups: list[str] | None, codes: list[str] | None) -> dict[str, dict]:
    with open(EMITEN_CSV, newline="", encoding="utf-8") as f:
        rows = {r["kode"].strip().upper(): r for r in csv.DictReader(f)}
    if codes:
        codes = [c.upper() for c in codes]
        return {c: rows.get(c, {"kode": c, "kelompok": "Lainnya", "nama": c}) for c in codes}
    if groups:
        g = {x.lower() for x in groups}
        rows = {k: v for k, v in rows.items() if v["kelompok"].lower() in g}
    return rows


def classify(name: str) -> str | None:
    """Tentukan jenis file dari nama lampiran IDX."""
    n = name.lower()
    if n.endswith(".zip") and ("instance" in n or "xbrl" in n):
        return "xbrl"
    if n.endswith((".xlsx", ".xls")):
        return "xlsx"
    if n.endswith(".pdf"):
        return "pdf"
    if n.endswith(".zip"):
        return "zip"
    return None


class IDX:
    def __init__(self, delay: float):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)
        self.delay = delay
        self._warm = False

    def warm(self):
        if not self._warm:
            try:
                self.s.get(PAGE, timeout=30)
            except requests.RequestException:
                pass
            self._warm = True

    def get(self, url, **kw):
        self.warm()
        for attempt in range(4):
            try:
                r = self.s.get(url, timeout=60, **kw)
            except requests.RequestException as e:
                print(f"   ! jaringan: {e}; coba lagi", file=sys.stderr)
                time.sleep(3 * (attempt + 1))
                continue
            if r.status_code == 200:
                time.sleep(self.delay + random.random() * self.delay)
                return r
            if r.status_code == 403:
                raise SystemExit(
                    "\nIDX menolak permintaan (HTTP 403, Cloudflare).\n"
                    "Jalankan dari koneksi rumah/kampus, atau unduh manual (lihat README).\n"
                )
            print(f"   ! HTTP {r.status_code}; coba lagi", file=sys.stderr)
            time.sleep(5 * (attempt + 1))
        return None

    def reports(self, year: int, periode: str, kode: str = "") -> list[dict]:
        out, start, size = [], 0, 100
        while True:
            params = {
                "indexFrom": start, "pageSize": size, "year": year,
                "reportType": "rdf", "EmitenType": "s", "periode": periode,
                "kodeEmiten": kode, "SortColumn": "KodeEmiten", "SortOrder": "asc",
            }
            r = self.get(API, params=params)
            if r is None:
                break
            js = r.json()
            res = js.get("Results") or []
            out.extend(res)
            total = js.get("ResultCount") or 0
            start += size
            if not res or start >= total:
                break
        return out

    def company_profiles(self) -> list[dict]:
        r = self.get(PROFILE_API, params={"emitenType": "s", "start": 0, "length": 9999})
        return (r.json().get("data") or []) if r is not None else []


def refresh_emiten(idx: IDX):
    """Perbarui config/emiten.csv dari profil perusahaan IDX (sub-sektor IDX-IC)."""
    rules = [("Bank", "bank"), ("Asuransi", "asuransi"), ("Asuransi", "insurance"),
             ("Pembiayaan", "pembiayaan"), ("Pembiayaan", "financing")]
    found = {}
    for p in idx.company_profiles():
        text = " ".join(str(p.get(k, "")) for k in ("SubSektor", "Industri", "SubIndustri")).lower()
        for grp, kw in rules:
            if kw in text:
                found[p["KodeEmiten"].strip()] = (grp, p.get("NamaEmiten", "").strip())
                break
    if not found:
        print("Profil perusahaan tidak terbaca; daftar emiten tidak diubah.")
        return
    with open(EMITEN_CSV, newline="", encoding="utf-8") as f:
        old = {r["kode"]: r for r in csv.DictReader(f)}
    for k, (g, n) in found.items():
        old[k] = {"kode": k, "kelompok": g, "nama": n}
    with open(EMITEN_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["kode", "kelompok", "nama"])
        w.writeheader()
        for k in sorted(old, key=lambda x: (old[x]["kelompok"], x)):
            w.writerow(old[k])
    print(f"Daftar emiten diperbarui: {len(found)} emiten keuangan dari profil IDX.")


def load_manifest() -> dict[str, dict]:
    if not MANIFEST.exists():
        return {}
    with open(MANIFEST, newline="", encoding="utf-8") as f:
        return {r["path"]: r for r in csv.DictReader(f)}


def save_manifest(m: dict[str, dict]):
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    cols = ["kode", "kelompok", "tahun", "periode", "jenis", "file", "path",
            "bytes", "url", "diunggah_idx", "diunduh"]
    with open(MANIFEST, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for k in sorted(m):
            w.writerow({c: m[k].get(c, "") for c in cols})


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tahun", nargs="+", default=["2020-2024"], help="mis. 2024 atau 2019-2024")
    ap.add_argument("--periode", nargs="+", default=PERIODE, choices=PERIODE)
    ap.add_argument("--kelompok", nargs="+", default=["Bank", "Asuransi", "Pembiayaan"])
    ap.add_argument("--emiten", nargs="+", help="kode emiten tertentu (mengabaikan --kelompok)")
    ap.add_argument("--jenis", nargs="+", default=["xlsx", "xbrl"], choices=["xlsx", "xbrl", "pdf"])
    ap.add_argument("--jeda", type=float, default=1.0, help="jeda antar-permintaan (detik)")
    ap.add_argument("--perbarui-emiten", action="store_true",
                    help="perbarui config/emiten.csv dari profil perusahaan IDX dulu")
    ap.add_argument("--per-emiten", action="store_true",
                    help="minta daftar per emiten (lebih lambat, tapi lebih andal)")
    a = ap.parse_args()

    idx = IDX(a.jeda)
    if a.perbarui_emiten:
        refresh_emiten(idx)

    emiten = load_emiten(a.kelompok, a.emiten)
    years = parse_years(a.tahun)
    want = set(a.jenis)
    manifest = load_manifest()
    print(f"{len(emiten)} emiten · tahun {years} · periode {a.periode} · jenis {sorted(want)}")

    n_new = n_skip = 0
    for y in years:
        for p in a.periode:
            print(f"\n== {y} {p} ==")
            if a.per_emiten or len(emiten) <= 5:
                results = []
                for k in emiten:
                    results += idx.reports(y, p, k)
            else:
                results = idx.reports(y, p)
            for res in results:
                kode = (res.get("KodeEmiten") or "").strip().upper()
                if kode not in emiten:
                    continue
                for att in res.get("Attachments") or []:
                    name = att.get("File_Name") or Path(att.get("File_Path", "")).name
                    jenis = classify(name)
                    if jenis not in want:
                        continue
                    rel = Path(kode) / f"{y}_{p}" / name
                    dest = RAW / rel
                    key = rel.as_posix()
                    size = int(att.get("File_Size") or 0)
                    if dest.exists() and (not size or dest.stat().st_size == size):
                        n_skip += 1
                        continue
                    url = BASE + quote(att["File_Path"].replace("//", "/"), safe="/:")
                    r = idx.get(url)
                    if r is None:
                        print(f"   x gagal: {kode} {name}")
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(r.content)
                    manifest[key] = {
                        "kode": kode, "kelompok": emiten[kode]["kelompok"], "tahun": y,
                        "periode": p, "jenis": jenis, "file": name, "path": key,
                        "bytes": len(r.content), "url": url,
                        "diunggah_idx": res.get("File_Modified", ""),
                        "diunduh": time.strftime("%Y-%m-%d %H:%M"),
                    }
                    n_new += 1
                    print(f"   + {kode} {name} ({len(r.content)//1024} KB)")
            save_manifest(manifest)

    print(f"\nSelesai: {n_new} file baru, {n_skip} sudah ada.")
    print("Langkah berikut: python scripts/build_dataset.py")


if __name__ == "__main__":
    main()
