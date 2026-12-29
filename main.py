import os
import sys
import io
import re
import threading
import flet as ft
import mesin_rpgm as mesin


class PenangkapLog(io.TextIOBase):
    """Menangkap output print() dari mesin_rpgm dan mengirimnya ke layar HP."""
    def __init__(self, callback_log, callback_progres):
        self.callback_log = callback_log
        self.callback_progres = callback_progres

    def write(self, teks):
        if not teks or not teks.strip():
            return len(teks)
        for baris in teks.splitlines():
            bersih = re.sub(r'\033\[[0-9;]*m', '', baris).strip()
            if not bersih:
                continue
            if bersih.startswith("##FILE|") or bersih.startswith("##TEKS|") or "% (" in bersih:
                self.callback_progres(bersih)
            else:
                self.callback_log(bersih)
        return len(teks)


def main(page: ft.Page):
    page.title = "RPG Maker All-in-One Suite v2.9"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 12
    page.scroll = ft.ScrollMode.AUTO

    default_dir = "/storage/emulated/0/RPGM" if os.path.exists("/storage/emulated/0") else os.getcwd()
    sedang_jalan = False

    input_work_dir = ft.TextField(
        label="Folder Proyek (data/, api_keys.txt)",
        value=default_dir,
        expand=True,
        text_size=13,
    )
    input_game_dir = ft.TextField(
        label="Folder Utama Game (untuk Scan/CSV/Sisa)",
        value=default_dir,
        expand=True,
        text_size=13,
    )
    dropdown_rasio = ft.Dropdown(
        label="Rasio Kotak Dialog",
        value="Standar (4:3)",
        options=[
            ft.dropdown.Option("Portrait (9:16)"),
            ft.dropdown.Option("Standar (4:3)"),
            ft.dropdown.Option("Widescreen (16:9)"),
        ],
        expand=True,
    )

    # --- FILE PICKER FLET 1.0+ (ASYNC) ---
    file_picker = ft.FilePicker()

    async def buka_picker(field_tujuan):
        hasil = await file_picker.get_directory_path()
        if hasil:
            field_tujuan.value = hasil
            tambah_log(f"[Folder] {hasil}")

    # --- PROGRESS BAR & LOG ---
    teks_file = ft.Text("File ini: -", size=12, weight=ft.FontWeight.BOLD)
    bar_file = ft.ProgressBar(value=0, color=ft.Colors.GREEN_600)
    teks_total = ft.Text("Total: -", size=12, weight=ft.FontWeight.BOLD)
    bar_total = ft.ProgressBar(value=0, color=ft.Colors.BLUE_600)

    kolom_log = ft.ListView(expand=True, spacing=2, auto_scroll=True)
    kotak_log = ft.Container(
        content=kolom_log,
        bgcolor="#1e1e1e",
        border_radius=8,
        padding=10,
        height=230,
    )

    file_ke = [0, 0]

    def tambah_log(pesan):
        warna = ft.Colors.GREEN_300 if "[SELESAI]" in pesan or "[AMAN]" in pesan else (
            ft.Colors.RED_300 if "[!]" in pesan or "Error" in pesan or "BERHENTI" in pesan else ft.Colors.WHITE
        )
        kolom_log.controls.append(
            ft.Text(pesan, color=warna, font_family="monospace", size=11)
        )
        if len(kolom_log.controls) > 150:
            kolom_log.controls.pop(0)
        page.update()

    def update_progres(baris):
        if baris.startswith("##FILE|"):
            _, ke, total, nama = baris.split("|", 3)
            file_ke[0], file_ke[1] = int(ke), int(total)
            teks_file.value = f"File ({ke}/{total}): {nama}"
            bar_file.value = 0
            bar_total.value = (int(ke) - 1) / max(1, int(total))
            teks_total.value = f"Total: {bar_total.value * 100:.1f}%"
        elif baris.startswith("##TEKS|"):
            _, sel, tot = baris.split("|")
            if int(tot) > 0:
                rasio = int(sel) / int(tot)
                bar_file.value = rasio
                teks_file.value = f"Progres: {rasio * 100:.1f}% ({sel}/{tot})"
        else:
            cocok = re.match(r"\s*([\d.]+)% \((\d+)/(\d+)\)", baris)
            if cocok:
                persen = float(cocok.group(1))
                bar_file.value = persen / 100.0
                teks_file.value = f"File ini: {persen:.1f}% ({cocok.group(2)}/{cocok.group(3)})"
                if file_ke[1] > 0:
                    tot_p = (file_ke[0] - 1 + persen / 100.0) / file_ke[1]
                    bar_total.value = tot_p
                    teks_total.value = f"Total: {tot_p * 100:.1f}% (file {file_ke[0]}/{file_ke[1]})"
        page.update()

    # --- EKSEKUSI MESIN DI BACKGROUND THREAD ---
    def jalankan_tugas(argumen_list, nama_tugas):
        nonlocal sedang_jalan
        if sedang_jalan:
            tambah_log("[INFO] Tunggu proses sebelumnya selesai dulu.")
            return

        w_dir = input_work_dir.value.strip()
        if not os.path.isdir(w_dir):
            tambah_log(f"[Error] Folder proyek tidak ditemukan: {w_dir}")
            return

        sedang_jalan = True
        bar_file.value = None
        tambah_log(f"=== Memulai: {nama_tugas} ===")
        page.update()

        kode_rasio = {"Portrait (9:16)": "1", "Standar (4:3)": "2", "Widescreen (16:9)": "3"}[dropdown_rasio.value]

        def worker():
            nonlocal sedang_jalan
            stdout_asli = sys.stdout
            stdin_asli = sys.stdin
            sys.stdout = PenangkapLog(tambah_log, update_progres)
            sys.stdin = io.StringIO(kode_rasio + "\n")
            try:
                mesin.jalankan_mesin(w_dir, argumen_list)
            except SystemExit as e:
                tambah_log(f"[Berhenti] Kode keluar: {e.code}")
            except Exception as e:
                tambah_log(f"[Error] {type(e).__name__}: {e}")
            finally:
                sys.stdout = stdout_asli
                sys.stdin = stdin_asli
                sedang_jalan = False
                bar_file.value = 1.0
                tambah_log(f"=== Selesai: {nama_tugas} ===")
                page.update()

        threading.Thread(target=worker, daemon=True).start()

    # --- KONTEN MASING-MASING MODUL ---
    panel_json = ft.Column([
        ft.Row([
            input_work_dir,
            ft.Button("Pilih", on_click=lambda _: page.run_task(buka_picker, input_work_dir)),
        ]),
        dropdown_rasio,
        ft.Row([
            ft.Button(
                "Mulai Translate JSON",
                bgcolor=ft.Colors.GREEN_600,
                color=ft.Colors.WHITE,
                expand=True,
                on_click=lambda _: jalankan_tugas([], "Translate JSON"),
            ),
            ft.Button(
                "Rapikan Baris",
                bgcolor=ft.Colors.BLUE_600,
                color=ft.Colors.WHITE,
                expand=True,
                on_click=lambda _: jalankan_tugas(["rapikan"], "Rapikan Potong Baris"),
            ),
        ]),
        ft.Row([
            ft.Button(
                "Pasang manual.txt",
                bgcolor=ft.Colors.AMBER_700,
                color=ft.Colors.WHITE,
                expand=True,
                on_click=lambda _: jalankan_tugas(["pasang"], "Pasang manual.txt"),
            ),
            ft.Button(
                "Terjemah Bantuan",
                bgcolor=ft.Colors.PURPLE_600,
                color=ft.Colors.WHITE,
                expand=True,
                on_click=lambda _: jalankan_tugas(["bantuan"], "Terjemah Bantuan"),
            ),
        ]),
    ], spacing=10)

    panel_sisa = ft.Column([
        ft.Row([
            input_game_dir,
            ft.Button("Pilih", on_click=lambda _: page.run_task(buka_picker, input_game_dir)),
        ]),
        ft.Row([
            ft.Button(
                "Scan Teks Inggris",
                bgcolor=ft.Colors.BLUE_600,
                color=ft.Colors.WHITE,
                expand=True,
                on_click=lambda _: jalankan_tugas(["scan", input_game_dir.value.strip()], "Scan Inggris"),
            ),
            ft.Button(
                "Terjemah Sisa & Misi",
                bgcolor=ft.Colors.GREEN_600,
                color=ft.Colors.WHITE,
                expand=True,
                on_click=lambda _: jalankan_tugas(["sisa", input_game_dir.value.strip()], "Teks Tersisa"),
            ),
        ]),
        ft.Row([
            ft.Button(
                "Translate CSV",
                bgcolor=ft.Colors.TEAL_600,
                color=ft.Colors.WHITE,
                expand=True,
                on_click=lambda _: jalankan_tugas(["csv"], "Translate CSV"),
            ),
            ft.Button(
                "Ulang CSV Belum",
                bgcolor=ft.Colors.ORANGE_700,
                color=ft.Colors.WHITE,
                expand=True,
                on_click=lambda _: jalankan_tugas(["csv_ulang"], "Ulang CSV"),
            ),
        ]),
    ], spacing=10)

    # --- NAVIGASI TAB ---
    wadah_panel = ft.Container(content=panel_json, padding=10)

    def ganti_tab(e):
        wadah_panel.content = panel_json if e.control.selected_index == 0 else panel_sisa

    nav_tab = ft.CupertinoSlidingSegmentedButton(
        selected_index=0,
        on_change=ganti_tab,
        controls=[
            ft.Text("1. JSON & Manual"),
            ft.Text("2. Scan, Sisa & CSV"),
        ],
    )

    # --- SUSUN HALAMAN UTAMA ---
    page.add(
        ft.Container(
            content=ft.Text("RPG Maker All-in-One Suite v2.9", size=18, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
            bgcolor="#1a237e",
            padding=12,
            border_radius=8,
        ),
        nav_tab,
        wadah_panel,
        ft.Divider(),
        teks_file,
        bar_file,
        teks_total,
        bar_total,
        ft.Text("Log Aktivitas:", size=12, weight=ft.FontWeight.BOLD),
        kotak_log,
    )


ft.run(main)
