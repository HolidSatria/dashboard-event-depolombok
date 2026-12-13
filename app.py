
import streamlit as st
import pandas as pd
import re
from pathlib import Path

# ==================================================
# 1. KONFIGURASI HALAMAN
# ==================================================
st.set_page_config(
    page_title="Dashboard Event Toko",
    page_icon="🏪",
    layout="wide"
)

# ==================================================
# 2. NAMA FILE CSV
# ==================================================
CSV_FILE = "12.Form Pendataan Event Desember 2026 (3).csv"
CSV_PATH = Path(__file__).parent / CSV_FILE

if not CSV_PATH.exists():
    st.error(f"File CSV tidak ditemukan: {CSV_FILE}")
    st.stop()


# ==================================================
# 3. FUNGSI NORMALISASI
# ==================================================
def normalisasi(teks):
    teks = str(teks)
    teks = teks.replace("\ufeff", "")
    teks = teks.replace('"', "")
    return re.sub(r"[^A-Z0-9]", "", teks.upper())


# ==================================================
# 4. BACA CSV DENGAN DETEKSI PEMISAH OTOMATIS
# ==================================================
def baca_csv(path):

    kandidat_pemisah = [";", "\t", ",", "|"]
    hasil_terbaik = None
    skor_terbaik = -1
    pemisah_terbaik = None

    for pemisah in kandidat_pemisah:

        try:
            percobaan = pd.read_csv(
                path,
                sep=pemisah,
                header=None,
                encoding="cp1252",
                dtype=str,
                engine="python",
                on_bad_lines="warn"
            )

            if percobaan.shape[1] < 2:
                continue

            skor = percobaan.shape[1]

            # Cari baris yang mengandung header KDTK
            for i in range(min(30, len(percobaan))):

                isi = [
                    normalisasi(x)
                    for x in percobaan.iloc[i].fillna("").tolist()
                ]

                if any(
                    "KDTK" in x and "WAJIBISI" in x
                    for x in isi
                ):
                    skor += 1000
                    break

            if skor > skor_terbaik:
                skor_terbaik = skor
                hasil_terbaik = percobaan
                pemisah_terbaik = pemisah

        except Exception:
            continue

    if hasil_terbaik is None:
        raise ValueError(
            "CSV tidak berhasil dibaca. Periksa format file."
        )

    return hasil_terbaik, pemisah_terbaik


try:
    raw, pemisah_dipakai = baca_csv(CSV_PATH)

except Exception as e:
    st.error(f"Gagal membaca CSV: {e}")
    st.stop()


# ==================================================
# 5. CARI BARIS HEADER
# ==================================================
header_index = None

for i in range(min(30, len(raw))):

    isi_baris = [
        normalisasi(x)
        for x in raw.iloc[i].fillna("").tolist()
    ]

    if any(
        "KDTK" in x and "WAJIBISI" in x
        for x in isi_baris
    ):
        header_index = i
        break


if header_index is None:
    st.error("Header KDTK tidak ditemukan.")

    st.write("Pemisah yang digunakan:", repr(pemisah_dipakai))
    st.write("Contoh isi CSV:")
    st.dataframe(raw.head(10))

    st.stop()


# ==================================================
# 6. PASANG HEADER DAN DATA
# ==================================================
header = raw.iloc[header_index].fillna("").astype(str).tolist()

df = raw.iloc[header_index + 1:].copy()
df.columns = header
df = df.reset_index(drop=True)


# ==================================================
# 7. STANDARISASI NAMA KOLOM
# ==================================================
pemetaan_kolom = {
    "KDTKWAJIBISI": "KDTK\n(Wajib Isi)",
    "NAMATOKORUMUS": "NAMA TOKO\n(Rumus)",
    "ASRUMUS": "AS\n(Rumus)",
    "AMRUMUS": "AM\n(Rumus)",
    "TGLEVENTWAJIBISI": "TGL EVENT\n(Wajib Isi)",
    "HARIRUMUS": "HARI\n(Rumus)",
    "PICEVENTWAJIBISI": "PIC EVENT\n(Wajib Isi)",
    "TARGET": "Target"
}

kolom_baru = []

for col in df.columns:

    nama_asli = str(col).replace("\ufeff", "").replace('"', "").strip()
    kunci = normalisasi(nama_asli)

    nama_baru = pemetaan_kolom.get(kunci, nama_asli)

    kolom_baru.append(nama_baru)


# Pastikan nama kolom unik
jumlah_nama = {}
kolom_unik = []

for nama in kolom_baru:

    if nama not in jumlah_nama:
        jumlah_nama[nama] = 0
        kolom_unik.append(nama)

    else:
        jumlah_nama[nama] += 1
        kolom_unik.append(
            f"{nama}_{jumlah_nama[nama]}"
        )

df.columns = kolom_unik


# ==================================================
# 8. BERSIHKAN ISI DATA
# ==================================================
for i in range(df.shape[1]):

    df.iloc[:, i] = (
        df.iloc[:, i]
        .fillna("")
        .astype(str)
        .str.strip()
    )

df = df.reset_index(drop=True)


# ==================================================
# 9. KONSTANTA NAMA KOLOM
# ==================================================
KDTK_COL = "KDTK\n(Wajib Isi)"
TOKO_COL = "NAMA TOKO\n(Rumus)"
AS_COL = "AS\n(Rumus)"
AM_COL = "AM\n(Rumus)"
TANGGAL_COL = "TGL EVENT\n(Wajib Isi)"
HARI_COL = "HARI\n(Rumus)"
PIC_COL = "PIC EVENT\n(Wajib Isi)"
TARGET_COL = "Target"


# ==================================================
# 10. VALIDASI KOLOM
# ==================================================
kolom_wajib = [
    KDTK_COL,
    TOKO_COL,
    AS_COL,
    AM_COL,
    TANGGAL_COL,
    HARI_COL
]

kolom_hilang = [
    kolom for kolom in kolom_wajib
    if kolom not in df.columns
]

if kolom_hilang:

    st.error(
        "Kolom wajib tidak ditemukan: "
        + ", ".join(kolom_hilang)
    )

    st.write("Pemisah CSV:", repr(pemisah_dipakai))
    st.write("Nama kolom yang berhasil dibaca:")
    st.write([repr(col) for col in df.columns])

    st.stop()


# ==================================================
# 11. BERSIHKAN DATA KDTK
# ==================================================
df = df[
    df[KDTK_COL].astype(str).str.strip() != ""
].reset_index(drop=True)


# ==================================================
# 12. FUNGSI TARGET
# ==================================================
def hitung_target(series):

    total = pd.to_numeric(
        series.astype(str)
        .str.replace(".", "", regex=False)
        .str.replace(",", "", regex=False),
        errors="coerce"
    ).sum()

    return total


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
# 13. SIDEBAR
# ==================================================
st.sidebar.title("🏪 Event Dashboard")

menu = st.sidebar.radio(
    "Pilih Menu",
    [
        "🔎 Cari KDTK",
        "👤 Cari AM",
        "🧑‍💼 Cari AS",
        "📅 Cari Tanggal"
    ]
)

st.sidebar.info(
    "Dashboard pencarian event toko berdasarkan "
    "KDTK, AM, AS, dan Tanggal."
)

st.sidebar.divider()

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
                if TARGET_COL in hasil.columns:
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
