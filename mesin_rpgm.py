# RPG Maker MV/MZ All-in-One Suite
# Riwayat versi:
#   2.7 (2026-12-28): pencarian tab 5 dan 6 digabung ke tab Cari Teks.
#   2.3 (2026-12-27): tips game di log dihapus, menu rasio tidak muncul di aplikasi,
#                     Scan melewati komentar, kondisi, dan label cabang pilihan.
#   2.2 (2026-12-27): isi manual memakai engine isi_manual.py (batch, retry, UA mobile, DeepL).
#   2.1 (2026-12-27): isi manual bisa pakai DeepL, lindungi kamus/nama, laporan cek_manual.txt.
#   2.0 (2026-12-27): isi otomatis manual.txt tetap mengisi walau kode rusak di Google Translate.
#   1.9 (2026-12-27): panduan fungsi tiap tombol di tab Teks Tersisa.
#   1.8 (2026-12-27): teks bantuan pilihan (komentar 108/408) ikut diterjemahkan.
#   1.7 (2026-12-27): Scan menampilkan kode perintah, melewati nama file suara dan kode teks.
#   1.5 (2026-12-27): tab Teks Tersisa (naskah tersandi, teks misi, pencarian).
#   1.4 (2026-12-26): UI diperjelas + keterangan fungsi & alur kerja tiap modul,
#                     tooltip tombol, status bar, window lebih fleksibel.
#   1.3 (2026-12-26): siap dibuat .exe dengan PyInstaller.
#   1.2 (2026-12-26): mesin v2.8 digabung ke satu file; matikan PC hanya lewat centang;
#                     checkpoint tiap 10 teks; log UTF-8.
#   1.1 (2026-12-26): perbaiki URL API, backup font, impor JS, backup manual.txt,
#                     PC tidak dimatikan jika skrip v2.8 gagal.
#   1.0             : versi awal.
import os
import re
import sys
import json
import time
import random
import shutil
import html
import zipfile
import threading
import subprocess
import textwrap
from datetime import datetime
import requests
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from collections import Counter

try:
    from openai import OpenAI
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False

VERSI_SUITE = "2.9"

# Folder tempat aplikasi berada, baik dijalankan sebagai .py maupun .exe
FOLDER_APP = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))

POLA_KODE_RPGM = re.compile(
    r'(\\[Tt]\[[^\]]*\]|\\[a-zA-Z]+\[\d+\]|\\[a-zA-Z]+|\\\W|<[^>]+>|%+\d+|\{\d+\})'
)
POLA_TOKEN_SISA = re.compile(r'<\s*[xk]\s+id\s*=\s*["\']?\d+["\']?\s*/?\s*>', re.IGNORECASE)
POLA_DIALOG_SCRIPT = re.compile(
    r"""^(\s*\$gameVariables\.setValue\(\s*21\s*,\s*(["'])(?!(?:[A-Za-z]{3,10}[\^>]?\.)?/)(?:[A-Z][a-z]*[A-Z][A-Za-z]*[\^>]?\.)?)((?:\\.|(?!\2)[^\\])+)(\2\s*\)\s*;?\s*)$"""
)

KATA_TEKNIS_JS = {
    "use strict", "testMode", "true", "false", "GameLanguage", "function",
    "undefined", "left", "right", "center", "top", "alphabetic", "refresh",
    "initialize", "update", "drawItem", "drawText", "drawTextEx", "addCommand",
    "resetFontSettings", "time", "xunlu", "autolook", "touchUI"
}

EN_MARKER = re.compile(
    r'\b(the|and|you|your|to|of|in|is|are|for|with|on|at|from|this|that|can|will|have|quest|enter|find|guide|reward|main|side|current|completed|status|items|equipment|skills|companions)\b',
    re.IGNORECASE
)

IGNORE_ASSET = re.compile(
    r'^([a-zA-Z0-9_./-]+(\.png|\.ogg|\.m4a|\.json|\.js)?|#[0-9a-fA-F]{6}|\\V\[\d+\]|\\N\[\d+\])$'
)

KONFIG_RASIO = {
    "Portrait (9:16)": (32, 42),
    "Standar (4:3)": (38, 50),
    "Widescreen (16:9)": (62, 76),
}

SAFETY_SETTINGS = [
    {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
]

# Komentar, template literal, dan regex ikut dikenali supaya tanda petik di dalamnya tidak terbaca sebagai teks.
POLA_TOKEN_JS = re.compile(
    r"""//[^\n]*|/\*[\s\S]*?\*/|`(?:\\[\s\S]|[^`\\])*`"""
    r"""|(?:(?<=[=(,:\[!&|?{};+])|(?<=return))[ \t]*/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/"""
    r"""|(?P<teks>"(?:\\[\s\S]|[^"\\\n])*"|'(?:\\[\s\S]|[^'\\\n])*')"""
)

def cari_string_js(kode):
    return [m for m in POLA_TOKEN_JS.finditer(kode) if m.group("teks")]

def amankan_kutip(teks, kutip):
    """Escape tanda petik yang belum di-escape; yang sudah di-escape dibiarkan."""
    token = re.findall(r"\\.|\\$|.", teks)
    return "".join("\\" + t if t in (kutip, "\\") else t for t in token)

# ===== MESIN PENERJEMAH JSON v2.8 (digabung) =====
VERSI = "2.8"

# Gaya terjemahan (berlaku untuk semua genre game). Ubah di sini bila perlu.
GAYA = (
    "Terjemahkan ke Bahasa Indonesia yang natural, luwes, tidak kaku, dan mudah dimengerti. "
    "Terjemahkan makna kalimat secara utuh, jangan kata per kata. "
    "Sesuaikan nada dengan genre, situasi, dan watak pembicara. "
    "Gunakan kata ganti yang konsisten: aku/kamu untuk akrab, saya/Anda untuk formal. "
    "Kata 'master' sebagai panggilan kepada majikan atau pemilik menjadi 'tuan'; "
    "jika jelas berarti pengajar atau pelatih, menjadi 'guru'. "
    "Pertahankan emosi: terkejut, panik, takut, marah, malu, sedih, atau gembira harus terasa. "
    "Gagap ditulis mengikuti kata hasil terjemahan, misalnya 'I-I can't' menjadi 'A-aku nggak bisa'. "
    "Pertahankan elipsis, tanda seru, tanda tanya, dan suara yang dipanjangkan sesuai intensitas aslinya. "
    "Ganti seruan asing dengan seruan Indonesia yang wajar (misalnya 'Eh?!', 'Hah?!', 'Astaga!', 'Kyaa!'). "
    "Jangan menerjemahkan nama karakter. "
)

# ================= PENGATURAN =================
FOLDER = os.path.dirname(os.path.abspath(__file__))  # folder tempat skrip ini
KEY_FILE = os.path.join(FOLDER, "api_keys.txt")

INPUT_DIR = os.path.join(FOLDER, "data")
OUTPUT_DIR = os.path.join(FOLDER, "hasil")
CHECKPOINT_DIR = os.path.join(FOLDER, "temp_checkpoint")
LOG_FILE = os.path.join(FOLDER, "log_translate.txt")

UKURAN_BATCH = 10         # Jumlah kotak dialog per 1 kali kirim
DELAY_DETIK = 3.0         # Jeda normal antar pengiriman (detik)
JEDA_LIMIT_TAHAP_1 = 20   # Jeda tunggu tahap 1 saat kena limit per menit (detik)
JEDA_LIMIT_TAHAP_2 = 40   # Jeda tunggu tahap 2 jika masih kena limit per menit (detik)
SIMPAN_TIAP_BLOK = 10     # Simpan checkpoint otomatis setiap kelipatan blok ini
MATIKAN_PC = False        # Diatur lewat centang di aplikasi, bukan di sini
JEDA_MATI_DETIK = 300     # Hitung mundur sebelum PC mati (detik)

# Mode alternatif (bisa juga lewat argumen terminal: "pasang" atau "rapikan")
MODE_PASANG = False       # True = pasang isi manual.txt ke folder hasil
MODE_RAPIKAN = False      # True = rapikan ulang potong baris di folder hasil tanpa API

# Pengaturan rasio layar (akan diperbarui saat memilih di awal)
# Format: "kode": ("Nama Rasio", batas_dengan_wajah, batas_tanpa_wajah)
RASIO_MESIN = {
    "1": ("Portrait (9:16)",   32, 42),
    "2": ("Standar (4:3)",     38, 50),
    "3": ("Widescreen (16:9)", 62, 76),
}
LEBAR_BARIS_WAJAH = 38
LEBAR_BARIS_POLOS = 50
# ==============================================

BIRU = "\033[94m"
KUNING = "\033[93m"
MERAH = "\033[91m"
HIJAU = "\033[92m"
CYAN = "\033[96m"
RESET = "\033[0m"

HOST = "generativelanguage." + "googleapis.com"
BASE = "https://" + HOST + "/v1beta/models/"
DAFTAR_MODEL = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]

DAFTAR_API_KEY = []
indeks_api_aktif = 0
indeks_model_aktif = 0
ada_kuota_habis = False
total_teks = 0
teks_selesai = 0
waktu_mulai_file = 0.0
blok_terproses_sesi = 0

def muat_api_key(path):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            baris = [b.strip() for b in f]
    except FileNotFoundError:
        sys.exit(f"File API key tidak ditemukan: {path}")
    except OSError as e:
        sys.exit(f"File API key tidak bisa dibaca: {e}")
    kunci = [b for b in baris if b and not b.startswith("#")]
    if not kunci:
        sys.exit(f"File API key masih kosong: {path}")
    return kunci

def pilih_rasio_layar():
    global LEBAR_BARIS_WAJAH, LEBAR_BARIS_POLOS
    # Menu hanya untuk terminal. Dari aplikasi, pilihan dikirim lewat stdin tanpa tampilan.
    interaktif = sys.stdin is not None and sys.stdin.isatty()
    if interaktif:
        print(f"\n{CYAN}=== PILIH UKURAN KOTAK DIALOG GAME (V{VERSI}) ==={RESET}")
        for kode, (nama, w_wajah, w_polos) in RASIO_MESIN.items():
            print(f"  {kode}. {nama:<18} -> Wajah: {w_wajah} huruf | Polos: {w_polos} huruf")

    while True:
        try:
            pilihan = input("\nMasukkan pilihan [1/2/3] (Enter = 2): " if interaktif else "").strip() or "2"
        except EOFError:
            pilihan = "2"
        if pilihan in RASIO_MESIN:
            nama, LEBAR_BARIS_WAJAH, LEBAR_BARIS_POLOS = RASIO_MESIN[pilihan]
            log_pesan(f"[RASIO] Dipilih: {nama} (Wajah: {LEBAR_BARIS_WAJAH}, Polos: {LEBAR_BARIS_POLOS})", warna=HIJAU)
            break
        print(f"{MERAH}Pilihan tidak valid. Ketik 1, 2, atau 3.{RESET}")

def waktu_sekarang():
    return datetime.now().strftime("%H:%M:%S")

def log_pesan(pesan, tampilkan=True, warna=""):
    baris = f"[{waktu_sekarang()}] {pesan}"
    if tampilkan:
        # Jam hanya ditulis di file log, tidak di layar
        print(f"{warna}{pesan}{RESET}" if warna else pesan, flush=True)
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as lf:
            lf.write(baris + "\n")
    except Exception:
        pass

def lapor_file(ke, total, nama):
    # Penanda untuk bar progres di aplikasi (tidak ditampilkan di log)
    print(f"##FILE|{ke}|{total}|{nama}", flush=True)

def lapor_teks(selesai, total):
    print(f"##TEKS|{selesai}|{total}", flush=True)

def format_jam(detik):
    detik = max(0, int(detik))
    return f"{detik // 3600:02d}:{detik % 3600 // 60:02d}:{detik % 60:02d}"

def tampilkan_progres(jumlah_bertambah=1, dari_checkpoint=False):
    global teks_selesai, blok_terproses_sesi
    if total_teks > 0:
        teks_selesai += jumlah_bertambah
        if not dari_checkpoint:
            blok_terproses_sesi += jumlah_bertambah
        persen = min(100.0, teks_selesai / total_teks * 100)
        sisa_blok = max(0, total_teks - teks_selesai)
        berjalan = time.time() - waktu_mulai_file
        if sisa_blok == 0:
            sisa = "selesai"
        elif blok_terproses_sesi > 0:
            sisa = "sisa \u00b1" + format_jam(berjalan / blok_terproses_sesi * sisa_blok)
        else:
            sisa = "sisa menghitung..."
        print(f"{HIJAU}  {persen:.1f}% ({teks_selesai}/{total_teks}) | berjalan {format_jam(berjalan)} | {sisa}{RESET}", flush=True)

# --- PROTEKSI KODE RPG MAKER (MASKING) ---
def amankan_kode(teks):
    daftar_kode = []
    def ganti_ke_token(match):
        daftar_kode.append(match.group(0))
        return f"[[KODE_{len(daftar_kode) - 1}]]"
    teks_aman = POLA_KODE_RPGM.sub(ganti_ke_token, teks)
    return teks_aman, daftar_kode

def pulihkan_kode(teks, daftar_kode):
    hasil = teks
    for idx, kode_asli in enumerate(daftar_kode):
        pola_token = re.compile(r'\[\[\s*KODE_' + str(idx) + r'\s*\]\]', re.IGNORECASE)
        hasil = pola_token.sub(lambda _: kode_asli, hasil)
    return hasil

def kode_lengkap(hasil, daftar_kode):
    return all(
        re.search(rf"\[\[\s*KODE_{i}\s*\]\]", hasil, re.IGNORECASE)
        for i in range(len(daftar_kode))
    )

# --- BUNGKUS BARIS PINTAR TANPA MENGHITUNG KODE ---
def bungkus_baris_pintar(teks, lebar_maks):
    hasil_akhir = []
    for paragraf in teks.split("\n"):
        teks_polos = POLA_KODE_RPGM.sub("", paragraf)
        if len(teks_polos) <= lebar_maks:
            hasil_akhir.append(paragraf)
            continue

        kata_kata = paragraf.split(" ")
        baris_sekarang = []
        panjang_visual = 0

        for kata in kata_kata:
            panjang_kata = len(POLA_KODE_RPGM.sub("", kata))
            spasi = 1 if baris_sekarang else 0
            if panjang_visual + spasi + panjang_kata <= lebar_maks:
                baris_sekarang.append(kata)
                panjang_visual += spasi + panjang_kata
            else:
                if baris_sekarang:
                    hasil_akhir.append(" ".join(baris_sekarang))
                baris_sekarang = [kata]
                panjang_visual = panjang_kata

        if baris_sekarang:
            hasil_akhir.append(" ".join(baris_sekarang))

    return "\n".join(hasil_akhir)

def rapikan_hasil_terjemahan(teks_asli, teks_hasil, lebar_maks=None):
    if not teks_hasil:
        return teks_asli
    hasil = teks_hasil.strip()
    if hasil.startswith("```") and hasil.endswith("```"):
        baris = hasil.splitlines()
        if len(baris) >= 3:
            hasil = "\n".join(baris[1:-1]).strip()
    # token asli sudah dipulihkan; sisanya karangan model, buang
    hasil = re.sub(r"\[\[\s*KODE_\d+\s*\]\]", "", hasil, flags=re.IGNORECASE)
    if not hasil.strip():
        return teks_asli
    if lebar_maks:
        hasil = bungkus_baris_pintar(hasil, lebar_maks)
    return hasil

# --- KAMUS, KONTEKS, PEMBICARA, LAPORAN GAGAL ---
KAMUS_FILE = os.path.join(FOLDER, "kamus.txt")
GAGAL_FILE = os.path.join(FOLDER, "gagal.txt")
JUMLAH_KONTEKS = 5
KAMUS = {}
NAMA_KARAKTER = set()
KONTEKS = []
PEMBICARA = {}
file_aktif = ""

def muat_kamus_dan_nama():
    try:
        with open(KAMUS_FILE, "r", encoding="utf-8-sig") as f:
            for baris in f:
                if "=" in baris and not baris.lstrip().startswith("#"):
                    asal, arti = (x.strip() for x in baris.split("=", 1))
                    if asal and arti:
                        KAMUS[asal] = arti
    except FileNotFoundError:
        pass
    try:
        with open(os.path.join(INPUT_DIR, "Actors.json"), "r", encoding="utf-8-sig") as f:
            for a in json.load(f):
                if isinstance(a, dict):
                    for k in ("name", "nickname"):
                        if str(a.get(k, "")).strip() and k == "name":
                            NAMA_KARAKTER.add(a[k].strip())
    except (OSError, ValueError):
        pass

def catat_gagal(alasan, teks):
    try:
        with open(GAGAL_FILE, "a", encoding="utf-8") as f:
            f.write(f"{file_aktif} | {alasan} | {json.dumps(teks, ensure_ascii=False)}\n")
    except OSError:
        pass

def info_tambahan(daftar_teks):
    info = ""
    gabung = "\n".join(daftar_teks).lower()
    istilah = [f"{a} = {b}" for a, b in KAMUS.items() if a.lower() in gabung]
    if istilah:
        info += "KAMUS WAJIB: " + "; ".join(istilah) + "\n"
    nama = [n for n in NAMA_KARAKTER if n.lower() in gabung]
    if nama:
        info += "NAMA KARAKTER (jangan diubah): " + ", ".join(nama) + "\n"
    bicara = [f"teks ke-{i} diucapkan {PEMBICARA[t]}" for i, t in enumerate(daftar_teks, 1) if PEMBICARA.get(t)]
    if bicara:
        info += "PEMBICARA (hanya info, jangan ditulis di hasil): " + "; ".join(bicara) + "\n"
    if KONTEKS:
        info += "DIALOG SEBELUMNYA (hanya konteks, jangan diterjemahkan ulang): " + json.dumps(KONTEKS, ensure_ascii=False) + "\n"
    return info

def dapat_header_aktif():
    return {"x-goog-api-key": DAFTAR_API_KEY[indeks_api_aktif].strip()}

def ganti_ke_api_berikutnya(alasan):
    global indeks_api_aktif
    if indeks_api_aktif + 1 < len(DAFTAR_API_KEY):
        indeks_api_aktif += 1
        log_pesan(f"[Key {indeks_api_aktif}/{len(DAFTAR_API_KEY)}] error {alasan}, ganti ke key {indeks_api_aktif + 1}", warna=MERAH)
        return True
    return False

def ganti_ke_model_cadangan():
    global indeks_model_aktif, indeks_api_aktif, ada_kuota_habis
    if indeks_model_aktif + 1 < len(DAFTAR_MODEL):
        indeks_model_aktif += 1
        indeks_api_aktif = 0
        ada_kuota_habis = False
        log_pesan(f"[MODEL] Semua key habis, ganti ke {DAFTAR_MODEL[indeks_model_aktif]} mulai dari key 1", warna=HIJAU)
        return True
    return False

def hentikan_darurat(alasan):
    log_pesan(f"[BERHENTI AMAN] {alasan}", warna=MERAH)
    log_pesan("[INFO] Progres terakhir tetap tersimpan aman di checkpoint.", warna=HIJAU)
    sys.exit(1)

def panggil_api_gemini(prompt, mode_json=False, jumlah_baris=1):
    global ada_kuota_habis
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "safetySettings": SAFETY_SETTINGS
    }
    if mode_json:
        payload["generationConfig"] = {
            "responseMimeType": "application/json",
            "responseSchema": {"type": "ARRAY", "items": {"type": "STRING"}},
        }

    while True:
        tahap_tunggu_429 = 0
        for percobaan in range(1, 6):
            try:
                log_pesan(f"  -> Key {indeks_api_aktif + 1}/{len(DAFTAR_API_KEY)} | {DAFTAR_MODEL[indeks_model_aktif]} | {jumlah_baris} baris", warna=CYAN)
                response = requests.post(BASE + DAFTAR_MODEL[indeks_model_aktif] + ":generateContent", headers=dapat_header_aktif(), json=payload, timeout=120)
                if response.status_code == 200:
                    res_json = response.json()
                    candidates = res_json.get("candidates", [])
                    if not candidates or "content" not in candidates[0]:
                        time.sleep(DELAY_DETIK)
                        return None
                    if candidates[0].get("finishReason") == "MAX_TOKENS":
                        log_pesan("[!] Jawaban terpotong (MAX_TOKENS), ditolak.", warna=KUNING)
                        time.sleep(DELAY_DETIK)
                        return None
                    parts = candidates[0]["content"].get("parts", [])
                    hasil_mentah = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                    time.sleep(DELAY_DETIK)
                    return hasil_mentah if hasil_mentah.strip() else None

                elif response.status_code in (401, 403):
                    if ganti_ke_api_berikutnya(f"{response.status_code} (key tidak valid)"):
                        break
                    elif ada_kuota_habis and ganti_ke_model_cadangan():
                        break
                    else:
                        hentikan_darurat("Semua API Key tidak valid (Error 401/403).")

                elif response.status_code == 429:
                    log_pesan(f"[429] {' '.join(response.text.split())[:600]}", tampilkan=False)
                    if "per day" in response.text or "PerDay" in response.text:
                        tahap_tunggu_429 = 2
                    if tahap_tunggu_429 == 0:
                        tahap_tunggu_429 = 1
                        log_pesan(f"[Key {indeks_api_aktif + 1}/{len(DAFTAR_API_KEY)}] error 429, tunggu {JEDA_LIMIT_TAHAP_1} detik (tahap 1)", warna=KUNING)
                        time.sleep(JEDA_LIMIT_TAHAP_1)
                        continue
                    elif tahap_tunggu_429 == 1:
                        tahap_tunggu_429 = 2
                        log_pesan(f"[Key {indeks_api_aktif + 1}/{len(DAFTAR_API_KEY)}] error 429, tunggu {JEDA_LIMIT_TAHAP_2} detik (tahap 2)", warna=KUNING)
                        time.sleep(JEDA_LIMIT_TAHAP_2)
                        continue
                    else:
                        ada_kuota_habis = True
                        if ganti_ke_api_berikutnya("429") or ganti_ke_model_cadangan():
                            break
                        else:
                            hentikan_darurat("Semua API Key sudah habis kuota di semua model (Error 429). Lanjutkan besok.")

                else:
                    log_pesan(f"[!] Error server ({response.status_code}) (percobaan {percobaan}/5), ulang dalam 5 detik...", warna=MERAH)
                    time.sleep(5)

            except Exception as e:
                log_pesan(f"[!] Gangguan koneksi (percobaan {percobaan}/5): {e}, ulang dalam 5 detik...", warna=MERAH)
                time.sleep(5)
        else:
            hentikan_darurat("Gagal terhubung ke server setelah 5 kali percobaan.")

def translate_single(text, lebar_maks=None):
    if not text or not isinstance(text, str) or not text.strip():
        return text
    if text.strip() in KAMUS:
        return KAMUS[text.strip()]
    if text.strip() in NAMA_KARAKTER:
        return text

    teks_aman, daftar_kode = amankan_kode(text)

    prompt = (
        "Kamu adalah penerjemah video game profesional. Terjemahkan teks game berikut. " + GAYA + "\n" + info_tambahan([text]) +
        "ATURAN KETAT:\n"
        "1. Pertahankan pemisahan baris (Enter) yang ada.\n"
        "2. DILARANG KERAS mengubah, menghapus, atau menerjemahkan token [[KODE_0]], [[KODE_1]], dst.\n"
        "3. Berikan HANYA hasil terjemahannya saja tanpa penjelasan:\n\n"
        f"{teks_aman}"
    )

    hasil_mentah = panggil_api_gemini(prompt)
    if hasil_mentah is None:
        log_pesan("[INFO] 1 baris dialog sensitif dilewati (mempertahankan teks asli)...", warna=HIJAU)
        catat_gagal("diblokir/terpotong", text)
        return text

    if not kode_lengkap(hasil_mentah, daftar_kode):
        log_pesan(f"[!] Token kode hilang, teks asli dipertahankan: {text!r}", warna=KUNING)
        catat_gagal("kode hilang", text)
        return text

    hasil_pulih = pulihkan_kode(hasil_mentah, daftar_kode)
    return rapikan_hasil_terjemahan(text, hasil_pulih, lebar_maks=lebar_maks)

def translate_batch(daftar_item):
    if not daftar_item:
        return []
    if len(daftar_item) == 1:
        return [translate_single(daftar_item[0][0], daftar_item[0][1])]

    daftar_aman = []
    peta_kode_batch = []

    for teks_asli, _ in daftar_item:
        teks_aman, daftar_kode = amankan_kode(teks_asli)
        daftar_aman.append(teks_aman)
        peta_kode_batch.append(daftar_kode)

    prompt = (
        "Kamu adalah penerjemah video game profesional. Terjemahkan setiap elemen array JSON berikut agar menyatu dengan alur cerita antar elemen. " + GAYA + "\n" + info_tambahan([t for t, _ in daftar_item]) +
        "ATURAN KETAT:\n"
        f"1. Balas dengan array JSON berisi tepat {len(daftar_aman)} string, urutannya sama.\n"
        "2. Jangan menggabungkan atau menghapus elemen. Pertahankan pemisahan baris.\n"
        "3. DILARANG KERAS mengubah, menghapus, atau menerjemahkan token [[KODE_0]], [[KODE_1]], dst.\n\n"
        + json.dumps(daftar_aman, ensure_ascii=False)
    )

    hasil_mentah = panggil_api_gemini(prompt, mode_json=True, jumlah_baris=len(daftar_item))
    if hasil_mentah is None:
        log_pesan("[INFO] Batch terkena filter keamanan, memecah ke mode satuan agar baris aman tetap diterjemahkan...", warna=HIJAU)
        return [translate_single(t, b) for (t, b) in daftar_item]

    try:
        daftar_hasil = json.loads(hasil_mentah)
    except ValueError:
        daftar_hasil = None

    if (not isinstance(daftar_hasil, list) or len(daftar_hasil) != len(daftar_item)
            or not all(isinstance(h, str) and h.strip() for h in daftar_hasil)):
        jumlah = len(daftar_hasil) if isinstance(daftar_hasil, list) else 0
        log_pesan(f"[INFO] Format batch tidak lengkap ({jumlah}/{len(daftar_item)}), membagi dua batch...", warna=HIJAU)
        tengah = len(daftar_item) // 2
        return translate_batch(daftar_item[:tengah]) + translate_batch(daftar_item[tengah:])

    hasil_dict = dict(enumerate(daftar_hasil, 1))

    hasil_akhir = []
    for idx in range(1, len(daftar_item) + 1):
        teks_asli, lebar_maks = daftar_item[idx - 1]
        daftar_kode = peta_kode_batch[idx - 1]
        kunci = teks_asli.strip()
        if kunci in KAMUS or kunci in NAMA_KARAKTER:
            hasil_akhir.append(KAMUS.get(kunci, teks_asli))
            continue
        if not kode_lengkap(hasil_dict[idx], daftar_kode):
            log_pesan("[INFO] Token kode hilang, mengulang teks ini secara satuan...", warna=HIJAU)
            hasil_akhir.append(translate_single(teks_asli, lebar_maks))
            continue
        teks_pulih = pulihkan_kode(hasil_dict[idx], daftar_kode)
        hasil_akhir.append(rapikan_hasil_terjemahan(teks_asli, teks_pulih, lebar_maks=lebar_maks))
    return hasil_akhir

def tulis_json_aman(path, isi, indent=None):
    sementara = path + ".tmp"
    with open(sementara, "w", encoding="utf-8") as f:
        json.dump(isi, f, ensure_ascii=False, indent=indent)
    os.replace(sementara, path)

def simpan_checkpoint(ckpt_path, data_root, blok_sudah):
    try:
        os.makedirs(os.path.dirname(ckpt_path), exist_ok=True)
        tulis_json_aman(ckpt_path, {"blok_sudah": blok_sudah, "data": data_root})
    except Exception as e:
        log_pesan(f"[!] Gagal menyimpan checkpoint: {e}", warna=MERAH)

# --- PENGISIAN DIALOG 401 AMAN DENGAN DETEKSI WAJAH/POLOS ---
def kumpulkan_target_event_list(event_list, targets):
    if not isinstance(event_list, list):
        return
    i = 0
    while i < len(event_list):
        cmd = event_list[i]
        if not isinstance(cmd, dict):
            i += 1
            continue
        code = cmd.get("code")
        params = cmd.get("parameters", [])

        if code == 401 and len(params) > 0 and isinstance(params[0], str):
            grup_cmd = [cmd]
            teks_gabungan = [params[0]]
            j = i + 1
            while j < len(event_list):
                next_cmd = event_list[j]
                if isinstance(next_cmd, dict) and next_cmd.get("code") == 401:
                    next_params = next_cmd.get("parameters", [])
                    if len(next_params) > 0 and isinstance(next_params[0], str):
                        grup_cmd.append(next_cmd)
                        teks_gabungan.append(next_params[0])
                        j += 1
                        continue
                break

            blok_asli = "\n".join(teks_gabungan)
            if blok_asli.strip():
                ada_wajah = False
                nama = ""
                k = i - 1
                if k >= 0 and isinstance(event_list[k], dict) and event_list[k].get("code") == 101:
                    p = event_list[k].get("parameters", [])
                    ada_wajah = bool(len(p) > 0 and p[0])
                    nama = p[4] if len(p) > 4 and p[4] else (f"wajah {p[0]} #{p[1]}" if ada_wajah and len(p) > 1 else "")

                batas_lebar = LEBAR_BARIS_WAJAH if ada_wajah else LEBAR_BARIS_POLOS

                def terapkan_401(hasil_str, gc=grup_cmd, el=event_list, b_lebar=batas_lebar):
                    gabung_bersih = " ".join(hasil_str.split())
                    baris = bungkus_baris_pintar(gabung_bersih, b_lebar).split("\n")
                    while len(baris) < len(gc):
                        baris.append("")
                    for c, t in zip(gc, baris):
                        c["parameters"][0] = t
                    pos = next(n for n, c in enumerate(el) if c is gc[-1]) + 1
                    el[pos:pos] = [
                        {"code": 401, "indent": gc[-1].get("indent", 0), "parameters": [t]}
                        for t in baris[len(gc):]
                    ]

                if nama:
                    terapkan_401.pembicara = nama
                targets.append((blok_asli, batas_lebar, terapkan_401))
            i = j
            continue

        elif code == 108 and params and str(params[0]).strip() == "選択肢ヘルプ":
            # teks bantuan pilihan: baris 408 di bawahnya tampil di layar
            j = i + 1
            while j < len(event_list) and isinstance(event_list[j], dict) and event_list[j].get("code") == 408:
                p408 = event_list[j].get("parameters", [])
                if p408 and isinstance(p408[0], str) and p408[0].strip():
                    def terapkan_bantuan(hasil_str, p=p408):
                        p[0] = " ".join(hasil_str.split())
                    terapkan_bantuan.bantuan = True
                    targets.append((p408[0], None, terapkan_bantuan))
                j += 1

        elif code == 405 and len(params) > 0 and isinstance(params[0], str) and params[0].strip():
            def terapkan_405(hasil_str, p=params):
                p[0] = hasil_str
            targets.append((params[0], LEBAR_BARIS_POLOS, terapkan_405))

        elif code in (355, 655) and len(params) > 0 and isinstance(params[0], str) and POLA_DIALOG_SCRIPT.match(params[0]):
            m = POLA_DIALOG_SCRIPT.match(params[0])
            kalimat = re.sub(r"\\(.)", lambda x: "\n" if x.group(1) == "n" else x.group(1), m.group(3))
            def terapkan_script(hasil_str, p=params, m=m):
                q = m.group(2)
                aman = hasil_str.replace("\\", "\\\\").replace(q, "\\" + q).replace("\n", "\\n")
                p[0] = m.group(1) + aman + m.group(4)
            targets.append((kalimat, None, terapkan_script))

        elif code == 102 and len(params) > 0 and isinstance(params[0], list):
            for idx in range(len(params[0])):
                if isinstance(params[0][idx], str) and params[0][idx].strip():
                    def terapkan_102(hasil_str, lst=params[0], index=idx):
                        lst[index] = hasil_str
                    targets.append((params[0][idx], None, terapkan_102))

        elif code == 101 and len(params) > 4 and isinstance(params[4], str) and params[4].strip():
            def terapkan_101(hasil_str, p=params):
                p[4] = hasil_str
            targets.append((params[4], None, terapkan_101))

        i += 1

def kumpulkan_semua_target(filename, data):
    targets = []
    if filename.startswith("Map") and filename != "MapInfos.json" and isinstance(data, dict):
        if "displayName" in data and isinstance(data["displayName"], str) and data["displayName"].strip():
            def terapkan_dn(hasil_str, d=data):
                d["displayName"] = hasil_str
            targets.append((data["displayName"], None, terapkan_dn))
        for ev in data.get("events", []):
            if isinstance(ev, dict) and "pages" in ev:
                for page in ev["pages"]:
                    if isinstance(page, dict) and "list" in page:
                        kumpulkan_target_event_list(page["list"], targets)

    elif filename.lower() == "scenario.json" and isinstance(data, dict):
        for daftar_perintah in data.values():
            kumpulkan_target_event_list(daftar_perintah, targets)
        # baris komentar pembuat game (//) tidak diterjemahkan
        targets = [t for t in targets if not t[0].lstrip().startswith("//")]

    elif filename == "CommonEvents.json" and isinstance(data, list):
        for ev in data:
            if isinstance(ev, dict) and "list" in ev:
                kumpulkan_target_event_list(ev["list"], targets)

    elif filename == "System.json" and isinstance(data, dict):
        def tambah(wadah, kunci):
            if isinstance(wadah[kunci], str) and wadah[kunci].strip():
                def terapkan(hasil_str, w=wadah, k=kunci):
                    w[k] = hasil_str
                targets.append((wadah[kunci], None, terapkan))
        terms = data.get("terms", {})
        daftar = [terms.get(k) for k in ("basic", "commands", "params")]
        daftar += [data.get(k) for k in ("elements", "skillTypes", "weaponTypes", "armorTypes", "equipTypes")]
        for isi in daftar:
            if isinstance(isi, list):
                for n in range(len(isi)):
                    tambah(isi, n)
        pesan = terms.get("messages")
        if isinstance(pesan, dict):
            for k in pesan:
                tambah(pesan, k)

    elif filename == "Troops.json" and isinstance(data, list):
        for troop in data:
            if isinstance(troop, dict) and "pages" in troop:
                for page in troop["pages"]:
                    if isinstance(page, dict) and "list" in page:
                        kumpulkan_target_event_list(page["list"], targets)

    elif isinstance(data, list):
        target_keys = ["name", "nickname", "profile", "description", "message1", "message2", "message3", "message4"]
        for item in data:
            if isinstance(item, dict):
                for key in target_keys:
                    if key in item and isinstance(item[key], str) and item[key].strip():
                        def terapkan_key(hasil_str, obj=item, k=key):
                            obj[k] = hasil_str
                        bungkus = LEBAR_BARIS_POLOS if key in ("description", "profile") else None
                        targets.append((item[key], bungkus, terapkan_key))

    return targets

def process_json_data(filename, data, ckpt_path, skip_until):
    global total_teks, teks_selesai, waktu_mulai_file, blok_terproses_sesi, file_aktif
    file_aktif = filename
    KONTEKS.clear()
    targets = kumpulkan_semua_target(filename, data)
    # lewati teks yang isinya hanya kode
    targets = [t for t in targets if POLA_KODE_RPGM.sub("", t[0]).strip()]
    total_teks = len(targets)
    teks_selesai = 0
    waktu_mulai_file = time.time()
    blok_terproses_sesi = 0

    if total_teks == 0:
        return

    log_pesan(f"{total_teks} teks perlu diterjemahkan.", warna=CYAN)
    mulai_dari = min(skip_until, total_teks)
    if mulai_dari > 0:
        log_pesan(f"[INFO] Melanjutkan dari checkpoint blok ke-{mulai_dari}/{total_teks}...", warna=HIJAU)
        tampilkan_progres(jumlah_bertambah=mulai_dari, dari_checkpoint=True)

    idx = mulai_dari
    sejak_simpan_terakhir = 0

    while idx < total_teks:
        akhir_batch = min(idx + UKURAN_BATCH, total_teks)
        potongan = targets[idx:akhir_batch]
        daftar_item = [(item[0], item[1]) for item in potongan]
        PEMBICARA.clear()
        for item in potongan:
            PEMBICARA[item[0]] = getattr(item[2], "pembicara", "")

        try:
            hasil_batch = translate_batch(daftar_item)
        except BaseException:
            simpan_checkpoint(ckpt_path, data, idx)
            raise

        for (_, _, fungsi_terapkan), hasil_teks in zip(potongan, hasil_batch):
            fungsi_terapkan(hasil_teks)
        KONTEKS.extend(h for (_, lebar_maks, _), h in zip(potongan, hasil_batch) if lebar_maks)
        del KONTEKS[:-JUMLAH_KONTEKS]

        jumlah_baru = len(potongan)
        idx = akhir_batch
        sejak_simpan_terakhir += jumlah_baru
        tampilkan_progres(jumlah_bertambah=jumlah_baru, dari_checkpoint=False)

        if sejak_simpan_terakhir >= SIMPAN_TIAP_BLOK and idx < total_teks:
            simpan_checkpoint(ckpt_path, data, idx)
            sejak_simpan_terakhir = 0

# --- MODE RAPIKAN ULANG FOLDER HASIL (TANPA API) ---
def rapikan_ulang_hasil():
    pilih_rasio_layar()
    if not os.path.exists(OUTPUT_DIR):
        log_pesan(f"[!] Folder 'hasil' tidak ditemukan: {OUTPUT_DIR}", warna=MERAH)
        return

    files = sorted([f for f in os.listdir(OUTPUT_DIR) if f.endswith(".json")])
    if not files:
        log_pesan(f"[!] Tidak ada file .json di dalam folder 'hasil'.", warna=MERAH)
        return

    skip_files = {"MapInfos.json", "Animations.json", "Tilesets.json"}
    log_pesan(f"=== MERAPIKAN ULANG POTONG BARIS DI FOLDER 'hasil' ({len(files)} file) ===", warna=CYAN)

    total_diubah = 0
    for nomor_file, filename in enumerate(files, 1):
        lapor_file(nomor_file, len(files), filename)
        if filename in skip_files:
            continue
        path = os.path.join(OUTPUT_DIR, filename)
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
        except Exception as e:
            log_pesan(f"[!] Gagal membaca {filename}: {e}", warna=MERAH)
            continue

        targets = kumpulkan_semua_target(filename, data)
        jumlah_dialog = 0
        for teks_lama, lebar_maks, fungsi_terapkan in targets:
            if lebar_maks:
                fungsi_terapkan(teks_lama)
                jumlah_dialog += 1

        if jumlah_dialog > 0:
            tulis_json_aman(path, data, indent=2)
            total_diubah += jumlah_dialog
            log_pesan(f"[RAPI] {filename}: {jumlah_dialog} blok teks dirapikan", warna=HIJAU)

    log_pesan(f"=== SELESAI! Total {total_diubah} blok teks dirapikan. Silakan salin isi folder 'hasil' ke game. ===", warna=HIJAU)

# --- ISI MANUAL ---
MANUAL_FILE = os.path.join(FOLDER, "manual.txt")

def rata(teks):
    return " ".join(teks.split())

def baca_manual():
    isi = {}
    try:
        with open(MANUAL_FILE, "r", encoding="utf-8-sig") as f:
            nama = asli = None
            for baris in f.read().splitlines():
                if baris.startswith("### ") and "|" in baris:
                    nama, asli = baris.split("|", 1)[1].strip(), None
                elif baris.startswith("ASLI:"):
                    asli = baris[5:].strip()
                elif baris.startswith("ARTI:") and nama and asli:
                    isi[(nama, asli)] = baris[5:].strip()
                    asli = None
    except FileNotFoundError:
        pass
    return isi

def buat_manual():
    isi = baca_manual()
    try:
        with open(GAGAL_FILE, "r", encoding="utf-8") as f:
            for baris in f.read().splitlines():
                try:
                    nama, _, teks = baris.split(" | ", 2)
                    isi.setdefault((nama, rata(json.loads(teks))), "")
                except ValueError:
                    continue
    except FileNotFoundError:
        return
    if not isi:
        return
    with open(MANUAL_FILE + ".tmp", "w", encoding="utf-8") as f:
        for n, ((nama, asli), arti) in enumerate(isi.items(), 1):
            f.write(f"### {n} | {nama}\nASLI: {asli}\nARTI: {arti}\n\n")
    os.replace(MANUAL_FILE + ".tmp", MANUAL_FILE)
    log_pesan(f"[MANUAL] {len(isi)} baris ada di manual.txt", warna=KUNING)

def pasang_manual():
    per_file = {}
    for (nama, asli), arti in baca_manual().items():
        if not arti:
            continue
        if sorted(POLA_KODE_RPGM.findall(asli)) != sorted(POLA_KODE_RPGM.findall(arti)):
            log_pesan(f"[!] Kode tidak cocok, dilewati ({nama}): {asli}", warna=MERAH)
            continue
        per_file.setdefault(nama, {})[asli] = arti
    if not per_file:
        log_pesan("[MANUAL] Belum ada baris ARTI yang bisa dipasang.", warna=KUNING)
    for nama, daftar in per_file.items():
        path = os.path.join(OUTPUT_DIR, nama)
        if not os.path.exists(path):
            log_pesan(f"[!] Belum ada di folder hasil: {nama}", warna=MERAH)
            continue
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        terpasang = set()
        for teks, lebar_maks, terapkan in kumpulkan_semua_target(nama, data):
            kunci = rata(teks)
            if kunci in daftar:
                arti = daftar[kunci]
                terapkan(bungkus_baris_pintar(arti, lebar_maks) if lebar_maks else arti)
                terpasang.add(kunci)
        tulis_json_aman(path, data, indent=2)
        log_pesan(f"[MANUAL] {nama}: {len(terpasang)} dari {len(daftar)} baris terpasang", warna=HIJAU)

def terjemah_bantuan():
    """Hanya menerjemahkan teks bantuan pilihan di folder hasil; teks lain tidak disentuh."""
    global DAFTAR_API_KEY, file_aktif
    DAFTAR_API_KEY = muat_api_key(KEY_FILE)
    muat_kamus_dan_nama()
    if not os.path.isdir(OUTPUT_DIR):
        log_pesan(f"[!] Folder hasil tidak ditemukan: {OUTPUT_DIR}", warna=MERAH)
        return
    catatan = os.path.join(FOLDER, "bantuan_selesai.json")
    selesai = set()
    if os.path.exists(catatan):
        with open(catatan, "r", encoding="utf-8") as f:
            selesai = set(json.load(f))
    files = sorted(f for f in os.listdir(OUTPUT_DIR) if f.endswith(".json"))
    total = 0
    for nomor, nama in enumerate(files, 1):
        path = os.path.join(OUTPUT_DIR, nama)
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        targets = [t for t in kumpulkan_semua_target(nama, data)
                   if getattr(t[2], "bantuan", False) and t[0] not in selesai]
        if not targets:
            continue
        file_aktif = nama
        KONTEKS.clear()
        lapor_file(nomor, len(files), nama)
        if not os.path.exists(path + ".bak_bantuan"):
            shutil.copy2(path, path + ".bak_bantuan")
        for i in range(0, len(targets), UKURAN_BATCH):
            potongan = targets[i:i + UKURAN_BATCH]
            for (asli, _, terapkan), hasil in zip(potongan, translate_batch([(t[0], None) for t in potongan])):
                if hasil != asli:
                    terapkan(hasil)
                    selesai.add(" ".join(hasil.split()))
                    total += 1
            tulis_json_aman(path, data, indent=2)
            tulis_json_aman(catatan, sorted(selesai))
            lapor_teks(i + len(potongan), len(targets))
    buat_manual()
    log_pesan(f"[BANTUAN] {total} baris diterjemahkan. Salin isi folder hasil ke folder data game.", warna=HIJAU)

def tulis_info_game(jumlah_file):
    judul = ""
    try:
        with open(os.path.join(INPUT_DIR, "System.json"), "r", encoding="utf-8-sig") as f:
            judul = str(json.load(f).get("gameTitle", "")).strip()
    except (OSError, ValueError, AttributeError):
        pass
    judul = judul or "(judul tidak ditemukan)"
    isi = (
        f"Nama game    : {judul}\n"
        f"Selesai pada : {datetime.now().strftime('%d-%m-%Y %H:%M')}\n"
        f"Versi script : {VERSI}\n"
        f"Jumlah file  : {jumlah_file} file JSON\n"
    )
    for folder in (INPUT_DIR, OUTPUT_DIR):
        try:
            with open(os.path.join(folder, "info_game.txt"), "w", encoding="utf-8") as f:
                f.write(isi)
        except OSError as e:
            log_pesan(f"[!] Gagal membuat info_game.txt: {e}", warna=MERAH)
    log_pesan(f"[INFO] info_game.txt dibuat untuk game: {judul}", warna=HIJAU)

# ===== TEKS TERSISA (naskah tersandi scenario/*.sl + teks MISSION) =====
import glob

POLA_PILIHAN = re.compile(r"(?<= )([^ =]+=)([^ /\r]+)(?=/)")
POLA_MISI = re.compile(r"""(setNextMission\(\s*)(["'])((?:\\.|(?!\2).)*)\2""")

def xor_naskah(s, kunci):
    b = bytearray(s.encode("utf-16-le", "surrogatepass"))
    b[0::2] = bytes(x ^ (kunci & 255) for x in b[0::2])
    return b.decode("utf-16-le", "surrogatepass")

def folder_game(game, nama):
    mv = os.path.join(game, "www", nama)
    return mv if os.path.isdir(mv) else os.path.join(game, nama)

def kunci_naskah(game):
    """Kunci dari pengaturan plugin TS_Decode. None = format tidak dikenal."""
    path = os.path.join(folder_game(game, "js"), "plugins.js")
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        baris = next((b for b in f if '"name":"TS_Decode"' in b), None)
    if baris is None:
        return None
    if '"Decode":"true"' not in baris:
        return 0
    cocok = re.search(r'"Key":"(\d+)"', baris)
    return int(cocok.group(1)) if cocok else 255

def bagian_naskah(baris):
    inti = baris.strip()
    if not inti or inti[0] in ";*":
        return []
    if inti[0] == "@":
        if not inti.startswith("@select "):
            return []
        return [(c.start(2), c.end(2), c.group(2).replace("\u3000", " "))
                for c in POLA_PILIHAN.finditer(baris) if re.search("[A-Za-z]{2}", c.group(2))]
    mulai = len(baris) - len(baris.lstrip())
    nama = re.match(r"\[[^\]]*\]\s*", inti)
    if nama:
        mulai += nama.end()
    teks = baris[mulai:].rstrip()
    if not re.search("[A-Za-z]", teks):
        return []
    bersih = teks.replace("\\n", "\n").replace("\uff03\u30cf\u30fc\u30c8\uff03", "<hati>").replace("\uff03\u306f\u30fc\u3068\uff03", "<hati>")
    return [(mulai, mulai + len(teks), bersih)]

def pasang_naskah(baris, daftar, cache):
    pilihan = baris.lstrip().startswith("@")
    for awal, akhir, teks in reversed(daftar):
        hasil = cache.get(teks)
        if hasil is None:
            continue
        hasil = hasil.replace("<hati>", "\uff03\u30cf\u30fc\u30c8\uff03")
        if pilihan:
            hasil = hasil.replace("\n", " ").replace(" ", "\u3000").replace("/", "-")
        else:
            hasil = hasil.replace("\r", "").replace("\n", "\\n")
            if hasil.startswith(("@", ";", "*", "[")):
                hasil = "\u2026 " + hasil
        baris = baris[:awal] + hasil + baris[akhir:]
    return baris

def terjemah_ke_cache(teks, cache, file_cache):
    baru = [t for t in dict.fromkeys(teks) if t not in cache]
    for i in range(0, len(baru), UKURAN_BATCH):
        kelompok = baru[i:i + UKURAN_BATCH]
        for t, h in zip(kelompok, translate_batch([(t, 9999) for t in kelompok])):
            if h != t:
                cache[t] = h
        lapor_teks(i + len(kelompok), len(baru))
        with open(file_cache + ".tmp", "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
        os.replace(file_cache + ".tmp", file_cache)

def naskah_asli(game):
    ori = os.path.join(game, "scenario_ori")
    return ori if os.path.isdir(ori) else os.path.join(game, "scenario")

def cari_teks(game, cari):
    kunci = kunci_naskah(game)
    ketemu = 0
    for folder in (os.path.join(game, "scenario"), folder_game(game, "data"), folder_game(game, "js")):
        for path in glob.glob(os.path.join(glob.escape(folder), "**", "*"), recursive=True):
            if not path.lower().endswith((".sl", ".json", ".js", ".txt", ".csv")):
                continue
            with open(path, "rb") as f:
                isi = f.read().decode("utf-8-sig", "replace")
            if path.lower().endswith(".sl") and kunci:
                isi = xor_naskah(isi, kunci)
            for no, baris in enumerate(isi.split("\n"), 1):
                posisi = baris.lower().find(cari.lower())
                if posisi >= 0:
                    ketemu += 1
                    if ketemu <= 50:
                        print(f"{os.path.relpath(path, game)} baris {no}: {baris[max(0, posisi - 80):posisi + 80].strip()}")
    print(f"Ditemukan: {ketemu}")

def terjemah_naskah(game, cache, file_cache):
    asli, tujuan = os.path.join(game, "scenario_ori"), os.path.join(game, "scenario")
    if not os.path.isdir(tujuan):
        print("[Naskah] Tidak ada folder scenario, dilewati.")
        return
    kunci = kunci_naskah(game)
    if kunci is None or not glob.glob(os.path.join(glob.escape(tujuan), "**", "*.sl"), recursive=True):
        print("[Naskah] Format folder scenario ini belum didukung, tidak diubah.")
        return
    if not os.path.isdir(asli):
        shutil.copytree(tujuan, asli)
        print("[Naskah] Cadangan dibuat: scenario_ori")
    files = sorted(glob.glob(os.path.join(glob.escape(asli), "**", "*.sl"), recursive=True))
    for no, path in enumerate(files, 1):
        with open(path, "rb") as f:
            baris = xor_naskah(f.read().decode("utf-8"), kunci).split("\n")
        peta = [bagian_naskah(b) for b in baris]
        lapor_file(no, len(files), os.path.basename(path))
        print(f"[{no}/{len(files)}] {os.path.basename(path)}")
        terjemah_ke_cache([t for d in peta for _, _, t in d], cache, file_cache)
        hasil = "\n".join(pasang_naskah(b, d, cache) for b, d in zip(baris, peta))
        with open(os.path.join(tujuan, os.path.relpath(path, asli)), "wb") as f:
            f.write(xor_naskah(hasil, kunci).encode("utf-8"))

def terjemah_misi(game, cache, file_cache):
    def jelajah(o):
        for k, v in (o.items() if isinstance(o, dict) else enumerate(o) if isinstance(o, list) else []):
            if isinstance(v, str):
                yield o, k
            else:
                yield from jelajah(v)

    def lepas(s):
        return re.sub(r"\\(.)", r"\1", s)

    total = 0
    daftar_file = glob.glob(os.path.join(glob.escape(folder_game(game, "data")), "*.json"))
    for nomor_file, path in enumerate(daftar_file, 1):
        lapor_file(nomor_file, len(daftar_file), os.path.basename(path))
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        tempat = [(w, k) for w, k in jelajah(data) if POLA_MISI.search(w[k])]
        sudah = set(cache.values())
        teks = [lepas(c.group(3)) for w, k in tempat for c in POLA_MISI.finditer(w[k])]
        teks = [t for t in teks if re.search("[A-Za-z]", t) and t not in sudah]
        if not teks:
            continue
        terjemah_ke_cache(teks, cache, file_cache)

        def ganti(c):
            hasil = cache.get(lepas(c.group(3)))
            if hasil is None:
                return c.group(0)
            q = c.group(2)
            return c.group(1) + q + hasil.replace("\n", " ").replace("\\", "\\\\").replace(q, "\\" + q) + q

        for w, k in tempat:
            w[k] = POLA_MISI.sub(ganti, w[k])
        if not os.path.exists(path + ".bak_mission"):
            shutil.copy2(path, path + ".bak_mission")
        tulis_json_aman(path, data)
        total += len(teks)
    print(f"[Misi] {total} teks misi diterjemahkan.")

POLA_INGGRIS = re.compile(
    r"\b(the|you|your|and|is|are|was|what|where|why|how|he|she|his|her|it's|i'm|my|we|they|not|don't|can't|of|this|that|here|there|with|have|has|will|let's|good|please|thank|thanks|open|night|morning)\b",
    re.IGNORECASE)

def cari_akar_game(game):
    """Kalau yang dipilih folder induk, turun ke subfolder yang berisi game."""
    def ada(p):
        return os.path.isfile(os.path.join(folder_game(p, "data"), "System.json"))
    if ada(game):
        return game
    calon = [os.path.join(game, n) for n in os.listdir(game)]
    calon = [p for p in calon if os.path.isdir(p) and ada(p)]
    if len(calon) == 1:
        print(f"[Info] Memakai subfolder game: {calon[0]}")
        return calon[0]
    sys.exit("Folder game tidak dikenali. Pilih folder yang berisi file .exe game.")

def scan_inggris(game):
    hasil = []
    def cek(sumber, tempat, teks):
        if POLA_INGGRIS.search(POLA_KODE_RPGM.sub(" ", teks)):  # \is, \c dll. bukan kata Inggris
            hasil.append(f"{sumber} | {tempat} | {' '.join(teks.split())[:150]}")

    def jelajah(o, jalur, sumber):
        if isinstance(o, dict):
            audio = "volume" in o and "pitch" in o  # nama file suara, jangan diterjemahkan
            for k, v in o.items():
                if audio and k == "name":
                    continue
                kode = f"(kode {o.get('code')})" if k == "parameters" and "code" in o else ""
                jelajah(v, f"{jalur}{kode}.{k}", sumber)
        elif isinstance(o, list):
            bantuan = False  # baris 408 di bawah 選択肢ヘルプ tampil di layar
            for i, v in enumerate(o):
                kode = v.get("code") if isinstance(v, dict) else None
                if kode == 108:
                    p = v.get("parameters") or [""]
                    bantuan = str(p[0]).strip() == "選択肢ヘルプ"
                elif kode != 408:
                    bantuan = False
                # komentar, kondisi, dan label cabang pilihan tidak tampil di game
                if kode in (108, 111, 402) or (kode == 408 and not bantuan):
                    continue
                jelajah(v, f"{jalur}[{i}]", sumber)
        elif isinstance(o, str):
            misi = [c.group(3) for c in POLA_MISI.finditer(o)]
            if misi:
                for t in misi:
                    cek(sumber, jalur + " (misi)", t)
            elif " " in o and not re.search(r"\$|this\.|\);|\.png|\.ogg", o):
                cek(sumber, jalur, o)

    for path in glob.glob(os.path.join(glob.escape(folder_game(game, "data")), "*.json")):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                jelajah(json.load(f), "", os.path.relpath(path, game))
        except (OSError, ValueError) as e:
            print(f"[!] Tidak terbaca: {os.path.basename(path)} ({e})")

    kunci = kunci_naskah(game)
    naskah = glob.glob(os.path.join(glob.escape(os.path.join(game, "scenario")), "**", "*.sl"), recursive=True)
    if naskah and kunci is None:
        print("[!] Format naskah scenario belum didukung, tidak ikut discan.")
    elif naskah:
        for path in naskah:
            with open(path, "rb") as f:
                isi = xor_naskah(f.read().decode("utf-8", "replace"), kunci)
            for no, baris in enumerate(isi.split("\n"), 1):
                for _, _, teks in bagian_naskah(baris):
                    cek(os.path.relpath(path, game), f"baris {no}", teks)

    pasti = len(hasil)
    for path in glob.glob(os.path.join(glob.escape(folder_game(game, "js")), "plugins", "*.js")):
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            for no, baris in enumerate(f, 1):
                if baris.lstrip().startswith(("//", "*", "/*")):
                    continue
                for c in re.finditer(r"""(["'])((?:\\.|(?!\1).)*)\1""", baris):
                    if " " in c.group(2).strip():
                        cek(os.path.relpath(path, game), f"baris {no}", c.group(2))

    nama = re.sub(r"\W+", "_", os.path.basename(os.path.normpath(game))) or "game"
    laporan = os.path.join(FOLDER, f"laporan_scan_{nama}.txt")
    with open(laporan, "w", encoding="utf-8-sig") as f:
        f.write("=== DATA DAN NASKAH ===\n" + "\n".join(hasil[:pasti]))
        f.write("\n\n=== PLUGIN JS (bisa jadi bukan teks tampilan) ===\n" + "\n".join(hasil[pasti:]) + "\n")
    for baris in hasil[:30]:
        print(baris)
    print(f"[Scan] Data/naskah: {pasti} | Plugin JS: {len(hasil) - pasti}")
    print(f"[Scan] Laporan lengkap: {laporan}")

def mode_teks_tersisa(argumen):
    global DAFTAR_API_KEY, INPUT_DIR
    mode, game = argumen[0].lower(), cari_akar_game(argumen[1])
    if mode == "scan":
        scan_inggris(game)
        return
    if mode == "cari":
        cari_teks(game, argumen[2])
        return
    DAFTAR_API_KEY = muat_api_key(KEY_FILE)
    INPUT_DIR = folder_game(game, "data")
    muat_kamus_dan_nama()
    # cache dipisah per game
    nama = re.sub(r"\W+", "_", os.path.basename(os.path.normpath(game))) or "game"
    file_cache = os.path.join(FOLDER, f"cache_sisa_{nama}.json")
    cache = {}
    if os.path.exists(file_cache):
        with open(file_cache, "r", encoding="utf-8") as f:
            cache = json.load(f)
    terjemah_misi(game, cache, file_cache)
    terjemah_naskah(game, cache, file_cache)
    print("=== TEKS TERSISA SELESAI ===")

def terjemah_csv(ulang=False):
    """Terjemahkan kolom 'en' game_messages.csv, hasil ke hasil_csv/."""
    global DAFTAR_API_KEY
    import csv
    sumber = os.path.join(FOLDER, "game_messages.csv")
    tujuan = os.path.join(FOLDER, "hasil_csv", "game_messages.csv")
    file_cache = os.path.join(FOLDER, "cache_csv.json")
    lebar, per_kirim = 62, 25
    if not os.path.exists(sumber):
        log_pesan(f"File tidak ditemukan: {sumber}", warna=MERAH)
        return
    csv.field_size_limit(10**8)
    with open(sumber, encoding="utf-8-sig", newline="") as f:
        baris = list(csv.reader(f))
    if not baris or "en" not in baris[0]:
        log_pesan("Kolom 'en' tidak ada di game_messages.csv", warna=MERAH)
        return
    kol = baris[0].index("en")
    try:
        with open(file_cache, encoding="utf-8") as f:
            cache = json.load(f)
    except FileNotFoundError:
        cache = {}
    if ulang:
        cache = {k: v for k, v in cache.items() if k != v}
    antre = list(dict.fromkeys(
        r[kol] for r in baris[1:]
        if len(r) > kol and r[kol] not in cache and POLA_KODE_RPGM.sub("", r[kol]).strip()))
    DAFTAR_API_KEY = muat_api_key(KEY_FILE)
    muat_kamus_dan_nama()
    KONTEKS.clear()
    PEMBICARA.clear()
    log_pesan(f"{len(antre)} teks CSV perlu diterjemahkan.", warna=CYAN)
    for i in range(0, len(antre), per_kirim):
        potong = antre[i:i + per_kirim]
        hasil = translate_batch([(t, lebar) for t in potong])
        cache.update(zip(potong, hasil))
        tulis_json_aman(file_cache, cache)
        KONTEKS[:] = hasil[-JUMLAH_KONTEKS:]
        lapor_teks(i + len(potong), len(antre))
    for r in baris[1:]:
        if len(r) > kol:
            r[kol] = cache.get(r[kol], r[kol])
    os.makedirs(os.path.dirname(tujuan), exist_ok=True)
    with open(tujuan, "w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(baris)
    sisa = [k for k, v in cache.items() if k == v]
    with open(os.path.join(FOLDER, "belum_diterjemahkan.txt"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(sisa))
    log_pesan(f"{len(sisa)} teks masih sama dengan aslinya (lihat belum_diterjemahkan.txt).", warna=KUNING)
    log_pesan(f"=== SEMUA PROSES SELESAI! Hasil: {tujuan} ===", warna=HIJAU)

def main():
    global total_teks, DAFTAR_API_KEY
    argumen = [a.lower() for a in sys.argv[1:]]

    if argumen[:1] in (["sisa"], ["cari"], ["scan"]):
        mode_teks_tersisa(sys.argv[1:])
        return

    if argumen[:1] in (["csv"], ["csv_ulang"]):
        terjemah_csv(argumen[0] == "csv_ulang")
        return

    if argumen[:1] == ["bantuan"]:
        terjemah_bantuan()
        return

    if MODE_RAPIKAN or "rapikan" in argumen:
        rapikan_ulang_hasil()
        return

    if MODE_PASANG or "pasang" in argumen:
        pilih_rasio_layar()
        pasang_manual()
        return

    DAFTAR_API_KEY = muat_api_key(KEY_FILE)
    kunci_valid = [k for k in DAFTAR_API_KEY if k.strip() and not k.startswith("MASUKKAN_")]
    if not kunci_valid:
        print(f"{MERAH}DAFTAR_API_KEY masih kosong!{RESET}")
        return

    if not os.path.exists(INPUT_DIR):
        log_pesan(f"Folder tidak ditemukan: {INPUT_DIR}", warna=MERAH)
        return

    pilih_rasio_layar()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(CHECKPOINT_DIR, exist_ok=True)
    skip_files = {"MapInfos.json", "Animations.json", "Tilesets.json"}

    files = sorted([f for f in os.listdir(INPUT_DIR) if f.endswith(".json")])
    if not files:
        log_pesan(f"Tidak ada file .json di: {INPUT_DIR} (PC tidak dimatikan)", warna=MERAH)
        return
    jumlah_diterjemahkan = 0
    muat_kamus_dan_nama()

    log_pesan(f"=== Penerjemah RPG Maker v{VERSI} | {len(kunci_valid)} key ===", warna=CYAN)
    log_pesan(f"{len(files)} file JSON | model {DAFTAR_MODEL[0]}, cadangan {DAFTAR_MODEL[1]}", warna=CYAN)

    for nomor_file, filename in enumerate(files, 1):
        lapor_file(nomor_file, len(files), filename)
        out_path = os.path.join(OUTPUT_DIR, filename)
        in_path = os.path.join(INPUT_DIR, filename)
        ckpt_path = os.path.join(CHECKPOINT_DIR, filename + ".ckpt")

        if os.path.exists(out_path):
            log_pesan(f"[LEWATI]  {filename} (sudah selesai di folder hasil)", warna=HIJAU)
            continue

        skip_until = 0
        if os.path.exists(ckpt_path):
            try:
                with open(ckpt_path, "r", encoding="utf-8") as cf:
                    ckpt = json.load(cf)
                skip_until = ckpt.get("blok_sudah", 0)
                data = ckpt.get("data")
                if data is None:
                    raise ValueError("Data checkpoint kosong")
            except Exception:
                skip_until = 0
                with open(in_path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
        else:
            with open(in_path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)

        if filename in skip_files:
            log_pesan(f"[SALIN]   {filename} (file sistem, disalin tanpa diubah)", warna=HIJAU)
        else:
            log_pesan(f"\n[PROSES]  {filename}", warna=CYAN)
            total_teks = 0
            process_json_data(filename, data, ckpt_path, skip_until)
            jumlah_diterjemahkan += total_teks > 0

        tulis_json_aman(out_path, data, indent=2)

        if os.path.exists(ckpt_path):
            os.remove(ckpt_path)

        log_pesan(f"[SELESAI] Tersimpan: {out_path}", warna=HIJAU)

    buat_manual()
    tulis_info_game(len(files))
    log_pesan("=== SEMUA PROSES SELESAI! Silakan salin isi folder 'hasil' ke folder 'data' game Anda. ===", warna=HIJAU)

    if MATIKAN_PC and jumlah_diterjemahkan > 0 and sys.platform == "win32":
        log_pesan(f"[MATIKAN] PC akan mati dalam {JEDA_MATI_DETIK} detik. Batalkan dengan perintah: shutdown /a", warna=KUNING)
        os.system(f"shutdown /s /f /t {JEDA_MATI_DETIK}")

def jalankan_mesin(folder, argumen):
    global FOLDER, KEY_FILE, INPUT_DIR, OUTPUT_DIR, CHECKPOINT_DIR, LOG_FILE, KAMUS_FILE, GAGAL_FILE, MANUAL_FILE
    FOLDER = folder
    KEY_FILE, KAMUS_FILE, GAGAL_FILE, MANUAL_FILE, LOG_FILE = (os.path.join(folder, n) for n in (
        "api_keys.txt", "kamus.txt", "gagal.txt", "manual.txt", "log_translate.txt"))
    INPUT_DIR, OUTPUT_DIR, CHECKPOINT_DIR = (os.path.join(folder, n) for n in ("data", "hasil", "temp_checkpoint"))
    sys.argv = [sys.argv[0]] + argumen
    main()

# ===== TOOLTIP =====
# Peringatan "mungkin macet" jika tidak ada aktivitas selama ini (detik)
BATAS_DIAM_DETIK = 600

class ToolTip:
    """Tooltip sederhana saat mouse hover di widget."""
    def __init__(self, widget, text, delay=400):
        self.widget = widget
        self.text = text
        self.delay = delay
        self.tipwindow = None
        self.id_after = None
        widget.bind("<Enter>", self._schedule)
        widget.bind("<Leave>", self._hide)
        widget.bind("<ButtonPress>", self._hide)

    def _schedule(self, event=None):
        self._cancel()
        self.id_after = self.widget.after(self.delay, self._show)

    def _cancel(self):
        if self.id_after:
            self.widget.after_cancel(self.id_after)
            self.id_after = None

    def _show(self):
        if self.tipwindow:
            return
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tipwindow = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        label = tk.Label(
            tw, text=self.text, justify="left", background="#ffffe0",
            relief="solid", borderwidth=1, font=("Segoe UI", 8),
            padx=6, pady=4, wraplength=320
        )
        label.pack()

    def _hide(self, event=None):
        self._cancel()
        if self.tipwindow:
            self.tipwindow.destroy()
            self.tipwindow = None


# ===== APLIKASI =====
class RPGMSuiteApp:
    def __init__(self, root):
        self.root = root
        self.root.title(f"RPG Maker MV/MZ All-in-One Suite v{VERSI_SUITE}")
        self.root.geometry("860x800")
        self.root.minsize(820, 680)
        self.root.resizable(True, True)

        self.work_dir = tk.StringVar(value=FOLDER_APP)
        self.game_dir = tk.StringVar()
        self.rasio_var = tk.StringVar(value="Standar (4:3)")
        self.matikan_pc_var = tk.BooleanVar(value=False)
        self.api_key_js = tk.StringVar()
        self.model_js = tk.StringVar(value="gemini-2.5-flash")
        self.judul_font_var = tk.StringVar()

        self.is_running = False
        self.stop_flag = False

        self._build_ui()
        self.log(f"=== RPG Maker All-in-One Suite v{VERSI_SUITE} siap digunakan ===")
        self.log("Pilih tab modul di atas, lalu ikuti keterangan di masing-masing tab.")

    def _build_ui(self):
        # --- Header singkat ---
        hdr = tk.Frame(self.root)
        hdr.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(
            hdr,
            text=f"RPG Maker MV/MZ All-in-One Suite  •  v{VERSI_SUITE}",
            font=("Segoe UI", 11, "bold"),
            fg="#1a237e"
        ).pack(side="left")
        tk.Label(
            hdr,
            text="JSON + Manual + Plugin JS + Font",
            font=("Segoe UI", 9),
            fg="#546e7a"
        ).pack(side="right")

        nb = ttk.Notebook(self.root)
        nb.pack(fill="x", padx=10, pady=6)

        self.tab_json = ttk.Frame(nb, padding=10)
        self.tab_manual = ttk.Frame(nb, padding=10)
        self.tab_js = ttk.Frame(nb, padding=10)
        self.tab_font = ttk.Frame(nb, padding=10)
        self.tab_sisa = ttk.Frame(nb, padding=10)
        self.cari_var = tk.StringVar()

        nb.add(self.tab_json, text=" 1. Translate JSON (v2.8) ")
        # tab pengisi manual.txt diganti jendela "Isi Manual" di Tab 1
        nb.add(self.tab_js, text=" 2. Scan & Plugin JS ")
        nb.add(self.tab_font, text=" 3. Pengganti Font (v2.4) ")
        nb.add(self.tab_sisa, text=" 4. Teks Tersisa ")

        self.tab_csv = ttk.Frame(nb, padding=10)
        nb.add(self.tab_csv, text=" 5. Translate CSV ")
        self._init_tab_csv()
        self.tab_cari = ttk.Frame(nb, padding=10)
        nb.add(self.tab_cari, text=" 6. Cari Teks ")
        self._init_tab_cari()

        self._init_tab_json()
        self._init_tab_js()
        self._init_tab_font()
        self._init_tab_sisa()

        frame_prog = tk.LabelFrame(self.root, text="Proses", padx=8, pady=4)
        frame_prog.pack(fill="x", padx=10, pady=(0, 4))
        frame_prog.columnconfigure(1, weight=1)

        def buat_bar(baris, judul):
            tk.Label(frame_prog, text=judul, width=8, anchor="w").grid(row=baris, column=0)
            bar = ttk.Progressbar(frame_prog, maximum=100, mode="determinate")
            bar.grid(row=baris, column=1, sticky="ew", pady=2)
            info = tk.StringVar(value="-")
            tk.Label(frame_prog, textvariable=info, width=30, anchor="w").grid(row=baris, column=2, padx=(8, 0))
            return bar, info

        self.bar_file, self.info_file = buat_bar(0, "File ini")
        self.bar_total, self.info_total = buat_bar(1, "Total")
        self.info_waktu = tk.StringVar(value="Belum ada proses")
        tk.Label(frame_prog, textvariable=self.info_waktu, anchor="w", font=("Segoe UI", 8)).grid(row=2, column=0, columnspan=3, sticky="w")
        self.file_ke, self.file_total = 0, 0
        self.teks_sisa_waktu = ""

        frame_log = tk.LabelFrame(self.root, text="Log Aktivitas & Progres", padx=8, pady=6)
        frame_log.pack(fill="both", expand=True, padx=10, pady=(0, 4))

        self.log_box = scrolledtext.ScrolledText(frame_log, height=10, state="disabled", font=("Consolas", 9))
        self.log_box.pack(fill="both", expand=True)

        # --- Status bar ---
        self.status_var = tk.StringVar(value="Siap • Pilih modul di tab atas")
        status = tk.Label(
            self.root, textvariable=self.status_var, anchor="w",
            relief="sunken", font=("Segoe UI", 8), fg="#37474f", padx=6
        )
        status.pack(fill="x", side="bottom", padx=0, pady=0)

    def log(self, pesan):
        self.waktu_aktivitas = time.time()
        if pesan.lstrip().startswith(("[ERROR]", "[Error]", "[BERHENTI AMAN]", "Traceback")):
            self.pesan_gagal = pesan.strip()
        elif pesan.lstrip().startswith(("[Selesai]", "[AMAN]", "[Cek]", "=== SEMUA")):
            self.pesan_akhir = pesan.strip()
        self.log_box.configure(state="normal")
        self.log_box.insert(tk.END, pesan + "\n")
        self.log_box.see(tk.END)
        self.log_box.configure(state="disabled")
        self.root.update_idletasks()

    def set_status(self, teks):
        self.status_var.set(teks)
        self.root.update_idletasks()

    # ----- Bar progres -----
    def mulai_progres(self):
        self.file_ke, self.file_total = 0, 0
        self.teks_sisa_waktu = ""
        self.ada_progres = False
        self.waktu_mulai = time.time()
        self.waktu_aktivitas = time.time()
        self.sudah_diingatkan = False
        self.pesan_gagal = ""
        self.pesan_akhir = ""
        self.info_file.set("Sedang bekerja...")
        self.info_total.set("-")
        self.bar_total["value"] = 0
        # Bergerak bolak-balik sampai jumlah pekerjaan diketahui
        self.bar_file.configure(mode="indeterminate")
        self.bar_file.start(15)
        self._detak()

    def _detak(self):
        if not self.is_running:
            return
        teks = "Berjalan " + format_jam(time.time() - self.waktu_mulai)
        if self.teks_sisa_waktu:
            teks += " | file ini: " + self.teks_sisa_waktu
        self.info_waktu.set(teks)
        # Pengawas macet: ingatkan sekali jika lama tidak ada aktivitas
        if not self.sudah_diingatkan and time.time() - self.waktu_aktivitas > BATAS_DIAM_DETIK:
            self.sudah_diingatkan = True
            self.root.after(0, self._popup, "warning", "Proses mungkin macet",
                            f"Tidak ada aktivitas selama {BATAS_DIAM_DETIK // 60} menit.\nCek log. Tekan Hentikan lalu jalankan lagi jika macet.")
        self.root.after(1000, self._detak)

    def _isi_bar_file(self, persen, keterangan):
        self.bar_file.stop()
        self.bar_file.configure(mode="determinate")
        self.bar_file["value"] = persen
        self.info_file.set(keterangan)
        self.ada_progres = True

    def set_progres(self, selesai, total, satuan="teks"):
        if total <= 0:
            return
        persen = min(100.0, selesai / total * 100)
        self._isi_bar_file(persen, f"{persen:.1f}% ({selesai}/{total} {satuan})")
        if self.file_total:
            semua = (self.file_ke - 1 + persen / 100) / self.file_total * 100
            self.bar_total["value"] = semua
            self.info_total.set(f"{semua:.1f}% (file {self.file_ke}/{self.file_total})")
        else:
            self.bar_total["value"] = persen
            self.info_total.set(f"{persen:.1f}%")

    def set_file(self, ke, total, nama):
        self.file_ke, self.file_total = ke, total
        self.teks_sisa_waktu = ""
        self._isi_bar_file(0, nama[:30])
        semua = (ke - 1) / total * 100
        self.bar_total["value"] = semua
        self.info_total.set(f"{semua:.1f}% (file {ke}/{total})")

    def baca_progres(self, baris):
        """Ubah output mesin menjadi isi bar. True = baris penanda, tidak perlu masuk log."""
        self.waktu_aktivitas = time.time()
        if baris.startswith("##FILE|"):
            _, ke, total, nama = baris.split("|", 3)
            self.set_file(int(ke), int(total), nama)
            return True
        if baris.startswith("##TEKS|"):
            _, selesai, total = baris.split("|")
            self.set_progres(int(selesai), int(total))
            return True
        cocok = re.match(r"\s*[\d.]+% \((\d+)/(\d+)\) \|.*\| (.+)$", baris)
        if cocok:
            self.teks_sisa_waktu = cocok.group(3)
            self.set_progres(int(cocok.group(1)), int(cocok.group(2)))
        return False

    def akhiri_progres(self, status):
        self.bar_file.stop()
        self.bar_file.configure(mode="determinate")
        if not self.ada_progres:
            self.bar_file["value"] = 0
            self.info_file.set(status)
        self.info_waktu.set(f"{status} | lama {format_jam(time.time() - self.waktu_mulai)}")

    def jalankan_thread(self, func, nama="Proses"):
        if self.is_running:
            messagebox.showwarning("Sibuk", "Tunggu proses yang sedang berjalan selesai dulu.")
            return
        self.is_running = True
        self.stop_flag = False
        self.set_status(f"Berjalan: {nama}...")
        self.mulai_progres()
        threading.Thread(target=self._wrap_thread, args=(func, nama), daemon=True).start()

    def _popup(self, jenis, judul, isi):
        self.root.bell()
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.attributes("-topmost", False)
        {"info": messagebox.showinfo, "warning": messagebox.showwarning,
         "error": messagebox.showerror}[jenis](judul, isi, parent=self.root)

    def _wrap_thread(self, func, nama="Proses"):
        try:
            func()
        except BaseException as e:  # termasuk sys.exit()
            self.log(f"[ERROR] {type(e).__name__}: {e}")
        finally:
            if self.stop_flag:
                jenis, status, isi = "warning", "Dihentikan", "Proses dihentikan."
            elif self.pesan_gagal:
                jenis, status, isi = "error", "Error", "Proses terhenti karena error:\n\n" + self.pesan_gagal[:600]
            else:
                jenis, status, isi = "info", "Selesai", "Proses selesai.\n\n" + self.pesan_akhir[:600]
            self.is_running = False
            self.set_status(f"{status}: {nama}")
            self.akhiri_progres(self.status_var.get())
            isi += f"\n\nLama: {format_jam(time.time() - self.waktu_mulai)}"
            self.root.after(0, self._popup, jenis, f"{status}: {nama}", isi)

    def _buat_desc(self, parent, teks):
        """Label keterangan fungsi modul (warna abu-abu, wrap)."""
        lbl = tk.Label(
            parent, text=teks, justify="left", anchor="w",
            font=("Segoe UI", 8), fg="#455a64", wraplength=800,
            bg="#f5f7fa", relief="groove", padx=8, pady=5
        )
        lbl.pack(fill="x", pady=(0, 8))
        return lbl

    def _init_tab_json(self):
        self._buat_desc(
            self.tab_json,
            "FUNGSI MODUL: Menerjemahkan seluruh file JSON data game RPG Maker (Map, CommonEvents, System, "
            "Actors, Items, Skills, dll) ke Bahasa Indonesia memakai Gemini API. "
            "Mendukung proteksi kode control (\\C, \\N, dll), checkpoint otomatis, kamus, konteks dialog, "
            "dan wrapping baris sesuai rasio layar. Hasil disimpan di folder 'hasil/'.\n\n"
            "ALUR KERJA YANG DISARANKAN:\n"
            "1. Mulai Translate JSON  →  2. Jika ada yang gagal, buka Tab 2 (Isi Otomatis manual.txt)  →  "
            "3. Kembali ke sini, klik 'Pasang manual.txt'  →  4. (Opsional) Rapikan Potong Baris"
        )

        f1 = tk.Frame(self.tab_json)
        f1.pack(fill="x", pady=2)
        tk.Label(f1, text="Folder Proyek (berisi data/, api_keys.txt, kamus.txt):").pack(anchor="w")
        row = tk.Frame(f1)
        row.pack(fill="x")
        tk.Entry(row, textvariable=self.work_dir, width=88).pack(side="left", padx=(0, 6))
        btn_pilih = tk.Button(row, text="Pilih...", command=lambda: self._pilih_dir(self.work_dir))
        btn_pilih.pack(side="left")
        ToolTip(btn_pilih, "Pilih folder proyek yang berisi folder data/, api_keys.txt, dan kamus.txt")

        f2 = tk.Frame(self.tab_json)
        f2.pack(fill="x", pady=6)
        tk.Label(f2, text="Rasio Kotak Dialog:").pack(side="left")
        cb = ttk.Combobox(f2, textvariable=self.rasio_var, values=list(KONFIG_RASIO.keys()), state="readonly", width=22)
        cb.pack(side="left", padx=8)
        ToolTip(cb, "Portrait = HP/Portrait mode | Standar = 4:3 klasik | Widescreen = 16:9 modern")
        chk = tk.Checkbutton(f2, text="Matikan PC otomatis setelah selesai", variable=self.matikan_pc_var)
        chk.pack(side="left", padx=15)
        ToolTip(chk, "Hanya aktif di Windows. PC akan mati 5 menit setelah translate selesai sukses.")

        f3 = tk.Frame(self.tab_json)
        f3.pack(fill="x", pady=6)

        btn1 = tk.Button(f3, text="Mulai Translate JSON", bg="#dff7e2", width=19, height=2,
                         command=lambda: self.jalankan_thread(self.proses_json_v28, "Translate JSON"))
        btn1.pack(side="left", padx=4)
        ToolTip(btn1, "Mulai menerjemahkan semua file JSON di folder data/.\n"
                      "Butuh api_keys.txt berisi Gemini API key.\nCheckpoint tersimpan otomatis.")

        btn2 = tk.Button(f3, text="Rapikan Potong Baris", bg="#e1f0ff", width=18, height=2,
                         command=lambda: self.jalankan_thread(self.rapikan_hasil_v28, "Rapikan baris"))
        btn2.pack(side="left", padx=4)
        ToolTip(btn2, "Rapikan ulang panjang baris dialog di folder 'hasil/' sesuai rasio yang dipilih.\n"
                      "Tidak memakai API, aman dijalankan kapan saja.")

        b_isi = tk.Button(f3, text="Isi Manual", bg="#eadcf8", width=14, height=2, command=self.buka_isi_manual)
        b_isi.pack(side="left", padx=4)
        ToolTip(b_isi, "Membuka jendela pengisi manual.txt.")

        btn3 = tk.Button(f3, text="Pasang manual.txt", bg="#fff4d9", width=15, height=2,
                         command=lambda: self.jalankan_thread(self.pasang_manual_v28, "Pasang manual"))
        btn3.pack(side="left", padx=4)
        ToolTip(btn3, "Memasang terjemahan dari manual.txt ke file JSON di folder 'hasil/'.\n"
                      "Lakukan SETELAH mengisi ARTI lewat tombol Isi Manual.\n"
                      "Ini yang benar-benar mengubah data game.")

        btn4 = tk.Button(f3, text="Hentikan Aman", fg="#b71c1c", width=13, height=2, command=self._hentikan)
        btn4.pack(side="left", padx=4)
        ToolTip(btn4, "Hentikan proses setelah batch saat ini selesai.\nCheckpoint tetap tersimpan.")

    def _init_tab_csv(self):
        t = self.tab_csv
        self._buat_desc(t, "Terjemahkan kolom 'en' di game_messages.csv. Salin CSV asli ke Folder Proyek (Tab 1). "
                           "Hasil ada di hasil_csv/. Tutup game sebelum memasang.")
        baris = ttk.Frame(t)
        baris.pack(fill="x", pady=2)
        for teks, perintah in (
                ("Mulai Translate CSV", lambda: self.jalankan_thread(lambda: self._jalankan_skrip_v28("csv"), "Translate CSV")),
                ("Coba Ulang yang Belum", lambda: self.jalankan_thread(lambda: self._jalankan_skrip_v28("csv_ulang"), "Coba ulang CSV")),
                ("Cek Kepanjangan", self.csv_cek_panjang),
                ("Pasang ke Game", self.csv_pasang),
                ("Kembalikan Asli", self.csv_pulihkan),
                ("Hentikan", self._hentikan)):
            ttk.Button(baris, text=teks, command=perintah).pack(side="left", padx=2)
        baris = ttk.Frame(t)
        baris.pack(fill="x", pady=2)
        ttk.Label(baris, text="Folder Utama Game:", width=20).pack(side="left")
        ttk.Entry(baris, textvariable=self.game_dir).pack(side="left", fill="x", expand=True)
        ttk.Button(baris, text="Pilih...", command=lambda: self._pilih_dir(self.game_dir)).pack(side="left", padx=4)

    def _init_tab_cari(self):
        t = self.tab_cari
        self._buat_desc(t, "Cari di folder data, js, scenario, dan game_messages.csv. Hanya hasil [CSV] yang bisa "
                           "diedit (setelah Translate CSV). Hasil lain menampilkan lokasinya saja.")
        for label, var, teks, perintah in (
                ("Folder Proyek:", self.work_dir, "Pilih...", lambda: self._pilih_dir(self.work_dir)),
                ("Folder Utama Game:", self.game_dir, "Pilih...", lambda: self._pilih_dir(self.game_dir)),
                ("Cari teks / kunci:", self.cari_var, "Cari", self.cari_semua)):
            baris = ttk.Frame(t)
            baris.pack(fill="x", pady=2)
            ttk.Label(baris, text=label, width=20).pack(side="left")
            isian = ttk.Entry(baris, textvariable=var)
            isian.pack(side="left", fill="x", expand=True)
            ttk.Button(baris, text=teks, command=perintah).pack(side="left", padx=4)
        isian.bind("<Return>", lambda e: self.cari_semua())
        self.csv_daftar = tk.Listbox(t, height=6, exportselection=False)
        self.csv_daftar.pack(fill="x", pady=2)
        self.csv_daftar.bind("<<ListboxSelect>>", lambda e: self.csv_pilih())
        self.csv_asli = ttk.Label(t, text="Asli: -", wraplength=800, justify="left")
        self.csv_asli.pack(fill="x")
        self.csv_edit = tk.Text(t, height=4, wrap="word", state="disabled")
        self.csv_edit.pack(fill="x", pady=2)
        self.tombol_simpan = ttk.Button(t, text="Simpan Perubahan", command=self.csv_simpan, state="disabled")
        self.tombol_simpan.pack(side="left")
        ttk.Button(t, text="Pasang CSV ke Game", command=self.csv_pasang).pack(side="left", padx=6)
        self.csv_temuan = []
        self.csv_terpilih = None

    def _csv_path(self, *bagian):
        return os.path.join(self.work_dir.get().strip(), *bagian)

    def _csv_baca(self, path):
        import csv
        csv.field_size_limit(10**8)
        with open(path, encoding="utf-8-sig", newline="") as f:
            return list(csv.reader(f))

    def _csv_muat(self):
        """(baris asli, baris hasil, indeks kolom en) atau None."""
        try:
            asli = self._csv_baca(self._csv_path("game_messages.csv"))
            hasil = self._csv_baca(self._csv_path("hasil_csv", "game_messages.csv"))
            kol = asli[0].index("en")
            if len(asli) != len(hasil):
                raise ValueError("jumlah baris CSV asli dan hasil berbeda")
        except (OSError, ValueError, IndexError) as e:
            messagebox.showwarning("CSV", f"Selesaikan Translate CSV dulu.\n{e}")
            return None
        return asli, hasil, kol

    def cari_semua(self):
        kata = self.cari_var.get().strip().lower()
        game = self.game_dir.get().strip()
        if not kata or not os.path.isdir(game):
            messagebox.showwarning("Cari", "Pilih Folder Utama Game dan isi teks yang dicari.")
            return
        self.csv_daftar.delete(0, "end")
        self.csv_temuan = []  # (keterangan, teks asli, arti; None = tidak bisa diedit)
        self._tampilkan("-", None)

        def tambah(judul, temuan):
            self.csv_temuan.append(temuan)
            self.csv_daftar.insert("end", judul)

        # 1) game_messages.csv
        sumber = self._csv_path("game_messages.csv")
        if not os.path.isfile(sumber):
            sumber = os.path.join(game, "game_messages.csv")
        hasil_path = self._csv_path("hasil_csv", "game_messages.csv")
        try:
            if os.path.isfile(sumber):
                asli = self._csv_baca(sumber)
                kol = asli[0].index("en")
                hasil = None
                if sumber == self._csv_path("game_messages.csv") and os.path.isfile(hasil_path):
                    hasil = self._csv_baca(hasil_path)
                    if len(hasil) != len(asli):
                        hasil = None
                for i, a in enumerate(asli[1:], 1):
                    arti = hasil[i][kol] if hasil else None
                    if kata in "\n".join(a + [arti or ""]).lower():
                        kunci = a[3] if len(a) > 3 else f"baris {i + 1}"
                        tampil = " ".join((arti or a[kol]).split())
                        tambah(f"[CSV] {kunci}  |  {tampil}", (kunci, a[kol], arti))
                        if len(self.csv_temuan) >= 200:
                            break
        except (OSError, ValueError, IndexError) as e:
            self.log(f"[Cari] game_messages.csv dilewati: {e}")

        # 2) file di folder data, js, scenario
        kunci_sl = kunci_naskah(game)
        for folder in (os.path.join(game, "scenario"), folder_game(game, "data"), folder_game(game, "js")):
            for path in glob.glob(os.path.join(glob.escape(folder), "**", "*"), recursive=True):
                if len(self.csv_temuan) >= 200:
                    break
                if not path.lower().endswith((".sl", ".json", ".js", ".txt", ".csv")):
                    continue
                try:
                    with open(path, "rb") as f:
                        isi = f.read().decode("utf-8-sig", "replace")
                except OSError:
                    continue
                if path.lower().endswith(".sl") and kunci_sl:
                    isi = xor_naskah(isi, kunci_sl)
                for no, baris in enumerate(isi.split("\n"), 1):
                    posisi = baris.lower().find(kata)
                    if posisi < 0:
                        continue
                    lokasi = f"{os.path.relpath(path, game)} baris {no}"
                    cuplikan = baris[max(0, posisi - 80):posisi + len(kata) + 80].strip()
                    tambah(f"{lokasi}  |  {cuplikan}", (lokasi, cuplikan, None))
                    if len(self.csv_temuan) >= 200:
                        break
        self.log(f"[Cari] Ditemukan {len(self.csv_temuan)} (maksimal 200).")

    def _tampilkan(self, keterangan, arti):
        self.csv_terpilih = None
        self.csv_asli.config(text=keterangan)
        self.csv_edit.config(state="normal")
        self.csv_edit.delete("1.0", "end")
        if arti is None:
            self.csv_edit.config(state="disabled")
            self.tombol_simpan.config(state="disabled")
        else:
            self.csv_edit.insert("1.0", arti)
            self.tombol_simpan.config(state="normal")

    def csv_pilih(self):
        pilih = self.csv_daftar.curselection()
        if not pilih:
            return
        item = self.csv_temuan[pilih[0]]
        kunci, asli, arti = item
        self._tampilkan(f"{kunci}\nAsli: {asli}", arti)
        if arti is not None:
            self.csv_terpilih = item

    def csv_simpan(self):
        import csv
        if self.is_running:
            messagebox.showwarning("Sibuk", "Tunggu proses selesai dulu.")
            return
        muat = self._csv_muat() if self.csv_terpilih else None
        if not muat:
            return
        asli, hasil, kol = muat
        kunci, teks_asli, _ = self.csv_terpilih
        baru = self.csv_edit.get("1.0", "end-1c")
        kode = lambda x: sorted(m.group(0) for m in POLA_KODE_RPGM.finditer(x))
        if kode(baru) != kode(teks_asli) and not messagebox.askyesno(
                "Kode berubah", "Kode seperti \\C[..] berbeda dari aslinya. Tetap simpan?"):
            return
        for a, h in list(zip(asli, hasil))[1:]:
            if a[kol] == teks_asli:
                h[kol] = baru
        with open(self._csv_path("hasil_csv", "game_messages.csv"), "w", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows(hasil)
        try:
            with open(self._csv_path("cache_csv.json"), encoding="utf-8") as f:
                cache = json.load(f)
        except FileNotFoundError:
            cache = {}
        cache[teks_asli] = baru
        tulis_json_aman(self._csv_path("cache_csv.json"), cache)
        self.cari_semua()
        self.log(f"[CSV] {kunci} disimpan. Klik 'Pasang ke Game' agar berlaku.")

    def csv_cek_panjang(self):
        muat = self._csv_muat()
        if not muat:
            return
        _, hasil, kol = muat
        panjang = [f"{r[3]}\n{r[kol]}" for r in hasil[1:] if r[kol].count("\n") >= 4]
        with open(self._csv_path("dialog_kepanjangan.txt"), "w", encoding="utf-8") as f:
            f.write("\n\n".join(panjang))
        self.log(f"[CSV] {len(panjang)} teks lebih dari 4 baris. Daftar: dialog_kepanjangan.txt "
                 "(cari kuncinya di tab Cari Teks untuk memendekkan).")

    def csv_pasang(self):
        game = self.game_dir.get().strip()
        tujuan = os.path.join(game, "game_messages.csv")
        if self.is_running or not os.path.isfile(tujuan) or not self._csv_muat():
            self.log("[CSV] Belum bisa memasang: cek Folder Utama Game dan pastikan proses selesai.")
            return
        cadangan = tujuan + ".asli"
        if not messagebox.askyesno("Pasang", f"Timpa {tujuan} dengan hasil terjemahan?"):
            return
        if not os.path.exists(cadangan):
            shutil.copy2(tujuan, cadangan)
        shutil.copy2(self._csv_path("hasil_csv", "game_messages.csv"), tujuan)
        self.log(f"[CSV] Terpasang. Cadangan: {cadangan}")

    def csv_pulihkan(self):
        tujuan = os.path.join(self.game_dir.get().strip(), "game_messages.csv")
        if not os.path.isfile(tujuan + ".asli"):
            self.log("[CSV] Cadangan tidak ditemukan.")
            return
        shutil.copy2(tujuan + ".asli", tujuan)
        self.log("[CSV] CSV asli dikembalikan.")

    def _init_tab_manual(self):
        self._buat_desc(
            self.tab_manual,
            "FUNGSI MODUL: Mengisi kolom ARTI di file manual.txt secara otomatis. "
            "Menggunakan Google Translate gratis (GTX endpoint) + kamus lokal, tanpa perlu API key Gemini. "
            "Cocok untuk menambal baris yang gagal / diblokir filter AI di modul Translate JSON.\n\n"
            "PENTING — BEDA DENGAN 'PASANG MANUAL.TXT':\n"
            "• Tab ini (Pengisi) hanya mengisi file manual.txt, TIDAK mengubah file game.\n"
            "• Tombol 'Pasang manual.txt' ada di Tab 1, berfungsi memasang isi ARTI ke folder hasil/.\n"
            "• Urutan: Isi dulu di sini → lalu Pasang di Tab 1."
        )

        f1 = tk.Frame(self.tab_manual)
        f1.pack(fill="x", pady=4)

        btn1 = tk.Button(f1, text="1. Isi Otomatis manual.txt", bg="#dff7e2", width=25, height=2,
                         command=lambda: self.jalankan_thread(self.isi_manual_gtx, "Isi manual GTX"))
        btn1.pack(side="left", padx=4)
        ToolTip(btn1, "Mengisi semua baris ARTI yang masih kosong di manual.txt\n"
                      "menggunakan Google Translate + kamus.txt.\nBackup otomatis dibuat sebelum proses.")

        btn2 = tk.Button(f1, text="2. Samakan Sisa Gagal = ASLI", bg="#e1f0ff", width=25, height=2,
                         command=lambda: self.jalankan_thread(self.samakan_manual_asli, "Samakan ARTI"))
        btn2.pack(side="left", padx=4)
        ToolTip(btn2, "Baris ARTI yang masih kosong akan diisi dengan teks ASLI-nya.\n"
                      "Berguna jika ingin mempertahankan teks asli untuk baris yang gagal.")

        btn3 = tk.Button(f1, text="3. Reset Semua ARTI: (Backup)", bg="#ffebee", fg="#b71c1c", width=25, height=2,
                         command=lambda: self.jalankan_thread(self.reset_arti_manual, "Reset ARTI"))
        btn3.pack(side="left", padx=4)
        ToolTip(btn3, "Mengosongkan semua kolom ARTI (backup ke manual_backup.txt).\n"
                      "Gunakan jika ingin mengisi ulang dari awal.")

    def _init_tab_js(self):
        self._buat_desc(
            self.tab_js,
            "FUNGSI MODUL: Menangani teks yang tersisa di plugin JavaScript (khususnya CNTL_TranslationOverride.js). "
            "Juga bisa scan folder data/ untuk mencari sisa teks Inggris yang belum diterjemahkan.\n\n"
            "ALUR KERJA:\n"
            "1. Scan Sisa Inggris (cek apa yang masih berbahasa Inggris)\n"
            "2. Ekstrak JS → TXT (keluarkan teks dari plugin ke file teks_plugin.txt)\n"
            "3. Translate TXT (AI) (terjemahkan file itu)\n"
            "4. Impor TXT → JS (masukkan kembali ke plugin, backup .bak otomatis dibuat)"
        )

        f1 = tk.Frame(self.tab_js)
        f1.pack(fill="x", pady=2)
        tk.Label(f1, text="Folder Utama Game (sejajar Game.exe / index.html):").pack(anchor="w")
        row = tk.Frame(f1)
        row.pack(fill="x")
        tk.Entry(row, textvariable=self.game_dir, width=88).pack(side="left", padx=(0, 6))
        btn_pilih = tk.Button(row, text="Pilih...", command=lambda: self._pilih_dir(self.game_dir))
        btn_pilih.pack(side="left")
        ToolTip(btn_pilih, "Pilih folder utama game (tempat Game.exe atau www/ berada)")

        f2 = tk.Frame(self.tab_js)
        f2.pack(fill="x", pady=6)
        tk.Label(f2, text="API Key Gemini:").pack(side="left")
        ent_key = tk.Entry(f2, textvariable=self.api_key_js, width=42, show="*")
        ent_key.pack(side="left", padx=6)
        ToolTip(ent_key, "Boleh dikosongkan jika api_keys.txt sudah ada di Folder Proyek (Tab 1)")
        tk.Label(f2, text="Model:").pack(side="left")
        ent_model = tk.Entry(f2, textvariable=self.model_js, width=22)
        ent_model.pack(side="left", padx=6)
        ToolTip(ent_model, "Contoh: gemini-2.5-flash, gemini-2.0-flash, gemini-1.5-flash")

        f3 = tk.Frame(self.tab_js)
        f3.pack(fill="x", pady=4)

        btn1 = tk.Button(f3, text="Scan Sisa Inggris", bg="#e1f0ff", width=18, height=2,
                         command=lambda: self.jalankan_thread(self.scan_sisa_js, "Scan sisa Inggris"))
        btn1.pack(side="left", padx=3)
        ToolTip(btn1, "Memindai folder data/ dan plugins/ mencari sisa teks Inggris.\n"
                      "Hasil disimpan di rekap_sisa_inggris.txt")

        btn2 = tk.Button(f3, text="Ekstrak JS → TXT", bg="#fff4d9", width=18, height=2,
                         command=lambda: self.jalankan_thread(self.ekstrak_js_plugin, "Ekstrak JS"))
        btn2.pack(side="left", padx=3)
        ToolTip(btn2, "Mengekstrak string dari CNTL_TranslationOverride.js\n"
                      "ke file teks_plugin.txt agar mudah diterjemahkan.")

        btn3 = tk.Button(f3, text="Translate TXT (AI)", bg="#dff7e2", width=18, height=2,
                         command=lambda: self.jalankan_thread(self.translate_js_ai, "Translate JS AI"))
        btn3.pack(side="left", padx=3)
        ToolTip(btn3, "Menerjemahkan teks_plugin.txt menggunakan Gemini API.\n"
                      "Butuh API Key yang valid.")

        btn4 = tk.Button(f3, text="Impor TXT → JS", bg="#f3e5f5", width=18, height=2,
                         command=lambda: self.jalankan_thread(self.impor_js_plugin, "Impor ke JS"))
        btn4.pack(side="left", padx=3)
        ToolTip(btn4, "Memasukkan kembali terjemahan dari teks_plugin.txt\n"
                      "ke file CNTL_TranslationOverride.js (backup .bak dibuat otomatis).")

    def _init_tab_font(self):
        self._buat_desc(
            self.tab_font,
            "FUNGSI MODUL: Mengganti seluruh file font game dengan satu font baru.\n\n"
            "PERSIAPAN SEBELUM JALANKAN:\n"
            "1. Taruh font ASLI game di folder:  font/fonts_game/  (atau fonts_game/ di Folder Proyek)\n"
            "2. Taruh 1 font PENGGANTI di folder:  font/font_baru/  (file .ttf / .otf)\n"
            "3. (Opsional) Isi nama arsip backup di bawah\n\n"
            "Yang terjadi saat dijalankan: salin font baru → backup font lama ke .zip → hapus font lama."
        )

        f1 = tk.Frame(self.tab_font)
        f1.pack(fill="x", pady=4)
        tk.Label(f1, text="Nama Arsip Backup (.zip):").pack(side="left")
        ent = tk.Entry(f1, textvariable=self.judul_font_var, width=40)
        ent.pack(side="left", padx=8)
        ToolTip(ent, "Nama file backup, contoh: Backup_Font_Game. Boleh dikosongkan.")
        btn = tk.Button(f1, text="Jalankan Ganti Font & Backup", bg="#dff7e2", width=28, height=2,
                        command=lambda: self.jalankan_thread(self.proses_ganti_font, "Ganti Font"))
        btn.pack(side="left", padx=6)
        ToolTip(btn, "1. Salin font baru ke folder hasil/\n"
                     "2. Backup font asli ke .zip\n"
                     "3. Hapus font lama di fonts_game/\n"
                     "Pastikan font_baru/ berisi 1 file font (.ttf/.otf)")

    def _init_tab_sisa(self):
        t = self.tab_sisa
        self._buat_desc(t, "Untuk game yang JSON-nya sudah diterjemahkan tetapi masih berbahasa Inggris. "
                           "Menerjemahkan teks MISSION dan naskah scenario/*.sl (plugin TS_Decode). "
                           "Untuk teks lain, pakai tab Cari Teks untuk menemukan lokasinya. Tutup game sebelum menerjemahkan.")
        for label, var in (("Folder Proyek (api_keys.txt):", self.work_dir), ("Folder Utama Game:", self.game_dir)):
            baris = ttk.Frame(t)
            baris.pack(fill="x", pady=3)
            ttk.Label(baris, text=label, width=28).pack(side="left")
            ttk.Entry(baris, textvariable=var).pack(side="left", fill="x", expand=True)
            ttk.Button(baris, text="Pilih...", command=lambda v=var: self._pilih_dir(v)).pack(side="left", padx=4)
        baris = ttk.Frame(t)
        baris.pack(fill="x", pady=6)
        ttk.Button(baris, text="Terjemahkan Teks Tersisa", command=lambda: self._mulai_sisa("sisa")).pack(side="left")
        ttk.Button(baris, text="Hentikan", command=self._hentikan).pack(side="left", padx=6)
        ttk.Button(baris, text="Scan Otomatis Teks Inggris", command=lambda: self._mulai_sisa("scan")).pack(side="left")

        ttk.Label(t, justify="left", wraplength=720, text=(
            "PANDUAN TOMBOL\n"
            "• Scan Otomatis: membuat laporan teks Inggris di folder game. Tidak mengubah file.\n"
            "• Terjemahkan Teks Tersisa: hanya teks misi dan naskah scenario/*.sl. Mengubah folder game.\n"
            "• Terjemahkan Bantuan Pilihan: penjelasan yang muncul saat memilih pilihan (komentar 108/408). "
            "Mengubah folder hasil di Folder Proyek, cadangan .bak_bantuan. "
            "Setelah selesai, salin file .json dari hasil ke www\\data game.")).pack(anchor="w", pady=4)
        ttk.Button(t, text="Terjemahkan Bantuan Pilihan (folder hasil)",
                   command=lambda: self.jalankan_thread(lambda: self._jalankan_skrip_v28("bantuan"), "Bantuan Pilihan")).pack(anchor="w", pady=3)

    def _mulai_sisa(self, mode):
        game = self.game_dir.get().strip()
        cari = self.cari_var.get().strip()
        if not os.path.isdir(game):
            messagebox.showwarning("Folder Game", "Pilih Folder Utama Game terlebih dahulu.")
            return
        if mode == "cari" and not cari:
            messagebox.showwarning("Cari", "Isi teks yang dicari.")
            return
        argumen = [mode, os.path.abspath(game)] + ([cari] if mode == "cari" else [])
        self.jalankan_thread(lambda: self._jalankan_skrip_v28(argumen), "Teks Tersisa")

    def _pilih_dir(self, var_target):
        p = filedialog.askdirectory()
        if p:
            var_target.set(p)
            self.log(f"[Folder] {p}")
            self.set_status(f"Folder dipilih: {p}")

    def _hentikan(self):
        if not self.is_running:
            self.log("[INFO] Tidak ada proses yang sedang berjalan.")
            return
        self.stop_flag = True
        self.log("[INFO] Menghentikan proses setelah batch ini selesai...")
        self.set_status("Menghentikan...")

    def _ambil_key_pertama(self):
        if self.api_key_js.get().strip():
            return self.api_key_js.get().strip()
        key_file = os.path.join(self.work_dir.get(), "api_keys.txt")
        if os.path.exists(key_file):
            with open(key_file, "r", encoding="utf-8-sig") as f:
                for b in f:
                    b = b.strip()
                    if b and not b.startswith("#") and not b.startswith("MASUKKAN_"):
                        self.api_key_js.set(b)
                        return b
        return ""

    def scan_sisa_js(self):
        base = self.game_dir.get().strip()
        if not base or not os.path.exists(base):
            self.log("[Error] Pilih Folder Utama Game di Tab 2 terlebih dahulu.")
            return
        kandidat = [
            os.path.join(base, "www", "data"),
            os.path.join(base, "www", "js", "plugins"),
            os.path.join(base, "data-en"),
            os.path.join(base, "data"),
            os.path.join(base, "js", "plugins"),
        ]
        folders = [p for p in kandidat if os.path.exists(p)]
        self.log(f"[Scan] Memindai: {folders}")
        hitungan = Counter()
        contoh = {}

        def cek(teks, sumber):
            if not isinstance(teks, str):
                return
            t = teks.strip()
            if len(t) < 4 or IGNORE_ASSET.match(t):
                return
            if len(EN_MARKER.findall(t)) >= 2:
                hitungan[sumber] += 1
                contoh.setdefault(sumber, [])
                if len(contoh[sumber]) < 2:
                    contoh[sumber].append(t[:75])

        def walk_json(d, src):
            if isinstance(d, dict):
                for v in d.values():
                    walk_json(v, src)
            elif isinstance(d, list):
                for i in d:
                    walk_json(i, src)
            elif isinstance(d, str):
                cek(d, src)

        jumlah_file = sum(len(f) for d in folders for _, _, f in os.walk(d))
        nomor = 0
        for folder in folders:
            for root, _, files in os.walk(folder):
                for file in files:
                    nomor += 1
                    self.set_progres(nomor, jumlah_file, "file")
                    path = os.path.join(root, file)
                    rel = os.path.relpath(path, base)
                    if file.endswith(".json"):
                        with open(path, "r", encoding="utf-8-sig") as f:
                            walk_json(json.load(f), rel)
                    elif file.endswith(".js"):
                        with open(path, "r", encoding="utf-8-sig") as f:
                            for s in re.findall(r"[\x22\x27\x60]([^\x22\x27\x60\n]{6,})[\x22\x27\x60]", f.read()):
                                cek(s, rel)

        out_path = os.path.join(base, "rekap_sisa_inggris.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            for fp, jml in hitungan.most_common():
                f.write(f"{fp} -> {jml} kalimat\n")
                for c in contoh[fp]:
                    f.write(f"   Contoh: {c}\n")
                f.write("\n")

        self.log(f"\n[Selesai] Ditemukan {len(hitungan)} file dengan sisa teks Inggris:")
        for fp, jml in hitungan.most_common():
            self.log(f"• {fp} ({jml} kalimat)")
            for c in contoh[fp]:
                self.log(f"   - {c}")
        self.log(f"\nLaporan tersimpan di: {out_path}")

    def _cari_js_override(self, base):
        for k in [
            os.path.join(base, "js", "plugins", "CNTL_TranslationOverride.js"),
            os.path.join(base, "www", "js", "plugins", "CNTL_TranslationOverride.js"),
        ]:
            if os.path.exists(k):
                return k
        return None

    def ekstrak_js_plugin(self):
        base = self.game_dir.get().strip()
        js_path = self._cari_js_override(base) if base else None
        if not js_path:
            self.log("[Error] CNTL_TranslationOverride.js tidak ditemukan.")
            return
        with open(js_path, "r", encoding="utf-8-sig") as f:
            kode = f.read()
        hasil = []
        for i, match in enumerate(cari_string_js(kode)):
            isi = match.group(0)[1:-1]
            if (
                re.search(r'[a-zA-Z]{2,}', isi)
                and isi.strip() not in KATA_TEKNIS_JS
                and not isi.startswith("img/")
                and not isi.startswith("audio/")
            ):
                hasil.append(f"TX_{i:04d} ||| {isi}")
        txt_out = os.path.join(base, "teks_plugin.txt")
        with open(txt_out, "w", encoding="utf-8") as f:
            f.write("\n".join(hasil))
        self.log(f"[Selesai] {len(hasil)} baris teks diekstrak ke 'teks_plugin.txt'.")
    def translate_js_ai(self):
        if not HAS_OPENAI:
            self.log("[Error] Modul 'openai' belum terinstal.")
            return
        key = self._ambil_key_pertama()
        base = self.game_dir.get().strip()
        txt_path = os.path.join(base, "teks_plugin.txt")
        if not key or not os.path.exists(txt_path):
            self.log("[Error] Pastikan API Key terisi (atau ada di api_keys.txt) dan teks_plugin.txt sudah diekstrak.")
            return

        client = OpenAI(api_key=key, base_url="https://generativelanguage.googleapis.com/v1beta/openai/")
        with open(txt_path, "r", encoding="utf-8") as f:
            baris_list = [b.rstrip("\n") for b in f if " ||| " in b]

        hasil_map = {}
        total = len(baris_list)
        self.log(f"[AI JS] Menerjemahkan {total} baris teks plugin...")
        self.set_progres(0, total, "baris")

        for i in range(0, total, 50):
            if self.stop_flag:
                break
            batch = baris_list[i:i + 50]
            self.log(f"  Memproses baris {i + 1} - {min(i + 50, total)}...")
            resp = client.chat.completions.create(
                model=self.model_js.get().strip(),
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Terjemahkan teks game RPG ke Bahasa Indonesia yang alami. "
                            "Pertahankan format 'TX_XXXX ||| terjemahan' dan kode \\C, \\n, \\fs. "
                            "Jangan pakai tanda kutip ganda (\") di dalam terjemahan."
                        )
                    },
                    {"role": "user", "content": "\n".join(batch)}
                ]
            )
            for line in resp.choices[0].message.content.splitlines():
                if " ||| " in line:
                    k, v = line.split(" ||| ", 1)
                    hasil_map[k.strip()] = v
            self.set_progres(min(i + 50, total), total, "baris")

        final_lines = []
        for b in baris_list:
            k, v = b.split(" ||| ", 1)
            k_clean = k.strip()
            final_lines.append(f"{k_clean} ||| {hasil_map.get(k_clean, v)}")

        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(final_lines))
        self.log("[Selesai] teks_plugin.txt berhasil diterjemahkan!")

    def impor_js_plugin(self):
        base = self.game_dir.get().strip()
        js_path = self._cari_js_override(base) if base else None
        txt_path = os.path.join(base, "teks_plugin.txt")
        if not js_path or not os.path.exists(txt_path):
            self.log("[Error] File plugin JS atau teks_plugin.txt tidak ditemukan.")
            return

        bak_path = js_path + ".bak"
        if not os.path.exists(bak_path):
            shutil.copy2(js_path, bak_path)
            self.log(f"[Backup] Cadangan asli disimpan: {bak_path}")

        terjemahan = {}
        with open(txt_path, "r", encoding="utf-8") as f:
            for baris in f:
                if " ||| " in baris:
                    k, v = baris.rstrip("\n").split(" ||| ", 1)
                    terjemahan[k.strip()] = v

        with open(js_path, "r", encoding="utf-8-sig") as f:
            kode = f.read()

        if not any(k.startswith("TX_") for k in terjemahan):
            self.log("[Error] teks_plugin.txt dari versi lama. Klik 'Ekstrak JS -> TXT' lagi.")
            return
        potongan = []
        pos = 0
        for i, match in enumerate(cari_string_js(kode)):
            teks_penuh = match.group(0)
            kutip = teks_penuh[0]
            isi = teks_penuh[1:-1]
            kunci = f"TX_{i:04d}"
            potongan.append(kode[pos:match.start()])
            if (
                re.search(r'[a-zA-Z]{2,}', isi)
                and kunci in terjemahan
                and not isi.startswith("img/")
                and not isi.startswith("audio/")
            ):
                isi_baru = amankan_kutip(terjemahan[kunci], kutip)
                potongan.append(f"{kutip}{isi_baru}{kutip}")
            else:
                potongan.append(teks_penuh)
            pos = match.end()
        potongan.append(kode[pos:])
        with open(js_path, "w", encoding="utf-8") as f:
            f.write("".join(potongan))
        self.log("[Selesai] CNTL_TranslationOverride.js berhasil diperbarui!")

    def proses_ganti_font(self):
        root_f = os.path.join(self.work_dir.get(), "font")
        if not os.path.exists(root_f):
            root_f = self.work_dir.get()
        dir_asli = os.path.join(root_f, "fonts_game")
        dir_baru = os.path.join(root_f, "font_baru")
        dir_hasil = os.path.join(root_f, "hasil")
        dir_backup = os.path.join(root_f, "backup_7z")
        for d in (dir_asli, dir_baru, dir_hasil, dir_backup):
            os.makedirs(d, exist_ok=True)

        font_baru = [f for f in os.listdir(dir_baru) if f.lower().endswith((".ttf", ".otf", ".woff", ".woff2"))]
        font_game = [f for f in os.listdir(dir_asli) if f.lower().endswith((".ttf", ".otf", ".woff", ".woff2"))]
        if not font_baru or not font_game:
            self.log(f"[Info] Taruh 1 font pengganti di '{dir_baru}' dan font asli game di '{dir_asli}'.")
            return

        src_font = os.path.join(dir_baru, sorted(font_baru)[0])
        for f_lama in os.listdir(dir_hasil):
            p = os.path.join(dir_hasil, f_lama)
            if os.path.isfile(p):
                os.remove(p)

        for nomor_font, nama in enumerate(sorted(font_game), 1):
            shutil.copy2(src_font, os.path.join(dir_hasil, nama))
            self.set_progres(nomor_font, len(font_game), "font")
            self.log(f"[Font OK] {nama}")

        judul = re.sub(r'[\\/*?:"<>|\s]+', "_", self.judul_font_var.get().strip() or "Backup_Font_Game")
        path_zip = os.path.join(dir_backup, f"{judul}.zip")
        nomor = 2
        while os.path.exists(path_zip):
            path_zip = os.path.join(dir_backup, f"{judul}_{nomor}.zip")
            nomor += 1
        with zipfile.ZipFile(path_zip, "x", zipfile.ZIP_DEFLATED) as zf:
            for f in font_game:
                zf.write(os.path.join(dir_asli, f), arcname=f)
        with zipfile.ZipFile(path_zip) as zf:
            if zf.testzip() is not None:
                self.log("[Error] Backup rusak. Font asli TIDAK dihapus.")
                return
        for f in font_game:
            os.remove(os.path.join(dir_asli, f))
        self.log(f"[Selesai] Font baru siap di '{dir_hasil}' & backup tersimpan di '{path_zip}'.")
    def _muat_kamus_lengkap(self, folder_kerja):
        kamus, kamus_low, nama_kar = {}, {}, set()
        k_file = os.path.join(folder_kerja, "kamus.txt")
        if os.path.exists(k_file):
            with open(k_file, "r", encoding="utf-8-sig") as f:
                for b in f:
                    if "=" in b and not b.lstrip().startswith("#"):
                        a, r = (x.strip() for x in b.split("=", 1))
                        if a and r:
                            kamus[a] = r
                            kamus_low[a.lower()] = r
        act_file = os.path.join(folder_kerja, "data", "Actors.json")
        if os.path.exists(act_file):
            try:
                with open(act_file, "r", encoding="utf-8-sig") as f:
                    for a in json.load(f):
                        if isinstance(a, dict):
                            nm = str(a.get("name", "")).strip()
                            if len(nm) > 1:
                                nama_kar.add(nm)
                                kamus.setdefault(nm, nm)
                                kamus_low.setdefault(nm.lower(), nm)
            except Exception:
                pass
        pola_k = None
        if kamus:
            urut = sorted(kamus.keys(), key=len, reverse=True)
            pola_k = re.compile(r'(?<![a-zA-Z0-9_])(?:' + "|".join(re.escape(k) for k in urut) + r')(?![a-zA-Z0-9_])', re.IGNORECASE)
        return kamus, kamus_low, nama_kar, pola_k

    def reset_arti_manual(self):
        w_dir = self.work_dir.get().strip()
        m_file = os.path.join(w_dir, "manual.txt")
        if not os.path.exists(m_file):
            self.log("[Error] manual.txt tidak ditemukan.")
            return
        shutil.copy2(m_file, os.path.join(w_dir, "manual_backup.txt"))
        with open(m_file, "r", encoding="utf-8-sig") as f:
            lines = f.readlines()
        jml = 0
        out = []
        for b in lines:
            if b.startswith("ARTI:"):
                out.append("ARTI: \n")
                jml += 1
            else:
                out.append(b)
        with open(m_file, "w", encoding="utf-8") as f:
            f.writelines(out)
        self.log(f"[Selesai] {jml} baris ARTI: dikosongkan. Backup: manual_backup.txt")

    def samakan_manual_asli(self):
        w_dir = self.work_dir.get().strip()
        m_file = os.path.join(w_dir, "manual.txt")
        if not os.path.exists(m_file):
            self.log("[Error] manual.txt tidak ditemukan.")
            return
        with open(m_file, "r", encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
        out, asli_cur, jml = [], "", 0
        for b in lines:
            if b.startswith("ASLI:"):
                asli_cur = b[5:].strip()
                out.append(b)
            elif b.startswith("ARTI:"):
                arti_cur = b[5:].strip()
                if not arti_cur and asli_cur:
                    out.append(f"ARTI: {asli_cur}")
                    jml += 1
                else:
                    out.append(b)
            else:
                out.append(b)
        with open(m_file, "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")
        self.log(f"[Selesai] {jml} baris kosong disamakan dengan ASLI.")

    def isi_manual_gtx(self, pakai_deepl=True):
        """Isi kolom ARTI di manual.txt — logika dari isi_manual.py (batch + retry + UA mobile)."""
        w_dir = self.work_dir.get().strip()
        m_file = os.path.join(w_dir, "manual.txt")
        if not os.path.exists(m_file):
            self.log("[Error] manual.txt tidak ditemukan di folder proyek.")
            return

        kamus, kamus_low, nama_kar, pola_k = self._muat_kamus_lengkap(w_dir)
        POLA_TOKEN_SISA_LOKAL = re.compile(
            r'<\s*[xk]\s+id\s*=\s*["\']?\d+["\']?\s*/?\s*>', re.IGNORECASE
        )
        PEMISAH = "###BATAS_BARIS###"
        UKURAN_BATCH = 8
        DELAY_MIN, DELAY_MAX = 2.0, 3.8
        JEDA_LIMIT_AWAL = 30

        entri = []
        with open(m_file, "r", encoding="utf-8-sig") as f:
            hdr = asli = None
            for b in f.read().splitlines():
                if b.startswith("### ") and "|" in b:
                    hdr, asli = b.strip(), None
                elif b.startswith("ASLI:"):
                    asli = b[5:].strip()
                elif b.startswith("ARTI:") and hdr and asli is not None:
                    entri.append({"header": hdr, "asli": asli, "arti": b[5:].strip()})
                    hdr = asli = None

        if not entri:
            self.log("[!] Tidak ada data di dalam manual.txt.")
            return

        cadangan = os.path.join(w_dir, f"manual_backup_{time.strftime('%Y%m%d_%H%M%S')}.txt")
        shutil.copy2(m_file, cadangan)
        self.log(f"[Backup] {cadangan}")

        deepl = ""
        k_deepl = os.path.join(w_dir, "deepl_key.txt")
        if pakai_deepl and os.path.exists(k_deepl):
            with open(k_deepl, "r", encoding="utf-8-sig") as f:
                deepl = f.read().strip()
        self.log(f"[Manual] Penerjemah: {'DeepL, cadangan Google' if deepl else 'Google Translate'}")

        sess = requests.Session()
        sess.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
            )
        })

        def simpan_manual_aman(daftar):
            sementara = m_file + ".tmp"
            with open(sementara, "w", encoding="utf-8") as f:
                for idx, item in enumerate(daftar, 1):
                    nama_file = (
                        item["header"].split("|", 1)[1].strip()
                        if "|" in item["header"] else item["header"]
                    )
                    f.write(f"### {idx} | {nama_file}\nASLI: {item['asli']}\nARTI: {item['arti']}\n\n")
            os.replace(sementara, m_file)

        def amankan(teks):
            daftar_kode, daftar_kamus = [], []

            def ganti_kode(m):
                daftar_kode.append(m.group(0))
                return f'<x id="{len(daftar_kode) - 1}"/>'

            aman = POLA_KODE_RPGM.sub(ganti_kode, teks)
            if pola_k:
                def ganti_kamus(m):
                    kata = m.group(0)
                    arti = kamus.get(kata) or kamus_low.get(kata.lower(), kata)
                    daftar_kamus.append(arti)
                    return f'<k id="{len(daftar_kamus) - 1}"/>'
                aman = pola_k.sub(ganti_kamus, aman)
            return aman, daftar_kode, daftar_kamus

        def pulihkan(teks, daftar_kode, daftar_kamus):
            hasil = teks
            for jenis, daftar in (("k", daftar_kamus), ("x", daftar_kode)):
                for idx in range(len(daftar)):
                    if not re.search(
                        rf'<\s*{jenis}\s+id\s*=\s*["\']?{idx}["\']?\s*/?\s*>',
                        teks, re.IGNORECASE
                    ):
                        return ""
            for idx, arti_k in enumerate(daftar_kamus):
                hasil = re.compile(
                    rf'<\s*k\s+id\s*=\s*["\']?{idx}["\']?\s*/?\s*>', re.IGNORECASE
                ).sub(lambda _: arti_k, hasil)
            for idx, kode in enumerate(daftar_kode):
                hasil = re.compile(
                    rf'<\s*x\s+id\s*=\s*["\']?{idx}["\']?\s*/?\s*>', re.IGNORECASE
                ).sub(lambda _: kode, hasil)
            return re.sub(r" {2,}", " ", hasil).strip()

        def kode_cocok(asli, arti):
            return sorted(POLA_KODE_RPGM.findall(asli)) == sorted(POLA_KODE_RPGM.findall(arti))

        def google_translate(teks_kirim):
            url = "https://translate.googleapis.com/translate_a/single"
            params = {"client": "gtx", "sl": "auto", "tl": "id", "dt": "t", "q": teks_kirim}
            for percobaan in range(1, 5):
                if self.stop_flag:
                    return None
                try:
                    resp = sess.get(url, params=params, timeout=30)
                    if resp.status_code == 200:
                        data = resp.json()
                        if data and isinstance(data[0], list):
                            return "".join(part[0] for part in data[0] if part and part[0])
                    elif resp.status_code == 429:
                        tunggu = JEDA_LIMIT_AWAL * percobaan
                        self.log(f"  [!] Limit sementara (percobaan {percobaan}/4), tunggu {tunggu} detik...")
                        time.sleep(tunggu)
                    else:
                        self.log(f"  [!] Status HTTP {resp.status_code} ({percobaan}/4), ulang 5 detik...")
                        time.sleep(5)
                except Exception as e:
                    self.log(f"  [!] Gangguan koneksi ({percobaan}/4): {str(e)[:70]}, ulang 5 detik...")
                    time.sleep(5)
            return None

        def ke_xml(teks):
            bagian = re.split(r'(<[xk] id="\d+"/>)', teks)
            return "".join(
                b if i % 2 else html.escape(b, quote=False)
                for i, b in enumerate(bagian)
            )

        def deepl_translate(teks_kirim):
            nonlocal deepl
            daftar = [t.strip() for t in teks_kirim.split(PEMISAH)]
            host = "api-free.deepl.com" if deepl.endswith(":fx") else "api.deepl.com"
            for percobaan in range(1, 5):
                if self.stop_flag:
                    return None
                try:
                    resp = requests.post(
                        f"https://{host}/v2/translate",
                        headers={"Authorization": f"DeepL-Auth-Key {deepl}"},
                        json={
                            "text": [ke_xml(t) for t in daftar],
                            "target_lang": "ID",
                            "tag_handling": "xml",
                        },
                        timeout=30,
                    )
                    if resp.status_code == 200:
                        hasil = [html.unescape(t["text"]) for t in resp.json()["translations"]]
                        return f"\n\n{PEMISAH}\n\n".join(hasil)
                    if resp.status_code in (403, 456):
                        alasan = "kuota habis" if resp.status_code == 456 else "API key ditolak"
                        self.log(f"  [!] DeepL: {alasan}. Lanjut pakai Google Translate.")
                        deepl = ""
                        return None
                    if resp.status_code != 429 and resp.status_code < 500:
                        self.log(f"  [!] DeepL status {resp.status_code}")
                        return None
                except (requests.RequestException, ValueError, KeyError) as e:
                    self.log(f"  [!] DeepL gangguan: {str(e)[:70]}")
                time.sleep(5 * percobaan)
            return None

        def translate_direct(teks_kirim):
            if deepl:
                hasil = deepl_translate(teks_kirim)
                if hasil:
                    return hasil
            return google_translate(teks_kirim)

        def terjemahkan_satu(teks_asli):
            kunci = teks_asli.strip()
            if not kunci:
                return ""
            if kunci in kamus:
                return kamus[kunci]
            if kunci.lower() in kamus_low:
                return kamus_low[kunci.lower()]
            if kunci in nama_kar:
                return kunci
            teks_aman, daftar_kode, daftar_kamus = amankan(kunci)
            hasil_mentah = translate_direct(teks_aman)
            time.sleep(random.uniform(1.0, 1.8))
            if not hasil_mentah:
                return ""
            hasil_pulih = pulihkan(hasil_mentah, daftar_kode, daftar_kamus)
            if not hasil_pulih or POLA_TOKEN_SISA_LOKAL.search(hasil_pulih):
                return ""
            return hasil_pulih if kode_cocok(kunci, hasil_pulih) else ""

        def terjemahkan_grup(daftar_item):
            hasil_akhir = [""] * len(daftar_item)
            indeks_perlu_api = []
            daftar_aman, peta_kode, peta_kamus = [], [], []

            for i, item in enumerate(daftar_item):
                kunci = item["asli"].strip()
                if kunci in kamus:
                    hasil_akhir[i] = kamus[kunci]
                elif kunci.lower() in kamus_low:
                    hasil_akhir[i] = kamus_low[kunci.lower()]
                elif kunci in nama_kar:
                    hasil_akhir[i] = kunci
                else:
                    teks_aman, daftar_kode, daftar_kamus = amankan(kunci)
                    indeks_perlu_api.append(i)
                    daftar_aman.append(teks_aman)
                    peta_kode.append(daftar_kode)
                    peta_kamus.append(daftar_kamus)

            if not daftar_aman:
                return hasil_akhir

            gabungan = f"\n\n{PEMISAH}\n\n".join(daftar_aman)
            hasil_gabungan = translate_direct(gabungan)

            if hasil_gabungan:
                potongan = re.split(
                    r"\s*###\s*BATAS_BARIS\s*###\s*",
                    hasil_gabungan,
                    flags=re.IGNORECASE,
                )
                if len(potongan) == len(daftar_aman):
                    for idx_list, mentah, dk, dkm in zip(
                        indeks_perlu_api, potongan, peta_kode, peta_kamus
                    ):
                        asli = daftar_item[idx_list]["asli"]
                        pulih = pulihkan(mentah, dk, dkm)
                        if (
                            pulih
                            and kode_cocok(asli, pulih)
                            and not POLA_TOKEN_SISA_LOKAL.search(pulih)
                        ):
                            hasil_akhir[idx_list] = pulih
                        else:
                            hasil_akhir[idx_list] = terjemahkan_satu(asli)
                    return hasil_akhir

            self.log("  [!] Pemisah batch bergeser, memproses satuan...")
            for idx_list in indeks_perlu_api:
                if self.stop_flag:
                    break
                hasil_akhir[idx_list] = terjemahkan_satu(daftar_item[idx_list]["asli"])
            return hasil_akhir

        if kamus:
            jml_ubah = 0
            for item in entri:
                asli = item["asli"].strip()
                arti_lama = item["arti"].strip()
                if not arti_lama:
                    continue
                if asli in kamus and arti_lama != kamus[asli]:
                    item["arti"] = kamus[asli]
                    jml_ubah += 1
                elif asli.lower() in kamus_low and arti_lama != kamus_low[asli.lower()]:
                    item["arti"] = kamus_low[asli.lower()]
                    jml_ubah += 1
            if jml_ubah:
                simpan_manual_aman(entri)
                self.log(f"[KAMUS] {jml_ubah} baris diperbarui agar konsisten dengan kamus.txt.")

        belum = [item for item in entri if not item["arti"]]
        total_kosong = len(belum)
        sudah = len(entri) - total_kosong

        if total_kosong == 0:
            self.log(f"[INFO] Semua kolom ARTI ({len(entri)} baris) sudah terisi.")
        else:
            self.log(f"[Manual] Total: {len(entri)} | Sudah: {sudah} | Sisa kosong: {total_kosong}")
            selesai = 0
            for i in range(0, total_kosong, UKURAN_BATCH):
                if self.stop_flag:
                    self.log("[Dihentikan] Proses isi manual dihentikan.")
                    break
                potongan = belum[i:i + UKURAN_BATCH]
                hasil_batch = terjemahkan_grup(potongan)
                berhasil_batch = 0
                for item, arti_baru in zip(potongan, hasil_batch):
                    if arti_baru:
                        item["arti"] = arti_baru
                        berhasil_batch += 1
                selesai += len(potongan)
                self.set_progres(selesai, total_kosong, "baris")
                self.log(
                    f"  Progres: {selesai / total_kosong * 100:.1f}% "
                    f"({selesai}/{total_kosong}) | Berhasil batch: {berhasil_batch}/{len(potongan)}"
                )
                simpan_manual_aman(entri)
                if selesai < total_kosong and not self.stop_flag:
                    time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))
            sisa = sum(1 for e in belum if not e["arti"])
            self.log(f"[Selesai] Terisi {total_kosong - sisa} baris, masih kosong {sisa}.")

        masalah = []
        for n, e in enumerate(entri, 1):
            asli, arti = e["asli"].strip(), e["arti"].strip()
            alasan = []
            if not arti:
                alasan.append("Kolom ARTI masih kosong")
            else:
                if not kode_cocok(asli, arti):
                    alasan.append("Kode RPG Maker berubah/hilang")
                if POLA_TOKEN_SISA_LOKAL.search(arti):
                    alasan.append("Ada token XML yang tidak pulih")
                if "BATAS_BARIS" in arti.upper():
                    alasan.append("Pemisah batch bocor ke hasil")
                if (
                    asli == arti
                    and asli not in kamus
                    and asli.lower() not in kamus_low
                    and asli not in nama_kar
                ):
                    bersih = POLA_KODE_RPGM.sub("", asli).strip()
                    if re.search(r"[a-zA-Z\u3040-\u30ff\u4e00-\u9fff]", bersih):
                        alasan.append("Tidak berubah (sama persis dengan ASLI)")
            if alasan:
                nama_file = (
                    e["header"].split("|", 1)[1].strip()
                    if "|" in e["header"] else e["header"]
                )
                masalah.append(
                    f"### {n} | {nama_file}\n"
                    f"MASALAH : {', '.join(alasan)}\n"
                    f"ASLI    : {asli}\n"
                    f"ARTI    : {arti}\n"
                )

        laporan = os.path.join(w_dir, "cek_manual.txt")
        with open(laporan, "w", encoding="utf-8") as f:
            if masalah:
                f.write(f"LAPORAN PENGECEKAN manual.txt ({len(masalah)} baris perlu dicek)\n")
                f.write("=" * 55 + "\n\n")
                f.write("\n".join(masalah))
            else:
                f.write("Tidak ada masalah.\n")
        if masalah:
            self.log(f"[Cek] {len(masalah)} baris perlu diperiksa. Rincian: {laporan}")
        else:
            self.log("[AMAN] 100% lolos pengecekan. Lanjut: Tab 1 → Pasang manual.txt")

    def _jalankan_skrip_v28(self, argumen_opsional=""):
        w_dir = self.work_dir.get().strip()
        if not os.path.isdir(w_dir):
            self.log("[Error] Folder Proyek tidak ditemukan.")
            return

        kode_rasio = {"Portrait (9:16)": "1", "Standar (4:3)": "2", "Widescreen (16:9)": "3"}[self.rasio_var.get()]
        awalan = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-u", os.path.abspath(__file__)]
        cmd = awalan + ["--mesin", os.path.abspath(w_dir)]
        if argumen_opsional:
            cmd += argumen_opsional if isinstance(argumen_opsional, list) else [argumen_opsional]
        self.log(f"[v2.8] Menjalankan mesin penerjemah (Rasio {kode_rasio})...")

        proc = subprocess.Popen(
            cmd, cwd=w_dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"}
        )
        proc.stdin.write(kode_rasio + "\n")
        proc.stdin.close()
        tuntas = False
        baris_akhir = ""

        for line in proc.stdout:
            tuntas = tuntas or "SEMUA PROSES SELESAI" in line
            if self.stop_flag:
                proc.terminate()
                self.log("[Dihentikan] Proses v2.8 dihentikan aman (checkpoint tersimpan).")
                break
            bersih = re.sub(r'\033\[[0-9;]*m', '', line).rstrip()
            if bersih and not self.baca_progres(bersih):
                baris_akhir = bersih
                self.log(bersih)

        proc.wait()
        if tuntas and not self.stop_flag and self.file_total:
            self._isi_bar_file(100, "Selesai")
            self.bar_total["value"] = 100
            self.info_total.set(f"100% ({self.file_total} file)")
        if proc.returncode != 0 and not self.stop_flag:
            sebab = self.pesan_gagal or baris_akhir
            self.log(f"[Error] Skrip v2.8 gagal (kode {proc.returncode}). PC tidak dimatikan.\n{sebab}")
            return
        if not tuntas and not argumen_opsional and not self.stop_flag:
            self.log(f"[Error] Penerjemahan berhenti sebelum selesai.\n{baris_akhir}")
            return
        if tuntas and not self.stop_flag and self.matikan_pc_var.get() and not argumen_opsional and sys.platform == "win32":
            self.log("[MATIKAN] PC akan mati dalam 300 detik. Batalkan: shutdown /a")
            os.system("shutdown /s /f /t 300")

    def proses_json_v28(self):
        self._jalankan_skrip_v28("")

    def rapikan_hasil_v28(self):
        self._jalankan_skrip_v28("rapikan")

    def _baca_entri_manual(self, path):
        entri = []
        with open(path, "r", encoding="utf-8-sig") as f:
            nama = asli = None
            for b in f.read().splitlines():
                if b.startswith("### ") and "|" in b:
                    nama, asli = b.split("|", 1)[1].strip(), None
                elif b.startswith("ASLI:"):
                    asli = b[5:].strip()
                elif b.startswith("ARTI:") and nama and asli is not None:
                    entri.append({"nama": nama, "asli": asli, "arti": b[5:].strip()})
                    asli = None
        return entri

    def _simpan_entri_manual(self, path, entri):
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            for no, e in enumerate(entri, 1):
                f.write(f"### {no} | {e['nama']}\nASLI: {e['asli']}\nARTI: {e['arti']}\n\n")
        os.replace(path + ".tmp", path)

    def _kode_cocok(self, asli, arti):
        return sorted(POLA_KODE_RPGM.findall(asli)) == sorted(POLA_KODE_RPGM.findall(arti))

    def _isi_gemini(self, folder):
        path = os.path.join(folder, "manual.txt")
        kunci = []
        k_file = os.path.join(folder, "api_keys.txt")
        if os.path.exists(k_file):
            with open(k_file, "r", encoding="utf-8-sig") as f:
                kunci = [b.strip() for b in f if b.strip() and not b.strip().startswith(("#", "MASUKKAN_"))]
        if not kunci:
            self.log("[Manual] api_keys.txt tidak ada, Gemini dilewati.")
            return
        shutil.copy2(path, os.path.join(folder, f"manual_backup_{time.strftime('%Y%m%d_%H%M%S')}_gemini.txt"))
        kamus = self._muat_kamus_lengkap(folder)[0]
        entri = self._baca_entri_manual(path)
        kosong = [e for e in entri if not e["arti"]]
        nomor = 0
        for no, e in enumerate(kosong, 1):
            if self.stop_flag:
                break
            hasil = kamus.get(e["asli"], "")
            gagal_key = 0
            while not hasil and gagal_key < len(kunci):
                try:
                    res = requests.post(
                        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
                        headers={"x-goog-api-key": kunci[nomor]}, timeout=60,
                        json={"systemInstruction": {"parts": [{"text":
                              "Terjemahkan teks game ke bahasa Indonesia yang alami. Kode seperti \\C[1] atau \\N[2] "
                              "harus tetap persis. Balas hanya terjemahannya."}]},
                              "contents": [{"parts": [{"text": e["asli"]}]}]})
                    if res.status_code in (401, 403, 429):
                        nomor = (nomor + 1) % len(kunci)
                        gagal_key += 1
                        continue
                    res.raise_for_status()
                    bagian = res.json()["candidates"][0]["content"]["parts"]
                    hasil = " ".join("".join(p.get("text", "") for p in bagian).split())
                except (requests.RequestException, ValueError, KeyError, IndexError) as x:
                    self.log(f"  [Gemini] baris {no} tidak ada hasil ({type(x).__name__})")
                break
            if gagal_key >= len(kunci):
                self.log("[Manual] Semua key Gemini gagal/kuota habis.")
                break
            if hasil and self._kode_cocok(e["asli"], hasil):
                e["arti"] = hasil
                self._simpan_entri_manual(path, entri)
                self.log(f"  [Gemini] {no}/{len(kosong)} terisi")
            time.sleep(2)

    def _isi_semua_manual(self, folder, mesin):
        path = os.path.join(folder, "manual.txt")
        if mesin in ("Otomatis", "Gemini AI"):
            self._isi_gemini(folder)
        sisa = sum(1 for e in self._baca_entri_manual(path) if not e["arti"])
        if mesin != "Gemini AI" and sisa and not self.stop_flag:
            self.isi_manual_gtx(pakai_deepl=mesin != "Google Translate")
            sisa = sum(1 for e in self._baca_entri_manual(path) if not e["arti"])
        self.log(f"[Selesai] Isi manual. Masih kosong: {sisa} baris.")

    def buka_isi_manual(self):
        if self.is_running:
            messagebox.showinfo("Isi Manual", "Tunggu proses yang berjalan selesai.")
            return
        folder = self.work_dir.get().strip()
        path = os.path.join(folder, "manual.txt")
        if not os.path.exists(path):
            messagebox.showinfo("Isi Manual", "manual.txt belum ada di Folder Proyek.")
            return
        entri = self._baca_entri_manual(path)
        if not entri:
            messagebox.showinfo("Isi Manual", "manual.txt tidak berisi baris.")
            return
        entri_urut = sorted(range(len(entri)), key=lambda i: bool(entri[i]["arti"]))

        w = tk.Toplevel(self.root)
        w.title("Isi Manual")
        w.geometry("850x620")
        hitung = tk.StringVar()
        tk.Label(w, textvariable=hitung, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=8, pady=4)

        # bagian bawah dipasang dulu supaya tombol tidak terpotong saat jendela kecil
        bawah2 = tk.Frame(w)
        bawah2.pack(side="bottom", pady=(0, 8))
        bawah1 = tk.Frame(w)
        bawah1.pack(side="bottom", pady=6)
        t_arti = tk.Text(w, height=4, wrap="word", undo=True)
        t_arti.pack(side="bottom", fill="x", padx=8)
        tk.Label(w, text="Arti:").pack(side="bottom", anchor="w", padx=8)
        t_asli = tk.Text(w, height=4, wrap="word")
        t_asli.pack(side="bottom", fill="x", padx=8)
        tk.Label(w, text="Asli:").pack(side="bottom", anchor="w", padx=8)

        tengah = tk.Frame(w)
        tengah.pack(fill="both", expand=True, padx=8)
        kotak = tk.Listbox(tengah, exportselection=False)
        gulir = tk.Scrollbar(tengah, command=kotak.yview)
        kotak.config(yscrollcommand=gulir.set)
        gulir.pack(side="right", fill="y")
        kotak.pack(side="left", fill="both", expand=True)
        pilih = [0]

        def label(n):
            e = entri[entri_urut[n]]
            return ("[sudah] " if e["arti"] else "[kosong] ") + e["asli"][:120]

        def segarkan_hitung():
            hitung.set(f"Kosong: {sum(1 for e in entri if not e['arti'])} dari {len(entri)}")

        def tampil(n):
            pilih[0] = n
            e = entri[entri_urut[n]]
            t_asli.config(state="normal")
            t_asli.delete("1.0", "end")
            t_asli.insert("1.0", e["asli"])
            t_asli.config(state="disabled")
            t_arti.delete("1.0", "end")
            t_arti.insert("1.0", e["arti"])
            t_arti.edit_reset()
            kotak.selection_clear(0, "end")
            kotak.selection_set(n)
            kotak.see(n)

        def simpan(lanjut=True):
            n = pilih[0]
            e = entri[entri_urut[n]]
            arti = t_arti.get("1.0", "end").replace("\n", " ").strip()
            if arti and not self._kode_cocok(e["asli"], arti):
                messagebox.showwarning("Isi Manual", "Kode RPG Maker tidak sama dengan kalimat asli.", parent=w)
                return False
            e["arti"] = arti
            self._simpan_entri_manual(path, entri)
            kotak.delete(n)
            kotak.insert(n, label(n))
            segarkan_hitung()
            tampil(min(n + 1, len(entri) - 1) if lanjut else n)
            return True

        def jalankan(fungsi, nama):
            w.destroy()
            self.jalankan_thread(fungsi, nama)

        def pasang():
            if simpan(lanjut=False):
                jalankan(self.pasang_manual_v28, "Pasang manual")

        def reset():
            if messagebox.askyesno("Reset ARTI", "Kosongkan SEMUA ARTI? Backup dibuat.", parent=w):
                jalankan(self.reset_arti_manual, "Reset ARTI")

        def samakan():
            if messagebox.askyesno("Samakan", "Isi semua ARTI yang kosong dengan teks asli?", parent=w):
                jalankan(self.samakan_manual_asli, "Samakan ARTI")

        mesin = ttk.Combobox(bawah1, state="readonly", width=18,
                             values=["Otomatis", "Gemini AI", "DeepL / Google", "Google Translate"])
        mesin.current(0)
        mesin.pack(side="left", padx=4)

        def isi_semua():
            nama = mesin.get()
            jalankan(lambda: self._isi_semua_manual(folder, nama), "Isi manual")

        tk.Button(bawah1, text="Isi Semua Kosong", command=isi_semua).pack(side="left", padx=4)
        tk.Button(bawah1, text="Simpan", width=12, bg="#dff7e2", command=simpan).pack(side="left", padx=4)
        tk.Button(bawah1, text="Pasang ke Game", bg="#fff4d9", command=pasang).pack(side="left", padx=4)
        tk.Button(bawah2, text="Samakan Sisa = ASLI", command=samakan).pack(side="left", padx=4)
        tk.Button(bawah2, text="Reset ARTI", fg="#b71c1c", command=reset).pack(side="left", padx=4)

        for n in range(len(entri)):
            kotak.insert("end", label(n))
        kotak.bind("<<ListboxSelect>>", lambda _: kotak.curselection() and tampil(kotak.curselection()[0]))
        segarkan_hitung()
        tampil(0)

    def pasang_manual_v28(self):
        self._jalankan_skrip_v28("pasang")

if __name__ == "__main__":
    if sys.argv[1:2] == ["--mesin"]:
        for aliran in (sys.stdout, sys.stderr):
            aliran.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        sys.stdin.reconfigure(encoding="utf-8")
        jalankan_mesin(sys.argv[2], sys.argv[3:])
        sys.exit(0)
    os.system("")
    root = tk.Tk()
    app = RPGMSuiteApp(root)
    root.mainloop()
