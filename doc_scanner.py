import os
import sys
import uuid
import base64
import ctypes
import tempfile
import threading
import subprocess
import tkinter as tk
from tkinter import messagebox, filedialog
from datetime import datetime
import io
from PIL import Image, ImageTk, ImageOps
import customtkinter as ctk

WIA_ERRORS = {
    "0x80210001": "Неизвестная ошибка сканера (WIA_ERROR_GENERAL_ERROR).",
    "0x80210002": "В автоподатчике (ADF) закончилась бумага или лоток пуст.",
    "0x80210003": "Замятие бумаги в автоподатчике сканера.",
    "0x80210004": "Нет бумаги в лотке подачи.",
    "0x80210005": "Ошибка подачи бумаги в сканере.",
    "0x80210006": "Сканер занят другой программой или задачей.",
    "0x80210007": "Сканер разогревается, подождите несколько секунд.",
    "0x80210008": "Неверная команда драйвера сканера.",
    "0x80210009": "Сканер выключен, не готов или отсоединён кабель.",
    "0x8021000A": "Сбой связи со сканером (проверьте USB или сеть).",
    "0x8021000B": "Выбран неверный параметр сканирования (DPI / цветность).",
    "0x8021000C": "Требуется вмешательство пользователя (проверьте экран МФУ).",
    "0x8021000D": "Недостаточно памяти на устройстве для сканирования.",
    "0x80210015": "Сканеры не найдены в системе (проверьте питание и драйвер).",
    "0x80210016": "Открыта крышка сканера! Закройте крышку и повторите.",
    "0x80210017": "Лампа сканера не готова или неисправна.",
    "0x80070422": "Служба загрузки изображений Windows (stisvc) отключена!"
}

def translate_wia_error(raw_err):
    txt = str(raw_err).strip()
    for code, desc in WIA_ERRORS.items():
        if code.lower() in txt.lower():
            return f"{desc}\n(Код: {code})"
    if "no paper" in txt.lower() or "paper empty" in txt.lower():
        return WIA_ERRORS["0x80210002"]
    if "busy" in txt.lower():
        return WIA_ERRORS["0x80210006"]
    if "offline" in txt.lower() or "not ready" in txt.lower():
        return WIA_ERRORS["0x80210009"]
    return txt or "Не удалось выполнить сканирование."

def _run_ps_encoded(ps_code, timeout=60):
    enc = base64.b64encode(ps_code.encode("utf-16le")).decode("ascii")
    res = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", enc],
        capture_output=True, text=True, encoding="utf-8", errors="ignore",
        creationflags=subprocess.CREATE_NO_WINDOW, timeout=timeout
    )
    return res.stdout.strip(), res.stderr.strip()

def list_wia_scanners():
    ps = r'''
    try {
        $dm = New-Object -ComObject WIA.DeviceManager
        foreach ($d in $dm.DeviceInfos) {
            if ($d.Type -eq 1) {
                $name = $d.Properties("Name").Value
                Write-Output ($d.DeviceID + "|" + $name)
            }
        }
    } catch {
        Write-Output ("ERR|" + $_.Exception.Message)
    }
    '''
    out, err = _run_ps_encoded(ps, timeout=15)
    devices = []
    for line in out.splitlines():
        if "|" in line:
            did, name = line.split("|", 1)
            if did == "ERR":
                return [], translate_wia_error(name)
            devices.append((did.strip(), name.strip()))
    if not devices and err:
        return [], translate_wia_error(err)
    return devices, ""

def scan_wia_pages(device_id, use_adf=False, color_mode="color", dpi=200):
    out_dir = os.path.join(tempfile.gettempdir(), f"altay_scan_{uuid.uuid4().hex[:8]}")
    os.makedirs(out_dir, exist_ok=True)
    intent = 1 if color_mode == "color" else (2 if color_mode == "gray" else 4)
    feed = 1 if use_adf else 2

    ps = f'''
    $ErrorActionPreference = "Stop"
    try {{
        $dm = New-Object -ComObject WIA.DeviceManager
        $devInfo = $null
        foreach ($d in $dm.DeviceInfos) {{
            if ($d.DeviceID -eq '{device_id}') {{ $devInfo = $d; break }}
        }}
        if (-not $devInfo) {{ throw "Сканер не найден. Нажмите Обновить список." }}
        $dev = $devInfo.Connect()
        try {{ $dev.Properties("Document Handling Select").Value = {feed} }} catch {{}}
        $item = $dev.Items(1)
        try {{ $item.Properties("Current Intent").Value = {intent} }} catch {{}}
        try {{ $item.Properties("Horizontal Resolution").Value = {dpi} }} catch {{}}
        try {{ $item.Properties("Vertical Resolution").Value = {dpi} }} catch {{}}

        $idx = 1
        while ($true) {{
            try {{
                $img = $item.Transfer("{{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}}")
                $file = Join-Path '{out_dir}' ("page_" + $idx + ".bmp")
                if (Test-Path $file) {{ Remove-Item $file -Force }}
                $img.SaveFile($file)
                Write-Output ("PAGE|" + $file)
                $idx++
                if ({feed} -ne 1) {{ break }}
            }} catch {{
                $msg = $_.Exception.Message
                if ($idx -gt 1 -and ($msg -match "80210002" -or $msg -match "80210004" -or $msg -match "empty" -or $msg -match "не найдены")) {{
                    break
                }}
                throw $_
            }}
        }}
    }} catch {{
        $hex = ""
        if ($_.Exception.HResult) {{
            $hex = ("0x{{0:X8}}" -f $_.Exception.HResult)
        }}
        Write-Output ("ERR|" + $hex + " " + $_.Exception.Message)
    }}
    '''
    out, err = _run_ps_encoded(ps, timeout=180)
    pages = []
    for line in out.splitlines():
        if line.startswith("PAGE|"):
            p = line.split("|", 1)[1].strip()
            if os.path.exists(p):
                pages.append(p)
        elif line.startswith("ERR|"):
            return pages, translate_wia_error(line.split("|", 1)[1])
    if not pages and err:
        return [], translate_wia_error(err)
    return pages, ""
class DocumentScannerWindow(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Сканер документов (PDF / JPEG / Многостраничный) — Altay System Tools")
        self.geometry("860x710")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.configure(fg_color="#1e2124")
        try:
            ico_p = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "shield_icon.ico")
            if os.path.exists(ico_p):
                self.after(200, lambda: self.iconbitmap(ico_p))
        except Exception:
            pass

        self.devices = []
        self.pages = []
        self.cur_idx = 0
        self.scanning = False
        self._preview_tk = None

        self._build_ui()
        self.refresh_devices()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        top = ctk.CTkFrame(self, fg_color="#2b2d31", corner_radius=10, border_width=1, border_color="#3f4147")
        top.pack(fill="x", padx=14, pady=(12, 6))

        r1 = ctk.CTkFrame(top, fg_color="transparent")
        r1.pack(fill="x", padx=12, pady=(10, 6))
        ctk.CTkLabel(r1, text="Сканер / МФУ:", font=("Segoe UI", 12, "bold"), text_color="#f1f5f9").pack(side="left")

        self.dev_var = ctk.StringVar(value="Поиск устройств...")
        self.dev_menu = ctk.CTkOptionMenu(
            r1, variable=self.dev_var, values=["Поиск устройств..."], width=410, height=30,
            font=("Segoe UI", 11, "bold"), fg_color="#1e1f22", button_color="#3b3f45", button_hover_color="#484d54"
        )
        self.dev_menu.pack(side="left", padx=8)

        self.ref_btn = ctk.CTkButton(
            r1, text="↻ Обновить", width=105, height=30, font=("Segoe UI", 11, "bold"),
            fg_color="#3b3f45", hover_color="#484d54", command=self.refresh_devices
        )
        self.ref_btn.pack(side="left", padx=4)

        ctk.CTkButton(
            r1, text="⚙ Настроить WIA", width=130, height=30, font=("Segoe UI", 11, "bold"),
            fg_color="#4e5058", hover_color="#6d6f78", command=self.restart_wia_service
        ).pack(side="right")

        r2 = ctk.CTkFrame(top, fg_color="transparent")
        r2.pack(fill="x", padx=12, pady=(2, 10))

        ctk.CTkLabel(r2, text="Подача:", font=("Segoe UI", 11, "bold"), text_color="#cbd5e1").pack(side="left")
        self.feed_var = ctk.StringVar(value="Планшет (со стекла)")
        ctk.CTkOptionMenu(
            r2, variable=self.feed_var, values=["Планшет (со стекла)", "Автоподатчик (ADF - пачка)"],
            width=185, height=28, font=("Segoe UI", 11), fg_color="#1e1f22", button_color="#3b3f45"
        ).pack(side="left", padx=(6, 12))

        ctk.CTkLabel(r2, text="Цвет:", font=("Segoe UI", 11, "bold"), text_color="#cbd5e1").pack(side="left")
        self.color_var = ctk.StringVar(value="Цветной")
        ctk.CTkOptionMenu(
            r2, variable=self.color_var, values=["Цветной", "Оттенки серого", "Чёрно-белый"],
            width=135, height=28, font=("Segoe UI", 11), fg_color="#1e1f22", button_color="#3b3f45"
        ).pack(side="left", padx=(6, 12))

        ctk.CTkLabel(r2, text="DPI:", font=("Segoe UI", 11, "bold"), text_color="#cbd5e1").pack(side="left")
        self.dpi_var = ctk.StringVar(value="200")
        ctk.CTkOptionMenu(
            r2, variable=self.dpi_var, values=["150", "200", "300"],
            width=75, height=28, font=("Segoe UI", 11), fg_color="#1e1f22", button_color="#3b3f45"
        ).pack(side="left", padx=(6, 12))

        ctk.CTkLabel(r2, text="Формат:", font=("Segoe UI", 11, "bold"), text_color="#cbd5e1").pack(side="left")
        self.fmt_var = ctk.StringVar(value="PDF (один файл)")
        ctk.CTkOptionMenu(
            r2, variable=self.fmt_var, values=["PDF (один файл)", "JPEG (картинки)"],
            width=135, height=28, font=("Segoe UI", 11, "bold"), fg_color="#1f7a4c", button_color="#175e3a"
        ).pack(side="left", padx=(6, 0))
        act = ctk.CTkFrame(self, fg_color="#2b2d31", corner_radius=10, border_width=1, border_color="#3f4147")
        act.pack(fill="x", padx=14, pady=(0, 6))

        self.scan_new_btn = ctk.CTkButton(
            act, text="▶ Сканировать (новый пакет)", width=215, height=34, font=("Segoe UI", 12, "bold"),
            fg_color="#1f7a4c", hover_color="#175e3a", text_color="#ffffff",
            command=lambda: self.start_scan(append=False)
        )
        self.scan_new_btn.pack(side="left", padx=(12, 6), pady=8)

        self.scan_add_btn = ctk.CTkButton(
            act, text="+ Добавить лист", width=145, height=34, font=("Segoe UI", 12, "bold"),
            fg_color="#3b3f45", hover_color="#484d54", text_color="#f1f5f9",
            command=lambda: self.start_scan(append=True)
        )
        self.scan_add_btn.pack(side="left", padx=4, pady=8)

        self.save_btn = ctk.CTkButton(
            act, text="💾 Сохранить как...", width=155, height=34, font=("Segoe UI", 12, "bold"),
            fg_color="#2563eb", hover_color="#1d4ed8", text_color="#ffffff",
            command=lambda: self.save_result(quick_desktop=False)
        )
        self.save_btn.pack(side="right", padx=(4, 12), pady=8)

        self.quick_btn = ctk.CTkButton(
            act, text="⚡ На Рабочий стол", width=155, height=34, font=("Segoe UI", 12, "bold"),
            fg_color="#0f766e", hover_color="#115e59", text_color="#ffffff",
            command=lambda: self.save_result(quick_desktop=True)
        )
        self.quick_btn.pack(side="right", padx=4, pady=8)

        self.compress_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            act, text="Сжать PDF", variable=self.compress_var, width=20, checkbox_width=18, checkbox_height=18,
            font=("Segoe UI", 11, "bold"), text_color="#cbd5e1", fg_color="#1f7a4c", hover_color="#175e3a"
        ).pack(side="right", padx=6, pady=8)

        self.clear_btn = ctk.CTkButton(
            act, text="Очистить", width=90, height=34, font=("Segoe UI", 11, "bold"),
            fg_color="#4e5058", hover_color="#6d6f78", command=self.clear_pages
        )
        self.clear_btn.pack(side="right", padx=4, pady=8)

        mid = ctk.CTkFrame(self, fg_color="#181a1d", corner_radius=10, border_width=1, border_color="#3f4147")
        mid.pack(fill="both", expand=True, padx=14, pady=4)

        nav = ctk.CTkFrame(mid, fg_color="#232428", corner_radius=8, height=34)
        nav.pack(fill="x", padx=8, pady=(8, 4))
        nav.pack_propagate(False)

        self.prev_btn = ctk.CTkButton(nav, text="◀ Лист", width=80, height=24, font=("Segoe UI", 11, "bold"), fg_color="#3b3f45", command=lambda: self._switch_page(-1))
        self.prev_btn.pack(side="left", padx=6, pady=5)

        self.page_lbl = ctk.CTkLabel(nav, text="Страниц в пакете: 0", font=("Segoe UI", 11, "bold"), text_color="#f1f5f9")
        self.page_lbl.pack(side="left", padx=10)

        self.next_btn = ctk.CTkButton(nav, text="Лист ▶", width=80, height=24, font=("Segoe UI", 11, "bold"), fg_color="#3b3f45", command=lambda: self._switch_page(1))
        self.next_btn.pack(side="left", padx=6)

        ctk.CTkButton(nav, text="Сдвинуть ◀", width=92, height=24, font=("Segoe UI", 10, "bold"), fg_color="#4e5058", hover_color="#6d6f78", command=lambda: self._move_page(-1)).pack(side="left", padx=(10, 2))
        ctk.CTkButton(nav, text="Сдвинуть ▶", width=92, height=24, font=("Segoe UI", 10, "bold"), fg_color="#4e5058", hover_color="#6d6f78", command=lambda: self._move_page(1)).pack(side="left", padx=2)

        ctk.CTkButton(nav, text="✕ Удалить лист", width=110, height=24, font=("Segoe UI", 11, "bold"), fg_color="#7f1d1d", hover_color="#991b1b", command=self.delete_current_page).pack(side="right", padx=6)
        ctk.CTkButton(nav, text="↻ Повернуть 90°", width=120, height=24, font=("Segoe UI", 11, "bold"), fg_color="#3b3f45", hover_color="#484d54", command=self.rotate_current_page).pack(side="right", padx=4)

        self.canvas = tk.Canvas(mid, bg="#181a1d", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=(2, 8))

        self.err_box = ctk.CTkFrame(self, fg_color="#2b2d31", corner_radius=10, border_width=1, border_color="#3f4147")
        self.err_box.pack(fill="x", padx=14, pady=(4, 12))
        self.status_lbl = ctk.CTkLabel(
            self.err_box, text="Готов к работе. Выберите сканер и нажмите «Сканировать».",
            font=("Segoe UI", 11, "bold"), text_color="#2ecc71", anchor="w", justify="left", wraplength=810
        )
        self.status_lbl.pack(fill="x", padx=12, pady=8)
    def _set_status(self, text, is_error=False):
        if is_error:
            self.err_box.configure(fg_color="#3b1d20", border_color="#ef4444")
            self.status_lbl.configure(text=f"⚠ ОШИБКА СКАНЕРА: {text}", text_color="#fca5a5")
        else:
            self.err_box.configure(fg_color="#2b2d31", border_color="#3f4147")
            self.status_lbl.configure(text=text, text_color="#2ecc71")

    def restart_wia_service(self):
        self._set_status("Настройка служб сканирования (WIA / WSD / SSDP), брандмауэра и поиск устройств...")
        ps = (
            'foreach ($s in @("stisvc","DeviceAssociationService","SSDPSRV","upnphost","FDResPub")) { '
            '  Set-Service $s -StartupType Automatic -ErrorAction SilentlyContinue; '
            '  Start-Service $s -ErrorAction SilentlyContinue '
            '}; '
            'Restart-Service stisvc -Force -ErrorAction SilentlyContinue; '
            'netsh advfirewall firewall set rule group="Network Discovery" new enable=Yes | Out-Null; '
            'pnputil /scan-devices | Out-Null'
        )
        ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe", f'-NoProfile -Command "{ps}"', None, 0)
        self.after(3500, self.refresh_devices)

    def refresh_devices(self):
        self.ref_btn.configure(state="disabled", text="Поиск...")
        def _w():
            devs, err = list_wia_scanners()
            def _ui():
                if not self.winfo_exists():
                    return
                self.ref_btn.configure(state="normal", text="↻ Обновить")
                self.devices = devs
                if devs:
                    names = [f"{n} [{i+1}]" for i, (_, n) in enumerate(devs)]
                    self.dev_menu.configure(values=names)
                    self.dev_var.set(names[0])
                    self._set_status(f"Найдено сканеров: {len(devs)}. Готов к сканированию.")
                else:
                    self.dev_menu.configure(values=["Сканеры не найдены"])
                    self.dev_var.set("Сканеры не найдены")
                    self._set_status(err or "Сканеры не найдены. Проверьте USB/сеть и питание МФУ.", is_error=True)
            self.after(0, _ui)
        threading.Thread(target=_w, daemon=True).start()

    def start_scan(self, append=False):
        if self.scanning:
            return
        if not self.devices:
            self._set_status("Сначала подключите сканер и нажмите «Обновить».", is_error=True)
            return
        sel_txt = self.dev_var.get()
        dev_id = self.devices[0][0]
        for idx, (did, name) in enumerate(self.devices):
            if sel_txt == f"{name} [{idx+1}]":
                dev_id = did
                break

        use_adf = "ADF" in self.feed_var.get()
        c_map = {"Цветной": "color", "Оттенки серого": "gray", "Чёрно-белый": "bw"}
        c_mode = c_map.get(self.color_var.get(), "color")
        dpi = int(self.dpi_var.get())

        self.scanning = True
        self.scan_new_btn.configure(state="disabled")
        self.scan_add_btn.configure(state="disabled")
        self._set_status("Идёт сканирование... Пожалуйста, не открывайте крышку сканера.")

        def _scan_w():
            new_paths, err = scan_wia_pages(dev_id, use_adf=use_adf, color_mode=c_mode, dpi=dpi)
            def _done():
                if not self.winfo_exists():
                    return
                self.scanning = False
                self.scan_new_btn.configure(state="normal")
                self.scan_add_btn.configure(state="normal")
                if new_paths:
                    if not append:
                        self.pages.clear()
                    for p in new_paths:
                        img = Image.open(p).convert("RGB")
                        if c_mode in ("gray", "bw"):
                            img = ImageOps.autocontrast(img, cutoff=1)
                        self.pages.append(img)
                    self.cur_idx = len(self.pages) - 1
                    self._render_preview()
                    self._set_status(f"Отсканировано листов: {len(new_paths)}. Всего в пакете: {len(self.pages)}.")
                if err:
                    if use_adf and not new_paths and ("80210002" in err or "80210004" in err or "лоток пуст" in err.lower()):
                        if messagebox.askyesno("Лоток ADF пуст", "В автоподатчике нет бумаги.\nПереключиться на планшет (со стекла) и отсканировать?", parent=self):
                            self.feed_var.set("Планшет (со стекла)")
                            self.after(100, lambda: self.start_scan(append=append))
                            return
                    self._set_status(err, is_error=True)
            self.after(0, _done)
        threading.Thread(target=_scan_w, daemon=True).start()

    def _render_preview(self):
        self.canvas.delete("all")
        total = len(self.pages)
        if total == 0:
            self.page_lbl.configure(text="Страниц в пакете: 0")
            self.canvas.create_text(410, 185, text="Здесь появится предпросмотр отсканированных документов", fill="#64748b", font=("Segoe UI", 12, "bold"))
            return
        self.cur_idx = max(0, min(total - 1, self.cur_idx))
        self.page_lbl.configure(text=f"Лист {self.cur_idx + 1} из {total}")
        img = self.pages[self.cur_idx]
        cw, ch = 800, 355
        ratio = min(cw / img.width, ch / img.height)
        nw, nh = max(1, int(img.width * ratio)), max(1, int(img.height * ratio))
        resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
        self._preview_tk = ImageTk.PhotoImage(resized)
        self.canvas.create_image(410, 182, image=self._preview_tk, anchor="center")

    def _switch_page(self, delta):
        if self.pages:
            self.cur_idx = (self.cur_idx + delta) % len(self.pages)
            self._render_preview()

    def rotate_current_page(self):
        if self.pages:
            self.pages[self.cur_idx] = self.pages[self.cur_idx].rotate(-90, expand=True)
            self._render_preview()

    def delete_current_page(self):
        if self.pages:
            self.pages.pop(self.cur_idx)
            self._render_preview()

    def clear_pages(self):
        self.pages.clear()
        self.cur_idx = 0
        self._render_preview()
        self._set_status("Пакет страниц очищен.")

    def _move_page(self, delta):
        if len(self.pages) < 2:
            return
        new_idx = self.cur_idx + delta
        if 0 <= new_idx < len(self.pages):
            self.pages[self.cur_idx], self.pages[new_idx] = self.pages[new_idx], self.pages[self.cur_idx]
            self.cur_idx = new_idx
            self._render_preview()

    def _prepare_pdf_pages(self):
        if not self.compress_var.get():
            return self.pages
        compressed = []
        for pg in self.pages:
            w, h = pg.size
            max_side = 1754
            if max(w, h) > max_side:
                scale = max_side / float(max(w, h))
                pg_work = pg.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
            else:
                pg_work = pg
            buf = io.BytesIO()
            pg_work.save(buf, format="JPEG", quality=75, optimize=True)
            buf.seek(0)
            compressed.append(Image.open(buf).convert("RGB"))
        return compressed

    def save_result(self, quick_desktop=False):
        if not self.pages:
            messagebox.showwarning("Нет страниц", "Сначала отсканируйте хотя бы один документ.", parent=self)
            return
        ts = datetime.now().strftime("%d.%m_%H-%M-%S")
        is_pdf = "PDF" in self.fmt_var.get()
        desktop_dir = os.path.join(os.path.expanduser("~"), "Desktop")

        if is_pdf:
            if quick_desktop:
                fp = os.path.join(desktop_dir, f"Скан_{ts}.pdf")
            else:
                fp = filedialog.asksaveasfilename(
                    parent=self, title="Сохранить скан в PDF",
                    initialfile=f"Scan_{ts}.pdf", defaultextension=".pdf",
                    filetypes=[("PDF документ", "*.pdf")]
                )
            if not fp:
                return
            try:
                pdf_pages = self._prepare_pdf_pages()
                first, rest = pdf_pages[0], pdf_pages[1:]
                first.save(fp, "PDF", resolution=150.0, save_all=True, append_images=rest)
                size_kb = round(os.path.getsize(fp) / 1024, 1)
                self._set_status(f"PDF сохранён ({size_kb} КБ): {fp}")
                if quick_desktop:
                    os.startfile(fp)
                elif messagebox.askyesno("Готово", f"PDF успешно сохранён ({len(self.pages)} стр., {size_kb} КБ)!\nОткрыть файл сейчас?", parent=self):
                    os.startfile(fp)
            except Exception as e:
                self._set_status(f"Ошибка сохранения PDF: {e}", is_error=True)
        else:
            if quick_desktop:
                fp = os.path.join(desktop_dir, f"Скан_{ts}.jpg")
            else:
                fp = filedialog.asksaveasfilename(
                    parent=self, title="Сохранить скан в JPEG",
                    initialfile=f"Scan_{ts}.jpg", defaultextension=".jpg",
                    filetypes=[("JPEG изображение", "*.jpg;*.jpeg")]
                )
            if not fp:
                return
            try:
                base, ext = os.path.splitext(fp)
                saved_files = []
                for idx, pg in enumerate(self.pages):
                    out_p = fp if len(self.pages) == 1 else f"{base}_стр{idx+1}{ext}"
                    pg.save(out_p, "JPEG", quality=88, optimize=True)
                    saved_files.append(out_p)
                self._set_status(f"Сохранено JPEG-файлов: {len(saved_files)}")
                if quick_desktop:
                    os.startfile(saved_files[0])
                elif messagebox.askyesno("Готово", f"Сохранено изображений: {len(saved_files)}!\nОткрыть первый файл?", parent=self):
                    os.startfile(saved_files[0])
            except Exception as e:
                self._set_status(f"Ошибка сохранения JPEG: {e}", is_error=True)

    def _on_close(self):
        self.destroy()

def open_doc_scanner(parent):
    return DocumentScannerWindow(parent)
