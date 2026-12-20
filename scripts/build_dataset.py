#!/usr/bin/env python3
"""
Ubah file mentah di data/raw/ menjadi dataset siap riset di data/processed/.

Keluaran:
  inventaris.csv        satu baris per file: emiten, tahun, periode, jenis, ukuran
  fakta_xbrl.csv.gz     semua angka XBRL (format panjang): emiten, tahun, periode,
                        konsep, tanggal, nilai  -> nama konsep seragam antar-emiten
  fakta_excel.csv.gz    semua angka Excel IDX (format panjang): sheet, label ID/EN, kolom, nilai
  ringkasan.csv         panel lebar: indikator utama per emiten-periode (+ rasio)

Struktur folder mentah: data/raw/<KODE>/<TAHUN>_<PERIODE>/<file>
File yang diunduh manual boleh ditaruh di data/raw/_inbox/ dan akan dipindahkan
otomatis bila emiten & periodenya bisa dikenali (nama file IDX atau isi XBRL).
"""
from __future__ import annotations

import csv
import io
import re
import shutil
import sys
import zipfile
from pathlib import Path

import pandas as pd
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
INBOX = RAW / "_inbox"
OUT = ROOT / "data" / "processed"
EMITEN_CSV = ROOT / "config" / "emiten.csv"
INDIKATOR_CSV = ROOT / "config" / "indikator.csv"

PERIODE_ORDER = {"tw1": 1, "tw2": 2, "tw3": 3, "audit": 4}
PERIODE_BULAN = {"tw1": 3, "tw2": 6, "tw3": 9, "audit": 12}
IDX_NAME = re.compile(r"FinancialStatement-(\d{4})-(I{1,3}|Tahunan)-([A-Z]{4})", re.I)
ROMAN = {"I": "tw1", "II": "tw2", "III": "tw3", "TAHUNAN": "audit"}


def jenis_file(p: Path) -> str | None:
    n = p.name.lower()
    if n.endswith(".zip"):
        return "xbrl"
    if n.endswith((".xlsx", ".xls")):
        return "xlsx"
    if n.endswith(".pdf"):
        return "pdf"
    return None


# ------------------------------------------------------------------ XBRL
def _open_instance(path: Path) -> bytes | None:
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith((".xbrl", ".xml"))
                     and not n.lower().endswith(("_lab.xml", "_pre.xml", "_cal.xml", "_def.xml"))]
            if not names:
                return None
            names.sort(key=lambda n: ("instance" not in n.lower(), -z.getinfo(n).file_size))
            return z.read(names[0])
    return path.read_bytes()


def parse_xbrl(path: Path) -> tuple[list[dict], dict]:
    """Kembalikan (fakta, info). Hanya konteks tanpa dimensi (angka konsolidasian utama)."""
    data = _open_instance(path)
    if data is None:
        return [], {}
    root = etree.fromstring(data, parser=etree.XMLParser(huge_tree=True, recover=True))
    XBRLI = "http://www.xbrl.org/2003/instance"
    contexts = {}
    for c in root.iter(f"{{{XBRLI}}}context"):
        cid = c.get("id")
        has_dim = c.find(f".//{{{XBRLI}}}segment") is not None or c.find(f".//{{{XBRLI}}}scenario") is not None
        inst = c.findtext(f".//{{{XBRLI}}}instant")
        start = c.findtext(f".//{{{XBRLI}}}startDate")
        end = c.findtext(f".//{{{XBRLI}}}endDate")
        contexts[cid] = {"dim": has_dim, "mulai": (start or "").strip(), "akhir": (inst or end or "").strip()}

    facts, info = [], {}
    for el in root:
        if not isinstance(el.tag, str):
            continue
        ctx = el.get("contextRef")
        if not ctx:
            continue
        qn = etree.QName(el)
        concept = qn.localname
        text = (el.text or "").strip()
        if el.get("unitRef") is None:
            # fakta non-angka: simpan info entitas yang berguna
            if concept in ("EntityCode", "EntityName", "CurrentPeriodEndDate", "PeriodOfFinancialStatementsSubmissions",
                           "LevelOfRoundingUsedInFinancialStatements", "TypeOfReportOnAuditedFinancialStatements"):
                info.setdefault(concept, text)
            continue
        c = contexts.get(ctx, {})
        if c.get("dim"):
            continue
        try:
            val = float(text)
        except ValueError:
            continue
        facts.append({"konsep": concept, "prefix": qn.namespace.rsplit("/", 1)[-1] if qn.namespace else "",
                      "mulai": c.get("mulai", ""), "akhir": c.get("akhir", ""),
                      "nilai": val, "unit": el.get("unitRef"), "desimal": el.get("decimals", "")})
    return facts, info


# ------------------------------------------------------------------ Excel
def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and pd.notna(v)


def parse_excel(path: Path) -> list[dict]:
    """Baca semua sheet laporan IDX ke format panjang tanpa mengandalkan posisi kolom tetap."""
    out = []
    try:
        sheets = pd.read_excel(path, sheet_name=None, header=None)
    except Exception as e:  # file rusak / format lama
        print(f"   ! tidak bisa membaca {path.name}: {e}", file=sys.stderr)
        return out
    for sname, df in sheets.items():
        if df.empty:
            continue
        # judul sheet = teks pertama di sel paling atas
        title = next((str(v) for v in df.iloc[:3].values.flatten() if isinstance(v, str) and v.strip()), "")
        # baris header = baris pertama yang berisi teks di kolom-kolom angka
        header = {}
        for i in range(min(8, len(df))):
            row = df.iloc[i]
            texts = {j: str(v).strip() for j, v in row.items() if isinstance(v, (str, pd.Timestamp)) and str(v).strip()}
            if len(texts) >= 2:
                header = texts
                break
        for i, row in df.iterrows():
            vals = list(row.items())
            texts = [(j, v.strip()) for j, v in vals if isinstance(v, str) and v.strip()]
            nums = [(j, v) for j, v in vals if _is_num(v)]
            if not texts or not nums:
                continue
            label_id = texts[0][1]
            label_en = texts[-1][1] if len(texts) > 1 else ""
            for j, v in nums:
                out.append({"sheet": str(sname), "judul_sheet": title, "baris": int(i),
                            "label_id": label_id, "label_en": label_en,
                            "kolom": header.get(j, f"kolom_{j}"), "nilai": float(v)})
    return out


# ------------------------------------------------------------------ inbox
def sort_inbox():
    if not INBOX.exists():
        return
    for f in sorted(INBOX.iterdir()):
        if not f.is_file():
            continue
        kode = tahun = periode = None
        m = IDX_NAME.search(f.name)
        if m:
            tahun, periode, kode = m.group(1), ROMAN[m.group(2).upper()], m.group(3).upper()
        elif f.suffix.lower() == ".zip":
            _, info = parse_xbrl(f)
            kode = (info.get("EntityCode") or "").upper() or None
            end = info.get("CurrentPeriodEndDate", "")
            if end[:4].isdigit():
                tahun = end[:4]
                bulan = int(end[5:7]) if len(end) >= 7 else 12
                periode = {3: "tw1", 6: "tw2", 9: "tw3"}.get(bulan, "audit")
        if kode and tahun and periode:
            dest = RAW / kode / f"{tahun}_{periode}" / f.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), dest)
            print(f"   inbox -> {dest.relative_to(RAW)}")
        else:
            print(f"   ? inbox: tidak dikenali, biarkan: {f.name}")


# ------------------------------------------------------------------ ringkasan
def build_ringkasan(fx: pd.DataFrame, emiten: pd.DataFrame) -> pd.DataFrame:
    ind = pd.read_csv(INDIKATOR_CSV)
    if fx.empty:
        return pd.DataFrame()
    # nilai periode berjalan: tanggal akhir konteks == tanggal akhir periode laporan
    fx = fx.copy()
    fx["akhir_periode"] = fx["tahun"].astype(str) + "-" + fx["periode"].map(PERIODE_BULAN).map("{:02d}".format)
    cur = fx[fx["akhir"].str[:7] == fx["akhir_periode"]]
    # untuk konsep durasi: ambil yang dimulai awal tahun (YTD)
    cur = cur[(cur["mulai"] == "") | (cur["mulai"].str[:4] + cur["mulai"].str[5:7] == cur["tahun"].astype(str) + "01")]
    cur = cur.drop_duplicates(["kode", "tahun", "periode", "konsep"])
    piv = cur.pivot_table(index=["kode", "tahun", "periode"], columns="konsep", values="nilai", aggfunc="first")

    res = pd.DataFrame(index=piv.index)
    for _, r in ind.iterrows():
        cands = [c.strip() for c in str(r["konsep_kandidat"]).split("|")]
        s = pd.Series(float("nan"), index=piv.index)
        for c in cands:
            if c in piv.columns:
                s = s.fillna(piv[c])
        res[r["indikator"]] = s
    res = res.reset_index()
    # rasio sederhana
    def div(a, b):
        return (res[a] / res[b]).where(res[b] != 0) if a in res and b in res else None
    res["ROA (%)"] = div("Laba bersih", "Total aset") * 100 * 12 / res["periode"].map(PERIODE_BULAN)
    res["ROE (%)"] = div("Laba bersih", "Total ekuitas") * 100 * 12 / res["periode"].map(PERIODE_BULAN)
    res["Liabilitas / Ekuitas (x)"] = div("Total liabilitas", "Total ekuitas")
    if "Kredit / Piutang pembiayaan" in res and "Dana pihak ketiga" in res:
        res["LDR (%)"] = div("Kredit / Piutang pembiayaan", "Dana pihak ketiga") * 100
    res = res.merge(emiten[["kode", "kelompok", "nama"]], on="kode", how="left")
    if "LDR (%)" in res:  # LDR hanya bermakna untuk bank
        res.loc[res["kelompok"] != "Bank", "LDR (%)"] = float("nan")
    res["urut"] = res["periode"].map(PERIODE_ORDER)
    res = res.sort_values(["kelompok", "kode", "tahun", "urut"]).drop(columns="urut")
    lead = ["kode", "nama", "kelompok", "tahun", "periode"]
    return res[lead + [c for c in res.columns if c not in lead]]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sort_inbox()
    emiten = pd.read_csv(EMITEN_CSV)
    kel = dict(zip(emiten["kode"], emiten["kelompok"]))

    inv, fx_all, fe_all = [], [], []
    files = [p for p in RAW.glob("*/*/*") if p.is_file() and not p.parts[-3].startswith("_")]
    print(f"{len(files)} file mentah ditemukan")
    for p in sorted(files):
        kode, tp = p.parts[-3], p.parts[-2]
        if "_" not in tp:
            continue
        tahun, periode = tp.split("_", 1)
        j = jenis_file(p)
        if j is None:
            continue
        meta = {"kode": kode, "kelompok": kel.get(kode, "Lainnya"), "tahun": int(tahun), "periode": periode}
        n = 0
        if j == "xbrl":
            facts, _ = parse_xbrl(p)
            for f in facts:
                f.update(meta)
            fx_all += facts
            n = len(facts)
        elif j == "xlsx":
            facts = parse_excel(p)
            for f in facts:
                f.update(meta, file=p.name)
            fe_all += facts
            n = len(facts)
        inv.append({**meta, "jenis": j, "file": p.name, "kb": round(p.stat().st_size / 1024, 1),
                    "jumlah_angka": n, "path": p.relative_to(ROOT).as_posix()})

    inv_df = pd.DataFrame(inv, columns=["kode", "kelompok", "tahun", "periode", "jenis", "file", "kb", "jumlah_angka", "path"])
    inv_df.to_csv(OUT / "inventaris.csv", index=False)

    fx = pd.DataFrame(fx_all, columns=["kode", "kelompok", "tahun", "periode", "konsep", "prefix", "mulai", "akhir", "nilai", "unit", "desimal"])
    fx.to_csv(OUT / "fakta_xbrl.csv.gz", index=False, compression="gzip")
    fe = pd.DataFrame(fe_all, columns=["kode", "kelompok", "tahun", "periode", "file", "sheet", "judul_sheet", "baris", "label_id", "label_en", "kolom", "nilai"])
    fe.to_csv(OUT / "fakta_excel.csv.gz", index=False, compression="gzip")

    rk = build_ringkasan(fx, emiten)
    rk.to_csv(OUT / "ringkasan.csv", index=False)
    print(f"inventaris: {len(inv_df)} file | fakta XBRL: {len(fx):,} | fakta Excel: {len(fe):,} | ringkasan: {len(rk)} baris")
    print(f"Tersimpan di {OUT.relative_to(ROOT)}/  ·  Jalankan dashboard: streamlit run dashboard/app.py")


if __name__ == "__main__":
    main()
