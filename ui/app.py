"""Dashboard moderno dark (layout inspirado na referencia) exibindo apenas funcoes reais do PyDS4Mapper."""

import sys
import tkinter as tk
from pathlib import Path
from collections import deque
import threading
from tkinter import colorchooser, messagebox, ttk

try:
    import pystray  # type: ignore
    from PIL import Image  # type: ignore
except ImportError:
    pystray = None
    Image = None
from typing import Dict, List

from core.engine import MapperEngine, SlotInfo
from core.vigembus_check import download_and_launch_vigembus, is_vigembus_installed

# Paleta inspirada no layout dark cyan/teal
BG = "#0B111A"
SIDEBAR_BG = "#0E1622"
CARD = "#131D2B"
CARD_INNER = "#182436"
BORDER = "#223247"
ACCENT = "#14E0C8"
ACCENT_DIM = "#0D9488"
ACCENT_BG = "#0E2D33"
TEXT = "#F1F5F9"
MUTED = "#8FA3BF"
DANGER = "#EF4444"
WARN = "#F59E0B"

LED_PRESETS = [
    ("Azul", "#0088FF"),
    ("Ciano", "#14E0C8"),
    ("Verde", "#22C55E"),
    ("Amarelo", "#FACC15"),
    ("Laranja", "#F97316"),
    ("Vermelho", "#EF4444"),
    ("Roxo", "#A855F7"),
    ("Branco", "#F8FAFC"),
]

TOUCH_OPTIONS = [
    ("Passthrough (Nativo DS4)", "passthrough"),
    ("Clique = Select / Share", "select_button"),
    ("Desativado", "disabled"),
]


class MapperApp:
    def __init__(self, config_path: str = "config/profiles.json", start_minimized: bool = False) -> None:
        self.root = tk.Tk()
        self.root.title("PS4 Map para Windows")
        self._assets_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "assets"
        self._load_window_icon()
        self.root.geometry("1220x740")
        self.root.minsize(1060, 660)
        # Ajusta tk scaling conforme DPI real do Windows para fontes nitidas
        try:
            if sys.platform == "win32":
                dpi = self.root.winfo_fpixels("1i")
                if dpi > 0:
                    self.root.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass
        self.root.configure(bg=BG)

        self.selected_slot = tk.IntVar(value=0)
        self.source_var = tk.StringVar(value="hid")
        self.cfg_mode_var = tk.StringVar(value="ds4")
        self.cfg_touch_var = tk.StringVar(value="passthrough")
        self.log_var = tk.StringVar(value="Inicializando...")
        self.diag_var = tk.StringVar(value="HID: aguardando controle...")
        self.status_pill_var = tk.StringVar(value="● Servico: Parado")
        self.count_var = tk.StringVar(value="0/4 conectados")
        self._running = False
        self._active_page = "overview"
        self._hz_history = deque([0.0] * 40, maxlen=40)
        self._log_lines: List[str] = []

        self.engine = MapperEngine(
            config_path=config_path,
            on_log=self._safe_log,
            on_slots_update=lambda _s: None,
        )
        self.source_var.set(self.engine.input_source)

        self._configure_styles()
        self._build_shell()
        self._show_page("overview")
        self._load_slot_controls(0)
        self._tray_icon = None
        self._tray_enabled = False
        self._quitting = False
        self._setup_tray_icon()
        if start_minimized and self._tray_enabled:
            self.root.withdraw()
        self.root.protocol("WM_DELETE_WINDOW", self._on_window_close_button)
        self.root.after(40, self._refresh_loop)
        self.root.after(220, self._toggle_service)
        self.root.after(650, self._check_vigembus_prompt)

    def _load_window_icon(self) -> None:
        self._icon_photo = None
        self._sidebar_logo = None
        ico_path = self._assets_dir / "icon.ico"
        png_path = self._assets_dir / "icon.png"
        sb_path = self._assets_dir / "logo_sidebar.png"
        try:
            if png_path.exists():
                self._icon_photo = tk.PhotoImage(file=str(png_path))
                self.root.iconphoto(True, self._icon_photo)
        except Exception:
            pass
        try:
            if ico_path.exists() and sys.platform == "win32":
                self.root.iconbitmap(default=str(ico_path))
        except Exception:
            pass
        try:
            if sb_path.exists():
                self._sidebar_logo = tk.PhotoImage(file=str(sb_path))
        except Exception:
            pass

    def _configure_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", background=BG, foreground=TEXT, font=("Segoe UI", 9))
        style.configure("TRadiobutton", background=CARD, foreground=TEXT, font=("Segoe UI", 9))
        style.map("TRadiobutton", background=[("active", CARD)])
        style.configure("TCombobox", fieldbackground=CARD_INNER, background=CARD_INNER, foreground=TEXT)
        style.configure("Horizontal.TScale", background=CARD, troughcolor=CARD_INNER)

    # ------------------------------------------------------------------ SHELL
    def _build_shell(self) -> None:
        # Footer (packed first so it is never clipped)
        footer = tk.Frame(self.root, bg=SIDEBAR_BG, height=30, highlightbackground=BORDER, highlightthickness=1)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)
        tk.Label(footer, textvariable=self.log_var, bg=SIDEBAR_BG, fg=MUTED, font=("Segoe UI", 8), anchor="w", padx=14).pack(side="left", fill="x", expand=True)
        tk.Label(footer, textvariable=self.diag_var, bg=SIDEBAR_BG, fg=ACCENT, font=("Consolas", 8), anchor="e", padx=14).pack(side="right")

        # Main horizontal body
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True)

        # Left Sidebar
        self.sidebar = tk.Frame(body, bg=SIDEBAR_BG, width=220, highlightbackground=BORDER, highlightthickness=1)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        brand = tk.Frame(self.sidebar, bg=SIDEBAR_BG, padx=16, pady=18)
        brand.pack(fill="x")
        if self._sidebar_logo is not None:
            tk.Label(brand, image=self._sidebar_logo, bg=SIDEBAR_BG, bd=0).pack(side="left", padx=(0, 10))
        else:
            icon_c = tk.Canvas(brand, width=32, height=32, bg=SIDEBAR_BG, highlightthickness=0)
            icon_c.pack(side="left", padx=(0, 10))
            icon_c.create_oval(2, 6, 30, 26, outline=ACCENT, width=2)

        btxt = tk.Frame(brand, bg=SIDEBAR_BG)
        btxt.pack(side="left")
        tk.Label(btxt, text="PS4 Map", bg=SIDEBAR_BG, fg=ACCENT, font=("Segoe UI", 14, "bold")).pack(anchor="w")

        self.status_badge = tk.Label(
            self.sidebar,
            textvariable=self.status_pill_var,
            bg=ACCENT_BG,
            fg=ACCENT,
            font=("Segoe UI", 8, "bold"),
            padx=12,
            pady=6,
            anchor="w",
        )
        self.status_badge.pack(fill="x", padx=14, pady=(0, 14))

        self._nav_buttons: Dict[str, tk.Button] = {}
        self._add_nav_section("PRINCIPAL")
        self._add_nav_btn("overview", "▣  Visão Geral")
        self._add_nav_btn("slots", "▤  Controles (1–4)")

        self._add_nav_section("CONFIGURAÇÃO")
        self._add_nav_btn("tuning", "◈  LED, Touchpad & Deadzone")
        self._add_nav_btn("profiles", "✦  Auto Profiles (Jogos)")

        self._add_nav_section("SISTEMA")
        self._add_nav_btn("logs", "≡  Diagnóstico & Log")

        # Sidebar bottom action
        sb_bot = tk.Frame(self.sidebar, bg=SIDEBAR_BG, padx=14, pady=14)
        sb_bot.pack(side="bottom", fill="x")
        self.sb_count_lbl = tk.Label(sb_bot, textvariable=self.count_var, bg=CARD_INNER, fg=ACCENT, font=("Segoe UI", 8, "bold"), pady=5)
        self.sb_count_lbl.pack(fill="x", pady=(0, 8))
        self.toggle_btn = tk.Button(
            sb_bot,
            text="Iniciar Serviço",
            bg=ACCENT,
            fg="#051314",
            activebackground=ACCENT_DIM,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            pady=8,
            cursor="hand2",
            command=self._toggle_service,
        )
        self.toggle_btn.pack(fill="x")

        # Content area
        self.content = tk.Frame(body, bg=BG, padx=18, pady=14)
        self.content.pack(side="left", fill="both", expand=True)

        self.pages: Dict[str, tk.Frame] = {}
        self._build_overview_page()
        self._build_slots_page()
        self._build_tuning_page()
        self._build_profiles_page()
        self._build_logs_page()

    def _add_nav_section(self, label: str) -> None:
        tk.Label(self.sidebar, text=label, bg=SIDEBAR_BG, fg="#566A86", font=("Segoe UI", 7, "bold"), anchor="w", padx=18, pady=6).pack(fill="x")

    def _add_nav_btn(self, key: str, text: str) -> None:
        btn = tk.Button(
            self.sidebar,
            text=text,
            bg=SIDEBAR_BG,
            fg=MUTED,
            activebackground=CARD_INNER,
            activeforeground=TEXT,
            relief="flat",
            font=("Segoe UI", 9),
            anchor="w",
            padx=18,
            pady=8,
            cursor="hand2",
            command=lambda k=key: self._show_page(k),
        )
        btn.pack(fill="x", padx=8, pady=1)
        self._nav_buttons[key] = btn

    def _show_page(self, key: str) -> None:
        self._active_page = key
        for k, frame in self.pages.items():
            frame.pack_forget()
        self.pages[key].pack(fill="both", expand=True)
        for k, btn in self._nav_buttons.items():
            if k == key:
                btn.configure(bg=ACCENT_BG, fg=ACCENT, font=("Segoe UI", 9, "bold"))
            else:
                btn.configure(bg=SIDEBAR_BG, fg=MUTED, font=("Segoe UI", 9))

    # -------------------------------------------------------------- PAGE 1: OVERVIEW
    def _build_overview_page(self) -> None:
        page = tk.Frame(self.content, bg=BG)
        self.pages["overview"] = page

        # Header row
        hdr = tk.Frame(page, bg=BG)
        hdr.pack(fill="x", pady=(0, 10))
        tk.Label(hdr, text="Visão Geral do Controle", bg=BG, fg=TEXT, font=("Segoe UI", 16, "bold")).pack(side="left")

        slot_bar = tk.Frame(hdr, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=6, pady=3)
        slot_bar.pack(side="right")
        self._ov_slot_btns = []
        for i in range(4):
            b = tk.Button(
                slot_bar,
                text=f"Slot {i + 1}",
                bg=CARD,
                fg=MUTED,
                relief="flat",
                font=("Segoe UI", 8, "bold"),
                padx=10,
                pady=3,
                cursor="hand2",
                command=lambda s=i: self._select_overview_slot(s),
            )
            b.pack(side="left", padx=2)
            self._ov_slot_btns.append(b)

        # Status strip
        strip = tk.Frame(page, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=8)
        strip.pack(fill="x", pady=(0, 10))
        self.ov_device_var = tk.StringVar(value="Nenhum controle ativo neste slot")
        tk.Label(strip, textvariable=self.ov_device_var, bg=CARD, fg=TEXT, font=("Segoe UI", 9, "bold")).pack(side="left")

        self.ov_mode_pill = tk.Button(
            strip,
            text="Saída: DS4",
            bg=ACCENT_BG,
            fg=ACCENT,
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=12,
            pady=3,
            cursor="hand2",
            command=lambda: self._quick_toggle_mode(self.selected_slot.get()),
        )
        self.ov_mode_pill.pack(side="right")

        self.ov_src_lbl = tk.Label(strip, text="Entrada: HID Direto", bg=CARD_INNER, fg=MUTED, font=("Segoe UI", 8, "bold"), padx=10, pady=3)
        self.ov_src_lbl.pack(side="right", padx=(0, 8))

        # Middle split: Hero DS4 canvas (left) + Telemetry cards (right)
        mid = tk.Frame(page, bg=BG)
        mid.pack(fill="both", expand=True, pady=(0, 10))
        mid.columnconfigure(0, weight=3)
        mid.columnconfigure(1, weight=1)
        mid.rowconfigure(0, weight=1)

        # Hero DualShock 4 Visualizer Card
        hero_card = tk.Frame(mid, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        hero_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        self.ds4_canvas = tk.Canvas(hero_card, bg="#0F1724", highlightthickness=0)
        self.ds4_canvas.pack(fill="both", expand=True, padx=2, pady=2)
        self.ds4_canvas.bind("<Configure>", lambda _e: self._draw_ds4_static())
        self._draw_ds4_static()

        # Right telemetry column
        right = tk.Frame(mid, bg=BG, width=285)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_propagate(False)

        # Right Card 1: Real-time Polling Telemetry
        c_tel = tk.Frame(right, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=12, pady=10)
        c_tel.pack(fill="x", pady=(0, 8))
        tk.Label(c_tel, text="Telemetria em Tempo Real", bg=CARD, fg=TEXT, font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tel_row = tk.Frame(c_tel, bg=CARD)
        tel_row.pack(fill="x", pady=(6, 0))
        self.spark_canvas = tk.Canvas(tel_row, width=165, height=58, bg=CARD_INNER, highlightthickness=1, highlightbackground=BORDER)
        self.spark_canvas.pack(side="left")
        stats_col = tk.Frame(tel_row, bg=CARD, padx=8)
        stats_col.pack(side="left", fill="both", expand=True)
        self.tel_hz_var = tk.StringVar(value="-- Hz")
        self.tel_ms_var = tk.StringVar(value="-- ms")
        tk.Label(stats_col, text="Taxa", bg=CARD, fg=MUTED, font=("Segoe UI", 7)).pack(anchor="w")
        tk.Label(stats_col, textvariable=self.tel_hz_var, bg=CARD, fg=ACCENT, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        tk.Label(stats_col, text="Intervalo", bg=CARD, fg=MUTED, font=("Segoe UI", 7)).pack(anchor="w", pady=(4, 0))
        tk.Label(stats_col, textvariable=self.tel_ms_var, bg=CARD, fg=TEXT, font=("Segoe UI", 9, "bold")).pack(anchor="w")

        # Right Card 2: Stick Deadzone Monitor
        c_dz = tk.Frame(right, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=12, pady=10)
        c_dz.pack(fill="x", pady=(0, 8))
        tk.Label(c_dz, text="Monitor de Deadzone (Sticks)", bg=CARD, fg=TEXT, font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.radar_canvas = tk.Canvas(c_dz, height=112, bg=CARD_INNER, highlightthickness=1, highlightbackground=BORDER)
        self.radar_canvas.pack(fill="x", pady=(6, 0))

        # Right Card 3: Triggers & Touchpad
        c_tp = tk.Frame(right, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=12, pady=10)
        c_tp.pack(fill="both", expand=True)
        tk.Label(c_tp, text="Gatilhos & Touchpad", bg=CARD, fg=TEXT, font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.l2_txt = tk.StringVar(value="L2: 0%")
        self.r2_txt = tk.StringVar(value="R2: 0%")
        self.ov_touch_var = tk.StringVar(value="Touchpad: Solto")
        tk.Label(c_tp, textvariable=self.l2_txt, bg=CARD, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", pady=(6, 1))
        self.l2_bar = tk.Canvas(c_tp, height=7, bg=CARD_INNER, highlightthickness=0)
        self.l2_bar.pack(fill="x")
        self.l2_fill = self.l2_bar.create_rectangle(0, 0, 0, 7, fill=ACCENT, width=0)

        tk.Label(c_tp, textvariable=self.r2_txt, bg=CARD, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", pady=(6, 1))
        self.r2_bar = tk.Canvas(c_tp, height=7, bg=CARD_INNER, highlightthickness=0)
        self.r2_bar.pack(fill="x")
        self.r2_fill = self.r2_bar.create_rectangle(0, 0, 0, 7, fill=ACCENT, width=0)

        tk.Label(c_tp, textvariable=self.ov_touch_var, bg=CARD, fg=TEXT, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(10, 0))

        # Bottom 3-card row
        bot = tk.Frame(page, bg=BG)
        bot.pack(fill="x")
        bot.columnconfigure(0, weight=1)
        bot.columnconfigure(1, weight=1)
        bot.columnconfigure(2, weight=1)

        # Bottom Card A: Output Emulation Slot
        b1 = tk.Frame(bot, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=10)
        b1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        tk.Label(b1, text="Saída Virtual (Emulação)", bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.b_out_title = tk.Label(b1, text="DualShock 4 Virtual", bg=CARD, fg=TEXT, font=("Segoe UI", 11, "bold"))
        self.b_out_title.pack(anchor="w", pady=(4, 2))
        self.b_out_sub = tk.Label(b1, text="Via ViGEmBus • Botões △ ○ × □ nativos", bg=CARD, fg=ACCENT, font=("Segoe UI", 8))
        self.b_out_sub.pack(anchor="w")

        # Bottom Card B: Input Source / Steam Link Bridge
        b2 = tk.Frame(bot, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=10)
        b2.grid(row=0, column=1, sticky="nsew", padx=3)
        tk.Label(b2, text="Fonte de Entrada", bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 4))
        ttk.Radiobutton(b2, text="PS4 / PS5 Direto (USB / Bluetooth)", variable=self.source_var, value="hid", command=lambda: self.engine.set_input_source("hid")).pack(anchor="w")
        ttk.Radiobutton(b2, text="Bridge Steam Link (XInput → DS4)", variable=self.source_var, value="xinput_bridge", command=lambda: self.engine.set_input_source("xinput_bridge")).pack(anchor="w")

        # Bottom Card C: RGB Lightbar & Battery
        b3 = tk.Frame(bot, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=10)
        b3.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
        top_b3 = tk.Frame(b3, bg=CARD)
        top_b3.pack(fill="x")
        tk.Label(top_b3, text="LED & Bateria", bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(side="left")
        self.b_batt_lbl = tk.Label(top_b3, text="--%", bg=CARD, fg=ACCENT, font=("Segoe UI", 9, "bold"))
        self.b_batt_lbl.pack(side="right")

        sw_row = tk.Frame(b3, bg=CARD)
        sw_row.pack(fill="x", pady=(8, 0))
        for _name, hex_c in LED_PRESETS:
            tk.Button(
                sw_row,
                bg=hex_c,
                activebackground=hex_c,
                width=2,
                height=1,
                relief="flat",
                cursor="hand2",
                command=lambda c=hex_c: self._set_selected_led(c),
            ).pack(side="left", padx=2)
        tk.Button(
            sw_row,
            text="RGB",
            bg=CARD_INNER,
            fg=TEXT,
            relief="flat",
            font=("Segoe UI", 7, "bold"),
            padx=6,
            pady=2,
            cursor="hand2",
            command=lambda: self._pick_led_color(self.selected_slot.get()),
        ).pack(side="right")

        self._update_overview_slot_tabs()

    def _draw_ds4_static(self) -> None:
        c = self.ds4_canvas
        c.delete("all")
        w = max(c.winfo_width(), 520)
        h = max(c.winfo_height(), 320)
        cx, cy = w / 2, h / 2 + 12
        s = min(w / 620, h / 350)

        def pt(dx, dy):
            return cx + dx * s, cy + dy * s

        # Glow shadow behind controller
        x0, y0 = pt(-195, -90)
        x1, y1 = pt(195, 95)
        c.create_oval(x0, y0, x1, y1, fill="#0D1E2C", outline="")

        # Top L2 / R2 bars above shoulders
        self._ds4_l2_bg = c.create_rectangle(*pt(-160, -135), *pt(-85, -118), fill=CARD_INNER, outline=BORDER)
        self._ds4_l2_fill = c.create_rectangle(*pt(-160, -135), *pt(-160, -118), fill=ACCENT, outline="")
        c.create_text(*pt(-122, -146), text="L2", fill=MUTED, font=("Segoe UI", 8, "bold"))

        self._ds4_r2_bg = c.create_rectangle(*pt(85, -135), *pt(160, -118), fill=CARD_INNER, outline=BORDER)
        self._ds4_r2_fill = c.create_rectangle(*pt(85, -135), *pt(85, -118), fill=ACCENT, outline="")
        c.create_text(*pt(122, -146), text="R2", fill=MUTED, font=("Segoe UI", 8, "bold"))

        # Battery badge top right
        self._ds4_batt_txt = c.create_text(w - 22, 22, text="--%", fill=ACCENT, font=("Segoe UI", 10, "bold"), anchor="e")

        # Shoulder bumpers L1 / R1
        self._btn_items = {}
        self._btn_items["l1"] = c.create_rectangle(*pt(-158, -104), *pt(-86, -86), fill="#1E293B", outline="#334155", width=2)
        c.create_text(*pt(-122, -95), text="L1", fill=MUTED, font=("Segoe UI", 7, "bold"))
        self._btn_items["r1"] = c.create_rectangle(*pt(86, -104), *pt(158, -86), fill="#1E293B", outline="#334155", width=2)
        c.create_text(*pt(122, -95), text="R1", fill=MUTED, font=("Segoe UI", 7, "bold"))

        # Grips (left & right)
        c.create_polygon(
            *pt(-170, -70), *pt(-210, 45), *pt(-198, 130), *pt(-145, 136), *pt(-108, 55),
            smooth=True, fill="#19212E", outline="#2E3D52", width=2,
        )
        c.create_polygon(
            *pt(170, -70), *pt(210, 45), *pt(198, 130), *pt(145, 136), *pt(108, 55),
            smooth=True, fill="#19212E", outline="#2E3D52", width=2,
        )

        # Central body
        c.create_rectangle(*pt(-150, -86), *pt(150, 52), fill="#1D2635", outline="#2E3D52", width=2)
        c.create_oval(*pt(-185, -86), *pt(-65, 54), fill="#1D2635", outline="#2E3D52", width=2)
        c.create_oval(*pt(65, -86), *pt(185, 54), fill="#1D2635", outline="#2E3D52", width=2)
        # Smooth inner center mask
        c.create_rectangle(*pt(-146, -83), *pt(146, 50), fill="#1D2635", outline="")

        # Touchpad
        self._btn_items["touchpad"] = c.create_rectangle(*pt(-72, -80), *pt(72, -16), fill="#111824", outline="#334155", width=2)
        self._ds4_led_bar = c.create_line(*pt(-66, -77), *pt(66, -77), fill=self.engine.slots[self.selected_slot.get()].led_hex, width=4)
        self._ds4_touch_dot = c.create_oval(0, 0, 0, 0, fill=ACCENT, outline="")
        self._ds4_tp_bounds = (pt(-68, -73), pt(68, -20))

        # Share & Options
        self._btn_items["share"] = c.create_oval(*pt(-95, -68), *pt(-81, -46), fill="#263345", outline="#3D4F68", width=1.5)
        self._btn_items["options"] = c.create_oval(*pt(81, -68), *pt(95, -46), fill="#263345", outline="#3D4F68", width=1.5)

        # D-Pad
        self._btn_items["up"] = c.create_rectangle(*pt(-136, -50), *pt(-114, -26), fill="#263345", outline="#3D4F68", width=1.5)
        self._btn_items["down"] = c.create_rectangle(*pt(-136, -4), *pt(-114, 20), fill="#263345", outline="#3D4F68", width=1.5)
        self._btn_items["left"] = c.create_rectangle(*pt(-160, -26), *pt(-136, -4), fill="#263345", outline="#3D4F68", width=1.5)
        self._btn_items["right"] = c.create_rectangle(*pt(-114, -26), *pt(-90, -4), fill="#263345", outline="#3D4F68", width=1.5)

        # Face buttons (△ ○ × □)
        faces = [
            ("triangle", 125, -44, "△", "#22C55E"),
            ("circle", 156, -15, "○", "#EF4444"),
            ("cross", 125, 14, "×", "#38BDF8"),
            ("square", 94, -15, "□", "#E879F9"),
        ]
        for key, dx, dy, sym, sym_c in faces:
            self._btn_items[key] = c.create_oval(*pt(dx - 16, dy - 16), *pt(dx + 16, dy + 16), fill="#131B28", outline="#3D4F68", width=2)
            c.create_text(*pt(dx, dy), text=sym, fill=sym_c, font=("Segoe UI", max(10, int(13 * s)), "bold"))

        # PS button
        self._btn_items["ps"] = c.create_oval(*pt(-14, 18), *pt(14, 46), fill="#131B28", outline="#3D4F68", width=2)
        c.create_text(*pt(0, 32), text="PS", fill=MUTED, font=("Segoe UI", max(6, int(7 * s)), "bold"))

        # Analog stick rings + live dots
        self._lstick_center = pt(-64, 34)
        self._rstick_center = pt(64, 34)
        self._stick_r = 22 * s
        self._btn_items["l3"] = c.create_oval(*pt(-92, 6), *pt(-36, 62), fill="#111824", outline="#334155", width=2)
        self._btn_items["r3"] = c.create_oval(*pt(36, 6), *pt(92, 62), fill="#111824", outline="#334155", width=2)
        self._lstick_dot = c.create_oval(*pt(-78, 20), *pt(-50, 48), fill="#263345", outline=ACCENT, width=2)
        self._rstick_dot = c.create_oval(*pt(50, 20), *pt(78, 48), fill="#263345", outline=ACCENT, width=2)

        self._ds4_scale = s
        self._ds4_l2_coords = (pt(-160, -135), pt(-85, -118))
        self._ds4_r2_coords = (pt(85, -135), pt(160, -118))

    # -------------------------------------------------------------- PAGE 2: 4 SLOTS
    def _build_slots_page(self) -> None:
        page = tk.Frame(self.content, bg=BG)
        self.pages["slots"] = page
        tk.Label(page, text="Controles Conectados (Slots 1–4)", bg=BG, fg=TEXT, font=("Segoe UI", 16, "bold")).pack(anchor="w", pady=(0, 12))

        self.slot_widgets = {}
        grid = tk.Frame(page, bg=BG)
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        for i in range(4):
            row, col = divmod(i, 2)
            card = tk.Frame(grid, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=14)
            card.grid(row=row, column=col, sticky="nsew", padx=6, pady=6)

            top = tk.Frame(card, bg=CARD)
            top.pack(fill="x")
            tk.Label(top, text=f"SLOT {i + 1}", bg=CARD, fg=ACCENT, font=("Segoe UI", 9, "bold")).pack(side="left")
            led_dot = tk.Canvas(top, width=18, height=18, bg=CARD, highlightthickness=0, cursor="hand2")
            led_dot.pack(side="right")
            oval = led_dot.create_oval(2, 2, 16, 16, fill=self.engine.slots[i].led_hex, outline=BORDER)
            led_dot.bind("<Button-1>", lambda _e, s=i: self._pick_led_color(s))

            name_lbl = tk.Label(card, text="Vazio", bg=CARD, fg=MUTED, font=("Segoe UI", 13, "bold"), anchor="w")
            name_lbl.pack(fill="x", pady=(6, 2))
            conn_lbl = tk.Label(card, text="Conexao: -  |  Modo: DS4", bg=CARD, fg=MUTED, font=("Segoe UI", 9), anchor="w")
            conn_lbl.pack(fill="x")

            batt_row = tk.Frame(card, bg=CARD)
            batt_row.pack(fill="x", pady=(10, 6))
            batt_lbl = tk.Label(batt_row, text="Bateria: --", bg=CARD, fg=TEXT, font=("Segoe UI", 9, "bold"), width=15, anchor="e")
            batt_lbl.pack(side="right")
            batt_bar = tk.Canvas(batt_row, height=8, bg=CARD_INNER, highlightthickness=0)
            batt_bar.pack(side="left", fill="x", expand=True, padx=(0, 8))
            batt_fill = batt_bar.create_rectangle(0, 0, 0, 8, fill=ACCENT, width=0)

            btn_lbl = tk.Label(card, text="Botoes: -", bg=CARD, fg=MUTED, font=("Segoe UI", 8), anchor="w", wraplength=380)
            btn_lbl.pack(fill="x", pady=(4, 0))
            touch_lbl = tk.Label(card, text="Touchpad: -", bg=CARD, fg=MUTED, font=("Segoe UI", 8), anchor="w")
            touch_lbl.pack(fill="x")

            actions = tk.Frame(card, bg=CARD)
            actions.pack(fill="x", pady=(12, 0))
            tk.Button(actions, text="Ver no Dashboard", bg=CARD_INNER, fg=TEXT, relief="flat", padx=10, pady=5, cursor="hand2", command=lambda s=i: (self._select_overview_slot(s), self._show_page("overview"))).pack(side="left", padx=(0, 6))
            tk.Button(actions, text="LED / Touchpad", bg=CARD_INNER, fg=TEXT, relief="flat", padx=10, pady=5, cursor="hand2", command=lambda s=i: (self._load_slot_controls(s), self.selected_slot.set(s), self._show_page("tuning"))).pack(side="left")
            tk.Button(actions, text="DS4 ↔ Xbox", bg=ACCENT_BG, fg=ACCENT, relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=5, cursor="hand2", command=lambda s=i: self._quick_toggle_mode(s)).pack(side="right")

            self.slot_widgets[i] = {
                "name": name_lbl, "conn": conn_lbl, "batt_bar": batt_bar, "batt_fill": batt_fill,
                "batt_lbl": batt_lbl, "btn": btn_lbl, "touch": touch_lbl, "led_dot": led_dot, "led_oval": oval,
            }

    # -------------------------------------------------------------- PAGE 3: TUNING
    def _build_tuning_page(self) -> None:
        page = tk.Frame(self.content, bg=BG)
        self.pages["tuning"] = page
        tk.Label(page, text="LED, Touchpad & Deadzone", bg=BG, fg=TEXT, font=("Segoe UI", 16, "bold")).pack(anchor="w", pady=(0, 12))

        top = tk.Frame(page, bg=CARD, padx=16, pady=12, highlightbackground=BORDER, highlightthickness=1)
        top.pack(fill="x", pady=(0, 10))
        tk.Label(top, text="Editar controle:", bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(side="left", padx=(0, 10))
        for i in range(4):
            ttk.Radiobutton(top, text=f"Slot {i + 1}", variable=self.selected_slot, value=i, command=lambda s=i: self._load_slot_controls(s)).pack(side="left", padx=8)

        mid = tk.Frame(page, bg=BG)
        mid.pack(fill="x", pady=(0, 10))
        mid.columnconfigure(0, weight=1)
        mid.columnconfigure(1, weight=1)

        m_card = tk.Frame(mid, bg=CARD, padx=16, pady=14, highlightbackground=BORDER, highlightthickness=1)
        m_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        tk.Label(m_card, text="Saída Virtual (Ícones no jogo)", bg=CARD, fg=ACCENT, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))
        ttk.Radiobutton(m_card, text="DualShock 4 (botões △ ○ × □ nativos)", variable=self.cfg_mode_var, value="ds4", command=lambda: self.engine.set_slot_mode(self.selected_slot.get(), "ds4")).pack(anchor="w", pady=2)
        ttk.Radiobutton(m_card, text="Xbox 360 / XInput (compatibilidade universal)", variable=self.cfg_mode_var, value="xbox360", command=lambda: self.engine.set_slot_mode(self.selected_slot.get(), "xbox360")).pack(anchor="w", pady=2)

        t_card = tk.Frame(mid, bg=CARD, padx=16, pady=14, highlightbackground=BORDER, highlightthickness=1)
        t_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        tk.Label(t_card, text="Configuração do Touchpad", bg=CARD, fg=ACCENT, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))
        for label, val in TOUCH_OPTIONS:
            ttk.Radiobutton(t_card, text=label, variable=self.cfg_touch_var, value=val, command=lambda v=val: self.engine.set_slot_touchpad(self.selected_slot.get(), v)).pack(anchor="w", pady=2)

        led_card = tk.Frame(page, bg=CARD, padx=16, pady=14, highlightbackground=BORDER, highlightthickness=1)
        led_card.pack(fill="x", pady=(0, 10))
        tk.Label(led_card, text="Cor da Barra de LED", bg=CARD, fg=ACCENT, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))
        pr = tk.Frame(led_card, bg=CARD)
        pr.pack(fill="x")
        for name, hex_c in LED_PRESETS:
            tk.Button(
                pr, text=name, bg=hex_c,
                fg="#081214" if hex_c in ("#F8FAFC", "#FACC15", "#22C55E", "#14E0C8") else "#FFFFFF",
                relief="flat", font=("Segoe UI", 8, "bold"), padx=12, pady=6, cursor="hand2",
                command=lambda c=hex_c: self._set_selected_led(c),
            ).pack(side="left", padx=(0, 6))
        tk.Button(pr, text="Escolher cor RGB...", bg=CARD_INNER, fg=TEXT, relief="flat", padx=12, pady=6, cursor="hand2", command=lambda: self._pick_led_color(self.selected_slot.get())).pack(side="right")

        dz_card = tk.Frame(page, bg=CARD, padx=16, pady=14, highlightbackground=BORDER, highlightthickness=1)
        dz_card.pack(fill="x")
        tk.Label(dz_card, text="Deadzone Radial dos Analógicos e Gatilhos", bg=CARD, fg=ACCENT, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))
        self.dz_left_var = tk.DoubleVar(value=self.engine.left_dz)
        self.dz_right_var = tk.DoubleVar(value=self.engine.right_dz)
        self.dz_trig_var = tk.DoubleVar(value=self.engine.trigger_dz)
        for label, var, hi in (
            ("Analógico Esquerdo", self.dz_left_var, 0.35),
            ("Analógico Direito", self.dz_right_var, 0.35),
            ("Gatilhos L2 / R2", self.dz_trig_var, 0.25),
        ):
            r = tk.Frame(dz_card, bg=CARD)
            r.pack(fill="x", pady=3)
            tk.Label(r, text=label, bg=CARD, fg=TEXT, width=20, anchor="w").pack(side="left")
            ttk.Scale(r, from_=0.0, to=hi, variable=var, command=lambda _v: self.engine.set_deadzones(self.dz_left_var.get(), self.dz_right_var.get(), self.dz_trig_var.get())).pack(side="left", fill="x", expand=True, padx=10)

    # -------------------------------------------------------------- PAGE 4: PROFILES
    def _build_profiles_page(self) -> None:
        page = tk.Frame(self.content, bg=BG)
        self.pages["profiles"] = page
        tk.Label(page, text="Auto Profiles (Troca Automática por Jogo)", bg=BG, fg=TEXT, font=("Segoe UI", 16, "bold")).pack(anchor="w", pady=(0, 12))

        card = tk.Frame(page, bg=CARD, padx=16, pady=14, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True)
        tk.Label(card, text="Jogos em 'ds4' exibem botões PlayStation (△ ○ × □). Jogos em 'xbox360' usam XInput universal.", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(0, 10))
        self.rules_list = tk.Listbox(card, bg=CARD_INNER, fg=TEXT, selectbackground=ACCENT, selectforeground="#061414", borderwidth=0, font=("Consolas", 10))
        self.rules_list.pack(fill="both", expand=True, pady=(0, 10))
        self._refresh_rules_list()

        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x")
        self.exe_entry = tk.Entry(row, bg=CARD_INNER, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 10))
        self.exe_entry.pack(side="left", fill="x", expand=True, padx=(0, 8), ipady=5)
        self.rule_mode_var = tk.StringVar(value="ds4")
        ttk.Combobox(row, textvariable=self.rule_mode_var, values=("ds4", "xbox360"), width=9, state="readonly").pack(side="left", padx=(0, 8))
        tk.Button(row, text="Adicionar", bg=ACCENT, fg="#061414", relief="flat", font=("Segoe UI", 9, "bold"), padx=14, pady=6, cursor="hand2", command=self._add_rule).pack(side="left", padx=(0, 6))
        tk.Button(row, text="Remover", bg=CARD_INNER, fg=TEXT, relief="flat", padx=12, pady=6, cursor="hand2", command=self._remove_rule).pack(side="left")

    # -------------------------------------------------------------- PAGE 5: LOGS
    def _build_logs_page(self) -> None:
        page = tk.Frame(self.content, bg=BG)
        self.pages["logs"] = page
        tk.Label(page, text="Diagnóstico & Log ao Vivo", bg=BG, fg=TEXT, font=("Segoe UI", 16, "bold")).pack(anchor="w", pady=(0, 12))
        card = tk.Frame(page, bg=CARD, padx=14, pady=12, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True)
        self.log_text = tk.Text(card, bg=CARD_INNER, fg=TEXT, font=("Consolas", 9), borderwidth=0, state="disabled", wrap="word")
        self.log_text.pack(fill="both", expand=True)

    # -------------------------------------------------------------- ACTIONS
    def _select_overview_slot(self, slot_id: int) -> None:
        self.selected_slot.set(slot_id)
        self._load_slot_controls(slot_id)
        self._update_overview_slot_tabs()

    def _update_overview_slot_tabs(self) -> None:
        cur = self.selected_slot.get()
        for i, b in enumerate(self._ov_slot_btns):
            if i == cur:
                b.configure(bg=ACCENT_BG, fg=ACCENT)
            else:
                b.configure(bg=CARD, fg=MUTED)

    def _refresh_rules_list(self) -> None:
        self.rules_list.delete(0, tk.END)
        for exe, mode in sorted(self.engine.auto_rules.items()):
            self.rules_list.insert(tk.END, f"{exe:<32} -> {mode.upper()}")

    def _add_rule(self) -> None:
        exe = self.exe_entry.get().strip()
        if not exe:
            return
        if not exe.lower().endswith(".exe"):
            exe += ".exe"
        self.engine.auto_rules[exe] = self.rule_mode_var.get()
        self.engine.save_config()
        self.exe_entry.delete(0, tk.END)
        self._refresh_rules_list()

    def _remove_rule(self) -> None:
        sel = self.rules_list.curselection()
        if not sel:
            return
        exe = self.rules_list.get(sel[0]).split("->")[0].strip()
        self.engine.auto_rules.pop(exe, None)
        self.engine.save_config()
        self._refresh_rules_list()

    def _toggle_service(self) -> None:
        if not self._running:
            self.engine.start()
            self._running = True
            self.toggle_btn.configure(text="Parar Serviço", bg=CARD_INNER, fg=TEXT)
            self.status_pill_var.set("● Serviço: Ativo")
            self.status_badge.configure(bg=ACCENT_BG, fg=ACCENT)
        else:
            self.engine.stop()
            self._running = False
            self.toggle_btn.configure(text="Iniciar Serviço", bg=ACCENT, fg="#051314")
            self.status_pill_var.set("● Serviço: Parado")
            self.status_badge.configure(bg="#261B1D", fg=DANGER)

    def _quick_toggle_mode(self, slot_id: int) -> None:
        cur = self.engine.slots[slot_id].mode
        nxt = "xbox360" if cur == "ds4" else "ds4"
        self.engine.set_slot_mode(slot_id, nxt)
        if self.selected_slot.get() == slot_id:
            self.cfg_mode_var.set(nxt)

    def _load_slot_controls(self, slot_id: int) -> None:
        slot = self.engine.slots[slot_id]
        self.cfg_mode_var.set(slot.mode)
        self.cfg_touch_var.set(slot.touchpad_mode)

    def _set_selected_led(self, hex_color: str) -> None:
        self.engine.set_slot_led(self.selected_slot.get(), hex_color)

    def _pick_led_color(self, slot_id: int) -> None:
        cur = self.engine.slots[slot_id].led_hex
        chosen = colorchooser.askcolor(color=cur, title=f"Cor do LED — Slot {slot_id + 1}")
        if chosen and chosen[1]:
            self.engine.set_slot_led(slot_id, chosen[1].upper())

    def _safe_log(self, msg: str) -> None:
        def append() -> None:
            self.log_var.set(msg)
            self._log_lines.append(msg)
            if len(self._log_lines) > 200:
                self._log_lines = self._log_lines[-200:]
            if hasattr(self, "log_text"):
                self.log_text.configure(state="normal")
                self.log_text.insert(tk.END, msg + "\n")
                self.log_text.see(tk.END)
                self.log_text.configure(state="disabled")
        self.root.after(0, append)

    # -------------------------------------------------------------- LIVE REFRESH (30 FPS)
    def _refresh_loop(self) -> None:
        connected_count = sum(1 for s in self.engine.slots.values() if s.connected)
        self.count_var.set(f"{connected_count}/4 conectados")
        sel = self.selected_slot.get()
        slot = self.engine.slots[sel]

        if slot.diag_text:
            self.diag_var.set(slot.diag_text)

        if self._active_page == "overview":
            self._update_overview(slot)
        elif self._active_page == "slots":
            self._update_slots_page()

        self.root.after(45, self._refresh_loop)

    def _update_overview(self, slot: SlotInfo) -> None:
        if slot.connected:
            self.ov_device_var.set(f"Slot {slot.slot_id + 1} — {slot.device_name} ({slot.connection})")
        else:
            self.ov_device_var.set(f"Slot {slot.slot_id + 1} — Aguardando controle...")

        self.ov_src_lbl.configure(
            text="Entrada: Steam Link (XInput)" if self.engine.input_source == "xinput_bridge" else "Entrada: HID Direto"
        )
        self.ov_mode_pill.configure(text=f"Saída: {slot.mode.upper()}")

        if slot.mode == "ds4":
            self.b_out_title.configure(text="DualShock 4 Virtual")
            self.b_out_sub.configure(text="Via ViGEmBus • Botões △ ○ × □ nativos")
        else:
            self.b_out_title.configure(text="Xbox 360 / XInput Virtual")
            self.b_out_sub.configure(text="Via ViGEmBus • Compatibilidade universal")

        batt_str = f"{slot.battery_pct}%{' ⚡' if slot.charging else ''}" if slot.battery_pct >= 0 else "--%"
        self.b_batt_lbl.configure(text=batt_str)
        self.ds4_canvas.itemconfig(self._ds4_batt_txt, text=batt_str)
        self.ds4_canvas.itemconfig(self._ds4_led_bar, fill=slot.led_hex)

        st = slot.last_state
        pressed = st.buttons if st else set()
        for key, item in self._btn_items.items():
            if key in pressed:
                self.ds4_canvas.itemconfig(item, fill=ACCENT, outline="#FFFFFF")
            else:
                base_fill = "#111824" if key in ("touchpad", "l3", "r3") else ("#131B28" if key in ("triangle", "circle", "cross", "square", "ps") else "#263345")
                if key in ("l1", "r1"):
                    base_fill = "#1E293B"
                self.ds4_canvas.itemconfig(item, fill=base_fill, outline="#3D4F68")

        lx, ly = (st.lx, st.ly) if st else (0.0, 0.0)
        rx, ry = (st.rx, st.ry) if st else (0.0, 0.0)
        l2, r2 = (st.l2, st.r2) if st else (0.0, 0.0)

        # Update analog stick dots on DS4 visualizer
        sr = self._stick_r * 0.65
        dot_r = 12 * self._ds4_scale
        lcx, lcy = self._lstick_center
        rcx, rcy = self._rstick_center
        self.ds4_canvas.coords(self._lstick_dot, lcx + lx * sr - dot_r, lcy + ly * sr - dot_r, lcx + lx * sr + dot_r, lcy + ly * sr + dot_r)
        self.ds4_canvas.coords(self._rstick_dot, rcx + rx * sr - dot_r, rcy + ry * sr - dot_r, rcx + rx * sr + dot_r, rcy + ry * sr + dot_r)

        # Update L2 / R2 bars above DS4
        (ax0, ay0), (ax1, ay1) = self._ds4_l2_coords
        self.ds4_canvas.coords(self._ds4_l2_fill, ax0, ay0, ax0 + (ax1 - ax0) * l2, ay1)
        (bx0, by0), (bx1, by1) = self._ds4_r2_coords
        self.ds4_canvas.coords(self._ds4_r2_fill, bx0, by0, bx0 + (bx1 - bx0) * r2, by1)

        # Touchpad dot
        if st and st.touch_active:
            (tx0, ty0), (tx1, ty1) = self._ds4_tp_bounds
            nx = max(0.0, min(1.0, st.touch_x / 1920.0))
            ny = max(0.0, min(1.0, st.touch_y / 942.0))
            px = tx0 + nx * (tx1 - tx0)
            py = ty0 + ny * (ty1 - ty0)
            self.ds4_canvas.coords(self._ds4_touch_dot, px - 5, py - 5, px + 5, py + 5)
        else:
            self.ds4_canvas.coords(self._ds4_touch_dot, 0, 0, 0, 0)

        # Right card trigger bars
        bw = max(self.l2_bar.winfo_width(), 120)
        self.l2_bar.coords(self.l2_fill, 0, 0, int(bw * l2), 7)
        self.r2_bar.coords(self.r2_fill, 0, 0, int(bw * r2), 7)
        self.l2_txt.set(f"L2: {int(l2 * 100)}%")
        self.r2_txt.set(f"R2: {int(r2 * 100)}%")
        self.ov_touch_var.set(f"Touchpad: {slot.touch_text} ({slot.touchpad_mode})")

        # Sparkline telemetry
        self._hz_history.append(slot.rate_hz)
        self.tel_hz_var.set(f"{int(slot.rate_hz)} Hz" if slot.connected else "-- Hz")
        self.tel_ms_var.set(f"{slot.interval_ms:.1f} ms" if slot.connected and slot.interval_ms > 0 else "-- ms")
        sc = self.spark_canvas
        sc.delete("all")
        vals = list(self._hz_history)
        mx = max(max(vals), 60.0)
        sw, sh = 165, 58
        pts = []
        for idx, v in enumerate(vals):
            x = (idx / max(1, len(vals) - 1)) * (sw - 4) + 2
            y = sh - 6 - (v / mx) * (sh - 14)
            pts.extend([x, y])
        if len(pts) >= 4:
            sc.create_line(*pts, fill=ACCENT, width=2, smooth=True)

        # Deadzone radar gauges
        rc = self.radar_canvas
        rc.delete("all")
        rw = max(rc.winfo_width(), 240)
        rh = 112
        rad = 38
        for idx, (sx, sy, dz, lbl) in enumerate((
            (lx, ly, self.engine.left_dz, "L"),
            (rx, ry, self.engine.right_dz, "R"),
        )):
            gx = rw * (0.27 if idx == 0 else 0.73)
            gy = rh * 0.52
            rc.create_oval(gx - rad, gy - rad, gx + rad, gy + rad, outline=BORDER, width=1.5)
            dz_r = max(2, rad * dz)
            rc.create_oval(gx - dz_r, gy - dz_r, gx + dz_r, gy + dz_r, outline=WARN, dash=(2, 2))
            rc.create_line(gx - rad, gy, gx + rad, gy, fill="#223247")
            rc.create_line(gx, gy - rad, gx, gy + rad, fill="#223247")
            px, py = gx + sx * rad, gy + sy * rad
            rc.create_oval(px - 4, py - 4, px + 4, py + 4, fill=ACCENT, outline="")
            rc.create_text(gx, gy - rad - 9, text=lbl, fill=MUTED, font=("Segoe UI", 8, "bold"))

    def _update_slots_page(self) -> None:
        for i, slot in self.engine.slots.items():
            w = self.slot_widgets[i]
            if slot.connected:
                w["name"].configure(text=slot.device_name, fg=TEXT)
            else:
                w["name"].configure(text="Vazio", fg=MUTED)
            w["conn"].configure(text=f"Conexao: {slot.connection}  |  Modo: {slot.mode.upper()}  |  Touch: {slot.touchpad_mode}")
            w["led_dot"].itemconfig(w["led_oval"], fill=slot.led_hex)

            bar_w = max(w["batt_bar"].winfo_width(), 120)
            if slot.battery_pct >= 0:
                fill_w = int((slot.battery_pct / 100.0) * bar_w)
                fill_c = DANGER if slot.battery_pct <= 20 else (WARN if slot.battery_pct <= 45 else ACCENT)
                w["batt_bar"].coords(w["batt_fill"], 0, 0, fill_w, 8)
                w["batt_bar"].itemconfig(w["batt_fill"], fill=fill_c)
                w["batt_lbl"].configure(text=f"Bateria: {slot.battery_pct}%{' ⚡' if slot.charging else ''}")
            else:
                w["batt_bar"].coords(w["batt_fill"], 0, 0, 0, 8)
                w["batt_lbl"].configure(text="Bateria: --")

            w["btn"].configure(text=f"Botoes: {slot.buttons_text}")
            w["touch"].configure(text=f"Touchpad: {slot.touch_text}")

    def _check_vigembus_prompt(self) -> None:
        if is_vigembus_installed():
            return
        resp = messagebox.askyesno(
            "Driver ViGEmBus necessario",
            "O driver ViGEmBus (necessario para criar controles virtuais de PS4 e Xbox) "
            "nao foi encontrado neste PC.\n\n"
            "Deseja baixar e abrir o instalador oficial da Nefarius agora?",
            parent=self.root,
        )
        if not resp:
            self._safe_log("ViGEmBus ausente: instale o driver para ativar a emulacao virtual.")
            return

        self._safe_log("Baixando instalador oficial do ViGEmBus...")

        def _worker() -> None:
            _ok, msg = download_and_launch_vigembus()
            self._safe_log(msg)

        threading.Thread(target=_worker, daemon=True).start()

    def _setup_tray_icon(self) -> None:
        if pystray is None or Image is None:
            return
        png_path = self._assets_dir / "icon.png"
        try:
            if png_path.exists():
                img = Image.open(png_path).convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
            else:
                img = Image.new("RGBA", (64, 64), (20, 224, 200, 255))

            menu = pystray.Menu(
                pystray.MenuItem("Abrir PS4 Map", lambda _i, _m: self.root.after(0, self._restore_window), default=True),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Slot 1: Modo DS4 (PlayStation)", lambda _i, _m: self.root.after(0, lambda: self.engine.set_slot_mode(0, "ds4"))),
                pystray.MenuItem("Slot 1: Modo Xbox 360", lambda _i, _m: self.root.after(0, lambda: self.engine.set_slot_mode(0, "xbox360"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Iniciar / Parar Servico", lambda _i, _m: self.root.after(0, self._toggle_service)),
                pystray.MenuItem("Sair", lambda _i, _m: self.root.after(0, self._quit_app)),
            )
            self._tray_icon = pystray.Icon("PS4Map", img, "PS4 Map para Windows", menu)
            threading.Thread(target=self._tray_icon.run, daemon=True).start()
            self._tray_enabled = True
        except Exception:
            self._tray_enabled = False

    def _on_window_close_button(self) -> None:
        """Ao clicar no X, minimiza para a bandeja do sistema (como Steam/WhatsApp)."""
        if self._tray_enabled and not self._quitting:
            self.root.withdraw()
            self._safe_log("PS4 Map rodando em segundo plano (bandeja do sistema).")
        else:
            self._quit_app()

    def _restore_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _quit_app(self) -> None:
        self._quitting = True
        try:
            if self._tray_icon is not None:
                self._tray_icon.stop()
        except Exception:
            pass
        self.engine.stop()
        self.root.destroy()

    def _on_close(self) -> None:
        self.engine.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
