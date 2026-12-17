
import streamlit as st
import pandas as pd
import re
from pathlib import Path
from io import BytesIO

# =====================================================
# 1. KONFIGURASI
# =====================================================
st.set_page_config(
    page_title="Event Dashboard Cabang",
    page_icon="🏪",
    layout="wide"
)

# =====================================================
# 2. KONSTANTA JADWAL
# =====================================================
J_KDTK = "KDTK\n(Wajib Isi)"
J_TOKO = "NAMA TOKO\n(Rumus)"
J_AS = "AS\n(Rumus)"
J_AM = "AM\n(Rumus)"
J_TANGGAL = "TGL EVENT\n(Wajib Isi)"
J_HARI = "HARI\n(Rumus)"
J_PIC = "PIC EVENT\n(Wajib Isi)"
J_TARGET = "Target"

JADWAL_WAJIB = [
    J_KDTK, J_TOKO, J_AS, J_AM, J_TANGGAL, J_HARI
]

# =====================================================
# 3. FUNGSI UMUM
# =====================================================
def norm(value):
    value = str(value).replace("\ufeff", "").replace('"', "")
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def rupiah(value):
    try:
        return f"Rp {float(value):,.0f}".replace(",", ".")
    except (ValueError, TypeError):
        return "-"


def angka(series):
    return pd.to_numeric(
        series.astype(str)
        .str.replace(".", "", regex=False)
        .str.replace(",", "", regex=False),
        errors="coerce"
    )


def cari_baris_header(raw, kata_kunci, batas=50):
    for i in range(min(batas, len(raw))):
        isi = [norm(x) for x in raw.iloc[i].fillna("").tolist()]
        if all(any(k in x for x in isi) for k in kata_kunci):
            return i
    return None


def bersihkan_dataframe(df):
    df = df.copy()

    # Bersihkan isi berdasarkan posisi agar aman dari header duplikat
    for i in range(df.shape[1]):
        df.iloc[:, i] = (
            df.iloc[:, i]
            .fillna("")
            .astype(str)
            .str.strip()
        )

    # Nama kolom harus unik
    names = []
    counts = {}

    for col in df.columns:
        name = str(col).strip()
        if name in counts:
            counts[name] += 1
            name = f"{name}_{counts[name]}"
        else:
            counts[name] = 0
        names.append(name)

    df.columns = names
    return df.reset_index(drop=True)


# =====================================================
# 4. PEMROSESAN JADWAL EVENT
# =====================================================
J_MAP = {
    "KDTKWAJIBISI": J_KDTK,
    "NAMATOKORUMUS": J_TOKO,
    "ASRUMUS": J_AS,
    "AMRUMUS": J_AM,
    "TGLEVENTWAJIBISI": J_TANGGAL,
    "HARIRUMUS": J_HARI,
    "PICEVENTWAJIBISI": J_PIC,
    "TARGET": J_TARGET
}


def proses_jadwal(raw):
    header_idx = cari_baris_header(raw, ["KDTK", "WAJIBISI"])

    if header_idx is None:
        raise ValueError("Header KDTK tidak ditemukan pada file jadwal.")

    header = raw.iloc[header_idx].fillna("").astype(str).tolist()
    data = raw.iloc[header_idx + 1:].copy()
    data.columns = header

    names = []
    for col in data.columns:
        key = norm(col)
        names.append(J_MAP.get(key, str(col).strip()))

    data.columns = names
    data = bersihkan_dataframe(data)

    missing = [c for c in JADWAL_WAJIB if c not in data.columns]
    if missing:
        raise ValueError("Kolom jadwal belum lengkap: " + ", ".join(missing))

    data = data[data[J_KDTK].str.strip() != ""].reset_index(drop=True)

    if data.empty:
        raise ValueError("Tidak ada data jadwal yang dapat dibaca.")

    return data


def baca_jadwal(file):
    name = file.name.lower()
    content = file.getvalue()

    if name.endswith((".xlsx", ".xls")):
        raw = pd.read_excel(
            BytesIO(content), header=None, dtype=str
        )
        return proses_jadwal(raw)

    if name.endswith(".csv"):
        best = None
        best_score = -1

        for enc in ["utf-8-sig", "cp1252", "latin1"]:
            for sep in [";", "\t", ",", "|"]:
                try:
                    raw = pd.read_csv(
                        BytesIO(content),
                        sep=sep,
                        header=None,
                        dtype=str,
                        encoding=enc,
                        engine="python",
                        on_bad_lines="skip"
                    )
                    idx = cari_baris_header(raw, ["KDTK", "WAJIBISI"])
                    if idx is not None and raw.shape[1] > best_score:
                        best = raw
                        best_score = raw.shape[1]
                except Exception:
                    pass

        if best is None:
            raise ValueError("Format CSV jadwal tidak dikenali.")

        return proses_jadwal(best)

    raise ValueError("Gunakan file XLSX, XLS, atau CSV.")


# =====================================================
# 5. PEMROSESAN DATABASE PERFORMANCE
# =====================================================
def cari_kolom(df, pilihan):
    lookup = {norm(c): c for c in df.columns}
    for p in pilihan:
        if norm(p) in lookup:
            return lookup[norm(p)]
    return None


def baca_performance(file):
    if not file.name.lower().endswith((".xlsx", ".xls")):
        raise ValueError("Database Performance harus berupa Excel.")

    excel = pd.ExcelFile(BytesIO(file.getvalue()))

    wajib_sheet = ["Detail", "Resume", "Sales", "Resume Teks", "Struktur Area"]
    missing_sheets = [s for s in wajib_sheet if s not in excel.sheet_names]

    if missing_sheets:
        raise ValueError(
            "Sheet tidak ditemukan: " + ", ".join(missing_sheets)
        )

    # -----------------------------
    # SHEET DETAIL
    # -----------------------------
    raw_detail = pd.read_excel(
        excel, sheet_name="Detail", header=None, dtype=str
    )

    idx_detail = cari_baris_header(raw_detail, ["KDTK", "NAMATOKO"])
    if idx_detail is None:
        raise ValueError("Header Kdtk dan Nama Toko tidak ditemukan di sheet Detail.")

    detail = raw_detail.iloc[idx_detail + 1:].copy()
    detail.columns = raw_detail.iloc[idx_detail].fillna("").astype(str).tolist()

    # Pada file contoh, kolom pertama kosong di header dan berisi kode tambahan.
    # Kolom Kdtk yang sebenarnya adalah kolom bernama Kdtk.
    detail = bersihkan_dataframe(detail)

    # Standarisasi nama kolom Detail
    detail_names = []
    for c in detail.columns:
        key = norm(c)
        aliases = {
            "KDTK": "KDTK",
            "NAMATOKO": "Nama Toko",
            "TGLEVENT": "Tgl Event",
            "AS": "AS",
            "AM": "AM",
            "PIC": "PIC",
            "SPDBERJALAN": "Spd Berjalan",
            "SPDNORMAL": "Spd Normal",
            "MARGINNORMAL": "Margin Normal",
            "MARGIN": "Margin Normal",
            "TARGETEVENT": "Target Event",
            "SALESEVENT": "Sales Event",
            "MARGINEVENT": "Margin Event",
            "ACH": "Ach%",
            "ACH": "Ach%",
            "FINALRANK": "Final Rank",
            "KETERANGAN": "Keterangan",
            "KATEGORI": "Kategori",
            "KEGIATAN": "Kegiatan"
        }
        detail_names.append(aliases.get(key, c))
    detail.columns = detail_names

    # Hilangkan baris tanpa KDTK
    if "KDTK" not in detail.columns:
        raise ValueError("Kolom Kdtk tidak ditemukan pada sheet Detail.")

    detail["KDTK"] = detail["KDTK"].astype(str).str.strip()
    detail = detail[detail["KDTK"] != ""].reset_index(drop=True)

    # -----------------------------
    # SHEET RESUME
    # -----------------------------
    raw_resume = pd.read_excel(
        excel, sheet_name="Resume", header=None, dtype=str
    )

    idx_resume = cari_baris_header(raw_resume, ["AS", "AM", "TOTALSALES"])
    if idx_resume is None:
        raise ValueError("Header AS, AM, Total Sales tidak ditemukan di Resume.")

    resume = raw_resume.iloc[idx_resume + 1:].copy()
    resume.columns = raw_resume.iloc[idx_resume].fillna("").astype(str).tolist()
    resume = bersihkan_dataframe(resume)

    # -----------------------------
    # SHEET SALES
    # -----------------------------
    sales = pd.read_excel(
        excel, sheet_name="Sales", header=0, dtype=str
    )
    sales = bersihkan_dataframe(sales)

    # -----------------------------
    # SHEET STRUKTUR AREA
    # -----------------------------
    struktur = pd.read_excel(
        excel, sheet_name="Struktur Area", header=0, dtype=str
    )
    struktur = bersihkan_dataframe(struktur)

    # -----------------------------
    # SHEET RESUME TEKS
    # -----------------------------
    resume_teks = pd.read_excel(
        excel, sheet_name="Resume Teks", header=None, dtype=str
    )

    return {
        "detail": detail,
        "resume": resume,
        "sales": sales,
        "struktur": struktur,
        "resume_teks": resume_teks,
        "nama_file": file.name,
        "sheets": excel.sheet_names
    }


# =====================================================
# 6. FUNGSI TAMPILAN PERFORMANCE
# =====================================================
def tampilkan_detail_performance(data):
    kolom_prioritas = [
        "KDTK", "Nama Toko", "Tgl Event", "AS", "AM", "PIC",
        "Spd Berjalan", "Spd Normal", "Target Event",
        "Sales Event", "Margin Event", "Ach%", "Growth Spd",
        "Growth Mrg", "Final Rank", "Keterangan", "Kategori", "Kegiatan"
    ]

    kolom = [c for c in kolom_prioritas if c in data.columns]

    if not kolom:
        st.dataframe(data, use_container_width=True, hide_index=True)
    else:
        st.dataframe(data[kolom], use_container_width=True, hide_index=True)


def tampilkan_kartu_performance(data):
    c1, c2, c3, c4 = st.columns(4)

    with c1:
        st.metric("Jumlah Event", len(data))

    if "Sales Event" in data.columns:
        with c2:
            st.metric(
                "Total Sales Event",
                rupiah(angka(data["Sales Event"]).sum())
            )

    if "Target Event" in data.columns:
        with c3:
            st.metric(
                "Total Target",
                rupiah(angka(data["Target Event"]).sum())
            )

    if "Keterangan" in data.columns:
        with c4:
            ach = (data["Keterangan"].astype(str).str.upper() == "ACH").sum()
            st.metric("Keterangan ACH", int(ach))


def cari_data_performance(data, kolom, nilai):
    if kolom not in data.columns:
        return data.iloc[0:0]

    return data[
        data[kolom].astype(str).str.strip().str.upper()
        == str(nilai).strip().upper()
    ]


# =====================================================
# 7. SIDEBAR - DUA MENU UTAMA
# =====================================================
st.sidebar.title("🏪 Event Dashboard")

bagian = st.sidebar.radio(
    "Pilih Dashboard",
    [
        "1. 📅 Jadwal Event Cabang",
        "2. 📊 Performance Event Cabang"
    ],
    key="bagian_dashboard"
)

if bagian == "1. 📅 Jadwal Event Cabang":
    submenu = st.sidebar.radio(
        "Menu Jadwal Event",
        [
            "📤 Upload Data",
            "🔎 Cari KDTK",
            "👤 Cari AM",
            "🧑‍💼 Cari AS",
            "📅 Cari Tanggal"
        ],
        key="submenu_jadwal"
    )
else:
    submenu = st.sidebar.radio(
        "Menu Performance Event",
        [
            "📤 Upload Data",
            "🔎 Cari KDTK",
            "👤 Cari AM",
            "🧑‍💼 Cari AS",
            "📅 Cari Tanggal",
            "🌐 Rekap All"
        ],
        key="submenu_performance"
    )


# =====================================================
# 8. DASHBOARD JADWAL - UPLOAD
# =====================================================
if bagian == "1. 📅 Jadwal Event Cabang":

    if submenu == "📤 Upload Data":
        st.title("📤 Upload Jadwal Event Cabang")

        st.write(
            "Upload file jadwal event terbaru. "
            "Data jadwal disimpan terpisah dari database performance."
        )

        upload = st.file_uploader(
            "Pilih file Excel atau CSV jadwal event",
            type=["xlsx", "xls", "csv"],
            key="upload_jadwal_file"
        )

        if upload and st.button(
            "🚀 Proses Jadwal Event",
            type="primary"
        ):
            try:
                with st.spinner("Memproses jadwal event..."):
                    jadwal_baru = baca_jadwal(upload)

                st.session_state["jadwal_df"] = jadwal_baru
                st.session_state["jadwal_filename"] = upload.name

                st.success("Jadwal event berhasil diproses!")

                st.metric("Total Data Jadwal", len(jadwal_baru))
                st.dataframe(
                    jadwal_baru.head(15),
                    use_container_width=True,
                    hide_index=True
                )

            except Exception as e:
                st.error(f"Gagal memproses jadwal: {e}")

        if "jadwal_df" in st.session_state:
            st.info(
                f"Data jadwal aktif: {st.session_state['jadwal_filename']} "
                f"({len(st.session_state['jadwal_df'])} baris)"
            )

    else:
        if "jadwal_df" not in st.session_state:
            st.warning("Silakan upload data terlebih dahulu melalui menu Upload Data.")
            st.stop()

        df = st.session_state["jadwal_df"]

        st.title("📅 Jadwal Event Cabang")
        st.caption("Sumber data: " + st.session_state["jadwal_filename"])

        if submenu == "🔎 Cari KDTK":
            st.subheader("Cari Jadwal Berdasarkan KDTK")
            value = st.text_input("Masukkan KDTK", placeholder="Contoh: TBGF")

            if value:
                hasil = cari_data_performance(df, J_KDTK, value)

                if hasil.empty:
                    st.error("KDTK tidak ditemukan.")
                else:
                    row = hasil.iloc[0]
                    a, b, c, d = st.columns(4)
                    a.metric("KDTK", row[J_KDTK])
                    b.metric("AS", row[J_AS])
                    c.metric("AM", row[J_AM])
                    d.metric("Jumlah Jadwal", len(hasil))

                    st.info("🏪 " + row[J_TOKO])

                    cols = [J_TANGGAL, J_HARI]
                    if J_PIC in hasil.columns:
                        cols.append(J_PIC)
                    if J_TARGET in hasil.columns:
                        cols.append(J_TARGET)

                    st.dataframe(hasil[cols], use_container_width=True, hide_index=True)

        elif submenu == "👤 Cari AM":
            st.subheader("Cari Jadwal Berdasarkan AM")
            value = st.text_input("Masukkan Kode AM", placeholder="Contoh: MYA")

            if value:
                hasil = cari_data_performance(df, J_AM, value)
                if hasil.empty:
                    st.error("AM tidak ditemukan.")
                else:
                    st.success(f"Ditemukan {len(hasil)} jadwal.")
                    cols = [J_KDTK, J_TOKO, J_AS, J_TANGGAL, J_HARI]
                    if J_PIC in hasil.columns:
                        cols.append(J_PIC)
                    if J_TARGET in hasil.columns:
                        cols.append(J_TARGET)
                    st.dataframe(hasil[cols], use_container_width=True, hide_index=True)

        elif submenu == "🧑‍💼 Cari AS":
            st.subheader("Cari Jadwal Berdasarkan AS")
            value = st.text_input("Masukkan Kode AS", placeholder="Contoh: MSI")

            if value:
                hasil = cari_data_performance(df, J_AS, value)
                if hasil.empty:
                    st.error("AS tidak ditemukan.")
                else:
                    st.success(f"Ditemukan {len(hasil)} jadwal.")
                    cols = [J_KDTK, J_TOKO, J_AM, J_TANGGAL, J_HARI]
                    if J_PIC in hasil.columns:
                        cols.append(J_PIC)
                    if J_TARGET in hasil.columns:
                        cols.append(J_TARGET)
                    st.dataframe(hasil[cols], use_container_width=True, hide_index=True)

        elif submenu == "📅 Cari Tanggal":
            st.subheader("Cari Jadwal Berdasarkan Tanggal")
            value = st.text_input("Masukkan Tanggal", placeholder="Contoh: 7")

            if value:
                hasil = cari_data_performance(df, J_TANGGAL, value)
                if hasil.empty:
                    st.error("Tidak ada jadwal pada tanggal tersebut.")
                else:
                    st.success(f"Ditemukan {len(hasil)} jadwal.")
                    cols = [J_KDTK, J_TOKO, J_AS, J_AM, J_TANGGAL, J_HARI]
                    if J_PIC in hasil.columns:
                        cols.append(J_PIC)
                    if J_TARGET in hasil.columns:
                        cols.append(J_TARGET)
                    st.dataframe(hasil[cols], use_container_width=True, hide_index=True)


# =====================================================
# 9. DASHBOARD PERFORMANCE - UPLOAD
# =====================================================
else:

    if submenu == "📤 Upload Data":
        st.title("📤 Upload Performance Event Cabang")

        st.write(
            "Upload database performance bulanan. "
            "File Excel harus memiliki lima sheet: "
            "Detail, Resume, Sales, Resume Teks, dan Struktur Area."
        )

        upload = st.file_uploader(
            "Pilih Database Performance Excel",
            type=["xlsx", "xls"],
            key="upload_performance_file"
        )

        if upload and st.button(
            "🚀 Proses Database Performance",
            type="primary"
        ):
            try:
                with st.spinner("Memproses lima sheet database..."):
                    perf_baru = baca_performance(upload)

                st.session_state["performance_data"] = perf_baru

                st.success("Database Performance berhasil diproses!")

                st.metric(
                    "Total Data Toko",
                    len(perf_baru["detail"])
                )

                st.write("File aktif:", perf_baru["nama_file"])
                st.write("Sheet berhasil dibaca:", ", ".join(perf_baru["sheets"]))

                st.subheader("Preview Detail Performance")
                tampilkan_detail_performance(perf_baru["detail"].head(10))

                st.subheader("Preview Resume AS/AM")
                st.dataframe(
                    perf_baru["resume"].head(10),
                    use_container_width=True,
                    hide_index=True
                )

            except Exception as e:
                st.error(f"Gagal memproses database performance: {e}")

        if "performance_data" in st.session_state:
            st.info(
                "Database aktif: "
                + st.session_state["performance_data"]["nama_file"]
            )

    else:

        if "performance_data" not in st.session_state:
            st.warning(
                "Silakan upload database Performance terlebih dahulu."
            )
            st.stop()

        perf = st.session_state["performance_data"]

        detail = perf["detail"]
        resume = perf["resume"]
        sales = perf["sales"]
        struktur = perf["struktur"]

        st.title("📊 Performance Event Cabang")
        st.caption("Sumber database: " + perf["nama_file"])

        # Cari nama kolom secara fleksibel
        d_kdtk = cari_kolom(detail, ["KDTK"])
        d_toko = cari_kolom(detail, ["Nama Toko"])
        d_tanggal = cari_kolom(detail, ["Tgl Event"])
        d_as = cari_kolom(detail, ["AS"])
        d_am = cari_kolom(detail, ["AM"])

        r_as = cari_kolom(resume, ["AS"])
        r_am = cari_kolom(resume, ["AM"])

        # -------------------------------------------------
        # PERFORMANCE: CARI KDTK
        # -------------------------------------------------
        if submenu == "🔎 Cari KDTK":
            st.subheader("Cari Performance Berdasarkan KDTK")

            value = st.text_input("Masukkan KDTK", placeholder="Contoh: TAR9")

            if value:
                hasil = cari_data_performance(detail, d_kdtk, value)

                if hasil.empty:
                    st.error("KDTK tidak ditemukan.")
                else:
                    row = hasil.iloc[0]

                    a, b, c, d = st.columns(4)
                    a.metric("KDTK", row[d_kdtk])
                    b.metric("AS", row[d_as] if d_as else "-")
                    c.metric("AM", row[d_am] if d_am else "-")
                    d.metric("Tanggal Event", row[d_tanggal] if d_tanggal else "-")

                    if d_toko:
                        st.info("🏪 " + row[d_toko])

                    tampilkan_kartu_performance(hasil)
                    tampilkan_detail_performance(hasil)

                    # Data penjualan toko dari sheet Sales
                    s_kdtk = cari_kolom(sales, ["shop"])
                    if s_kdtk:
                        sales_toko = cari_data_performance(sales, s_kdtk, value)
                        if not sales_toko.empty:
                            st.subheader("Riwayat Sales Harian")
                            st.dataframe(
                                sales_toko,
                                use_container_width=True,
                                hide_index=True
                            )

        # -------------------------------------------------
        # PERFORMANCE: CARI AM
        # -------------------------------------------------
        elif submenu == "👤 Cari AM":
            st.subheader("Performance Berdasarkan AM")

            value = st.text_input("Masukkan Kode AM", placeholder="Contoh: MYA")

            if value:
                hasil = cari_data_performance(detail, d_am, value)

                if hasil.empty:
                    st.error("AM tidak ditemukan.")
                else:
                    st.success(f"Ditemukan {len(hasil)} event.")
                    tampilkan_kartu_performance(hasil)
                    tampilkan_detail_performance(hasil)

                    if r_am:
                        resume_hasil = cari_data_performance(resume, r_am, value)
                        if not resume_hasil.empty:
                            st.subheader("Evaluasi dan Ranking AM")
                            st.dataframe(
                                resume_hasil,
                                use_container_width=True,
                                hide_index=True
                            )

        # -------------------------------------------------
        # PERFORMANCE: CARI AS
        # -------------------------------------------------
        elif submenu == "🧑‍💼 Cari AS":
            st.subheader("Performance Berdasarkan AS")

            value = st.text_input("Masukkan Kode AS", placeholder="Contoh: MDN")

            if value:
                hasil = cari_data_performance(detail, d_as, value)

                if hasil.empty:
                    st.error("AS tidak ditemukan.")
                else:
                    st.success(f"Ditemukan {len(hasil)} event.")
                    tampilkan_kartu_performance(hasil)
                    tampilkan_detail_performance(hasil)

                    if r_as:
                        resume_hasil = cari_data_performance(resume, r_as, value)
                        if not resume_hasil.empty:
                            st.subheader("Evaluasi dan Ranking AS")
                            st.dataframe(
                                resume_hasil,
                                use_container_width=True,
                                hide_index=True
                            )

        # -------------------------------------------------
        # PERFORMANCE: CARI TANGGAL
        # -------------------------------------------------
        elif submenu == "📅 Cari Tanggal":
            st.subheader("Performance Berdasarkan Tanggal")

            value = st.text_input(
                "Masukkan Tanggal Event",
                placeholder="Contoh: 1"
            )

            if value:
                hasil = cari_data_performance(detail, d_tanggal, value)

                if hasil.empty:
                    st.error("Tidak ada event pada tanggal tersebut.")
                else:
                    st.success(f"Ditemukan {len(hasil)} event.")
                    tampilkan_kartu_performance(hasil)
                    tampilkan_detail_performance(hasil)

        # -------------------------------------------------
        # PERFORMANCE: REKAP ALL
        # -------------------------------------------------
        elif submenu == "🌐 Rekap All":
            st.subheader("🌐 Rekap Keseluruhan Performance Event Cabang")

            tampilkan_kartu_performance(detail)

            st.divider()

            # Rekap berdasarkan kategori kegiatan
            kategori_col = cari_kolom(detail, ["Kategori"])
            if kategori_col:
                st.subheader("Rekap Berdasarkan Kategori Event")
                rekap_kategori = (
                    detail.groupby(kategori_col)
                    .size()
                    .reset_index(name="Jumlah Event")
                    .sort_values("Jumlah Event", ascending=False)
                )
                st.dataframe(
                    rekap_kategori,
                    use_container_width=True,
                    hide_index=True
                )

            # Ranking AS dan AM
            st.subheader("Ranking Performance AS dan AM")

            if r_as and r_am:
                rank_col = cari_kolom(resume, ["Rank Final"])
                if rank_col:
                    resume_rank = resume.copy()
                    resume_rank[rank_col] = pd.to_numeric(
                        resume_rank[rank_col],
                        errors="coerce"
                    )
                    resume_rank = resume_rank.sort_values(
                        rank_col,
                        ascending=True
                    )

                st.dataframe(
                    resume_rank,
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.info("Kolom AS/AM atau Rank Final tidak ditemukan pada Resume.")

            # Rekap semua toko
            st.subheader("Detail Seluruh Toko")
            tampilkan_detail_performance(detail)

            # Sales harian
            st.subheader("Data Sales Harian")
            st.caption(
                "Data dari sheet Sales. Untuk menjaga tampilan tetap ringan, "
                "hanya 500 baris pertama ditampilkan."
            )
            st.dataframe(
                sales.head(500),
                use_container_width=True,
                hide_index=True
            )

            # Struktur area
            st.subheader("Struktur Area")
            st.dataframe(
                struktur,
                use_container_width=True,
                hide_index=True
            )

            # Resume teks
            st.subheader("Resume Teks")
            teks = perf["resume_teks"]
            for _, row in teks.iterrows():
                isi = " ".join(
                    str(x) for x in row.tolist()
                    if pd.notna(x) and str(x).strip()
                )
                if isi:
                    st.write(isi)
