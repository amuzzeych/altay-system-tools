import os, sys, subprocess, threading, tkinter as tk, customtkinter as ctk

C128 = ["212222","222122","222221","121223","121322","131222","122213","122312","132212","221213","221312","231212","112232","122132","122231","113222","123122","123221","223211","221132","221231","213212","223112","312131","311222","321122","321221","312212","322112","322211","212123","212321","232121","111323","131123","131321","112313","132113","132311","211313","231113","231311","112133","112331","132131","113123","113321","133121","313121","211331","231131","213113","213311","213131","311123","311321","331121","312113","312311","332111","314111","221411","431111","111224","111422","121124","121421","141122","141221","112214","112412","122114","122411","142112","142211","241211","221114","413111","241112","134111","111242","121142","121241","114212","124112","124211","411212","421112","421211","212141","214121","412121","111143","111341","131141","114113","114311","411113","411311","113141","114131","311141","411131","211412","211214","211232","2331112"]

PRESETS = {
    "Honeywell": [
        ("1. Сброс на заводские (DEFALT)", "DEFALT."),
        ("2. Обычная касса: USB Keyboard", "PAP124."),
        ("3. Режим ЛЬГОТА: USB COM Port", "PAP131."),
        ("4. ЛЬГОТА: Отключить S/N к COM", "USBSN_0."),
        ("5. Суффикс [CR] (Enter)", "VSUFCR."),
        ("6. Передача нечитаемых GS1 (ЧЗ)", "KBDNPE1."),
        ("7. ALT-ввод Windows (RU/EN)", "KBDALT6."),
    ],
    "Zebra": [
        ("1. Сброс на заводские", "92"),
        ("2. Обычная касса: USB HID", "01"),
        ("3. Режим ЛЬГОТА: USB CDC (COM)", "04"),
        ("4. Суффикс Enter (<CR>)", "07"),
        ("5. ALT-ввод / Emulate Keypad", "14"),
        ("6. Разделитель GS1 (F8 / GS)", "27"),
    ]
}

def render_c128_on_canvas(cnv, title, cmd, width=680, height=180):
    cnv.delete("all")
    codes = [104, 96] + [ord(c) - 32 for c in cmd if 32 <= ord(c) <= 126]
    csum = sum(v * i for i, v in enumerate(codes)) - 104
    codes += [csum % 103, 106]
    bits = "".join(C128[c] for c in codes)
    total_units = sum(int(x) for x in bits)
    bw = max(2, min(4, width // (total_units + 20)))
    x = max(20, (width - total_units * bw) // 2)
    cnv.create_text(width // 2, 20, text=title, font=("Segoe UI", 11, "bold"), fill="#111111")
    for i, w in enumerate(bits):
        wp = int(w) * bw
        if i % 2 == 0: cnv.create_rectangle(x, 40, x + wp, height - 35, fill="black", outline="")
        x += wp
    cnv.create_text(width // 2, height - 18, text=f"[FNC3]{cmd}", font=("Consolas", 10), fill="#333333")
def show_wizard(app, brand="Honeywell"):
    win = ctk.CTkToplevel(app)
    win.title(f"Настройка сканера {brand} (Касса / Льгота / ЧЗ)")
    win.geometry("760x640")
    win.resizable(False, False)
    win.transient(app)
    win.grab_set()

    top = ctk.CTkFrame(win)
    top.pack(fill="x", padx=12, pady=8)
    hdr_row = ctk.CTkFrame(top, fg_color="transparent")
    hdr_row.pack(fill="x", padx=10, pady=(6, 2))
    ctk.CTkLabel(hdr_row, text="1. Тест сканирования (пикните ШК или марку ЧЗ):", font=("Segoe UI", 12, "bold")).pack(side="left")
    ports_btn = ctk.CTkButton(hdr_row, text="Обновить COM-порты", width=155, height=26, font=("Segoe UI", 11, "bold"), fg_color="#1f7a4c", hover_color="#175e3a")
    ports_btn.pack(side="right")

    row = ctk.CTkFrame(top, fg_color="transparent")
    row.pack(fill="x", padx=10, pady=4)
    sv = ctk.StringVar()
    ent = ctk.CTkEntry(row, textvariable=sv, height=32, font=("Consolas", 13))
    ent.pack(side="left", fill="x", expand=True, padx=(0, 6))
    ent.focus_set()
    box = ctk.CTkTextbox(top, height=100, font=("Consolas", 12))
    box.pack(fill="x", padx=10, pady=(4, 8))
    state = {"timer": None, "had_cr": False, "ports_text": "опрос..."}

    def refresh_ports(show_if_empty=True):
        ports_btn.configure(state="disabled", text="Поиск...")
        def _worker():
            try:
                cmd = 'powershell -NoProfile -Command "Get-CimInstance Win32_SerialPort | ForEach-Object { $_.DeviceID + \' — \' + $_.Caption }"'
                out = subprocess.check_output(cmd, shell=True, creationflags=subprocess.CREATE_NO_WINDOW).decode("cp866", errors="ignore").strip()
                out = ", ".join(line.strip() for line in out.splitlines() if line.strip())
            except Exception: out = ""
            state["ports_text"] = out if out else "нет (режим USB Keyboard)"
            def _ui():
                ports_btn.configure(state="normal", text="Обновить COM-порты")
                if show_if_empty and not sv.get(): check(False)
            win.after(0, _ui)
        threading.Thread(target=_worker, daemon=True).start()

    ports_btn.configure(command=lambda: (sv.set(""), refresh_ports(True), ent.focus_set()))

    def check(cr=False):
        if cr: state["had_cr"] = True
        is_cr, raw = state["had_cr"], sv.get()
        box.delete("1.0", "end")
        if not raw:
            box.insert("end", f"Ожидание ШК...\n• COM-порты (Льгота): {state['ports_text']}")
            return
        cyr = any("а" <= c.lower() <= "я" for c in raw)
        gs = ("\x1d" in raw) or (chr(29) in raw)
        ctype = "Марка ЧЗ (DataMatrix GS1)" if (gs or len(raw) > 25) else ("Товарный EAN-13" if (len(raw) == 13 and raw.isdigit()) else "Прочий / служебный ШК")
        box.insert("end", f"Тип: {ctype} | Символов: {len(raw)} | Код: {repr(raw)}\n• Суффикс Enter [CR]: {'OK' if is_cr else 'НЕТ (нужно пропикать суффикс!)'}\n• Раскладка: {'ОШИБКА (идёт кириллица!)' if cyr else 'OK'}\n• Разделитель GS1 (ЧЗ): {'Найден (\\x1d)' if gs else 'Не найден'}")
    def on_key_release(e):
        if e.keysym in ("Return", "KP_Enter", "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R"): return
        if state["timer"] is not None: win.after_cancel(state["timer"])
        state["timer"] = win.after(180, lambda: check(False))

    def on_return(e):
        if state["timer"] is not None: win.after_cancel(state["timer"]); state["timer"] = None
        check(True); ent.select_range(0, "end")
        return "break"

    def clear_input():
        if state["timer"] is not None: win.after_cancel(state["timer"]); state["timer"] = None
        state["had_cr"] = False; sv.set(""); check(False); ent.focus_set()

    ctk.CTkButton(row, text="Очистить", width=85, command=clear_input).pack(side="left")
    ent.bind("<KeyRelease>", on_key_release)
    ent.bind("<Return>", on_return)

    bot = ctk.CTkFrame(win); bot.pack(fill="both", expand=True, padx=12, pady=(0, 10))
    ctrl = ctk.CTkFrame(bot, fg_color="transparent"); ctrl.pack(fill="x", padx=10, pady=(8, 4))
    bv = ctk.StringVar(value=brand if brand in PRESETS else "Honeywell")
    cv = ctk.StringVar(value=PRESETS[bv.get()][0][0])
    step_bar = ctk.CTkFrame(bot, fg_color="transparent"); step_bar.pack(fill="x", padx=10, pady=(2, 4))
    step_lbl = ctk.CTkLabel(step_bar, text="Шаг 1 из 7", font=("Segoe UI", 12, "bold"), text_color="#1f7a4c"); step_lbl.pack(side="left")
    cnv = tk.Canvas(bot, bg="white", height=185); cnv.pack(fill="both", expand=True, padx=10, pady=(4, 8))

    def draw(*a):
        items = PRESETS[bv.get()]; titles = [t for t, _ in items]; cur = cv.get()
        idx = titles.index(cur) if cur in titles else 0
        step_lbl.configure(text=f"Шаг {idx + 1} из {len(items)}")
        prev_btn.configure(state="normal" if idx > 0 else "disabled")
        next_btn.configure(state="normal" if idx < len(items) - 1 else "disabled")
        render_c128_on_canvas(cnv, f"{bv.get()} — {cur}", dict(items).get(cur, ""), width=700, height=185)

    def step_move(delta):
        items = PRESETS[bv.get()]; titles = [t for t, _ in items]; cur = cv.get()
        idx = titles.index(cur) if cur in titles else 0
        cv.set(titles[max(0, min(len(items) - 1, idx + delta))]); draw()

    def open_all_sheet():
        b_name = bv.get()
        sheet = ctk.CTkToplevel(win); sheet.title(f"Все ШК — {b_name}"); sheet.geometry("740x650"); sheet.transient(win)
        scroll = ctk.CTkScrollableFrame(sheet, fg_color="#eef7f1"); scroll.pack(fill="both", expand=True, padx=10, pady=10)
        for title, cmd in PRESETS[b_name]:
            c = tk.Canvas(scroll, bg="white", width=680, height=155, highlightthickness=1, highlightbackground="#cccccc"); c.pack(pady=6)
            render_c128_on_canvas(c, f"{b_name} — {title}", cmd, width=680, height=155)
        app.apply_custom_cursor(sheet)

    def on_b(ch):
        win.title(f"Настройка сканера {ch} (Касса / Льгота / ЧЗ)")
        cm.configure(values=[t for t, _ in PRESETS[ch]]); cv.set(PRESETS[ch][0][0]); draw()

    ctk.CTkOptionMenu(ctrl, variable=bv, values=["Honeywell", "Zebra"], command=on_b, width=150).pack(side="left", padx=(0, 8))
    cm = ctk.CTkOptionMenu(ctrl, variable=cv, values=[t for t, _ in PRESETS[bv.get()]], command=draw, width=540); cm.pack(side="left", fill="x", expand=True)
    ctk.CTkButton(step_bar, text="Все ШК списком", width=130, height=28, font=("Segoe UI", 11, "bold"), fg_color="#2b6cb0", hover_color="#1e4e8c", command=open_all_sheet).pack(side="right", padx=(6, 0))
    next_btn = ctk.CTkButton(step_bar, text="Следующий шаг ▶", width=145, height=28, font=("Segoe UI", 11, "bold"), fg_color="#1f7a4c", hover_color="#175e3a", command=lambda: step_move(1)); next_btn.pack(side="right", padx=(6, 0))
    prev_btn = ctk.CTkButton(step_bar, text="◀ Назад", width=95, height=28, font=("Segoe UI", 11, "bold"), fg_color="#6c7a72", hover_color="#535e58", command=lambda: step_move(-1)); prev_btn.pack(side="right")
    check(False); refresh_ports(True); draw(); app.apply_custom_cursor(win)
