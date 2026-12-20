"""Buat data CONTOH (sintetis) untuk menguji pipeline & dashboard tanpa akses IDX.
Pakai: python tests/make_sample.py <folder_repo_salinan>
Angka di sini acak, bukan data sebenarnya."""
import random, sys, zipfile
from pathlib import Path
import pandas as pd

root = Path(sys.argv[1])
raw = root / "data" / "raw"
END = {"tw1": "03-31", "tw2": "06-30", "tw3": "09-30", "audit": "12-31"}
def xbrl(kode, y, p, a):
    e = f"{y}-{END[p]}"
    facts = {"Assets": a, "Liabilities": a*.85, "Equity": a*.15, "ProfitLoss": a*.006*{"tw1":1,"tw2":2,"tw3":3,"audit":4}[p],
             "CashAndCashEquivalents": a*.05, "Loans": a*.6, "Deposits": a*.7}
    body = [f'<xbrli:context id="I"><xbrli:entity><xbrli:identifier scheme="x">{kode}</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:instant>{e}</xbrli:instant></xbrli:period></xbrli:context>',
            f'<xbrli:context id="D"><xbrli:entity><xbrli:identifier scheme="x">{kode}</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>{y}-01-01</xbrli:startDate><xbrli:endDate>{e}</xbrli:endDate></xbrli:period></xbrli:context>',
            f'<xbrli:context id="P"><xbrli:entity><xbrli:identifier scheme="x">{kode}</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:instant>{y-1}-12-31</xbrli:instant></xbrli:period></xbrli:context>',
            '<xbrli:unit id="IDR"><xbrli:measure>iso4217:IDR</xbrli:measure></xbrli:unit>',
            f'<idx-dei:EntityCode contextRef="D">{kode}</idx-dei:EntityCode>',
            f'<idx-dei:CurrentPeriodEndDate contextRef="D">{e}</idx-dei:CurrentPeriodEndDate>']
    for k, v in facts.items():
        ctx = "D" if k == "ProfitLoss" else "I"
        body.append(f'<idx-cor:{k} contextRef="{ctx}" unitRef="IDR" decimals="-6">{v:.0f}</idx-cor:{k}>')
        body.append(f'<idx-cor:{k} contextRef="P" unitRef="IDR" decimals="-6">{v*.9:.0f}</idx-cor:{k}>')
    xml = ('<?xml version="1.0"?><xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" '
           'xmlns:iso4217="http://www.xbrl.org/2003/iso4217" xmlns:idx-cor="http://www.idx.co.id/xbrl/taxonomy/2020-01-01/cor" '
           'xmlns:idx-dei="http://www.idx.co.id/xbrl/taxonomy/2020-01-01/dei">' + "".join(body) + "</xbrli:xbrl>")
    return xml
random.seed(1)
for kode, base in [("BBCA", 1.4e15), ("BBRI", 1.9e15), ("ASRM", 2e12), ("BFIN", 2.5e13)]:
    for y in (2023, 2024):
        for p in END:
            if kode == "ASRM" and p != "audit":
                continue
            a = base * (1 + .05*(y-2023)) * random.uniform(.97, 1.03)
            d = raw / kode / f"{y}_{p}"; d.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(d / "instance.zip", "w") as z:
                z.writestr("instance.xbrl", xbrl(kode, y, p, a))
            if p == "audit":
                df = pd.DataFrame([["Laporan posisi keuangan", None, None, None],
                                   [None, f"31 Desember {y}", f"31 Desember {y-1}", None],
                                   ["Jumlah aset", a, a*.9, "Total assets"],
                                   ["Jumlah liabilitas", a*.85, a*.8, "Total liabilities"]])
                with pd.ExcelWriter(d / f"FinancialStatement-{y}-Tahunan-{kode}.xlsx") as w:
                    df.to_excel(w, sheet_name="2000000", header=False, index=False)
# satu file di inbox untuk menguji pemilahan otomatis
(raw / "_inbox").mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(raw / "_inbox" / "instance.zip", "w") as z:
    z.writestr("instance.xbrl", xbrl("BFIN", 2022, "audit", 2.2e13))
print("data contoh dibuat di", raw)
