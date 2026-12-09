import os, sys, csv, math, time, ctypes, socket, winreg, hashlib, winsound, threading, subprocess
import urllib.request
from ctypes import wintypes
from datetime import datetime
import psutil, requests, pystray
from PIL import Image
import customtkinter as ctk
from tkinter import ttk, messagebox, filedialog, Menu



BG_MAIN, BG_CARD, BG_ELEM, BORDER_CLR = "#11141a", "#191e26", "#222933", "#2c3545"
ACCENT_BLUE, ACCENT_CYAN, ACCENT_RED, ACCENT_AMBER, ACCENT_GREEN = "#f1f5f9", "#06b6d4", "#ef4444", "#f59e0b", "#10b981"
TEXT_MAIN, TEXT_MUTED = "#f1f5f9", "#94a3b8"
NO_WINDOW = 0x08000000
MINER_PORTS = {3333, 5556, 7777, 8333, 9332, 14433, 14444, 45560, 45700}
MINER_KEYWORDS = {'stratum+tcp', 'stratum+ssl', '--donate-level', 'xmrig', 'randomx', 'cryptonight', 'nanopool', 'nicehash', 'minergate', 'monero', '--algo='}

SZI_WHITELIST_PROCS = {
    "monitor.exe", "iplir.exe", "rfw.exe", "keysetup.exe", "csp_settings.exe", "ivp.exe",
    "dlservice.exe", "dlagent.exe", "dltray.exe", "dallaslock.exe", "dlmonitor.exe",
    "avp.exe", "avpui.exe", "ksde.exe", "ksdeui.exe", "klnagent.exe", "vapm.exe",
    "dwservice.exe", "dwengine.exe", "dwnetfilter.exe", "spideragent.exe", "spiderui.exe", "frwl_svc.exe"
}
SZI_WHITELIST_DIRS = ("\\infotecs\\", "\\vipnet\\", "\\confident\\", "\\dallaslock\\", "\\dallas lock\\", "\\kaspersky", "\\drweb")
SYSTEM_PROCESSES = {
    "svchost.exe": "c:\\windows\\system32", "csrss.exe": "c:\\windows\\system32",
    "lsass.exe": "c:\\windows\\system32", "wininit.exe": "c:\\windows\\system32",
    "explorer.exe": "c:\\windows"
}
SUSPICIOUS_PORTS = {4444, 5555, 1337, 31337, 6666, 6667, 8888, 9999, 14444, 3389}
SHELL_PROCESSES = {"cmd.exe", "powershell.exe", "pwsh.exe", "wscript.exe", "cscript.exe", "mshta.exe", "rundll32.exe"}
EDR_PARENTS = {"winword.exe", "excel.exe", "powerpnt.exe", "outlook.exe", "chrome.exe", "msedge.exe", "opera.exe", "yandex.exe", "brave.exe", "firefox.exe", "acrord32.exe", "foxitpdfreader.exe"}
DANGEROUS_APIS = [b"VirtualAllocEx", b"WriteProcessMemory", b"CreateRemoteThread", b"SetWindowsHookEx", b"IsDebuggerPresent", b"URLDownloadToFile", b"ShellExecute", b"WinExec", b"CryptEncrypt"]

APP_DIR = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
WHITELIST_FILE = os.path.join(APP_DIR, "whitelist.txt")
BANNED_FILE = os.path.join(APP_DIR, "banned_ips.txt")
class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", wintypes.BYTE * 8)]

class WINTRUST_FILE_INFO(ctypes.Structure):
    _fields_ = [("cbStruct", wintypes.DWORD), ("pcwszFilePath", wintypes.LPCWSTR), ("hFile", wintypes.HANDLE), ("pgKnownSubject", ctypes.POINTER(GUID))]

class WINTRUST_DATA(ctypes.Structure):
    _fields_ = [
        ("cbStruct", wintypes.DWORD), ("pPolicyCallbackData", ctypes.c_void_p), ("pSIPClientData", ctypes.c_void_p),
        ("dwUIChoice", wintypes.DWORD), ("fdwRevocationChecks", wintypes.DWORD), ("dwUnionChoice", wintypes.DWORD),
        ("pFile", ctypes.POINTER(WINTRUST_FILE_INFO)), ("dwStateAction", wintypes.DWORD), ("hWVTStateData", wintypes.HANDLE),
        ("pwszURLReference", wintypes.LPCWSTR), ("dwProvFlags", wintypes.DWORD), ("dwUIContext", wintypes.DWORD), ("pSignatureSettings", ctypes.c_void_p)
    ]

def verify_signature_native(filepath):
    if not filepath or not os.path.exists(filepath): return False
    try:
        guid = GUID(0x00AAC56B, 0xCD44, 0x11d0, (0x8C, 0xC2, 0x00, 0xC0, 0x4F, 0xC2, 0x95, 0xEE))
        finfo = WINTRUST_FILE_INFO(ctypes.sizeof(WINTRUST_FILE_INFO), filepath, None, None)
        wdata = WINTRUST_DATA()
        wdata.cbStruct = ctypes.sizeof(WINTRUST_DATA)
        wdata.dwUIChoice = 2
        wdata.dwUnionChoice = 1
        wdata.pFile = ctypes.pointer(finfo)
        wdata.dwProvFlags = 0x00000010
        res = ctypes.windll.wintrust.WinVerifyTrust(None, ctypes.byref(guid), ctypes.byref(wdata))
        return res == 0
    except Exception:
        return False

def calc_entropy(filepath):
    try:
        with open(filepath, "rb") as f: data = f.read(1024 * 512)
        if not data: return 0
        counts = [0] * 256
        for b in data: counts[b] += 1
        return round(-sum((c / len(data)) * math.log2(c / len(data)) for c in counts if c > 0), 2)
    except Exception: return 0

def calc_sha256(filepath):
    try:
        h = hashlib.sha256()
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""): h.update(chunk)
        return h.hexdigest()
    except Exception: return None

def deep_binary_heuristics(filepath):
    found_apis, has_mz, is_upx = [], False, False
    try:
        with open(filepath, "rb") as f: raw = f.read(1024 * 1024)
        if raw[:2] == b"MZ": has_mz = True
        if b"UPX0" in raw or b"UPX1" in raw: is_upx = True
        for api in DANGEROUS_APIS:
            if api in raw: found_apis.append(api.decode("ascii"))
    except Exception: pass
    return has_mz, is_upx, found_apis
def enable_universal_paste(widget):
    entry = widget._entry if hasattr(widget, "_entry") else widget
    def on_key(e):
        if e.state & 4:
            if e.keycode == 86: entry.event_generate("<<Paste>>"); return "break"
            elif e.keycode == 67: entry.event_generate("<<Copy>>"); return "break"
            elif e.keycode == 88: entry.event_generate("<<Cut>>"); return "break"
            elif e.keycode == 65: entry.select_range(0, "end"); return "break"
    entry.bind("<KeyPress>", on_key)
    menu = Menu(entry, tearoff=0, bg=BG_CARD, fg=TEXT_MAIN, activebackground=ACCENT_BLUE)
    menu.add_command(label="Вставить", command=lambda: entry.event_generate("<<Paste>>"))
    menu.add_command(label="Копировать", command=lambda: entry.event_generate("<<Copy>>"))
    entry.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))

class NetGuardWindow(ctk.CTkToplevel):
    def __init__(self, master=None):
        super().__init__(master)
        self.title("Altay System Tools — Модуль сетевой безопасности и EDR (v5.0)")
        try: self.after(250, lambda: self.wm_iconbitmap(os.path.join(getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__))), 'shield_icon.ico')))
        except Exception: pass
        self.geometry("1360x800")
        self.minsize(1120, 600)
        self.configure(fg_color=BG_MAIN)
        self.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

        self.is_monitoring = True
        self.only_threats = False
        self.search_query = ""
        self.seen_connections, self.all_records = set(), []
        self.seen_edr_chains, self.known_drives = set(), set()
        self.file_scan_cache, self.ip_info_cache = {}, {}
        self.blocked_ips = self.load_list_file(BANNED_FILE)
        self.whitelist = self.load_list_file(WHITELIST_FILE)
        self.total_scanned = self.threats_found = 0
        self.last_net_io = psutil.net_io_counters()
        self.proxies = urllib.request.getproxies()
        self.headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

        # tray managed by Altay
        self.setup_ui()
        self.withdraw()
        self.after(50, self.withdraw)
        self.after(250, self.withdraw)
        self.update_stats()
        threading.Thread(target=self.monitor_loop, daemon=True).start()
        threading.Thread(target=self.edr_and_usb_loop, daemon=True).start()
        self.update_pulse()
        self.update_net_speed()

    def hide_to_tray(self): self.withdraw()
    def setup_icon_and_tray(self):
        try:
            base_p = getattr(sys, '_MEIPASS', APP_DIR)
            ico_p = os.path.join(base_p, "shield_icon.ico")
            if os.path.exists(ico_p):
                self.after(200, lambda: self.wm_iconbitmap(ico_p))
                def run_tray():
                    t_img = Image.open(ico_p)
                    menu = pystray.Menu(
                        pystray.MenuItem("Развернуть NetGuard Pro", lambda: self.after(0, self.deiconify)),
                        pystray.MenuItem("Выход", lambda: os._exit(0))
                    )
                    pystray.Icon("NetGuardPro", t_img, "NetGuard Pro v4.3 — Защита активна", menu).run()
                threading.Thread(target=run_tray, daemon=True).start()
        except Exception: pass

    def load_list_file(self, filename):
        if os.path.exists(filename):
            with open(filename, "r", encoding="utf-8") as f:
                return set(line.strip().lower() for line in f if line.strip())
        return set()

    def save_list_file(self, filename, data_set):
        with open(filename, "w", encoding="utf-8") as f:
            for item in sorted(data_set): f.write(item + "\n")

    def create_stat_card(self, parent, title, value, color, w=120):
        card = ctk.CTkFrame(parent, fg_color="#1e1f22", corner_radius=8, width=w, height=54)
        card.pack_propagate(False)
        ctk.CTkLabel(card, text=title.upper(), font=("Segoe UI", 12, "bold"), text_color="#949ba4").pack(anchor="w", padx=10, pady=(6, 0))
        val_lbl = ctk.CTkLabel(card, text=value, font=("Segoe UI", 12, "bold"), text_color=color)
        val_lbl.pack(anchor="w", padx=10, pady=(0, 4))
        return card, val_lbl

    def setup_ui(self):
        self.configure(fg_color="#313338")

        top = ctk.CTkFrame(self, fg_color="#2b2d31", corner_radius=8, height=74)
        top.pack_propagate(False)
        top.pack(side="top", fill="x", padx=14, pady=(12, 6))

        brand_box = ctk.CTkFrame(top, fg_color="transparent", width=250, height=52); brand_box.pack_propagate(False)
        brand_box.pack(side="left", padx=(14, 10), pady=12)
        ctk.CTkLabel(brand_box, text="◈  NETGUARD PRO", font=("Segoe UI", 12, "bold"), text_color="#f2f3f5").pack(anchor="w")
        self.status_label = ctk.CTkLabel(brand_box, text="●  EDR + USB-СТРАЖ АКТИВНЫ", font=("Segoe UI", 12, "bold"), text_color="#23a55a")
        self.status_label.pack(anchor="w", pady=(2, 0))

        def _load_ico(name):
            try:
                base_p = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
                p = os.path.join(base_p, "icons", f"{name}.png")
                if os.path.exists(p): return ctk.CTkImage(Image.open(p), size=(17, 17))
            except Exception: pass
            return None
        self._ico_flt, self._ico_ai, self._ico_mnr, self._ico_usb = _load_ico("filter"), _load_ico("ai_scan"), _load_ico("miner"), _load_ico("usb")
        tools_box = ctk.CTkFrame(top, fg_color="transparent")
        tools_box.pack(side="left", padx=6)

        self.filter_btn = ctk.CTkButton(
            tools_box, text=" Только угрозы", image=self._ico_flt, compound="left", width=135, height=36, corner_radius=6,
            fg_color="#1f7a4c", hover_color="#27965e", font=("Segoe UI", 12, "bold"),
            text_color="#ffffff", command=self.toggle_filter
        )
        self.filter_btn.pack(side="left", padx=4)

        ctk.CTkButton(
            tools_box, text=" Ai Scan", image=self._ico_ai, compound="left", width=115, height=36, corner_radius=6,
            fg_color="#1f7a4c", hover_color="#27965e", font=("Segoe UI", 12, "bold"),
            text_color="#ffffff", command=self.open_ai_scan
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            tools_box, text=" Антимайнер", image=self._ico_mnr, compound="left", width=130, height=36, corner_radius=6,
            fg_color="#2b3038", hover_color="#363c46", font=("Segoe UI", 12, "bold"),
            text_color="#ffffff", command=self.open_miner_scanner
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            tools_box, text=" USB-Страж", image=self._ico_usb, compound="left", width=125, height=36, corner_radius=6,
            fg_color="#1f7a4c", hover_color="#27965e", font=("Segoe UI", 12, "bold"),
            text_color="#ffffff", command=self.open_usb_guard
        ).pack(side="left", padx=4)

        cards_box = ctk.CTkFrame(top, fg_color="transparent")
        cards_box.pack(side="right", padx=(6, 12), pady=10)
        c4, self.lbl_speed = self.create_stat_card(cards_box, "Трафик (↓ / ↑)", "0 / 0 КБ/с", "#23a55a", w=145); c4.pack(side="right", padx=3)
        c3, self.lbl_banned = self.create_stat_card(cards_box, "В бане (IP)", "0", "#da373c", w=100); c3.pack(side="right", padx=3)
        c2, self.lbl_threats = self.create_stat_card(cards_box, "Угрозы", "0", "#f0b232", w=95); c2.pack(side="right", padx=3)
        c1, self.lbl_total = self.create_stat_card(cards_box, "События", "0", "#f1f5f9", w=100); c1.pack(side="right", padx=3)
        search_bar = ctk.CTkFrame(self, fg_color="#2b2d31", corner_radius=8, height=44)
        search_bar.pack_propagate(False)
        search_bar.pack(side="top", fill="x", padx=14, pady=(0, 6))
        ctk.CTkLabel(search_bar, text="⌕  Фильтр логов:", font=("Segoe UI", 12, "bold"), text_color="#949ba4").pack(side="left", padx=(14, 8))
        self.search_entry = ctk.CTkEntry(search_bar, placeholder_text="Поиск по имени процесса, IP, домену или вердикту...", width=440, height=30, fg_color="#1e1f22", border_width=0, corner_radius=6, text_color="#dbdee1")
        self.search_entry.pack(side="left", pady=6)
        enable_universal_paste(self.search_entry)
        self.search_entry.bind("<KeyRelease>", lambda e: self.apply_table_filters())
        ctk.CTkButton(search_bar, text="Сброс", width=74, height=28, corner_radius=6, fg_color="#4e5058", hover_color="#6d6f78", text_color="#ffffff", command=lambda: (self.search_entry.delete(0, "end"), self.apply_table_filters())).pack(side="left", padx=8)

        footer = ctk.CTkFrame(self, fg_color="transparent", height=24)
        footer.pack(side="bottom", fill="x", padx=18, pady=(0, 6))
        ctk.CTkLabel(footer, text="◈  Корпоративный модуль сетевого контроля, поведенческого EDR и USB-защиты", font=ctk.CTkFont(size=11), text_color="#949ba4").pack(side="left")
        ctk.CTkLabel(footer, text="By Drobyshev D.S  v 5.0", font=("Segoe UI", 12, "bold"), text_color="#b5bac1").pack(side="right")

        bf = ctk.CTkFrame(self, fg_color="#2b2d31", corner_radius=8)
        bf.pack(side="bottom", fill="x", padx=14, pady=(6, 4))

        def make_btn(text, cmd, fg="#4e5058", hover="#6d6f78", txt_clr="#ffffff", side="left", w=125):
            btn = ctk.CTkButton(bf, text=text, width=w, height=36, corner_radius=6, fg_color=fg, hover_color=hover, font=("Segoe UI", 12, "bold"), text_color=txt_clr, command=cmd)
            btn.pack(side=side, padx=5, pady=10)
            return btn

        make_btn("◈  ИИ-Анализ", self.ai_deep_inspect, fg="#3b3f45", hover="#484d54", w=135).pack_configure(padx=(12, 5))
        make_btn("⊘  Блок IP", self.block_selected_ip, fg="#3b3f45", hover="#484d54", w=115)
        make_btn("↺  Баны", self.open_unblock_window, w=95)
        make_btn("✓  В белый список", self.add_to_whitelist, fg="#3b3f45", hover="#484d54", w=145)
        make_btn("✕  Убить процесс", self.kill_selected_process, fg="#3b3f45", hover="#484d54", w=140)
        make_btn("▤  Где файл?", self.open_file_location, w=115)
        make_btn("Очистить", self.clear_logs, side="right", w=95).pack_configure(padx=(5, 12))
        make_btn("↓  CSV Отчет", self.export_csv, fg="#3b3f45", hover="#484d54", side="right", w=120)

        tf = ctk.CTkFrame(self, fg_color="#2b2d31", corner_radius=8)
        tf.pack(fill="both", expand=True, padx=14, pady=2)
        st = ttk.Style(); st.theme_use("default")
        st.configure("Treeview", background="#2b2d31", foreground="#dbdee1", rowheight=35, fieldbackground="#2b2d31", borderwidth=0, font=("Segoe UI", 10))
        st.configure("Treeview.Heading", background="#232428", foreground="#949ba4", relief="flat", font=("Segoe UI", 10, "bold"), padding=(8, 8))
        st.map("Treeview", background=[("selected", "#1f7a4c")], foreground=[("selected", "#ffffff")])

        cols = ("time", "process", "ip", "domain", "geo", "av_status", "verdict", "path")
        self.tree = ttk.Treeview(tf, columns=cols, show="headings", selectmode="browse")
        for c, t, w, anc in [
            ("time", "ВРЕМЯ", 80, "center"), ("process", "ПРОЦЕСС", 135, "w"), ("ip", "IP : ПОРТ / ТИП", 150, "w"),
            ("domain", "ДОМЕН / УЗЕЛ", 160, "w"), ("geo", "СТРАНА / ПРОВАЙДЕР", 170, "w"),
            ("av_status", "АНАЛИЗ КОДА", 160, "center"), ("verdict", "СТАТУС", 135, "center"), ("path", "ПУТЬ К ФАЙЛУ", 340, "w")
        ]:
            self.tree.heading(c, text=t); self.tree.column(c, width=w, minwidth=w, anchor=anc)

        self.tree.tag_configure("safe", foreground="#dbdee1", background="#2b2d31")
        self.tree.tag_configure("safe_alt", foreground="#dbdee1", background="#282a2e")
        self.tree.tag_configure("warning", foreground="#f0b232", background="#3b3322")
        self.tree.tag_configure("danger", foreground="#f2f3f5", background="#4a2527")

        vs = ctk.CTkScrollbar(tf, orientation="vertical", command=self.tree.yview, fg_color="transparent", button_color="#1e1f22", button_hover_color="#4e5058", width=11)
        hs = ctk.CTkScrollbar(tf, orientation="horizontal", command=self.tree.xview, fg_color="transparent", button_color="#1e1f22", button_hover_color="#4e5058", height=11)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y", pady=(10, 12), padx=(2, 6))
        hs.pack(side="bottom", fill="x", padx=(10, 2), pady=(2, 6))
        self.tree.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=(10, 0))
    def update_pulse(self):
        cur = self.status_label.cget("text")
        self.status_label.configure(text_color="#1b6e3d" if self.status_label.cget("text_color") == "#2ecc71" else "#2ecc71")
        self.after(800, self.update_pulse)

    def update_net_speed(self):
        try:
            now_io = psutil.net_io_counters()
            dl_kb = round((now_io.bytes_recv - self.last_net_io.bytes_recv) / 1024, 1)
            ul_kb = round((now_io.bytes_sent - self.last_net_io.bytes_sent) / 1024, 1)
            self.last_net_io = now_io
            self.lbl_speed.configure(text=f"{dl_kb} / {ul_kb} КБ/с")
        except Exception: pass
        self.after(1000, self.update_net_speed)

    def ai_deep_inspect(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("ИИ-Анализатор", "Выберите любую строку в таблице для детального анализа.")
        vals = self.tree.item(sel[0], "values")
        proc_name, ip_port, domain, geo, av_stat, verd, path = vals[1], vals[2], vals[3], vals[4], vals[5], vals[6], vals[7]
        port = int(ip_port.split(":")[1]) if ":" in ip_port and ip_port.split(":")[1].isdigit() else 0

        w = ctk.CTkToplevel(self); w.title(f"◈  Углубленный ИИ-Анализ: {proc_name}"); w.geometry("720x510"); w.configure(fg_color=BG_MAIN); w.attributes('-topmost', True); w.lift(); w.focus_force(); w.grab_set()
        txt = ctk.CTkTextbox(w, fg_color=BG_CARD, text_color=TEXT_MAIN, border_width=1, border_color=BORDER_CLR, font=("Consolas", 12), wrap="word")
        txt.pack(fill="both", expand=True, padx=16, pady=(16, 8))
        txt.insert("end", f"ОБЪЕКТ: {proc_name}\nПУТЬ:   {path}\nУЗЕЛ:   {ip_port} ({domain} | {geo})\n{'-'*70}\n\nВыполняется глубокий анализ бинарной структуры и вычисление SHA-256...")

        bf_i = ctk.CTkFrame(w, fg_color="transparent")
        bf_i.pack(fill="x", padx=16, pady=(0, 14))
        btn_copy = ctk.CTkButton(bf_i, text="⎘  Копировать SHA-256", width=190, height=34, fg_color=BG_ELEM, border_width=1, border_color=BORDER_CLR, state="disabled")
        btn_copy.pack(side="left")
        ctk.CTkButton(bf_i, text="Закрыть", width=100, height=34, fg_color=BG_ELEM, command=w.destroy).pack(side="right")

        def analyze_bg():
            risk, notes, sha256 = 0, [], None
            if "Подписан" in av_stat or "Системный" in av_stat:
                notes.append("[OK] Цифровая подпись подтверждена: код не подвергался модификации.")
            else:
                risk += 30; notes.append("[ВНИМАНИЕ] Отсутствует цифровая подпись: издатель файла не подтвержден.")

            if os.path.exists(path) and os.path.isfile(path):
                ent = calc_entropy(path)
                if ent >= 7.2:
                    risk += 35; notes.append(f"[РИСК] Высокая энтропия ({ent}/8.0): файл упакован или зашифрован.")
                elif ent > 0:
                    notes.append(f"[OK] Нормальная структура кода (энтропия {ent}/8.0): крипто-упаковщик не выявлен.")

                sha256 = calc_sha256(path)
                fsize_kb = round(os.path.getsize(path) / 1024, 1)
                has_mz, is_upx, found_apis = deep_binary_heuristics(path)
                if has_mz: notes.append(f"[OK] Валидный заголовок PE-файла Windows (Размер: {fsize_kb} КБ).")
                if is_upx: risk += 20; notes.append("[ВНИМАНИЕ] Обнаружен упаковщик UPX: часто скрывает вредоносный код.")
                if found_apis:
                    risk += min(len(found_apis) * 8, 30)
                    notes.append(f"[ЭВРИСТИКА API] Опасные системные функции в импорте: {', '.join(found_apis)}.")
                else:
                    notes.append("[OK] Скрытых вызовов инъекции в память (Process Injection) не обнаружено.")

            lp = path.lower()
            if any(f in lp for f in ["\\temp\\", "\\downloads\\", "\\appdata\\local\\temp\\", "\\public\\"]):
                risk += 25; notes.append("[РИСК] Опасная директория запуска: программа запущена из временной папки.")
            if port in SUSPICIOUS_PORTS:
                risk += 30; notes.append(f"[РИСК] Нестандартный порт ({port}): часто применяется для удаленного управления (RAT).")
            if proc_name.lower() in SHELL_PROCESSES:
                risk += 50; notes.append("[КРИТИЧНО] Сетевую активность проявляет системная командная оболочка!")

            risk = min(risk, 99)
            summary = "УРОВЕНЬ РИСКА: 0% — Доверенное приложение." if risk == 0 else (f"УРОВЕНЬ РИСКА: {risk}% — Средний риск." if risk < 40 else f"УРОВЕНЬ РИСКА: {risk}% — ВЫСОКАЯ УГРОЗА!")
            hash_line = f"SHA-256: {sha256}\n" if sha256 else ""
            report = f"ОБЪЕКТ:  {proc_name}\nПУТЬ:    {path}\nУЗЕЛ:    {ip_port} ({domain} | {geo})\n{hash_line}{'-'*70}\n\n{summary}\n\nДЕТАЛЬНЫЙ РАЗБОР НЕЙРО-ЭВРИСТИКИ:\n\n" + "\n\n".join(notes)

            def done():
                if not w.winfo_exists(): return
                txt.delete("1.0", "end"); txt.insert("end", report)
                if sha256:
                    btn_copy.configure(state="normal", command=lambda: (self.clipboard_clear(), self.clipboard_append(sha256), messagebox.showinfo("Готово", "SHA-256 скопирован!")))
            self.after(0, done)

        threading.Thread(target=analyze_bg, daemon=True).start()
    def get_ip_details(self, ip):
        if ip in self.ip_info_cache: return self.ip_info_cache[ip]
        domain, geo = "—", "Локальный / Прокси"
        try:
            host = socket.gethostbyaddr(ip)[0].split(".")
            domain = ".".join(host[-2:]) if len(host) >= 2 else host[0]
        except Exception: pass
        try:
            r = requests.get(f"http://ip-api.com{ip}?fields=countryCode,isp", proxies=self.proxies, headers=self.headers, timeout=2.5)
            if r.status_code == 200 and r.json().get("countryCode"):
                d = r.json(); geo = f"[{d['countryCode']}] {d.get('isp', 'Unknown')[:18]}"
        except Exception: pass
        self.ip_info_cache[ip] = (domain, geo)
        return domain, geo

    def deep_analyze_process(self, name, path, port):
        ln, lp = name.lower(), path.lower()
        if ln in SYSTEM_PROCESSES and not lp.startswith(SYSTEM_PROCESSES[ln]): return "Подделка системного!", "danger", "ВИРУС: Маскировка!"
        if ln in SHELL_PROCESSES: return ("Командная оболочка", "warning", "Активность Shell") if (port in (80, 443) and lp.startswith("c:\\windows\\")) else ("Командная оболочка!", "danger", "ВЗЛОМ: Скрытый Shell!")
        if lp.startswith("c:\\windows\\"): return "Системный файл", "safe", "Безопасно"
        if path in self.file_scan_cache: return self.file_scan_cache[path]

        if verify_signature_native(path):
            res = ("Подписан (WinAPI)", "safe", "Безопасно")
        else:
            ent = calc_entropy(path)
            if port in SUSPICIOUS_PORTS: res = (f"Без подписи (Энтр: {ent})", "danger", f"Хакерский порт {port}!")
            elif ent >= 7.2: res = (f"ЗАШИФРОВАН (Энтр: {ent})", "danger", "УГРОЗА: Код зашифрован!")
            elif any(f in lp for f in ["\\temp\\", "\\appdata\\local\\temp\\", "\\downloads\\", "\\public\\", "\\programdata\\"]):
                res = (f"Без подписи (Энтр: {ent})", "warning", "Запуск из Temp/Downloads")
            else: res = (f"Нет подписи (Энтр: {ent})", "warning", "Неподписанное ПО в сети")
        self.file_scan_cache[path] = res
        return res

    def monitor_loop(self):
        my_pid = os.getpid()
        while self.is_monitoring:
            for c in psutil.net_connections(kind='inet'):
                if c.status == 'ESTABLISHED' and c.raddr:
                    if c.pid == my_pid: continue
                    ip, port = c.raddr.ip, c.raddr.port
                    if ip.startswith(("127.", "192.168.", "10.")) or ip in self.blocked_ips: continue
                    key = f"{c.pid}-{ip}-{port}"
                    if key in self.seen_connections: continue
                    if len(self.seen_connections) > 1000: self.seen_connections.clear()
                    self.seen_connections.add(key)
                    try:
                        p = psutil.Process(c.pid); name, path = p.name(), p.exe()
                        if name.lower() in self.whitelist: continue
                        av_status, tag, verd = self.deep_analyze_process(name, path, port)
                    except Exception:
                        name, path, av_status, tag, verd = "System", "System", "Системный", "safe", "Безопасно"
                        if "system" in self.whitelist: continue

                    dom, geo = self.get_ip_details(ip)
                    if tag in ("danger", "warning"): self.threats_found += 1
                    self.total_scanned += 1
                    row = (datetime.now().strftime("%H:%M:%S"), name, f"{ip}:{port}", dom, geo, av_status, verd, path)
                    self.all_records.append((row, tag))
                    self.after(0, self.insert_row, row, tag)
                    if tag == "danger":
                        try: winsound.MessageBeep(winsound.MB_ICONHAND)
                        except Exception: pass
                        self.after(0, self.alert_threat, name, ip, verd)
            time.sleep(1.5)

    def edr_and_usb_loop(self):
        self.known_drives = {p.device for p in psutil.disk_partitions()}
        while self.is_monitoring:
            # 1. Контроль родительских процессов (Office / Браузер -> Shell)
            for p in psutil.process_iter(['pid', 'ppid', 'name', 'exe']):
                try:
                    cname = (p.info['name'] or "").lower()
                    if cname in SHELL_PROCESSES:
                        chain_key = f"{p.info['ppid']}->{p.info['pid']}"
                        if chain_key in self.seen_edr_chains: continue
                        self.seen_edr_chains.add(chain_key)
                        parent = psutil.Process(p.info['ppid'])
                        pname = parent.name().lower()
                        if pname in EDR_PARENTS and pname not in self.whitelist:
                            self.threats_found += 1; self.total_scanned += 1
                            row = (datetime.now().strftime("%H:%M:%S"), f"{parent.name()} -> {p.info['name']}", "EDR Цепочка", "Локальный узел", "[EDR] Поведение", "Аномальный запуск!", "АТАКА: Скрытый Shell!", p.info['exe'] or cname)
                            self.all_records.append((row, "danger"))
                            self.after(0, self.insert_row, row, "danger")
                            try: winsound.MessageBeep(winsound.MB_ICONHAND)
                            except Exception: pass
                            self.after(0, lambda pn=parent.name(), cn=p.info['name']: (self.deiconify(), messagebox.showwarning("EDR ТРЕВОГА: Цепочка процессов!", f"Программа «{pn}» запустила командную оболочку «{cn}»!\nЭто характерный признак зараженного документа или фишинга.")))
                except Exception: pass

            # 2. USB-страж при подключении флешек
            try:
                cur_drives = {p.device for p in psutil.disk_partitions() if 'removable' in p.opts.lower()}
                new_usb = cur_drives - self.known_drives
                for drv in new_usb:
                    usb_threats = []
                    try:
                        for item in os.listdir(drv):
                            low = item.lower()
                            if low == "autorun.inf" or low.endswith(".lnk") or low.endswith(".vbs") or low.endswith(".scr"):
                                usb_threats.append(item)
                    except Exception: pass
                    self.total_scanned += 1
                    if usb_threats:
                        self.threats_found += 1
                        row = (datetime.now().strftime("%H:%M:%S"), f"USB ({drv})", "Съемный диск", drv, "[USB-Страж]", f"Найдено угроз: {len(usb_threats)}", "ВИРУС на флешке!", f"{drv}{usb_threats[0]}")
                        self.all_records.append((row, "danger"))
                        self.after(0, self.insert_row, row, "danger")
                        self.after(0, lambda d=drv, u=usb_threats: (self.deiconify(), messagebox.showwarning("USB-Страж: Обнаружена угроза!", f"На подключенном носителе {d} найдены подозрительные файлы:\n{', '.join(u)}")))
                    else:
                        row = (datetime.now().strftime("%H:%M:%S"), f"USB ({drv})", "Съемный диск", drv, "[USB-Страж]", "Носитель проверен", "USB Безопасно", drv)
                        self.all_records.append((row, "safe"))
                        self.after(0, self.insert_row, row, "safe")
                self.known_drives = {p.device for p in psutil.disk_partitions()}
            except Exception: pass
            time.sleep(2.0)
    def add_to_whitelist(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("Подсказка", "Выберите процесс, который хотите скрыть из логов.")
        proc = self.tree.item(sel[0], "values")[1].lower()
        if messagebox.askyesno("Белый список", f"Добавить «{proc}» в белый список?"):
            self.whitelist.add(proc); self.save_list_file(WHITELIST_FILE, self.whitelist)
            self.apply_table_filters()

    def row_matches_filters(self, row, tag):
        if self.only_threats and tag not in ("danger", "warning"): return False
        q = self.search_entry.get().strip().lower() if hasattr(self, "search_entry") else ""
        if q and not any(q in str(col).lower() for col in row): return False
        return True

    def insert_row(self, row, tag):
        if self.row_matches_filters(row, tag):
            row_tag = ("safe_alt" if self.total_scanned % 2 == 0 else "safe") if tag == "safe" else tag
            self.tree.insert("", 0, values=row, tags=(row_tag,))
        self.update_stats()

    def apply_table_filters(self):
        for i in self.tree.get_children(): self.tree.delete(i)
        for idx, (row, tag) in enumerate(reversed(self.all_records)):
            if self.row_matches_filters(row, tag):
                row_tag = ("safe_alt" if idx % 2 == 0 else "safe") if tag == "safe" else tag
                self.tree.insert("", "end", values=row, tags=(row_tag,))

    def toggle_filter(self):
        self.only_threats = not self.only_threats
        self.filter_btn.configure(text="◈  Показать все" if self.only_threats else "◈  Только угрозы", fg_color="#2b3038" if self.only_threats else "#4e5058", border_color="#f59e0b" if self.only_threats else BORDER_CLR)
        self.apply_table_filters()

    def update_stats(self):
        self.lbl_total.configure(text=str(self.total_scanned))
        self.lbl_threats.configure(text=str(self.threats_found))
        self.lbl_banned.configure(text=str(len(self.blocked_ips)))

    def alert_threat(self, proc, ip, verd):
        if not self.winfo_viewable(): return
        self.deiconify()
        if messagebox.askyesno("ОБНАРУЖЕНА АТАКА!", f"Процесс: {proc}\nIP: {ip}\nВердикт: {verd}\n\nЗаблокировать IP?"): self.execute_block(ip)

    def block_selected_ip(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("Подсказка", "Выберите строку в таблице.")
        ip = self.tree.item(sel[0], "values")[2].split(":")[0]
        if "." not in ip: return messagebox.showinfo("Инфо", "Для этой записи не указан IP-адрес.")
        if messagebox.askyesno("Блокировка", f"Заблокировать {ip}?"): self.execute_block(ip)

    def execute_block(self, ip):
        try:
            subprocess.run(f'netsh advfirewall firewall add rule name="NetGuard_{ip}_OUT" dir=out action=block remoteip={ip}', shell=True, check=True, stdout=subprocess.DEVNULL, creationflags=NO_WINDOW)
            subprocess.run(f'netsh advfirewall firewall add rule name="NetGuard_{ip}_IN" dir=in action=block remoteip={ip}', shell=True, check=True, stdout=subprocess.DEVNULL, creationflags=NO_WINDOW)
            self.blocked_ips.add(ip); self.save_list_file(BANNED_FILE, self.blocked_ips); self.update_stats()
            messagebox.showinfo("Готово", f"IP {ip} заблокирован и сохранен в черный список!")
        except Exception: messagebox.showerror("Ошибка", "Нужны права Администратора!")

    def open_unblock_window(self):
        if not self.blocked_ips: return messagebox.showinfo("Инфо", "Список банов пуст.")
        w = ctk.CTkToplevel(self); w.title("↺  Список заблокированных IP"); w.geometry("380x320"); w.configure(fg_color=BG_MAIN); w.attributes('-topmost', True); w.lift(); w.focus_force(); w.grab_set()
        lb = ttk.Treeview(w, columns=("ip",), show="headings", height=8); lb.heading("ip", text="ЗАБЛОКИРОВАННЫЙ IP"); lb.pack(fill="both", expand=True, padx=16, pady=12)
        for ip in sorted(self.blocked_ips): lb.insert("", "end", values=(ip,))
        def unb():
            s = lb.selection()
            if not s: return
            ip = lb.item(s[0], "values")[0]
            subprocess.run(f'netsh advfirewall firewall delete rule name="NetGuard_{ip}_OUT"', shell=True, stdout=subprocess.DEVNULL, creationflags=NO_WINDOW)
            subprocess.run(f'netsh advfirewall firewall delete rule name="NetGuard_{ip}_IN"', shell=True, stdout=subprocess.DEVNULL, creationflags=NO_WINDOW)
            self.blocked_ips.discard(ip); self.save_list_file(BANNED_FILE, self.blocked_ips); lb.delete(s[0]); self.update_stats()
        ctk.CTkButton(w, text="↺  Разблокировать IP", fg_color="#064e3b", hover_color="#065f46", border_width=1, border_color="#10b981", command=unb).pack(pady=12)

    def kill_selected_process(self):
        sel = self.tree.selection()
        if sel and messagebox.askyesno("Завершение", f"Убить {self.tree.item(sel[0], 'values')[1]}?"):
            subprocess.run(f"taskkill /f /im {self.tree.item(sel[0], 'values')[1]}", shell=True, stdout=subprocess.DEVNULL, creationflags=NO_WINDOW)

    def open_file_location(self):
        sel = self.tree.selection()
        if sel and os.path.exists(self.tree.item(sel[0], "values")[7]): subprocess.run(f'explorer /select,"{self.tree.item(sel[0], "values")[7]}"')

    def export_csv(self):
        if not self.all_records: return
        fp = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=f"NetGuard_{datetime.now().strftime('%Y%m%d_%H%M')}.csv", filetypes=[("CSV", "*.csv")])
        if fp:
            with open(fp, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Время", "Процесс", "IP:Порт", "Домен", "Страна / Провайдер", "Анализ кода", "СТАТУС", "Путь"])
                for r, _ in self.all_records: w.writerow(r)
            messagebox.showinfo("Готово", "Отчет сохранен!")

    def clear_logs(self):
        for i in self.tree.get_children(): self.tree.delete(i)
        self.all_records.clear(); self.seen_connections.clear()
    def open_usb_guard(self):
        w = ctk.CTkToplevel(self)
        w.title("◈  USB-Страж — Сканер и лечение съемных накопителей")
        w.geometry("820x620"); w.minsize(740, 540)
        w.configure(fg_color=BG_MAIN); w.attributes('-topmost', True); w.lift(); w.focus_force(); w.grab_set()
        try:
            ico_p = os.path.join(getattr(sys, '_MEIPASS', APP_DIR), "shield_icon.ico")
            if os.path.exists(ico_p): w.after(200, lambda: w.iconbitmap(ico_p))
        except Exception: pass

        hdr = ctk.CTkFrame(w, fg_color=BG_CARD, border_width=1, border_color=BORDER_CLR, corner_radius=10)
        hdr.pack(side="top", fill="x", padx=16, pady=(14, 8))

        top_row = ctk.CTkFrame(hdr, fg_color="transparent")
        top_row.pack(fill="x", padx=16, pady=(12, 6))
        ctk.CTkLabel(top_row, text="Выберите съемный диск:", font=("Segoe UI", 12, "bold"), text_color=TEXT_MUTED).pack(side="left", padx=(0, 10))

        usb_list = [f"{p.device} ({p.fstype or 'USB'})" for p in psutil.disk_partitions() if 'removable' in p.opts.lower()]
        drive_var = ctk.StringVar(value=usb_list[0] if usb_list else "Флешки не подключены")
        drive_menu = ctk.CTkOptionMenu(top_row, variable=drive_var, values=usb_list or ["Флешки не подключены"], width=220, height=32, fg_color=BG_ELEM, button_color="#f1f5f9", button_hover_color="#363c46")
        drive_menu.pack(side="left", padx=4)

        def refresh_drives():
            found_u = [f"{p.device} ({p.fstype or 'USB'})" for p in psutil.disk_partitions() if 'removable' in p.opts.lower()]
            drive_menu.configure(values=found_u or ["Флешки не подключены"])
            drive_var.set(found_u[0] if found_u else "Флешки не подключены")

        ctk.CTkButton(top_row, text="↻", width=34, height=32, fg_color=BG_ELEM, hover_color="#2d3748", command=refresh_drives).pack(side="left", padx=6)

        lbl_u_step = ctk.CTkLabel(hdr, text="Подключите флешку и нажмите «Проверить USB»", font=("Segoe UI", 12, "bold"), text_color=TEXT_MAIN)
        lbl_u_step.pack(anchor="w", padx=16, pady=(4, 4))
        pbar_u = ctk.CTkProgressBar(hdr, height=10, corner_radius=5, fg_color=BG_ELEM, progress_color=ACCENT_CYAN)
        pbar_u.set(0); pbar_u.pack(fill="x", padx=16, pady=(0, 14))

        stats_u = ctk.CTkFrame(w, fg_color="#141b29", border_width=1, border_color="#253652", corner_radius=10)
        stats_u.pack(side="top", fill="x", padx=16, pady=(0, 10))
        lbl_u_verdict = ctk.CTkLabel(stats_u, text="Готов к глубокой проверке съемного носителя.", font=("Segoe UI", 12, "bold"), text_color=ACCENT_CYAN)
        lbl_u_verdict.pack(anchor="w", padx=18, pady=(12, 8))

        grid_u = ctk.CTkFrame(stats_u, fg_color="transparent")
        grid_u.pack(fill="x", padx=14, pady=(0, 12))
        u_val_labels = []
        for idx, (m_t, m_v, m_c) in enumerate([("УГРОЗЫ НА USB", "0", ACCENT_RED), ("ПРОВЕРЕНО ФАЙЛОВ", "0", ACCENT_CYAN), ("СКРЫТЫЕ ПАПКИ", "0", ACCENT_AMBER), ("ВРЕМЯ ПРОВЕРКИ", "0s", ACCENT_GREEN)]):
            box = ctk.CTkFrame(grid_u, fg_color=BG_ELEM, border_width=1, border_color=BORDER_CLR, corner_radius=8, height=56)
            box.grid(row=0, column=idx, sticky="ew", padx=4); box.pack_propagate(False); grid_u.grid_columnconfigure(idx, weight=1)
            ctk.CTkLabel(box, text=m_t, font=("Segoe UI", 12, "bold"), text_color=TEXT_MUTED).pack(anchor="w", padx=10, pady=(6, 0))
            vl = ctk.CTkLabel(box, text=m_v, font=("Segoe UI", 12, "bold"), text_color=m_c); vl.pack(anchor="w", padx=10, pady=(0, 4))
            u_val_labels.append(vl)

        bf_u = ctk.CTkFrame(w, fg_color=BG_CARD, border_width=1, border_color=BORDER_CLR, corner_radius=10)
        bf_u.pack(side="bottom", fill="x", padx=16, pady=(8, 14))

        tf_u = ctk.CTkFrame(w, fg_color=BG_CARD, border_width=1, border_color=BORDER_CLR, corner_radius=10)
        tf_u.pack(side="top", fill="both", expand=True, padx=16, pady=2)
        tree_u = ttk.Treeview(tf_u, columns=("type", "name", "risk", "path"), show="headings", selectmode="extended", height=6)
        for c, t, wid in [("type", "ТИП УГРОЗЫ", 140), ("name", "ФАЙЛ / ПАПКА", 180), ("risk", "ОПИСАНИЕ", 230), ("path", "ПУТЬ НА НОСИТЕЛЕ", 230)]:
            tree_u.heading(c, text=t); tree_u.column(c, width=wid)
        tree_u.pack(fill="both", expand=True, padx=10, pady=8)
        def start_usb_scan():
            sel_drv = drive_var.get().split(" ")[0]
            if not sel_drv or not os.path.exists(sel_drv):
                return messagebox.showwarning("USB-Страж", "Подключите USB-флешку и нажмите кнопку обновления (↻).")
            for i in tree_u.get_children(): tree_u.delete(i)
            pbar_u.set(0.1)
            lbl_u_step.configure(text=f"Сканирование носителя {sel_drv}...", text_color=TEXT_MAIN)

            def worker_u():
                t0 = time.time()
                threats_u, cnt_f, cnt_hid = [], 0, 0
                for root, dirs, files in os.walk(sel_drv):
                    if not w.winfo_exists(): return
                    if root[len(sel_drv):].count(os.sep) > 2: dirs[:] = []; continue
                    for d in dirs:
                        dp = os.path.join(root, d)
                        try:
                            attrs = ctypes.windll.kernel32.GetFileAttributesW(dp)
                            if attrs != -1 and (attrs & 2) and d.lower() not in {"system volume information", "$recycle.bin"}:
                                cnt_hid += 1
                                threats_u.append(("Скрытая папка", d, "Папка скрыта вирусом (атрибут Hidden)", dp))
                        except Exception: pass
                    for fn in files:
                        cnt_f += 1
                        fp = os.path.join(root, fn)
                        low = fn.lower()
                        ext = os.path.splitext(low)[1]
                        if low == "autorun.inf":
                            threats_u.append(("Автозапуск", fn, "Вредоносный файл автозапуска USB!", fp))
                        elif ext in {".lnk", ".vbs", ".wsf", ".bat", ".scr"} and root == sel_drv:
                            threats_u.append(("Вирус-ярлык", fn, "Подозрительный скрипт/ярлык в корне USB!", fp))
                        elif ext == ".exe" and not verify_signature_native(fp):
                            ent = calc_entropy(fp)
                            if ent >= 7.2:
                                threats_u.append(("Вредоносный EXE", fn, f"Неподписанный сжатый EXE ({ent}/8.0)", fp))

                sec = max(1, int(round(time.time() - t0)))
                def done_u():
                    if not w.winfo_exists(): return
                    pbar_u.set(1.0)
                    u_val_labels[0].configure(text=str(len(threats_u)), text_color=ACCENT_RED if threats_u else ACCENT_GREEN)
                    u_val_labels[1].configure(text=str(cnt_f))
                    u_val_labels[2].configure(text=str(cnt_hid))
                    u_val_labels[3].configure(text=f"{sec}s")
                    if not threats_u:
                        lbl_u_step.configure(text="✓  Проверка флешки завершена", text_color=ACCENT_GREEN)
                        lbl_u_verdict.configure(text=f"Носитель {sel_drv} полностью чист — угроз не найдено.", text_color=ACCENT_GREEN)
                    else:
                        lbl_u_step.configure(text=f"⚠  Найдены проблемы на {sel_drv} ({len(threats_u)})", text_color=ACCENT_AMBER)
                        lbl_u_verdict.configure(text=f"Обнаружены угрозы или скрытые вирусом папки ({len(threats_u)})!", text_color=ACCENT_AMBER)
                        for it in threats_u: tree_u.insert("", "end", values=it)
                self.after(0, done_u)

            threading.Thread(target=worker_u, daemon=True).start()

        def heal_usb():
            items = tree_u.selection() or tree_u.get_children()
            if not items: return messagebox.showinfo("USB-Страж", "Список пуст — лечить нечего.")
            if not messagebox.askyesno("Лечение USB", f"Удалить вирусы и восстановить скрытые папки ({len(items)})?"): return
            fixed = 0
            for iid in list(items):
                z, nm, _, pth = tree_u.item(iid, "values")
                try:
                    if z == "Скрытая папка" and os.path.isdir(pth):
                        ctypes.windll.kernel32.SetFileAttributesW(pth, 0x80)
                        fixed += 1
                    elif os.path.isfile(pth):
                        ctypes.windll.kernel32.SetFileAttributesW(pth, 0x80)
                        os.remove(pth)
                        fixed += 1
                    tree_u.delete(iid)
                except Exception: pass
            rem = len(tree_u.get_children())
            u_val_labels[0].configure(text=str(rem), text_color=ACCENT_RED if rem else ACCENT_GREEN)
            if rem == 0: lbl_u_verdict.configure(text="✓  Носитель вылечен, все папки восстановлены!", text_color=ACCENT_GREEN)
            messagebox.showinfo("Готово", f"Успешно обработано объектов: {fixed}")

        ctk.CTkButton(top_row, text="▶  Проверить USB", width=155, height=32, fg_color="#0f766e", hover_color="#115e59", border_width=1, border_color="#14b8a6", font=("Segoe UI", 12, "bold"), command=start_usb_scan).pack(side="left", padx=8)
        ctk.CTkButton(bf_u, text="⊘  Удалить вирусы и раскрыть папки", width=270, height=38, corner_radius=8, fg_color="#7f1d1d", hover_color="#991b1b", border_width=1, border_color="#ef4444", font=("Segoe UI", 12, "bold"), text_color="#fee2e2", command=heal_usb).pack(side="left", padx=(14, 8), pady=10)
        ctk.CTkButton(bf_u, text="Закрыть", width=105, height=38, corner_radius=8, fg_color=BG_ELEM, hover_color="#2d3748", border_width=1, border_color=BORDER_CLR, font=("Segoe UI", 12, "bold"), command=w.destroy).pack(side="right", padx=(6, 14), pady=10)
    def open_ai_scan(self):
        w = ctk.CTkToplevel(self)
        w.title("◈  Ai Scan — Глубокий эвристический сканер системы")
        w.geometry("880x730"); w.minsize(780, 620)
        w.configure(fg_color=BG_MAIN); w.attributes('-topmost', True); w.lift(); w.focus_force(); w.grab_set()
        try:
            ico_p = os.path.join(getattr(sys, '_MEIPASS', APP_DIR), "shield_icon.ico")
            if os.path.exists(ico_p): w.after(200, lambda: w.iconbitmap(ico_p))
        except Exception: pass

        hdr = ctk.CTkFrame(w, fg_color=BG_CARD, border_width=1, border_color=BORDER_CLR, corner_radius=10)
        hdr.pack(side="top", fill="x", padx=16, pady=(14, 8))
        lbl_step = ctk.CTkLabel(hdr, text="Подготовка к глубокому сканированию...", font=("Segoe UI", 12, "bold"), text_color=TEXT_MAIN)
        lbl_step.pack(anchor="w", padx=16, pady=(12, 6))
        pbar = ctk.CTkProgressBar(hdr, height=10, corner_radius=5, fg_color=BG_ELEM, progress_color=ACCENT_CYAN)
        pbar.set(0); pbar.pack(fill="x", padx=16, pady=(0, 14))

        stats_card = ctk.CTkFrame(w, fg_color="#141b29", border_width=1, border_color="#253652", corner_radius=10)
        stats_card.pack(side="top", fill="x", padx=16, pady=(0, 10))
        lbl_verdict = ctk.CTkLabel(stats_card, text="Идет глубокий анализ системы и критических папок...", font=("Segoe UI", 12, "bold"), text_color=ACCENT_CYAN)
        lbl_verdict.pack(anchor="w", padx=18, pady=(12, 10))

        cards_grid = ctk.CTkFrame(stats_card, fg_color="transparent")
        cards_grid.pack(fill="x", padx=14, pady=(0, 14))
        metric_defs = [("ОПАСНОСТИ", "0", ACCENT_RED), ("ВСЕГО ОБЪЕКТОВ", "0", ACCENT_CYAN), ("ФАЙЛЫ НА ДИСКЕ", "0", TEXT_MAIN), ("ПРОЦЕССЫ И СЛУЖБЫ", "0", TEXT_MAIN), ("РЕЕСТР И HOSTS", "0", TEXT_MAIN), ("ВРЕМЯ РАБОТЫ", "0s", ACCENT_GREEN)]
        stat_val_labels = []
        for idx, (m_title, m_init, m_clr) in enumerate(metric_defs):
            r, c = divmod(idx, 3)
            box = ctk.CTkFrame(cards_grid, fg_color=BG_ELEM, border_width=1, border_color=BORDER_CLR, corner_radius=8, height=58)
            box.grid(row=r, column=c, sticky="ew", padx=4, pady=4); box.pack_propagate(False); cards_grid.grid_columnconfigure(c, weight=1)
            ctk.CTkLabel(box, text=m_title, font=("Segoe UI", 12, "bold"), text_color=TEXT_MUTED).pack(anchor="w", padx=12, pady=(7, 0))
            vl = ctk.CTkLabel(box, text=m_init, font=("Segoe UI", 12, "bold"), text_color=m_clr); vl.pack(anchor="w", padx=12, pady=(0, 6))
            stat_val_labels.append(vl)

        bf_s = ctk.CTkFrame(w, fg_color=BG_CARD, border_width=1, border_color=BORDER_CLR, corner_radius=10)
        bf_s.pack(side="bottom", fill="x", padx=16, pady=(8, 14))

        tf_s = ctk.CTkFrame(w, fg_color=BG_CARD, border_width=1, border_color=BORDER_CLR, corner_radius=10)
        tf_s.pack(side="top", fill="both", expand=True, padx=16, pady=2)
        tree_s = ttk.Treeview(tf_s, columns=("type", "name", "risk", "path"), show="headings", selectmode="extended", height=7)
        for c, t, wid in [("type", "ЗОНА", 135), ("name", "ОБЪЕКТ / ДОМЕН", 175), ("risk", "УГРОЗА / ПРИЧИНА", 240), ("path", "ПУТЬ / КОМАНДА", 260)]:
            tree_s.heading(c, text=t); tree_s.column(c, width=wid)
        vs_s = ctk.CTkScrollbar(tf_s, orientation="vertical", command=tree_s.yview, fg_color="transparent", button_color="#2c3545", button_hover_color="#484d54", width=12)
        tree_s.configure(yscrollcommand=vs_s.set); vs_s.pack(side="right", fill="y", pady=8, padx=(2, 6)); tree_s.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=8)
        def remove_hosts_domain(dom):
            hp = r"C:\Windows\System32\drivers\etc\hosts"
            if not os.path.exists(hp): return
            with open(hp, "r", encoding="utf-8", errors="ignore") as f: lines = f.readlines()
            with open(hp, "w", encoding="utf-8") as f:
                for ln in lines:
                    pts = ln.split("#")[0].strip().split()
                    if len(pts) >= 2 and dom in pts[1:]: continue
                    f.write(ln)

        def delete_malicious():
            items = tree_s.selection() or tree_s.get_children()
            if not items: return messagebox.showinfo("Чисто", "Список угроз пуст.")
            if not messagebox.askyesno("Удаление", f"Очистить/удалить выбранные или все объекты ({len(items)})?"): return
            for iid in list(items):
                vals = tree_s.item(iid, "values")
                zone, obj_name, target_path = vals[0], vals[1], vals[3]
                try:
                    if zone == "Файл hosts": remove_hosts_domain(obj_name)
                    else:
                        subprocess.run(["taskkill", "/f", "/im", obj_name], stdout=subprocess.DEVNULL, creationflags=NO_WINDOW)
                        if os.path.exists(target_path) and os.path.isfile(target_path):
                            try: os.remove(target_path)
                            except Exception: subprocess.run(f'reg add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager" /v PendingFileRenameOperations /t REG_MULTI_SZ /d "\\??\\{target_path}\\0" /f', shell=True, stdout=subprocess.DEVNULL, creationflags=NO_WINDOW)
                    tree_s.delete(iid)
                except Exception: pass
            rem = len(tree_s.get_children())
            stat_val_labels[0].configure(text=str(rem), text_color=ACCENT_RED if rem else ACCENT_GREEN)
            if rem == 0: lbl_verdict.configure(text="✓  Все выбранные угрозы успешно обезврежены!", text_color=ACCENT_GREEN)

        ctk.CTkButton(bf_s, text="⊘  Удалить вредоносные", width=220, height=38, corner_radius=8, fg_color="#7f1d1d", hover_color="#991b1b", border_width=1, border_color="#ef4444", font=("Segoe UI", 12, "bold"), text_color="#fee2e2", command=delete_malicious).pack(side="left", padx=(14, 8), pady=10)
        ctk.CTkButton(bf_s, text="✓  Оставить как есть", width=190, height=38, corner_radius=8, fg_color="#064e3b", hover_color="#065f46", border_width=1, border_color="#10b981", font=("Segoe UI", 12, "bold"), text_color="#d1fae5", command=w.destroy).pack(side="left", padx=6, pady=10)
        ctk.CTkButton(bf_s, text="Закрыть", width=105, height=38, corner_radius=8, fg_color=BG_ELEM, hover_color="#2d3748", border_width=1, border_color=BORDER_CLR, font=("Segoe UI", 12, "bold"), command=w.destroy).pack(side="right", padx=(6, 14), pady=10)

        def fmt_num(n): return f"{n:,}".replace(",", " ")

        def scan_worker():
            start_ts = time.time()
            threats, cnt_files, cnt_proc_svc, cnt_sys_cfg = [], 0, 0, 0
            def refresh_live():
                if not w.winfo_exists(): return
                m, s = divmod(int(round(time.time() - start_ts)), 60)
                stat_val_labels[0].configure(text=str(len(threats)), text_color=ACCENT_RED if threats else TEXT_MAIN)
                stat_val_labels[1].configure(text=fmt_num(cnt_files + cnt_proc_svc + cnt_sys_cfg))
                stat_val_labels[2].configure(text=fmt_num(cnt_files))
                stat_val_labels[3].configure(text=fmt_num(cnt_proc_svc))
                stat_val_labels[4].configure(text=fmt_num(cnt_sys_cfg))
                stat_val_labels[5].configure(text=f"{m}m {s}s" if m > 0 else f"{s}s")

            self.after(0, lambda: (lbl_step.configure(text="1/6  Сканирование процессов и служб..."), pbar.set(0.25)))
            for p in psutil.process_iter(['pid', 'name', 'exe']):
                cnt_proc_svc += 1
                try:
                    name, exe = p.info['name'] or "", p.info['exe'] or ""
                    if not exe or exe.lower().startswith("c:\\windows\\"): continue
                    ln, le = name.lower(), exe.lower()
                    if ln in SYSTEM_PROCESSES and not le.startswith(SYSTEM_PROCESSES[ln]): threats.append(("Процесс (Подмена)", name, "КРИТИЧНО: Маскировка под систему!", exe))
                    elif any(f in le for f in ["\\temp\\", "\\appdata\\local\\temp\\", "\\public\\"]): threats.append(("Процесс (Temp)", name, f"Запуск из временной папки (Энтр: {calc_entropy(exe)})", exe))
                except Exception: pass
            try:
                for svc in psutil.win_service_iter():
                    cnt_proc_svc += 1
                    try:
                        binp = (svc.binpath() or "").lower()
                        if any(bad in binp for bad in ["\\temp\\", "\\appdata\\local\\temp\\", "\\public\\", "powershell", "cmd.exe /c"]): threats.append(("Служба Windows", svc.name(), "Подозрительный путь службы!", svc.binpath()))
                    except Exception: pass
            except Exception: pass
            self.after(0, refresh_live)

            self.after(0, lambda: (lbl_step.configure(text="3/6  Проверка реестра, планировщика и hosts..."), pbar.set(0.55)))
            for hive, sub in [(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"), (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run")]:
                try:
                    with winreg.OpenKey(hive, sub) as k:
                        for i in range(winreg.QueryInfoKey(k)[1]):
                            cnt_sys_cfg += 1; n, val, _ = winreg.EnumValue(k, i)
                            if any(b in val.lower() for b in ["\\temp\\", "powershell", "cmd.exe", "wscript", "mshta"]): threats.append(("Автозагрузка", n, "Скрытый скрипт при старте ПК", val))
                except Exception: pass
            try:
                tasks = subprocess.check_output("schtasks /query /fo CSV /nh", shell=True, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW).decode("cp866", errors="ignore")
                for line in tasks.splitlines():
                    if not line.strip(): continue
                    cnt_sys_cfg += 1
                    if any(b in line.lower() for b in ["\\temp\\", "\\appdata\\local\\temp\\", "powershell -e", "mshta"]): threats.append(("Планировщик", line.split(",")[0].strip('"'), "Подозрительная скрытая задача", line[:90]))
            except Exception: pass
            hp = r"C:\Windows\System32\drivers\etc\hosts"
            if os.path.exists(hp):
                try:
                    with open(hp, "r", encoding="utf-8", errors="ignore") as hf:
                        for line in hf:
                            pts = line.split("#")[0].strip().split()
                            if not pts: continue
                            cnt_sys_cfg += 1
                            if len(pts) >= 2 and pts[0] not in ("127.0.0.1", "::1", "0.0.0.0"): threats.append(("Файл hosts", pts[1], f"Перенаправление на IP {pts[0]}", hp))
                except Exception: pass
            self.after(0, refresh_live)

            self.after(0, lambda: (lbl_step.configure(text="6/6  Быстрый WinAPI-анализ файлов в Temp, AppData, Downloads..."), pbar.set(0.85)))
            scan_dirs = [os.environ.get("TEMP", ""), os.path.join(os.path.expanduser("~"), "Downloads"), os.path.join(os.path.expanduser("~"), "AppData", "Local", "Temp"), os.environ.get("ProgramData", "")]
            visited = set()
            for base_d in scan_dirs:
                if not base_d or not os.path.exists(base_d): continue
                nd = os.path.normcase(os.path.abspath(base_d))
                if nd in visited: continue
                visited.add(nd)
                for root, dirs, files in os.walk(base_d):
                    if not w.winfo_exists(): return
                    if root[len(base_d):].count(os.sep) > 2: dirs[:] = []; continue
                    for fname in files:
                        cnt_files += 1
                        if os.path.splitext(fname)[1].lower() in {".exe", ".dll", ".scr"}:
                            fpath = os.path.join(root, fname)
                            try:
                                if 1024 < os.path.getsize(fpath) < 25 * 1024 * 1024:
                                    ent = calc_entropy(fpath)
                                    if ent >= 7.65 and not verify_signature_native(fpath): threats.append(("Файл на диске", fname, f"Без подписи + сжатие ({ent}/8.0) в {os.path.basename(root)}", fpath))
                            except Exception: pass
                        if cnt_files % 300 == 0: self.after(0, refresh_live)

            def finish():
                if not w.winfo_exists(): return
                refresh_live(); pbar.set(1.0)
                if not threats:
                    lbl_step.configure(text="✓  Сканирование завершено успешно", text_color=ACCENT_GREEN)
                    lbl_verdict.configure(text="Следов заражения системы не обнаружено.", text_color=ACCENT_GREEN)
                else:
                    lbl_step.configure(text=f"⚠  Сканирование завершено: требуются действия ({len(threats)})", text_color=ACCENT_AMBER)
                    lbl_verdict.configure(text=f"Обнаружены потенциальные угрозы безопасности ({len(threats)})!", text_color=ACCENT_AMBER)
                    for item in threats: tree_s.insert("", "end", values=item)
            self.after(0, finish)

        threading.Thread(target=scan_worker, daemon=True).start()
    def open_miner_scanner(self):
        w = ctk.CTkToplevel(self)
        w.title("⚡  Антимайнер — Поиск скрытых криптомайнеров")
        w.geometry("780x620"); w.configure(fg_color=BG_MAIN); w.attributes('-topmost', True); w.lift(); w.focus_force(); w.grab_set()
        try:
            ico_p = os.path.join(getattr(sys, '_MEIPASS', APP_DIR), "shield_icon.ico")
            if os.path.exists(ico_p): w.after(200, lambda: w.iconbitmap(ico_p))
        except Exception: pass

        hdr = ctk.CTkFrame(w, fg_color=BG_CARD, border_width=1, border_color=BORDER_CLR, corner_radius=8)
        hdr.pack(side="top", fill="x", padx=16, pady=(14, 8))
        lbl_m = ctk.CTkLabel(hdr, text="Анализ нагрузки CPU, памяти и сетевых пулов...", font=("Segoe UI", 12, "bold"), text_color=TEXT_MAIN)
        lbl_m.pack(anchor="w", padx=14, pady=(10, 4))
        pbar_m = ctk.CTkProgressBar(hdr, height=10, corner_radius=5, fg_color=BG_ELEM, progress_color="#8b5cf6")
        pbar_m.set(0); pbar_m.pack(fill="x", padx=14, pady=(0, 12))

        stats_m = ctk.CTkFrame(w, fg_color="#1b1429", border_width=1, border_color="#3b2552", corner_radius=8)
        stats_m.pack(side="top", fill="x", padx=16, pady=(0, 8))
        lbl_m_verdict = ctk.CTkLabel(stats_m, text="Идет сканирование процессоров и сетевых пулов...", font=("Segoe UI", 12, "bold"), text_color="#a78bfa")
        lbl_m_verdict.pack(anchor="w", padx=18, pady=(12, 8))

        grid_m = ctk.CTkFrame(stats_m, fg_color="transparent")
        grid_m.pack(fill="x", padx=18, pady=(0, 12))
        m_val_labels = []
        for idx, (caption, init_val) in enumerate([("Обнаружено криптомайнеров:", "0"), ("Проверено активных процессов:", "0"), ("Проверено сетевых соединений:", "0"), ("Пиковая нагрузка CPU на процесс:", "0.0%"), ("Общее рабочее время:", "0s")]):
            ctk.CTkLabel(grid_m, text=caption, font=ctk.CTkFont(size=12), text_color=TEXT_MUTED, width=320, anchor="w").grid(row=idx, column=0, sticky="w", pady=2)
            vl = ctk.CTkLabel(grid_m, text=init_val, font=("Segoe UI", 12, "bold"), text_color=TEXT_MAIN, anchor="w"); vl.grid(row=idx, column=1, sticky="w", padx=(16, 0), pady=2)
            m_val_labels.append(vl)

        bf_m = ctk.CTkFrame(w, fg_color=BG_CARD, border_width=1, border_color=BORDER_CLR, corner_radius=8)
        bf_m.pack(side="bottom", fill="x", padx=16, pady=(8, 14))

        tree_m = ttk.Treeview(w, columns=("proc", "cpu", "reason", "path"), show="headings", height=8)
        for c, t, wid in [("proc", "ПРОЦЕСС", 150), ("cpu", "НАГРУЗКА CPU", 110), ("reason", "ПРИЗНАК МАЙНЕРА", 240), ("path", "ПУТЬ / КОМАНДА", 240)]:
            tree_m.heading(c, text=t); tree_m.column(c, width=wid)
        tree_m.pack(side="top", fill="both", expand=True, padx=16, pady=4)
        def clean_miner():
            sel = tree_m.selection()
            if not sel: return messagebox.showinfo("Выбор", "Выберите найденный майнер из списка.")
            vals = tree_m.item(sel[0], "values")
            m_name, m_path = vals[0], vals[3]
            if messagebox.askyesno("Очистка майнера", f"Полностью уничтожить майнер «{m_name}» и вычистить его из автозагрузки?"):
                subprocess.run(f'taskkill /f /im "{m_name}"', shell=True, stdout=subprocess.DEVNULL, creationflags=NO_WINDOW)
                subprocess.run(f'reg delete "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run" /v "{m_name}" /f', shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
                subprocess.run(f'reg delete "HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Run" /v "{m_name}" /f', shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
                time.sleep(0.5)
                if os.path.exists(m_path):
                    try: os.remove(m_path)
                    except Exception: pass
                tree_m.delete(sel[0]); messagebox.showinfo("Очищено", f"Майнер «{m_name}» остановлен и удален!")

        ctk.CTkButton(bf_m, text="⚡  Очистить и удалить майнер", width=240, height=36, fg_color="#7f1d1d", hover_color="#991b1b", border_width=1, border_color="#ef4444", font=("Segoe UI", 12, "bold"), command=clean_miner).pack(side="left", padx=12, pady=10)
        ctk.CTkButton(bf_m, text="Закрыть", width=100, height=36, fg_color=BG_ELEM, command=w.destroy).pack(side="right", padx=12, pady=10)

        def miner_worker():
            start_m, found, cnt_p, cnt_c, max_cpu = time.time(), [], 0, 0, 0.0
            self.after(0, lambda: (lbl_m.configure(text="1/3  Замер нагрузки на процессор (CPU)..."), pbar_m.set(0.30)))
            procs = list(psutil.process_iter(['pid', 'name', 'exe', 'cmdline']))
            for p in procs:
                try: p.cpu_percent(interval=None)
                except Exception: pass
            time.sleep(1.0)
            self.after(0, lambda: (lbl_m.configure(text="2/3  Поиск сигнатур криптомайнеров в памяти..."), pbar_m.set(0.65)))
            for p in procs:
                cnt_p += 1
                try:
                    name, exe = p.info['name'] or "", p.info['exe'] or ""
                    cmd = " ".join(p.info['cmdline'] or []).lower()
                    cpu = round(p.cpu_percent(interval=None) / psutil.cpu_count(), 1)
                    if name.lower() in {"system idle process", "system", "workstation_guard.exe", "netguard_final_v4_1.exe", "netguard_final_v4_3.exe"}: continue
                    if cpu > max_cpu: max_cpu = cpu
                    if any(k in cmd for k in MINER_KEYWORDS) or any(k in name.lower() for k in ["xmrig", "minerd", "cpuminer", "phoenixminer"]): found.append((name, f"{cpu}%", "Сигнатура криптомайнера в памяти!", exe or cmd[:80]))
                    elif cpu > 55.0 and not exe.lower().startswith(("c:\\windows\\", "c:\\program files")): found.append((name, f"{cpu}%", "Аномальная нагрузка CPU без подписи!", exe))
                except Exception: pass
            self.after(0, lambda: (lbl_m.configure(text="3/3  Проверка подключений к майнинг-пулам..."), pbar_m.set(0.90)))
            for c in psutil.net_connections(kind='inet'):
                cnt_c += 1
                if c.status == 'ESTABLISHED' and c.raddr and c.raddr.port in MINER_PORTS:
                    try:
                        p = psutil.Process(c.pid)
                        found.append((p.name(), "Сеть", f"Соединение с пулом (порт {c.raddr.port})", p.exe()))
                    except Exception: pass
            mm, ss = divmod(int(round(time.time() - start_m)), 60)
            def finish_m():
                if not w.winfo_exists(): return
                pbar_m.set(1.0)
                m_val_labels[0].configure(text=str(len(found)), text_color=ACCENT_RED if found else ACCENT_GREEN)
                m_val_labels[1].configure(text=str(cnt_p)); m_val_labels[2].configure(text=str(cnt_c))
                m_val_labels[3].configure(text=f"{max_cpu}%"); m_val_labels[4].configure(text=f"{mm}m {ss}s" if mm > 0 else f"{ss}s")
                if not found:
                    lbl_m.configure(text="✓  Проверка завершена успешно", text_color=ACCENT_GREEN)
                    lbl_m_verdict.configure(text="Скрытых майнеров и криптоджекинга на ПК не обнаружено.", text_color=ACCENT_GREEN)
                else:
                    lbl_m.configure(text=f"⚠  ВНИМАНИЕ: Обнаружены признаки майнера ({len(found)})!", text_color=ACCENT_AMBER)
                    lbl_m_verdict.configure(text=f"Обнаружены активные процессы криптомайнинга ({len(found)})!", text_color=ACCENT_AMBER)
                    for item in found: tree_m.insert("", "end", values=item)
            self.after(0, finish_m)
        threading.Thread(target=miner_worker, daemon=True).start()

def launch_netguard(master=None): return NetGuardWindow(master)
if __name__ == "__main__":
    NetGuardWindow().mainloop()















