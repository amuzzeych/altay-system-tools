import os, re, sys, base64, threading, subprocess, webbrowser
import customtkinter as ctk
from tkinter import messagebox

BROTHER_GUIDES = {
    "Brother MFC-L2700DN (Тонер и Барабан)": (
        "СБРОС ТОНЕРА:\n1. Откройте переднюю крышку.\n2. Зажмите [OK] на 2 сек (появится «Заменить барабан?»).\n"
        "3. Нажмите [Старт], затем наберите [0] и [0] («Принято») и закройте крышку.\n\n"
        "СБРОС БАРАБАНА: Откройте крышку -> зажмите [OK] на 2 сек -> нажмите [1] -> закройте крышку."
    ),
    "Brother DCP-L2500DR (Тонер и Барабан)": (
        "СБРОС ТОНЕРА:\n1. Откройте переднюю крышку.\n2. Зажмите [OK] на 2 сек -> нажмите [Старт].\n"
        "3. Нажмите [▲] 1 раз, затем [▼] 1 раз («00») -> нажмите [OK] и закройте крышку.\n\n"
        "СБРОС БАРАБАНА: Откройте крышку -> зажмите [OK] на 2 сек -> нажмите [▲] -> закройте крышку."
    ),
    "Kyocera ECOSYS M2235dn / M2540dn / M2040dn / M3145dn / MA4500x": (
        "СБРОС «НЕОРИГИНАЛЬНЫЙ ТОНЕР» / БЛОКИРОВКИ ПЕЧАТИ:\n"
        "1. Зажмите одновременно кнопки [OK] и [Стоп / Сброс] (красный круг) на 3–5 секунд.\n"
        "2. Принтер разблокируется и продолжит печатать."
    ),
    "Ricoh SP 311 / SP 325": (
        "СБРОС ОШИБОК RICOH:\n"
        "1. Откройте крышку, достаньте и встряхните картридж, вставьте обратно.\n"
        "2. Зажмите красную кнопку [Стоп / Сброс] на 3 секунды."
    ),
    "iRU Strato HM-2401DNW (Тонер и Фотобарабан)": (
        "СБРОС ОШИБОК iRU STRATO:\n"
        "1. Откройте переднюю крышку, переустановите драм-юнит с картриджем и плотно закройте крышку.\n"
        "2. Перезагрузите МФУ кнопкой питания на 10 секунд."
    ),
    "Brother: Режим «Продолжить печать» (Continue Mode)": (
        "Печать до полного окончания тонера:\n"
        "1. [Меню] -> [Общие настройки] -> [Заменить тонер] -> выберите [Продолжить] и нажмите [OK]."
    )
}
def _run_ps_b64(ps_script, timeout=25):
    enc = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", enc],
        capture_output=True, text=True, encoding="utf-8", errors="ignore",
        creationflags=subprocess.CREATE_NO_WINDOW, timeout=timeout
    )

def fix_print_system_silent():
    ps = (
        '$ErrorActionPreference = "SilentlyContinue"; Stop-Service Spooler -Force; '
        '$files = Get-ChildItem "$env:WINDIR\\System32\\spool\\PRINTERS\\*" -File; '
        '$cnt = ($files | Measure-Object).Count; $files | Remove-Item -Force; '
        'Set-Service Spooler -StartupType Automatic; Start-Service Spooler; '
        '(Get-Service Spooler).WaitForStatus("Running", "00:00:10"); Start-Sleep -Seconds 2; '
        'Get-CimInstance Win32_Printer | ForEach-Object { '
        '  if ($_.WorkOffline) { Set-Printer -Name $_.Name -WorkOffline $false }; '
        '  if ($_.PrinterStatus -eq 4 -or $_.ExtendedPrinterStatus -eq 7) { Resume-Printer -Name $_.Name } '
        '}; netsh advfirewall firewall set rule group="File and Printer Sharing" new enable=Yes | Out-Null; '
        'Write-Output "OK|$cnt"'
    )
    res = _run_ps_b64(ps, timeout=30)
    for line in res.stdout.splitlines():
        if line.startswith("OK|"): return True, int(line.split("|")[1])
    return False, 0

def get_printers_with_ip():
    ps = (
        '$ErrorActionPreference = "SilentlyContinue"; $svc = Get-Service Spooler; '
        'if ($svc -and $svc.Status -ne "Running") { Start-Service Spooler; Start-Sleep -Seconds 2 }; '
        '$seen = @{}; $ports = @{}; '
        'Get-CimInstance Win32_TCPIPPrinterPort | ForEach-Object { $ports[$_.Name] = $_.HostAddress }; '
        'Get-CimInstance Win32_Printer | ForEach-Object { '
        '  $seen[$_.Name] = $true; $ip = $ports[$_.PortName]; '
        '  if (-not $ip -and $_.PortName -match "(\\d+\\.\\d+\\.\\d+\\.\\d+)") { $ip = $matches[1] }; '
        '  if (-not $ip -and $_.SystemName -and $_.SystemName -ne $env:COMPUTERNAME) { $ip = $_.SystemName }; '
        '  Write-Output ($_.Name + "|" + $_.PrinterStatus + "|" + $_.PortName + "|" + $ip) '
        '}; '
        '$devKey = Get-ItemProperty "HKCU:\\Software\\Microsoft\\Windows NT\\CurrentVersion\\Devices"; '
        'if ($devKey) { $devKey.PSObject.Properties | Where-Object { $_.Name -notlike "PS*" } | ForEach-Object { '
        '  $n = $_.Name; if (-not $seen.ContainsKey($n)) { '
        '    $srv = ""; if ($n -match "^\\\\\\\\([^\\\\]+)") { $srv = $matches[1] }; '
        '    Write-Output ($n + "|3|" + $_.Value + "|" + $srv) } } }'
    )
    res = _run_ps_b64(ps, timeout=20)
    out = []
    for line in res.stdout.splitlines():
        parts = line.split("|")
        if len(parts) >= 4 and parts[0].strip():
            out.append({"name": parts[0].strip(), "status": parts[1].strip(), "port": parts[2].strip(), "ip": parts[3].strip()})
    return out
class PrinterFixWindow(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Фикс Принтера и сброс ошибок — Altay System Tools")
        self.geometry("760x640"); self.resizable(False, False); self.attributes("-topmost", True); self.configure(fg_color="#1e2124")
        try:
            ico_p = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "shield_icon.ico")
            if os.path.exists(ico_p): self.after(200, lambda: self.iconbitmap(ico_p))
        except Exception: pass
        self.printers = []
        self._build_ui()
        self.reload_printers()
        self.status_lbl.configure(text="✓ Список принтеров загружен. Нажмите «⚡ Повторить авто-лечение» для очистки очереди.", text_color="#2ecc71")
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def _build_ui(self):
        top = ctk.CTkFrame(self, fg_color="#2b2d31", corner_radius=10, border_width=1, border_color="#3f4147")
        top.pack(fill="x", padx=14, pady=(12, 6))
        hdr_row = ctk.CTkFrame(top, fg_color="transparent"); hdr_row.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(hdr_row, text="АВТОМАТИЧЕСКОЕ ЛЕЧЕНИЕ ОЧЕРЕДИ ПЕЧАТИ И СТАТУСА ПРИНТЕРОВ", font=("Segoe UI", 12, "bold"), text_color="#f1f5f9").pack(side="left")
        self.share_btn = ctk.CTkButton(hdr_row, text="📤 Расшарить по сети", width=165, height=28, font=("Segoe UI", 11, "bold"), fg_color="#0f766e", hover_color="#115e59", text_color="#ffffff", command=self.share_selected_printer)
        self.share_btn.pack(side="right")
        self.status_lbl = ctk.CTkLabel(top, text="Загрузка принтеров...", font=("Segoe UI", 11, "bold"), text_color="#2ecc71", anchor="w", justify="left", wraplength=710)
        self.status_lbl.pack(fill="x", padx=12, pady=(0, 8))
        r_sel = ctk.CTkFrame(top, fg_color="transparent"); r_sel.pack(fill="x", padx=12, pady=(0, 10))
        ctk.CTkLabel(r_sel, text="Принтер:", font=("Segoe UI", 11, "bold"), text_color="#cbd5e1").pack(side="left")
        self.prt_var = ctk.StringVar(value="Поиск принтеров...")
        self.prt_menu = ctk.CTkOptionMenu(r_sel, variable=self.prt_var, values=["Поиск принтеров..."], width=360, height=28, font=("Segoe UI", 11, "bold"), fg_color="#1e1f22", button_color="#3b3f45", command=lambda _v: self._update_ip_info())
        self.prt_menu.pack(side="left", padx=8)
        self.ip_lbl = ctk.CTkLabel(r_sel, text="Порт: —", font=("Segoe UI", 11, "bold"), text_color="#94a3b8"); self.ip_lbl.pack(side="left", padx=6)
        btn_row = ctk.CTkFrame(self, fg_color="transparent"); btn_row.pack(fill="x", padx=14, pady=4)
        self.fix_btn = ctk.CTkButton(btn_row, text="⚡ Повторить авто-лечение", width=195, height=34, font=("Segoe UI", 12, "bold"), fg_color="#1f7a4c", hover_color="#175e3a", text_color="#ffffff", command=self.run_auto_fix)
        self.fix_btn.pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="🌐 Веб-панель принтера (IP)", width=205, height=34, font=("Segoe UI", 12, "bold"), fg_color="#2563eb", hover_color="#1d4ed8", text_color="#ffffff", command=self.open_printer_web).pack(side="left", padx=6)
        ctk.CTkButton(btn_row, text="🖨 Пробная страница", width=165, height=34, font=("Segoe UI", 12, "bold"), fg_color="#3b3f45", hover_color="#484d54", text_color="#f1f5f9", command=self.print_test_page).pack(side="left", padx=6)
        ctk.CTkButton(btn_row, text="↻ Обновить", width=105, height=34, font=("Segoe UI", 11, "bold"), fg_color="#4e5058", hover_color="#6d6f78", command=self.reload_printers).pack(side="right")
        br_card = ctk.CTkFrame(self, fg_color="#2b2d31", corner_radius=10, border_width=1, border_color="#3f4147"); br_card.pack(fill="both", expand=True, padx=14, pady=(6, 12))
        ctk.CTkLabel(br_card, text="ИНСТРУКЦИЯ СБРОСА ОШИБОК ДЛЯ ВАШЕГО ПАРКА ПРИНТЕРОВ (BROTHER / KYOCERA / RICOH / IRU)", font=("Segoe UI", 12, "bold"), text_color="#f0b232").pack(anchor="w", padx=12, pady=(10, 4))
        models = list(BROTHER_GUIDES.keys())
        self.model_var = ctk.StringVar(value=models[0])
        ctk.CTkOptionMenu(br_card, variable=self.model_var, values=models, height=32, font=("Segoe UI", 11, "bold"), fg_color="#1e1f22", button_color="#3b3f45", command=self._on_model_change).pack(fill="x", padx=12, pady=(4, 8))
        self.guide_box = ctk.CTkTextbox(br_card, fg_color="#181a1d", text_color="#f1f5f9", border_width=1, border_color="#3f4147", font=("Segoe UI", 12), wrap="word")
        self.guide_box.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self._on_model_change(models[0])
    def _on_model_change(self, val):
        self.guide_box.configure(state="normal"); self.guide_box.delete("1.0", "end"); self.guide_box.insert("1.0", BROTHER_GUIDES.get(val, "")); self.guide_box.configure(state="disabled")

    def run_auto_fix(self):
        self.fix_btn.configure(state="disabled", text="Лечение...")
        def _w():
            ok, cleared = fix_print_system_silent(); prts = get_printers_with_ip()
            def _ui():
                if not self.winfo_exists(): return
                self.fix_btn.configure(state="normal", text="⚡ Повторить авто-лечение"); self.printers = prts; self._fill_printer_menu()
                self.status_lbl.configure(text=f"✓ Готово! Очередь очищена (удалено заданий: {cleared}), автономный режим снят.", text_color="#2ecc71")
            self.after(0, _ui)
        threading.Thread(target=_w, daemon=True).start()

    def reload_printers(self):
        def _w():
            prts = get_printers_with_ip()
            def _ui():
                if not self.winfo_exists(): return
                self.printers = prts; self._fill_printer_menu()
            self.after(0, _ui)
        threading.Thread(target=_w, daemon=True).start()

    def _fill_printer_menu(self):
        if not self.printers:
            self.prt_menu.configure(values=["Принтеры не найдены"]); self.prt_var.set("Принтеры не найдены"); self.ip_lbl.configure(text="Порт: —"); return
        names = [p["name"] for p in self.printers]; self.prt_menu.configure(values=names)
        if self.prt_var.get() not in names:
            br = next((n for n in names if any(k in n.lower() for k in ("brother", "kyocera", "ricoh", "iru"))), names[0]); self.prt_var.set(br)
        cur_low = self.prt_var.get().lower()
        for g_key in BROTHER_GUIDES:
            if ("l2700" in cur_low and "l2700" in g_key.lower()) or ("l2500" in cur_low and "l2500" in g_key.lower()) or ("kyocera" in cur_low and "kyocera" in g_key.lower()) or ("ricoh" in cur_low and "ricoh" in g_key.lower()) or ("iru" in cur_low and "iru" in g_key.lower()):
                self.model_var.set(g_key); self._on_model_change(g_key); break
        self._update_ip_info()

    def _get_selected_printer(self): return next((p for p in self.printers if p["name"] == self.prt_var.get()), None)

    def _update_ip_info(self):
        p = self._get_selected_printer()
        if not p: self.ip_lbl.configure(text="Порт: —")
        elif p["ip"]: self.ip_lbl.configure(text=f"IP/Сервер: {p['ip']}", text_color="#2ecc71")
        else: self.ip_lbl.configure(text=f"Порт: {p['port']}", text_color="#94a3b8")

    def share_selected_printer(self):
        p = self._get_selected_printer()
        if not p: return messagebox.showwarning("Принтер не выбран", "Сначала выберите принтер из списка.", parent=self)
        pname = p["name"]; safe_share = re.sub(r"[^A-Za-z0-9_-]+", "_", pname).strip("_") or "SharedPrinter"
        pname_b64 = base64.b64encode(pname.encode("utf-16le")).decode("ascii")
        self.share_btn.configure(state="disabled", text="Настройка...")
        def _w():
            ps = (
                f'$pName = [System.Text.Encoding]::Unicode.GetString([System.Convert]::FromBase64String("{pname_b64}")); '
                f'Set-Printer -Name $pName -Shared $true -ShareName "{safe_share}"; '
                f'netsh advfirewall firewall set rule group="File and Printer Sharing" new enable=Yes | Out-Null; '
                f'New-Item -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Print" -Force | Out-Null; '
                f'Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Print" -Name "RpcAuthnLevelPrivacyEnabled" -Value 0 -Type DWord -Force; '
                f'Write-Output ("OK|\\\\" + $env:COMPUTERNAME + "\\{safe_share}")'
            )
            res = _run_ps_b64(ps, timeout=20)
            unc = next((l.split("|", 1)[1].strip() for l in res.stdout.splitlines() if l.startswith("OK|")), "")
            def _ui():
                if not self.winfo_exists(): return
                self.share_btn.configure(state="normal", text="📤 Расшарить по сети")
                if unc:
                    self.clipboard_clear(); self.clipboard_append(unc)
                    self.status_lbl.configure(text=f"✓ Принтер расшарен! Путь скопирован: {unc}", text_color="#2ecc71")
                    messagebox.showinfo("Общий доступ открыт", f"Принтер опубликован в сети!\n\nСетевой путь (скопирован в буфер):\n{unc}", parent=self)
                else: self.status_lbl.configure(text="Ошибка расшаривания. Проверьте права администратора.", text_color="#fca5a5")
            self.after(0, _ui)
        threading.Thread(target=_w, daemon=True).start()

    def open_printer_web(self):
        p = self._get_selected_printer()
        if p and p["ip"]: webbrowser.open(f"http://{p['ip']}")
        else: messagebox.showinfo("Локальный / WSD принтер", "У принтера нет прямого IP-адреса. Используйте инструкцию сброса ниже.", parent=self)

    def print_test_page(self):
        p = self._get_selected_printer()
        if p:
            pname = p["name"].replace('"', '')
            subprocess.Popen(f'rundll32 printui.dll,PrintUIEntry /k /n "{pname}"', shell=True)
            self.status_lbl.configure(text=f"Пробная страница отправлена на «{pname}».", text_color="#2ecc71")

def open_printer_fix(parent): return PrinterFixWindow(parent)
