"""
Dashboard data penelitian: laporan keuangan IDX sektor keuangan
(bank, asuransi, pembiayaan).

Jalankan:  streamlit run dashboard/app.py
"""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
EMITEN_CSV = ROOT / "config" / "emiten.csv"

PERIODE_ORDER = {"tw1": 1, "tw2": 2, "tw3": 3, "audit": 4}
PERIODE_LABEL = {"tw1": "Q1", "tw2": "Q2", "tw3": "Q3", "audit": "FY"}
# warna kategori (urutan tetap, tervalidasi untuk buta warna)
KEL_COLOR = {"Bank": "#257de0", "Asuransi": "#f47230", "Pembiayaan": "#00b894", "Lainnya": "#8a8a8a"}
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
STATUS_COLOR = {"Tidak ada": "#e6e6e6", "Excel saja": "#9ec5f0", "XBRL saja": "#4f97e6", "Excel + XBRL": "#1a5fae"}

st.set_page_config(page_title="Data Penelitian IDX · Sektor Keuangan", layout="wide", page_icon="📊")


# ------------------------------------------------------------------ data
@st.cache_data
def load():
    emiten = pd.read_csv(EMITEN_CSV)
    def rd(name, **kw):
        p = PROC / name
        return pd.read_csv(p, **kw) if p.exists() else pd.DataFrame()
    inv = rd("inventaris.csv")
    rk = rd("ringkasan.csv")
    fx = rd("fakta_xbrl.csv.gz", dtype={"mulai": str, "akhir": str})
    fe = rd("fakta_excel.csv.gz")
    for df in (inv, rk, fx, fe):
        if not df.empty and "periode" in df:
            df["label"] = df["tahun"].astype(str) + " " + df["periode"].map(PERIODE_LABEL)
            df["urut"] = df["tahun"] * 10 + df["periode"].map(PERIODE_ORDER)
    return emiten, inv, rk, fx, fe


emiten, inv, rk, fx, fe = load()

st.title("📊 Data Penelitian: Laporan Keuangan IDX Sektor Keuangan")
st.caption("Bank · Asuransi · Perusahaan Pembiayaan — sumber: idx.co.id (Excel & XBRL)")

if inv.empty:
    st.warning(
        "Belum ada data di `data/processed/`. Jalankan dulu:\n\n"
        "```\npython scripts/download_idx.py --tahun 2020-2024\npython scripts/build_dataset.py\n```"
    )

# ------------------------------------------------------------------ filter (satu baris)
c1, c2, c3 = st.columns([2, 2, 3])
kel_all = ["Bank", "Asuransi", "Pembiayaan"]
kel = c1.multiselect("Kelompok", kel_all, default=kel_all)
years = sorted(inv["tahun"].unique()) if not inv.empty else []
yr = c2.select_slider("Tahun", options=years, value=(years[0], years[-1])) if len(years) > 1 else (years[0], years[0]) if years else (0, 9999)
em_opts = emiten[emiten["kelompok"].isin(kel)]
pick = c3.multiselect("Emiten (kosong = semua)", em_opts["kode"] + " · " + em_opts["nama"])
pick_codes = [p.split(" · ")[0] for p in pick] or list(em_opts["kode"])


def filt(df):
    if df.empty:
        return df
    return df[df["kode"].isin(pick_codes) & df["tahun"].between(*yr)]


tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["🗂️ Data yang saya miliki", "📈 Ringkasan & tren", "🔎 Penjelajah XBRL", "📄 Penjelajah Excel", "🧱 Bangun panel riset"]
)

# ------------------------------------------------------------------ 1. inventaris
with tab1:
    if not inv.empty:
        iv = filt(inv)
        periods = sorted(iv["label"].unique(), key=lambda s: (s[:4], ["Q1", "Q2", "Q3", "FY"].index(s[5:])))
        codes = em_opts[em_opts["kode"].isin(pick_codes)].sort_values(["kelompok", "kode"])
        n_slot = len(codes) * len(periods)
        have = iv[iv["jenis"].isin(["xlsx", "xbrl"])].groupby(["kode", "label"])["jenis"].agg(set)
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Emiten dengan data", f"{iv['kode'].nunique()} / {len(codes)}")
        k2.metric("File", f"{len(iv):,}")
        k3.metric("Kelengkapan emiten × periode", f"{len(have) / n_slot:.0%}" if n_slot else "–")
        k4.metric("Angka XBRL terekstrak", f"{int(iv.loc[iv['jenis']=='xbrl','jumlah_angka'].sum()):,}")

        def status(k, l):
            s = have.get((k, l), set())
            return {frozenset(): "Tidak ada", frozenset({"xlsx"}): "Excel saja",
                    frozenset({"xbrl"}): "XBRL saja"}.get(frozenset(s), "Excel + XBRL")

        grid = pd.DataFrame([{"kode": k, "label": l, "status": status(k, l)} for k in codes["kode"] for l in periods])
        cat = list(STATUS_COLOR)
        grid["z"] = grid["status"].map(cat.index)
        z = grid.pivot(index="kode", columns="label", values="z").reindex(index=codes["kode"], columns=periods)
        txt = grid.pivot(index="kode", columns="label", values="status").reindex(index=codes["kode"], columns=periods)
        n = len(cat)
        scale = []
        for i, c in enumerate(STATUS_COLOR.values()):
            scale += [(i / n, c), ((i + 1) / n, c)]
        ylab = [f"{k} · {kl}" for k, kl in zip(codes["kode"], codes["kelompok"])]
        fig = go.Figure(go.Heatmap(
            z=z.values, x=periods, y=ylab, text=txt.values, zmin=-0.5, zmax=n - 0.5,
            colorscale=scale, xgap=2, ygap=2, showscale=False,
            hovertemplate="%{y}<br>%{x}: <b>%{text}</b><extra></extra>",
        ))
        for name, c in STATUS_COLOR.items():  # legenda
            fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=name,
                                     marker=dict(size=12, color=c, symbol="square")))
        fig.update_layout(height=max(320, 18 * len(codes) + 120), margin=dict(l=10, r=10, t=30, b=10),
                          yaxis=dict(autorange="reversed"), legend=dict(orientation="h", y=1.04, x=0),
                          plot_bgcolor="rgba(0,0,0,0)")
        st.subheader("Peta kelengkapan data")
        st.plotly_chart(fig, width="stretch")

        st.subheader("Yang belum ada")
        miss = grid[grid["status"] == "Tidak ada"].merge(codes, on="kode")
        st.caption(f"{len(miss)} kombinasi emiten × periode belum punya Excel maupun XBRL "
                   "(bisa jadi emiten belum tercatat pada periode itu).")
        st.dataframe(miss[["kode", "nama", "kelompok", "label"]], hide_index=True, width="stretch", height=240)

        with st.expander("Daftar semua file"):
            st.dataframe(iv.drop(columns=["urut"]), hide_index=True, width="stretch")

# ------------------------------------------------------------------ 2. ringkasan
with tab2:
    if rk.empty:
        st.info("Ringkasan dibuat dari file XBRL. Unduh dengan `--jenis xbrl` lalu jalankan build_dataset.py.")
    else:
        r = filt(rk).sort_values("urut")
        metrics = [c for c in rk.columns if c not in ("kode", "nama", "kelompok", "tahun", "periode", "label", "urut")
                   and rk[c].notna().any()]
        a, b = st.columns([2, 1])
        m = a.selectbox("Indikator", metrics)
        only_fy = b.toggle("Hanya laporan tahunan (FY)", value=True)
        if only_fy:
            r = r[r["periode"] == "audit"]
        show = r["kode"].unique()[:8] if len(r["kode"].unique()) > 8 else r["kode"].unique()
        if len(r["kode"].unique()) > 8:
            st.caption("Grafik garis menampilkan 8 emiten pertama; pilih emiten di atas untuk membandingkan yang lain.")
        rr = r[r["kode"].isin(show)]
        color_map = {k: SERIES[i % 8] for i, k in enumerate(sorted(rk["kode"].unique()))}
        fig = px.line(rr, x="label", y=m, color="kode", markers=True, color_discrete_map=color_map,
                      hover_data=["nama"], category_orders={"label": list(rr.sort_values("urut")["label"].unique())})
        fig.update_traces(line=dict(width=2), marker=dict(size=8))
        fig.update_layout(hovermode="x unified", height=420, xaxis_title=None, legend_title=None,
                          margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, width="stretch")

        st.subheader("Perbandingan antar kelompok (median)")
        med = r.groupby(["kelompok", "label", "urut"], as_index=False)[m].median().sort_values("urut")
        fig2 = px.line(med, x="label", y=m, color="kelompok", markers=True, color_discrete_map=KEL_COLOR)
        fig2.update_traces(line=dict(width=2), marker=dict(size=8))
        fig2.update_layout(hovermode="x unified", height=340, xaxis_title=None, legend_title=None,
                           margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig2, width="stretch")

        st.dataframe(r.drop(columns=["urut"]), hide_index=True, width="stretch")
        st.download_button("⬇️ Unduh ringkasan (CSV)", r.drop(columns=["urut"]).to_csv(index=False), "ringkasan_filter.csv")

# ------------------------------------------------------------------ 3. XBRL
with tab3:
    if fx.empty:
        st.info("Belum ada fakta XBRL.")
    else:
        f = filt(fx)
        st.caption("Nama konsep XBRL seragam di semua emiten (taksonomi IDX), jadi paling cocok untuk data panel.")
        q = st.text_input("Cari konsep (mis. Assets, Loans, Premium, Profit)", "Assets")
        cnt = f[f["konsep"].str.contains(q, case=False, na=False)].groupby("konsep")["kode"].nunique().sort_values(ascending=False)
        if cnt.empty:
            st.warning("Tidak ada konsep yang cocok.")
        else:
            k = st.selectbox("Konsep", cnt.index, format_func=lambda c: f"{c}  ({cnt[c]} emiten)")
            sub = f[f["konsep"] == k].copy()
            # ambil nilai periode berjalan saja
            end = sub["tahun"].astype(str) + "-" + sub["periode"].map({"tw1": "03", "tw2": "06", "tw3": "09", "audit": "12"})
            sub = sub[sub["akhir"].str[:7] == end].drop_duplicates(["kode", "tahun", "periode"])
            wide = sub.pivot(index="kode", columns="label", values="nilai")
            wide = wide[sorted(wide.columns, key=lambda s: (s[:4], ["Q1", "Q2", "Q3", "FY"].index(s[5:])))]
            st.dataframe(wide.style.format("{:,.0f}", na_rep="–"), width="stretch")
            st.download_button("⬇️ Unduh (CSV)", wide.to_csv(), f"xbrl_{k}.csv")

# ------------------------------------------------------------------ 4. Excel
with tab4:
    if fe.empty:
        st.info("Belum ada data Excel.")
    else:
        f = filt(fe)
        q = st.text_input("Cari label akun (Indonesia/Inggris), mis. 'Jumlah aset', 'kredit', 'premi'", "Jumlah aset")
        hit = f[f["label_id"].str.contains(q, case=False, na=False) | f["label_en"].str.contains(q, case=False, na=False)]
        labels = hit.groupby("label_id")["kode"].nunique().sort_values(ascending=False)
        if labels.empty:
            st.warning("Tidak ada label yang cocok.")
        else:
            lab = st.selectbox("Label", labels.index, format_func=lambda c: f"{c}  ({labels[c]} emiten)")
            sub = hit[hit["label_id"] == lab]
            st.caption("Excel IDX punya beberapa kolom (periode berjalan, pembanding). Pilih kolom yang Anda butuhkan.")
            kol = st.selectbox("Kolom", sub["kolom"].value_counts().index)
            sub = sub[sub["kolom"] == kol].drop_duplicates(["kode", "tahun", "periode"])
            wide = sub.pivot(index="kode", columns="label", values="nilai")
            st.dataframe(wide.style.format("{:,.0f}", na_rep="–"), width="stretch")
            st.download_button("⬇️ Unduh (CSV)", wide.to_csv(), "excel_akun.csv")

# ------------------------------------------------------------------ 5. panel
with tab5:
    if fx.empty:
        st.info("Butuh data XBRL.")
    else:
        st.markdown("Pilih variabel → dapatkan **panel data** (emiten × periode) siap untuk Stata/R/EViews/Excel.")
        f = filt(fx)
        end = f["tahun"].astype(str) + "-" + f["periode"].map({"tw1": "03", "tw2": "06", "tw3": "09", "audit": "12"})
        cur = f[f["akhir"].str[:7] == end].drop_duplicates(["kode", "tahun", "periode", "konsep"])
        pop = cur.groupby("konsep")["kode"].nunique().sort_values(ascending=False)
        default = [c for c in ["Assets", "Liabilities", "Equity", "ProfitLoss"] if c in pop.index]
        sel = st.multiselect("Variabel (konsep XBRL, diurutkan dari yang paling banyak tersedia)", pop.index,
                             default=default, format_func=lambda c: f"{c} ({pop[c]})")
        fy = st.toggle("Hanya tahunan (FY)", value=True, key="fy5")
        if sel:
            p = cur[cur["konsep"].isin(sel)]
            if fy:
                p = p[p["periode"] == "audit"]
            panel = p.pivot_table(index=["kode", "kelompok", "tahun", "periode"], columns="konsep",
                                  values="nilai", aggfunc="first").reset_index()
            st.dataframe(panel, hide_index=True, width="stretch")
            st.caption(f"{len(panel)} observasi · {panel['kode'].nunique()} emiten")
            buf = io.BytesIO()
            panel.to_excel(buf, index=False)
            d1, d2 = st.columns(2)
            d1.download_button("⬇️ CSV", panel.to_csv(index=False), "panel.csv")
            d2.download_button("⬇️ Excel", buf.getvalue(), "panel.xlsx")
