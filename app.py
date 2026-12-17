import streamlit as st
import pandas as pd
import re
from io import BytesIO

# =========================================================
# 1. KONFIGURASI & TEMA
# =========================================================
st.set_page_config(
    page_title="Event Dashboard Cabang",
    page_icon="🏪",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    .block-container {padding-top: 1.4rem; padding-bottom: 2rem;}
    [data-testid="stMetric"] {
        background: #202833;
        border: 1px solid #344153;
        padding: 14px 16px;
        border-radius: 12px;
    }
    [data-testid="stMetricLabel"] {color: #B8C5D6;}
    [data-testid="stMetricValue"] {font-size: 1.55rem;}
    div[data-testid="stDataFrame"] {
        border: 1px solid #344153;
        border-radius: 10px;
        overflow: hidden;
    }
    .section-note {color: #9CA3AF; font-size: .88rem;}
    .dashboard-title {font-size: 1.65rem; font-weight: 700; margin-bottom: .15rem;}
</style>
""", unsafe_allow_html=True)

# =========================================================
# 2. KONSTANTA
# =========================================================
J_KDTK = "KDTK\n(Wajib Isi)"
J_TOKO = "NAMA TOKO\n(Rumus)"
J_AS = "AS\n(Rumus)"
J_AM = "AM\n(Rumus)"
J_TANGGAL = "TGL EVENT\n(Wajib Isi)"
J_HARI = "HARI\n(Rumus)"
J_PIC = "PIC EVENT\n(Wajib Isi)"
J_TARGET = "Target"

JADWAL_WAJIB = [J_KDTK, J_TOKO, J_AS, J_AM, J_TANGGAL, J_HARI]

# =========================================================
# 3. UTILITAS UMUM
# =========================================================
def norm(value):
    return re.sub(r"[^A-Z0-9]", "", str(value).replace("\ufeff", "").upper())

def clean_text(value):
    if pd.isna(value):
        return ""
    return str(value).strip()

def to_number(values):
    """Konversi angka Excel/teks ke numerik; aman untuk Series maupun satu nilai."""
    is_scalar = not isinstance(values, (pd.Series, pd.Index, list, tuple))
    s = pd.Series([values]) if is_scalar else pd.Series(values).copy()
    s = s.astype(str).str.strip()
    s = s.str.replace("Rp", "", regex=False).str.replace("%", "", regex=False)
    s = s.str.replace(" ", "", regex=False)

    # Format Indonesia: 1.234,56 -> 1234.56
    both = s.str.contains(",", na=False) & s.str.contains(r"\.", na=False)
    s.loc[both] = (
        s.loc[both].str.replace(".", "", regex=False)
        .str.replace(",", ".", regex=False)
    )

    # Format desimal koma: 12,5 -> 12.5
    comma_only = s.str.contains(",", na=False) & ~s.str.contains(r"\.", na=False)
    s.loc[comma_only] = s.loc[comma_only].str.replace(",", ".", regex=False)

    result = pd.to_numeric(s, errors="coerce")
    return result.iloc[0] if is_scalar else result

def fmt_rp(value):
    if pd.isna(value):
        return "-"
    return "Rp " + f"{value:,.0f}".replace(",", ".")

def fmt_num(value):
    if pd.isna(value):
        return "-"
    return f"{value:,.0f}".replace(",", ".")

def fmt_pct(value, decimal_input=False):
    if pd.isna(value):
        return "-"
    number = float(value) * 100 if decimal_input else float(value)
    return f"{number:,.1f}%".replace(",", "X").replace(".", ",").replace("X", ".")

def metric_row(items):
    cols = st.columns(len(items))
    for col, (label, value, help_text) in zip(cols, items):
        with col:
            st.metric(label, value, help=help_text)

def show_table(df, columns=None, height=420):
    if df is None or df.empty:
        st.info("Belum ada data untuk ditampilkan.")
        return
    view = df.copy()
    if columns:
        columns = [c for c in columns if c in view.columns]
        view = view[columns]
    st.dataframe(view, use_container_width=True, hide_index=True, height=height)

def find_col(df, candidates):
    lookup = {norm(c): c for c in df.columns}
    for candidate in candidates:
        key = norm(candidate)
        if key in lookup:
            return lookup[key]
    return None

def search_exact(df, col, value):
    if not col or col not in df.columns:
        return df.iloc[0:0]
    return df[df[col].astype(str).str.strip().str.upper() == str(value).strip().upper()]


def schedule_display(data):
    """Tampilkan data jadwal lengkap seperti format pencarian awal."""
    columns = [
        J_KDTK, J_TOKO, J_AS, J_AM,
        J_TANGGAL, J_HARI, J_PIC, J_TARGET
    ]
    view = data.copy()

    # Jaga konsistensi tampilan jika suatu file tidak memiliki PIC/Target.
    for col in columns:
        if col not in view.columns:
            view[col] = "-"

    view = view[columns].copy()
    view[J_TARGET] = view[J_TARGET].apply(
        lambda x: fmt_num(to_number(x))
        if str(x).strip() not in ["", "-", "nan", "None"]
        and pd.notna(to_number(x))
        else "-"
    )

    height = min(620, max(125, 38 * (len(view) + 1) + 8))
    st.dataframe(
        view,
        use_container_width=True,
        hide_index=True,
        height=height
    )

# =========================================================
# 4. PEMROSESAN JADWAL
# =========================================================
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

def cari_header(raw, required_tokens, limit=60):
    for i in range(min(limit, len(raw))):
        cells = [norm(x) for x in raw.iloc[i].fillna("").tolist()]
        if all(any(token in cell for cell in cells) for token in required_tokens):
            return i
    return None

def unique_columns(columns):
    counts, result = {}, []
    for col in columns:
        name = str(col).replace("\ufeff", "").strip()
        if name in counts:
            counts[name] += 1
            name = f"{name}_{counts[name]}"
        else:
            counts[name] = 0
        result.append(name)
    return result

def clean_frame(df):
    df = df.copy()
    for i in range(df.shape[1]):
        df.iloc[:, i] = df.iloc[:, i].fillna("").astype(str).str.strip()
    df.columns = unique_columns(df.columns)
    return df.reset_index(drop=True)

def process_schedule_raw(raw):
    """
    Pemrosesan Jadwal memakai pola coding lama:
    - Header utama berada pada baris Excel ke-3 (index 2).
    - Data dimulai dari baris Excel ke-5 (index 4).
    - Hanya kolom jadwal yang diperlukan yang dipakai, termasuk Target.
    """
    # Utamakan posisi header/data seperti coding jadwal lama.
    header_idx = 2
    data_start = 4

    if len(raw) <= header_idx:
        raise ValueError("File jadwal tidak memiliki baris header yang diharapkan.")

    header_values = raw.iloc[header_idx].fillna("").astype(str).tolist()
    header_keys = [norm(x) for x in header_values]

    # Jika format file berubah, cari baris header secara otomatis.
    if not any("KDTK" in x and "WAJIBISI" in x for x in header_keys):
        found = cari_header(raw, ["KDTK", "WAJIBISI"])
        if found is None:
            raise ValueError("Header KDTK (Wajib Isi) tidak ditemukan.")
        header_idx = found
        data_start = found + 2
        header_values = raw.iloc[header_idx].fillna("").astype(str).tolist()
        header_keys = [norm(x) for x in header_values]

    # Bentuk nama kolom dari header lama, kemudian petakan hanya field jadwal.
    mapped = []
    for original, key in zip(header_values, header_keys):
        if key.startswith("TARGET"):
            mapped.append(J_TARGET)
        elif key in J_MAP:
            mapped.append(J_MAP[key])
        else:
            mapped.append(str(original).replace("\ufeff", "").strip())

    data = raw.iloc[data_start:].copy()
    data.columns = unique_columns(mapped)
    data = clean_frame(data)

    # Pilih kolom secara eksplisit seperti coding jadwal lama.
    # Target dicari berdasarkan nama kolom yang diawali kata TARGET.
    target_candidates = [
        c for c in data.columns
        if norm(c).startswith("TARGET")
    ]
    if J_TARGET not in data.columns and target_candidates:
        data = data.rename(columns={target_candidates[0]: J_TARGET})

    # Bersihkan nilai KDTK dan buang baris kosong.
    if J_KDTK not in data.columns:
        raise ValueError("Kolom KDTK tidak ditemukan pada baris header ke-3.")

    data[J_KDTK] = data[J_KDTK].fillna("").astype(str).str.strip()
    data = data[data[J_KDTK] != ""].copy()

    # Pastikan semua field utama tersedia; PIC dan Target tetap disertakan
    # meskipun kosong agar layout tabel selalu konsisten.
    for col in [J_TOKO, J_AS, J_AM, J_TANGGAL, J_HARI, J_PIC, J_TARGET]:
        if col not in data.columns:
            data[col] = ""

    # Ambil hanya kolom jadwal yang digunakan dashboard.
    schedule_columns = [
        J_KDTK, J_TOKO, J_AS, J_AM,
        J_TANGGAL, J_HARI, J_PIC, J_TARGET
    ]
    data = data[schedule_columns].reset_index(drop=True)

    if data.empty:
        raise ValueError("Tidak ada baris data jadwal yang dapat dibaca.")

    return data


def read_schedule(upload):
    content = upload.getvalue()
    name = upload.name.lower()

    if name.endswith((".xlsx", ".xls")):
        raw = pd.read_excel(
            BytesIO(content),
            header=None,
            dtype=str
        )
        return process_schedule_raw(raw)

    if name.endswith(".csv"):
        # Coding lama membaca CSV dengan delimiter titik koma.
        # Tetap sediakan fallback delimiter jika file bulan berikutnya berbeda.
        candidates = []
        for encoding in ["cp1252", "utf-8-sig", "latin1"]:
            for sep in [";", "\t", ","]:
                try:
                    raw = pd.read_csv(
                        BytesIO(content),
                        sep=sep,
                        header=None,
                        dtype=str,
                        encoding=encoding,
                        engine="python",
                        on_bad_lines="skip"
                    )
                    header_row = raw.iloc[2].fillna("").astype(str).tolist() if len(raw) > 2 else []
                    keys = [norm(x) for x in header_row]
                    if any("KDTK" in x and "WAJIBISI" in x for x in keys):
                        candidates.append(raw)
                except Exception:
                    continue

        if not candidates:
            raise ValueError(
                "Format CSV tidak cocok dengan format jadwal lama. "
                "Pastikan header KDTK berada pada baris ke-3."
            )

        # Pilih hasil parse dengan kolom terbanyak; biasanya delimiter ;.
        raw = max(candidates, key=lambda x: x.shape[1])
        return process_schedule_raw(raw)

    raise ValueError("Gunakan file XLSX, XLS, atau CSV.")

# =========================================================
# 5. PEMROSESAN DATABASE PERFORMANCE
# =========================================================
DETAIL_MAP = {
    "KDTK": "KDTK", "NAMATOKO": "Nama Toko", "TGLEVENT": "Tgl Event",
    "AS": "AS", "AM": "AM", "PIC": "PIC", "SPDBERJALAN": "Spd Berjalan",
    "SPDNORMAL": "Spd Normal", "MARGINNORMAL": "Margin Normal",
    "MARGIN": "Margin Normal", "MARGINNORMAL": "Margin Normal",
    "TARGETEVENT": "Target Event", "SALESEVENT": "Sales Event",
    "MARGINEVENT": "Margin Event", "MRG": "Mrg%", "ACH": "Ach%",
    "GROWTHSPD": "Growth Spd", "GROWTHMRG": "Growth Mrg",
    "FINALRANK": "Final Rank", "AVGRANK": "Avg Rank",
    "KETERANGANGROWTH": "Keterangan Growth", "KETERANGAN": "Keterangan",
    "KATEGORI": "Kategori", "KATEGORIKEGIATAN": "Kategori Kegiatan",
    "KEGIATAN": "Kegiatan", "APC": "Apc", "DRY": "Dry",
    "PRODSUS": "Prodsus", "PERISHABLE": "Perishable",
    "TOTALPRODSUSPERISHABLE": "Total Prodsus & Perishable",
    "RPKONTRIBUSITOSP D": "Rp Kontribusi To Spd", "BIAYAEVENT": "Biaya Event",
    "RPUSULANBIAYA": "Rp Usulan Biaya"
}

def read_performance(upload):
    book = pd.ExcelFile(BytesIO(upload.getvalue()))
    required = ["Detail", "Resume", "Sales", "Resume Teks", "Struktur Area"]
    missing = [s for s in required if s not in book.sheet_names]
    if missing:
        raise ValueError("Sheet tidak ditemukan: " + ", ".join(missing))

    # Detail: header pada baris kelima di file contoh, dicari otomatis.
    raw = pd.read_excel(book, sheet_name="Detail", header=None, dtype=str)
    idx = cari_header(raw, ["KDTK", "NAMATOKO"])
    if idx is None:
        raise ValueError("Header Kdtk dan Nama Toko tidak ditemukan di Detail.")
    detail = raw.iloc[idx + 1:].copy()
    detail.columns = raw.iloc[idx].fillna("").astype(str).tolist()
    mapped = []
    for c in detail.columns:
        key = norm(c)
        mapped.append(DETAIL_MAP.get(key, str(c).strip()))
    detail.columns = unique_columns(mapped)
    detail = clean_frame(detail)
    if "KDTK" not in detail.columns:
        raise ValueError("Kolom Kdtk tidak ditemukan pada Detail.")
    detail = detail[detail["KDTK"].str.strip() != ""].reset_index(drop=True)

    # Resume: header AS dan AM dicari otomatis.
    raw_resume = pd.read_excel(book, sheet_name="Resume", header=None, dtype=str)
    idx_resume = cari_header(raw_resume, ["AS", "AM", "TOTALSALES"])
    if idx_resume is None:
        raise ValueError("Header Resume tidak ditemukan.")
    resume = raw_resume.iloc[idx_resume + 1:].copy()
    resume.columns = raw_resume.iloc[idx_resume].fillna("").astype(str).tolist()
    resume = clean_frame(resume)
    resume = resume[resume.iloc[:, 1].astype(str).str.strip() != ""].reset_index(drop=True)

    # Sales dan Struktur Area memiliki header di baris pertama.
    sales = clean_frame(pd.read_excel(book, sheet_name="Sales", header=0, dtype=str))
    struktur = clean_frame(pd.read_excel(book, sheet_name="Struktur Area", header=0, dtype=str))
    resume_teks = pd.read_excel(book, sheet_name="Resume Teks", header=None, dtype=str)

    return {
        "detail": detail, "resume": resume, "sales": sales,
        "struktur": struktur, "resume_teks": resume_teks,
        "filename": upload.name
    }

# =========================================================
# 6. FORMAT DATA PERFORMANCE
# =========================================================
RP_COLS = [
    "Spd Berjalan", "Spd Normal", "Margin Normal", "Target Event",
    "Sales Event", "Margin Event", "Rp Kontribusi To Spd",
    "Biaya Event", "Rp Usulan Biaya"
]
DECIMAL_PERCENT_COLS = ["%Margin", "Mrg%", "Ach%", "Growth Spd", "Growth Mrg"]
PERCENT_RESUME_COLS = [
    "Ach To Target \n(%)", "Growth SPD\n(%)", "Growth Margin\n(%)",
    "Kontribusi \nEvent To Sales Cabang"
]

def format_detail_table(data):
    view = data.copy()
    for col in RP_COLS:
        if col in view.columns:
            view[col] = to_number(view[col]).map(fmt_rp)
    for col in DECIMAL_PERCENT_COLS:
        if col in view.columns:
            view[col] = to_number(view[col]).map(lambda x: fmt_pct(x, True) if pd.notna(x) else "-")
    for col in ["Final Rank", "Avg Rank", "Rank Ach%", "Rank Spd", "Rank Mrg"]:
        if col in view.columns:
            view[col] = to_number(view[col]).map(fmt_num)

    # Kolom numerik lainnya dibulatkan maksimal 2 angka desimal.
    for col in view.columns:
        if col in RP_COLS or col in DECIMAL_PERCENT_COLS:
            continue
        numeric = to_number(view[col])
        if numeric.notna().any() and numeric.dropna().map(
            lambda x: float(x).is_integer()
        ).mean() < 1:
            view[col] = numeric.map(
                lambda x: f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                if pd.notna(x) else "-"
            )
    return view

def format_resume_table(data):
    view = data.copy()
    for col in view.columns:
        key = norm(col)
        if any(x in key for x in ["TOTALSALES", "TOTALMARGIN", "TOTALPRODSUS",
                                  "TOTALPERISH", "TOTALTARGET", "SPD", "MRGEVENT"]):
            if "RANK" not in key:
                # Persentase dikecualikan berdasarkan nama kolom.
                if "%" not in str(col) and "KONTRIBUSI" not in key:
                    numeric = to_number(view[col])
                    if numeric.notna().any():
                        view[col] = numeric.map(fmt_rp)
        if "RANK" in key or key in ["AVERAGERANK", "RANKFINAL"]:
            view[col] = to_number(view[col]).map(fmt_num)
    for col in PERCENT_RESUME_COLS:
        if col in view.columns:
            view[col] = to_number(view[col]).map(lambda x: fmt_pct(x) if pd.notna(x) else "-")
    return view

def performance_kpis(detail):
    count = len(detail)
    sales_col = find_col(detail, ["Sales Event"])
    target_col = find_col(detail, ["Target Event"])
    margin_col = find_col(detail, ["Margin Event"])
    ach_col = find_col(detail, ["Ach%"])
    final_rank = find_col(detail, ["Final Rank"])

    sales_total = to_number(detail[sales_col]).sum() if sales_col else 0
    target_total = to_number(detail[target_col]).sum() if target_col else 0
    margin_total = to_number(detail[margin_col]).sum() if margin_col else 0

    ach_count = 0
    if ach_col:
        ach_count = (to_number(detail[ach_col]) >= 1).sum()

    return [
        ("Total Event", fmt_num(count)),
        ("Total Sales Event", fmt_rp(sales_total)),
        ("Total Target", fmt_rp(target_total)),
        ("Total Margin Event", fmt_rp(margin_total)),
        ("Toko Achieve ≥100%", fmt_num(ach_count)),
        ("Pencapaian Toko", fmt_pct(ach_count / count * 100) if count else "0,00%")
    ]

# =========================================================
# 7. SIDEBAR
# =========================================================
st.sidebar.title("🏪 Event Dashboard")
dashboard = st.sidebar.radio(
    "Pilih Dashboard",
    ["1. Jadwal Event Cabang", "2. Performance Event Cabang"]
)

if dashboard == "1. Jadwal Event Cabang":
    submenu = st.sidebar.radio(
        "Menu Jadwal",
        ["Upload Data", "Cari KDTK", "Cari AM", "Cari AS", "Cari Tanggal"],
        key="jadwal_menu"
    )
else:
    submenu = st.sidebar.radio(
        "Menu Performance",
        ["Upload Data", "Cari KDTK", "Cari AM", "Cari AS", "Cari Tanggal", "Rekap All"],
        key="performance_menu"
    )

# =========================================================
# 8. JADWAL EVENT CABANG
# =========================================================
if dashboard == "1. Jadwal Event Cabang":
    if submenu == "Upload Data":
        st.title("📤 Upload Jadwal Event Cabang")
        st.caption("Unggah file jadwal terbaru. Data jadwal terpisah dari database performance.")
        uploaded = st.file_uploader("Pilih file Excel atau CSV", type=["xlsx", "xls", "csv"], key="jadwal_upload")
        if uploaded and st.button("Proses Jadwal", type="primary"):
            try:
                with st.spinner("Memproses file jadwal..."):
                    result = read_schedule(uploaded)
                st.session_state["jadwal_df"] = result
                st.session_state["jadwal_filename"] = uploaded.name
                st.success("Jadwal berhasil diproses.")
                metric_row([("Jumlah Jadwal", fmt_num(len(result)), None),
                            ("Jumlah Toko", fmt_num(result[J_KDTK].nunique()), None),
                            ("Jumlah AM", fmt_num(result[J_AM].nunique()), None),
                            ("Jumlah AS", fmt_num(result[J_AS].nunique()), None)])
                schedule_display(result.head(12))
            except Exception as e:
                st.error(f"Gagal memproses file: {e}")
        if "jadwal_df" in st.session_state:
            st.info(f"Data aktif: {st.session_state['jadwal_filename']}")
    else:
        if "jadwal_df" not in st.session_state:
            st.warning("Upload data jadwal terlebih dahulu melalui menu Upload Data.")
            st.stop()
        df = st.session_state["jadwal_df"]
        st.title("📅 Jadwal Event Cabang")
        st.caption(f"File aktif: {st.session_state['jadwal_filename']} • {len(df):,} baris data")
        if submenu == "Cari KDTK":
            st.subheader("🔎 Pencarian Jadwal per KDTK")
            value = st.text_input("Masukkan KDTK", placeholder="Contoh: TAR9")
            if value:
                result = search_exact(df, J_KDTK, value)
                if result.empty:
                    st.warning("KDTK tidak ditemukan.")
                else:
                    r = result.iloc[0]
                    metric_row([("KDTK", r[J_KDTK], None), ("Nama Toko", r[J_TOKO], None),
                                ("AS", r[J_AS], None), ("AM", r[J_AM], None)])
                    st.markdown("#### Detail Lengkap Jadwal Event")
                    schedule_display(result)
        elif submenu in ["Cari AM", "Cari AS"]:
            is_am = submenu == "Cari AM"
            col = J_AM if is_am else J_AS
            st.subheader("👤 Pencarian Jadwal per " + ("AM" if is_am else "AS"))
            value = st.text_input("Masukkan kode " + ("AM" if is_am else "AS"))
            if value:
                result = search_exact(df, col, value)
                if result.empty:
                    st.warning("Data tidak ditemukan.")
                else:
                    metric_row([("Jumlah Jadwal", fmt_num(len(result)), None),
                                ("Jumlah Toko", fmt_num(result[J_KDTK].nunique()), None),
                                ("Jumlah AS", fmt_num(result[J_AS].nunique()), None),
                                ("Jumlah AM", fmt_num(result[J_AM].nunique()), None)])
                    st.markdown("#### Detail Lengkap Jadwal Event")
                    schedule_display(result)
        elif submenu == "Cari Tanggal":
            st.subheader("📅 Pencarian Jadwal per Tanggal")
            value = st.text_input("Masukkan tanggal sesuai file", placeholder="Contoh: 7")
            if value:
                result = search_exact(df, J_TANGGAL, value)
                if result.empty:
                    st.warning("Tidak ada jadwal pada tanggal tersebut.")
                else:
                    metric_row([("Jumlah Event", fmt_num(len(result)), None),
                                ("Jumlah Toko", fmt_num(result[J_KDTK].nunique()), None),
                                ("Jumlah AS", fmt_num(result[J_AS].nunique()), None),
                                ("Jumlah AM", fmt_num(result[J_AM].nunique()), None)])
                    st.markdown("#### Detail Lengkap Jadwal Event")
                    schedule_display(result)

# =========================================================
# 9. PERFORMANCE EVENT CABANG
# =========================================================
else:
    if submenu == "Upload Data":
        st.title("📤 Upload Database Performance")
        st.caption("Unggah workbook performance dengan sheet Detail, Resume, Sales, Resume Teks, dan Struktur Area.")
        uploaded = st.file_uploader("Pilih database performance (.xlsx / .xls)", type=["xlsx", "xls"], key="perf_upload")
        if uploaded and st.button("Proses Database Performance", type="primary"):
            try:
                with st.spinner("Membaca seluruh sheet dan menyiapkan dashboard..."):
                    result = read_performance(uploaded)
                st.session_state["performance_db"] = result
                st.success("Database performance berhasil diproses.")
                metric_row([("Data Toko", fmt_num(len(result["detail"])), None),
                            ("Data Resume", fmt_num(len(result["resume"])), None),
                            ("Data Sales", fmt_num(len(result["sales"])), None),
                            ("Jumlah Sheet", fmt_num(5), None)])
                st.markdown("#### Preview Detail")
                show_table(format_detail_table(result["detail"].head(8)))
                st.markdown("#### Preview Resume AS/AM")
                show_table(format_resume_table(result["resume"].head(8)))
            except Exception as e:
                st.error(f"Gagal memproses database: {e}")
        if "performance_db" in st.session_state:
            st.info("Database aktif: " + st.session_state["performance_db"]["filename"])
    else:
        if "performance_db" not in st.session_state:
            st.warning("Upload database performance terlebih dahulu.")
            st.stop()

        db = st.session_state["performance_db"]
        detail, resume, sales = db["detail"], db["resume"], db["sales"]
        st.title("📊 Performance Event Cabang")
        st.caption(f"Database aktif: {db['filename']} • {len(detail):,} toko/event")

        d_kdtk = find_col(detail, ["KDTK"])
        d_toko = find_col(detail, ["Nama Toko"])
        d_tgl = find_col(detail, ["Tgl Event"])
        d_as = find_col(detail, ["AS"])
        d_am = find_col(detail, ["AM"])
        d_sales = find_col(detail, ["Sales Event"])
        d_target = find_col(detail, ["Target Event"])
        d_margin = find_col(detail, ["Margin Event"])
        d_ach = find_col(detail, ["Ach%"])
        d_growth = find_col(detail, ["Growth Spd"])
        d_rank = find_col(detail, ["Final Rank"])

        r_as = find_col(resume, ["AS"])
        r_am = find_col(resume, ["AM"])
        r_rank = find_col(resume, ["Rank Final"])
        r_ach = find_col(resume, ["Ach To Target (%)"])
        r_growth = find_col(resume, ["Growth SPD (%)"])
        r_sales = find_col(resume, ["Total Sales"])
        r_events = find_col(resume, ["Jumlah Event"])

        # --------------------- Cari KDTK ---------------------
        if submenu == "Cari KDTK":
            st.subheader("🔎 Performance per Toko")
            value = st.text_input("Masukkan KDTK", placeholder="Contoh: TAR9")
            if value:
                result = search_exact(detail, d_kdtk, value)
                if result.empty:
                    st.warning("KDTK tidak ditemukan.")
                else:
                    row = result.iloc[0]
                    metric_row([
                        ("KDTK", row[d_kdtk], None),
                        ("Nama Toko", row[d_toko] if d_toko else "-", None),
                        ("AS", row[d_as] if d_as else "-", None),
                        ("AM", row[d_am] if d_am else "-", None)
                    ])
                    kpis = []
                    if d_sales: kpis.append(("Sales Event", fmt_rp(to_number(result[d_sales]).sum()), None))
                    if d_target: kpis.append(("Target Event", fmt_rp(to_number(result[d_target]).sum()), None))
                    if d_margin: kpis.append(("Margin Event", fmt_rp(to_number(result[d_margin]).sum()), None))
                    if d_ach: kpis.append(("Ach%", fmt_pct(to_number(row[d_ach]), True), None))
                    if kpis: metric_row(kpis)
                    st.markdown("#### Detail Performance")
                    show_table(format_detail_table(result))
                    s_shop = find_col(sales, ["shop"])
                    if s_shop:
                        sales_result = search_exact(sales, s_shop, value)
                        if not sales_result.empty:
                            st.markdown("#### Riwayat Sales Harian")
                            show_table(sales_result)

        # --------------------- Cari AM / AS ---------------------
        elif submenu in ["Cari AM", "Cari AS"]:
            is_am = submenu == "Cari AM"
            search_col = d_am if is_am else d_as
            label = "AM" if is_am else "AS"
            st.subheader(f"👤 Performance berdasarkan {label}")
            options = sorted(detail[search_col].dropna().astype(str).unique()) if search_col else []
            value = st.selectbox(f"Pilih {label}", [""] + options)
            if value:
                result = search_exact(detail, search_col, value)
                st.markdown(f"#### Ringkasan {label} {value}")
                kpis = [("Jumlah Event", fmt_num(len(result)), None),
                        ("Jumlah Toko", fmt_num(result[d_kdtk].nunique()), None)]
                if d_sales: kpis.append(("Total Sales Event", fmt_rp(to_number(result[d_sales]).sum()), None))
                if d_target: kpis.append(("Total Target", fmt_rp(to_number(result[d_target]).sum()), None))
                if d_margin: kpis.append(("Total Margin", fmt_rp(to_number(result[d_margin]).sum()), None))
                metric_row(kpis[:4])
                if len(kpis) > 4: metric_row(kpis[4:])
                if d_ach:
                    ach_values = to_number(result[d_ach])
                    st.metric("Rata-rata Ach%", fmt_pct(ach_values.mean(), True))
                st.markdown("#### Daftar Toko dan Performance")
                show_table(format_detail_table(result))
                resume_col = r_am if is_am else r_as
                if resume_col:
                    resume_result = search_exact(resume, resume_col, value)
                    if not resume_result.empty:
                        st.markdown(f"#### Resume dan Ranking {label}")
                        show_table(format_resume_table(resume_result))

        # --------------------- Cari Tanggal ---------------------
        elif submenu == "Cari Tanggal":
            st.subheader("📅 Performance berdasarkan Tanggal")
            dates = sorted(detail[d_tgl].dropna().astype(str).unique()) if d_tgl else []
            value = st.selectbox("Pilih tanggal event", [""] + dates)
            if value:
                result = search_exact(detail, d_tgl, value)
                metric_row([
                    ("Jumlah Event", fmt_num(len(result)), None),
                    ("Jumlah Toko", fmt_num(result[d_kdtk].nunique()), None),
                    ("Total Sales", fmt_rp(to_number(result[d_sales]).sum()) if d_sales else "-", None),
                    ("Total Target", fmt_rp(to_number(result[d_target]).sum()) if d_target else "-", None)
                ])
                show_table(format_detail_table(result))

        # --------------------- REKAP ALL ---------------------
        elif submenu == "Rekap All":
            st.subheader("🌐 Executive Dashboard — Rekap Seluruh Cabang")

            # Filter dashboard
            f1, f2 = st.columns(2)
            with f1:
                am_options = ["Semua"] + sorted(detail[d_am].dropna().astype(str).unique()) if d_am else ["Semua"]
                selected_am = st.selectbox("Filter AM", am_options)
            with f2:
                as_options = ["Semua"] + sorted(detail[d_as].dropna().astype(str).unique()) if d_as else ["Semua"]
                selected_as = st.selectbox("Filter AS", as_options)

            filtered = detail.copy()
            if selected_am != "Semua" and d_am:
                filtered = filtered[filtered[d_am].astype(str) == selected_am]
            if selected_as != "Semua" and d_as:
                filtered = filtered[filtered[d_as].astype(str) == selected_as]

            st.markdown("#### Ringkasan KPI")
            sales_total = to_number(filtered[d_sales]).sum() if d_sales else 0
            target_total = to_number(filtered[d_target]).sum() if d_target else 0
            margin_total = to_number(filtered[d_margin]).sum() if d_margin else 0
            toko_count = filtered[d_kdtk].nunique() if d_kdtk else len(filtered)
            ach_count = (to_number(filtered[d_ach]) >= 1).sum() if d_ach else 0
            ach_rate = ach_count / len(filtered) * 100 if len(filtered) else 0

            metric_row([
                ("Jumlah Event", fmt_num(len(filtered)), None),
                ("Jumlah Toko", fmt_num(toko_count), None),
                ("Total Sales Event", fmt_rp(sales_total), None)
            ])
            metric_row([
                ("Total Target", fmt_rp(target_total), None),
                ("Total Margin Event", fmt_rp(margin_total), None),
                ("Toko Achieve ≥100%", f"{ach_count:,} ({fmt_pct(ach_rate)})", None)
            ])

            st.divider()

            # Grafik sales per AM
            if d_am and d_sales:
                st.markdown("#### Sales Event per AM")
                chart_am = filtered.copy()
                chart_am["_sales_num"] = to_number(chart_am[d_sales])
                chart_am = chart_am.groupby(d_am)["_sales_num"].sum().sort_values(ascending=False)
                if not chart_am.empty:
                    st.bar_chart(chart_am, use_container_width=True)

            # Grafik event per kategori
            category_col = find_col(filtered, ["Kategori Kegiatan", "Kategori", "Kegiatan"])
            if category_col:
                st.markdown("#### Jumlah Event per Kategori")
                chart_cat = filtered[category_col].replace("", "Tidak diisi").value_counts()
                st.bar_chart(chart_cat, use_container_width=True)

            # Grafik achievement toko
            if d_ach:
                st.markdown("#### Distribusi Achievement Toko")
                ach = to_number(filtered[d_ach])
                dist = pd.Series({
                    "Achieve ≥100%": int((ach >= 1).sum()),
                    "Belum Achieve <100%": int((ach < 1).sum())
                })
                st.bar_chart(dist, use_container_width=True)

            st.divider()

            # Ranking AS/AM dari Resume
            st.markdown("#### Ranking Performance AS dan AM")
            resume_filtered = resume.copy()
            if r_am and selected_am != "Semua":
                resume_filtered = resume_filtered[resume_filtered[r_am].astype(str) == selected_am]
            if r_as and selected_as != "Semua":
                resume_filtered = resume_filtered[resume_filtered[r_as].astype(str) == selected_as]
            if r_rank:
                resume_filtered["_rank_sort"] = to_number(resume_filtered[r_rank])
                resume_filtered = resume_filtered.sort_values("_rank_sort", ascending=True).drop(columns=["_rank_sort"])
            show_table(format_resume_table(resume_filtered), height=360)

            st.divider()
            st.markdown("#### Detail Performance Seluruh Toko")
            show_table(format_detail_table(filtered), height=520)

            # Resume teks
            with st.expander("Lihat Resume Teks"):
                for _, row in db["resume_teks"].iterrows():
                    text = " ".join(str(x) for x in row.tolist()
                                    if pd.notna(x) and str(x).strip() and str(x) != "nan")
                    if text:
                        st.write(text)
