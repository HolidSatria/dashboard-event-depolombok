
import streamlit as st
import pandas as pd
import re
import csv
from pathlib import Path
from io import BytesIO, StringIO

# ==================================================
# 1. KONFIGURASI HALAMAN
# ==================================================
st.set_page_config(
    page_title="Dashboard Event Toko",
    page_icon="🏪",
    layout="wide"
)

# ==================================================
# 2. KONSTANTA KOLOM
# ==================================================
KDTK_COL = "KDTK\n(Wajib Isi)"
TOKO_COL = "NAMA TOKO\n(Rumus)"
AS_COL = "AS\n(Rumus)"
AM_COL = "AM\n(Rumus)"
TANGGAL_COL = "TGL EVENT\n(Wajib Isi)"
HARI_COL = "HARI\n(Rumus)"
PIC_COL = "PIC EVENT\n(Wajib Isi)"
TARGET_COL = "Target"

KOLOM_WAJIB = [
    KDTK_COL,
    TOKO_COL,
    AS_COL,
    AM_COL,
    TANGGAL_COL,
    HARI_COL
]

CSV_DEFAULT = "12.Form Pendataan Event Desember 2026 (3).csv"


# ==================================================
# 3. FUNGSI NORMALISASI NAMA KOLOM
# ==================================================
def normalisasi(teks):
    teks = str(teks)
    teks = teks.replace("\ufeff", "")
    teks = teks.replace('"', "")
    return re.sub(r"[^A-Z0-9]", "", teks.upper())


PEMETAAN_KOLOM = {
    "KDTKWAJIBISI": KDTK_COL,
    "NAMATOKORUMUS": TOKO_COL,
    "ASRUMUS": AS_COL,
    "AMRUMUS": AM_COL,
    "TGLEVENTWAJIBISI": TANGGAL_COL,
    "HARIRUMUS": HARI_COL,
    "PICEVENTWAJIBISI": PIC_COL,
    "TARGET": TARGET_COL
}


# ==================================================
# 4. FUNGSI MENCARI HEADER
# ==================================================
def cari_header(data):

    for i in range(min(50, len(data))):

        isi_baris = [
            normalisasi(x)
            for x in data.iloc[i].fillna("").tolist()
        ]

        if any(
            "KDTK" in x and "WAJIBISI" in x
            for x in isi_baris
        ):
            return i

    return None


# ==================================================
# 5. FUNGSI MEMPROSES DATA
# ==================================================
def proses_dataframe(raw):

    header_index = cari_header(raw)

    if header_index is None:
        raise ValueError(
            "Header KDTK tidak ditemukan. "
            "Pastikan file memiliki kolom KDTK (Wajib Isi)."
        )

    # Ambil header
    header = (
        raw.iloc[header_index]
        .fillna("")
        .astype(str)
        .tolist()
    )

    # Ambil data setelah header
    data = raw.iloc[header_index + 1:].copy()

    data.columns = header
    data = data.reset_index(drop=True)

    # Standarisasi nama kolom
    nama_kolom = []

    for col in data.columns:

        nama_asli = (
            str(col)
            .replace("\ufeff", "")
            .replace('"', "")
            .strip()
        )

        kunci = normalisasi(nama_asli)

        nama_baru = PEMETAAN_KOLOM.get(
            kunci,
            nama_asli
        )

        nama_kolom.append(nama_baru)

    # Buat nama kolom unik jika ada duplikat
    jumlah_nama = {}
    kolom_unik = []

    for nama in nama_kolom:

        if nama not in jumlah_nama:
            jumlah_nama[nama] = 0
            kolom_unik.append(nama)

        else:
            jumlah_nama[nama] += 1
            kolom_unik.append(
                f"{nama}_{jumlah_nama[nama]}"
            )

    data.columns = kolom_unik

    # Bersihkan isi data berdasarkan posisi kolom
    for i in range(data.shape[1]):

        data.iloc[:, i] = (
            data.iloc[:, i]
            .fillna("")
            .astype(str)
            .str.strip()
        )

    # Validasi kolom wajib
    kolom_hilang = [
        col for col in KOLOM_WAJIB
        if col not in data.columns
    ]

    if kolom_hilang:
        raise ValueError(
            "Kolom wajib tidak ditemukan: "
            + ", ".join(kolom_hilang)
            + ". Periksa struktur file Excel."
        )

    # Hapus baris tanpa KDTK
    data = data[
        data[KDTK_COL].astype(str).str.strip() != ""
    ].reset_index(drop=True)

    if data.empty:
        raise ValueError(
            "Tidak ada data event yang berhasil dibaca."
        )

    return data


# ==================================================
# 6. FUNGSI MEMBACA FILE EXCEL
# ==================================================
def baca_excel(file):

    isi_file = BytesIO(file.getvalue())

    raw = pd.read_excel(
        isi_file,
        header=None,
        dtype=str,
        engine="openpyxl"
    )

    return proses_dataframe(raw)


# ==================================================
# 7. FUNGSI MEMBACA FILE CSV
# ==================================================
def baca_csv(file):

    isi_file = file.getvalue()

    pemisah = [";", "\t", ",", "|"]
    encoding_list = ["cp1252", "utf-8-sig", "latin1"]

    hasil_terbaik = None
    skor_terbaik = -1

    for encoding in encoding_list:

        for sep in pemisah:

            try:

                raw = pd.read_csv(
                    BytesIO(isi_file),
                    sep=sep,
                    header=None,
                    dtype=str,
                    encoding=encoding,
                    engine="python",
                    on_bad_lines="skip"
                )

                if raw.shape[1] < 2:
                    continue

                header_index = cari_header(raw)

                if header_index is None:
                    continue

                skor = raw.shape[1]

                if skor > skor_terbaik:
                    skor_terbaik = skor
                    hasil_terbaik = raw

            except Exception:
                continue

    if hasil_terbaik is None:
        raise ValueError(
            "CSV tidak dapat dibaca. "
            "Periksa pemisah kolom dan header."
        )

    return proses_dataframe(hasil_terbaik)


# ==================================================
# 8. FUNGSI MEMBACA FILE BERDASARKAN FORMAT
# ==================================================
def proses_file(file):

    nama_file = file.name.lower()

    if nama_file.endswith(".xlsx"):
        return baca_excel(file)

    elif nama_file.endswith(".xls"):
        raw = pd.read_excel(
            BytesIO(file.getvalue()),
            header=None,
            dtype=str,
            engine="xlrd"
        )
        return proses_dataframe(raw)

    elif nama_file.endswith(".csv"):
        return baca_csv(file)

    else:
        raise ValueError(
            "Format file tidak didukung. "
            "Gunakan Excel (.xlsx, .xls) atau CSV."
        )


# ==================================================
# 9. FUNGSI TARGET
# ==================================================
def hitung_target(series):

    angka = (
        series.astype(str)
        .str.replace(".", "", regex=False)
        .str.replace(",", "", regex=False)
    )

    return pd.to_numeric(
        angka,
        errors="coerce"
    ).sum()


def format_target(nilai):
    return f"{nilai:,.0f}".replace(",", ".")


def tampilkan_target(data, judul="Total Target"):

    if TARGET_COL in data.columns:

        total = hitung_target(data[TARGET_COL])

        st.metric(
            judul,
            format_target(total)
        )


# ==================================================
# 10. SIDEBAR DAN MENU
# ==================================================
st.sidebar.title("🏪 Event Dashboard")

menu = st.sidebar.radio(
    "Pilih Menu",
    [
        "🔎 Cari KDTK",
        "👤 Cari AM",
        "🧑‍💼 Cari AS",
        "📅 Cari Tanggal",
        "📤 Upload Data"
    ]
)

st.sidebar.info(
    "Dashboard pencarian event toko berdasarkan "
    "KDTK, AM, AS, dan Tanggal."
)


# ==================================================
# 11. MENU UPLOAD DATA
# ==================================================
if menu == "📤 Upload Data":

    st.title("📤 Upload Data Event Toko")

    st.write(
        "Upload file pendataan event terbaru. "
        "Dashboard akan membaca dan memproses data secara otomatis."
    )

    st.info(
        "Format yang didukung: Excel (.xlsx, .xls) dan CSV (.csv). "
        "Gunakan file dengan struktur kolom pendataan event yang sama."
    )

    file_upload = st.file_uploader(
        "Pilih File Excel atau CSV",
        type=["xlsx", "xls", "csv"],
        help="Upload file pendataan event bulan terbaru.",
        key="upload_event"
    )

    if file_upload is not None:

        if st.button(
            "🚀 Proses Data Sekarang",
            type="primary",
            use_container_width=True
        ):

            with st.spinner("Sedang membaca dan memproses data..."):

                try:

                    data_baru = proses_file(file_upload)

                    # Simpan data di session aplikasi
                    st.session_state["event_df"] = data_baru
                    st.session_state["event_filename"] = file_upload.name

                    st.success(
                        "Data berhasil diproses!"
                    )

                    st.metric(
                        "Total Data Event",
                        len(data_baru)
                    )

                    st.write(
                        "File aktif:",
                        file_upload.name
                    )

                    st.subheader("Preview Data")

                    st.dataframe(
                        data_baru.head(10),
                        use_container_width=True,
                        hide_index=True
                    )

                    st.info(
                        "Data baru sudah aktif. "
                        "Silakan pilih menu pencarian di sidebar."
                    )

                except Exception as e:

                    st.error(
                        f"Gagal memproses file: {e}"
                    )

    if "event_df" in st.session_state:

        st.divider()

        st.success(
            "Data aktif: "
            + st.session_state.get(
                "event_filename",
                "Data yang sudah di-upload"
            )
        )

        st.metric(
            "Jumlah Data Aktif",
            len(st.session_state["event_df"])
        )

    else:

        st.warning(
            "Belum ada data yang di-upload pada sesi ini."
        )

    st.stop()


# ==================================================
# 12. TENTUKAN DATA YANG DIGUNAKAN
# ==================================================
if "event_df" in st.session_state:

    df = st.session_state["event_df"]
    sumber_data = st.session_state.get(
        "event_filename",
        "Data Upload"
    )

else:

    # Jika belum upload, gunakan CSV bawaan
    csv_path = Path(__file__).parent / CSV_DEFAULT

    if not csv_path.exists():

        st.warning(
            "Belum ada data yang tersedia. "
            "Silakan buka menu Upload Data untuk memasukkan file."
        )

        st.stop()

    try:

        class FileCSV:
            name = CSV_DEFAULT

            def getvalue(self):
                return csv_path.read_bytes()

        df = baca_csv(FileCSV())
        sumber_data = CSV_DEFAULT

    except Exception as e:

        st.error(
            f"Gagal membaca data bawaan: {e}"
        )

        st.stop()


# ==================================================
# 13. INFORMASI DATA AKTIF
# ==================================================
st.sidebar.divider()

st.sidebar.success(
    "Data aktif: " + sumber_data
)

st.sidebar.metric(
    "Total Data Event",
    len(df)
)


# ==================================================
# 14. HEADER DASHBOARD
# ==================================================
st.title("🏪 Dashboard Event Toko")

st.caption(
    "Pencarian Event Berdasarkan KDTK, AM, AS, dan Tanggal"
)

st.caption(
    f"📁 Sumber data: {sumber_data}"
)


# ==================================================
# 15. MENU CARI KDTK
# ==================================================
if menu == "🔎 Cari KDTK":

    st.subheader("🔎 Cari Berdasarkan KDTK")

    kode = st.text_input(
        "Masukkan KDTK",
        placeholder="Contoh: TBGF"
    )

    if kode:

        hasil = df[
            df[KDTK_COL].str.upper().str.strip()
            == kode.upper().strip()
        ]

        if hasil.empty:

            st.error("KDTK tidak ditemukan.")

        else:

            toko = hasil.iloc[0]

            st.success("Data ditemukan!")

            col1, col2, col3, col4 = st.columns(4)

            with col1:
                st.metric("KDTK", toko[KDTK_COL])

            with col2:
                st.metric("AS", toko[AS_COL])

            with col3:
                st.metric("AM", toko[AM_COL])

            with col4:
                tampilkan_target(hasil, "Target")

            st.info(f"🏪 {toko[TOKO_COL]}")

            st.subheader("📅 Jadwal Event")

            kolom = [
                TANGGAL_COL,
                HARI_COL
            ]

            if PIC_COL in hasil.columns:
                kolom.append(PIC_COL)

            if TARGET_COL in hasil.columns:
                kolom.append(TARGET_COL)

            st.dataframe(
                hasil[kolom],
                use_container_width=True,
                hide_index=True
            )


# ==================================================
# 16. MENU CARI AM
# ==================================================
elif menu == "👤 Cari AM":

    st.subheader("👤 Cari Berdasarkan AM")

    am = st.text_input(
        "Masukkan Kode AM",
        placeholder="Contoh: MYA"
    )

    if am:

        hasil = df[
            df[AM_COL].str.upper().str.strip()
            == am.upper().strip()
        ]

        if hasil.empty:

            st.error("AM tidak ditemukan.")

        else:

            st.success(
                f"Ditemukan {len(hasil)} event."
            )

            tampilkan_target(hasil, "Total Target")

            kolom = [
                KDTK_COL,
                TOKO_COL,
                AS_COL
            ]

            if PIC_COL in hasil.columns:
                kolom.append(PIC_COL)

            kolom.append(TANGGAL_COL)

            if TARGET_COL in hasil.columns:
                kolom.append(TARGET_COL)

            st.dataframe(
                hasil[kolom],
                use_container_width=True,
                hide_index=True
            )


# ==================================================
# 17. MENU CARI AS
# ==================================================
elif menu == "🧑‍💼 Cari AS":

    st.subheader("🧑‍💼 Cari Berdasarkan AS")

    as_input = st.text_input(
        "Masukkan Kode AS",
        placeholder="Contoh: MSI"
    )

    if as_input:

        hasil = df[
            df[AS_COL].str.upper().str.strip()
            == as_input.upper().strip()
        ]

        if hasil.empty:

            st.error("AS tidak ditemukan.")

        else:

            st.success(
                f"Ditemukan {len(hasil)} event."
            )

            tampilkan_target(hasil, "Total Target")

            kolom = [
                KDTK_COL,
                TOKO_COL,
                AM_COL
            ]

            if PIC_COL in hasil.columns:
                kolom.append(PIC_COL)

            kolom.append(TANGGAL_COL)

            if TARGET_COL in hasil.columns:
                kolom.append(TARGET_COL)

            st.dataframe(
                hasil[kolom],
                use_container_width=True,
                hide_index=True
            )


# ==================================================
# 18. MENU CARI TANGGAL
# ==================================================
elif menu == "📅 Cari Tanggal":

    st.subheader("📅 Cari Berdasarkan Tanggal")

    tanggal = st.text_input(
        "Masukkan Tanggal Event",
        placeholder="Contoh: 7"
    )

    if tanggal:

        hasil = df[
            df[TANGGAL_COL].str.strip()
            == tanggal.strip()
        ]

        if hasil.empty:

            st.error(
                "Tidak ada event pada tanggal tersebut."
            )

        else:

            st.success(
                f"Ditemukan {len(hasil)} event."
            )

            tampilkan_target(
                hasil,
                "Total Target Tanggal Ini"
            )

            kolom = [
                KDTK_COL,
                TOKO_COL,
                AS_COL,
                AM_COL
            ]

            if PIC_COL in hasil.columns:
                kolom.append(PIC_COL)

            kolom.extend([
                TANGGAL_COL,
                HARI_COL
            ])

            if TARGET_COL in hasil.columns:
                kolom.append(TARGET_COL)

            st.dataframe(
                hasil[kolom],
                use_container_width=True,
                hide_index=True
            )
