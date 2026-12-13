"""Rust Tattoo Drawer — translucent overlay, auto color palette, and rotation painter."""

from __future__ import annotations

import os
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable

import win_input

# Must be called before creating any Tk windows so overlay & SendInput coordinates match 1:1.
win_input.enable_dpi_awareness()

import palette  # noqa: E402
import vectorizer  # noqa: E402

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")

ROTATION_METHODS: list[tuple[str, str]] = [
    ("ПКМ + перетаскивание", "rmb_drag"),
    ("СКМ + перетаскивание", "mmb_drag"),
    ("Клавиши A / D", "keys_ad"),
    ("Клавиши Q / E", "keys_qe"),
]
LABEL_TO_METHOD = {label: code for label, code in ROTATION_METHODS}
METHOD_TO_LABEL = {code: label for label, code in ROTATION_METHODS}


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = rgb
    return f"#{max(0, min(255, int(r))):02x}{max(0, min(255, int(g))):02x}{max(0, min(255, int(b))):02x}"


class BaseOverlayWindow:
    """Shared drag & bottom-right resize behavior for topmost borderless overlays."""

    MIN_WIDTH = 120
    MIN_HEIGHT = 100
    HEADER_H = 26

    def __init__(
        self,
        master: tk.Tk,
        title: str,
        header_text: str,
        geometry: str,
        alpha: float,
        accent_color: str,
    ) -> None:
        self.master = master
        self.top = tk.Toplevel(master)
        self.top.title(title)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        self.top.attributes("-alpha", alpha)
        self.top.geometry(geometry)
        self.top.configure(bg="#111827")

        self._drag_x = 0
        self._drag_y = 0
        self._resize_start_x = 0
        self._resize_start_y = 0
        self._resize_start_w = 0
        self._resize_start_h = 0
        self._on_geometry_change: Callable[[], None] | None = None

        self.header = tk.Frame(self.top, bg="#0f172a", height=self.HEADER_H, cursor="fleur")
        self.header.pack(fill=tk.X, side=tk.TOP)
        self.header.pack_propagate(False)

        self.header_label = tk.Label(
            self.header,
            text=header_text,
            bg="#0f172a",
            fg=accent_color,
            font=("Segoe UI", 8, "bold"),
            cursor="fleur",
        )
        self.header_label.pack(side=tk.LEFT, padx=8, pady=3)

        self.close_btn = tk.Label(
            self.header,
            text="✕",
            bg="#0f172a",
            fg="#f87171",
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            padx=6,
        )
        self.close_btn.pack(side=tk.RIGHT)
        self.close_btn.bind("<Button-1>", lambda _e: self.hide())

        self.canvas = tk.Canvas(
            self.top,
            bg="#ffffff",
            highlightthickness=0,
            bd=0,
            cursor="fleur",
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.grip = tk.Label(
            self.canvas,
            text="◢",
            bg="#0f172a",
            fg=accent_color,
            font=("Segoe UI", 10, "bold"),
            cursor="size_nw_se",
            padx=2,
            pady=0,
        )
        self.grip.place(relx=1.0, rely=1.0, anchor="se")

        for widget in (self.header, self.header_label, self.canvas):
            widget.bind("<ButtonPress-1>", self._start_move)
            widget.bind("<B1-Motion>", self._on_move)

        self.grip.bind("<ButtonPress-1>", self._start_resize)
        self.grip.bind("<B1-Motion>", self._on_resize)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

    def set_geometry_callback(self, cb: Callable[[], None]) -> None:
        self._on_geometry_change = cb

    def set_alpha(self, alpha: float) -> None:
        self.top.attributes("-alpha", max(0.1, min(0.95, float(alpha))))

    def is_visible(self) -> bool:
        return self.top.state() != "withdrawn"

    def show(self) -> None:
        self.top.deiconify()
        self.top.attributes("-topmost", True)
        self.top.update_idletasks()
        self.redraw()

    def hide(self) -> None:
        self.top.withdraw()

    def toggle(self) -> bool:
        if self.is_visible():
            self.hide()
            return False
        self.show()
        return True

    def get_inner_rect(self) -> tuple[int, int, int, int]:
        """Return physical screen coordinates (x, y, w, h) of the inner canvas."""
        self.top.update_idletasks()
        x = self.canvas.winfo_rootx()
        y = self.canvas.winfo_rooty()
        w = max(10, self.canvas.winfo_width())
        h = max(10, self.canvas.winfo_height())
        return x, y, w, h

    def redraw(self) -> None:
        raise NotImplementedError

    def _start_move(self, event: tk.Event) -> None:
        self._drag_x = event.x_root - self.top.winfo_x()
        self._drag_y = event.y_root - self.top.winfo_y()

    def _on_move(self, event: tk.Event) -> None:
        nx = event.x_root - self._drag_x
        ny = event.y_root - self._drag_y
        self.top.geometry(f"+{nx}+{ny}")

    def _start_resize(self, event: tk.Event) -> None:
        self._resize_start_x = event.x_root
        self._resize_start_y = event.y_root
        self._resize_start_w = self.top.winfo_width()
        self._resize_start_h = self.top.winfo_height()

    def _on_resize(self, event: tk.Event) -> None:
        dw = event.x_root - self._resize_start_x
        dh = event.y_root - self._resize_start_y
        nw = max(self.MIN_WIDTH, self._resize_start_w + dw)
        nh = max(self.MIN_HEIGHT, self._resize_start_h + dh)
        self.top.geometry(f"{nw}x{nh}")

    def _on_canvas_configure(self, _event: tk.Event) -> None:
        self.redraw()
        if self._on_geometry_change is not None:
            self._on_geometry_change()


class OverlayWindow(BaseOverlayWindow):
    """Translucent overlay for positioning & sizing the tattoo (with optional slice lines)."""

    MIN_WIDTH = 140
    MIN_HEIGHT = 140

    def __init__(self, master: tk.Tk, alpha: float = 0.45) -> None:
        self._layers: list[vectorizer.ColorLayer] = []
        self._img_w = 1
        self._img_h = 1
        self._keep_aspect = True
        self._slices = 1
        super().__init__(
            master=master,
            title="Рамка тату",
            header_text="Перетащите рамку на тело • Угол — размер • F6 — Старт",
            geometry="360x386+220+180",
            alpha=alpha,
            accent_color="#38bdf8",
        )

    def get_draw_rect(self) -> tuple[int, int, int, int]:
        return self.get_inner_rect()

    def set_layers(
        self,
        layers: list[vectorizer.ColorLayer],
        img_w: int,
        img_h: int,
        keep_aspect: bool,
        slices: int = 1,
    ) -> None:
        self._layers = layers
        self._img_w = max(1, img_w)
        self._img_h = max(1, img_h)
        self._keep_aspect = keep_aspect
        self._slices = max(1, int(slices))
        self.redraw()

    def redraw(self) -> None:
        self.canvas.delete("all")
        w = max(10, self.canvas.winfo_width())
        h = max(10, self.canvas.winfo_height())

        self.canvas.create_rectangle(1, 1, w - 2, h - 2, outline="#06b6d4", width=2)
        self.canvas.create_rectangle(3, 3, w - 4, h - 4, outline="#ef4444", width=1, dash=(6, 4))

        if not self._layers:
            self.canvas.create_text(
                w / 2,
                h / 2,
                text="Выберите картинку\nв окне управления",
                fill="#334155",
                font=("Segoe UI", 11, "bold"),
                justify=tk.CENTER,
            )
            return

        fitted_layers = vectorizer.fit_color_layers_to_box(
            self._layers,
            img_w=self._img_w,
            img_h=self._img_h,
            box_w=w,
            box_h=h,
            keep_aspect=self._keep_aspect,
        )
        for layer in fitted_layers:
            hex_col = _rgb_to_hex(layer.rgb)
            for stroke in layer.strokes:
                if len(stroke) < 2:
                    continue
                flat: list[float] = []
                for nx, ny in stroke:
                    flat.append(nx * w)
                    flat.append(ny * h)
                self.canvas.create_line(
                    *flat,
                    fill=hex_col,
                    width=1.6,
                    capstyle=tk.ROUND,
                    joinstyle=tk.ROUND,
                )

        if self._slices > 1:
            for k in range(1, self._slices):
                vx = (k / float(self._slices)) * w
                self.canvas.create_line(vx, 4, vx, h - 4, fill="#f97316", width=1.5, dash=(5, 4))


class PaletteOverlayWindow(BaseOverlayWindow):
    """Translucent grid overlay aligned over Rust's in-game color swatches."""

    MIN_WIDTH = 100
    MIN_HEIGHT = 60

    def __init__(
        self,
        master: tk.Tk,
        rect: tuple[int, int, int, int],
        cols: int = 8,
        rows: int = 4,
    ) -> None:
        self._cols = max(1, int(cols))
        self._rows = max(1, int(rows))
        rx, ry, rw, rh = rect
        win_y = max(0, ry - self.HEADER_H)
        geom = f"{max(self.MIN_WIDTH, rw)}x{max(self.MIN_HEIGHT, rh + self.HEADER_H)}+{rx}+{win_y}"
        super().__init__(
            master=master,
            title="Сетка палитры",
            header_text="Наведите сетку на палитру цветов в Rust • Угол — размер",
            geometry=geom,
            alpha=0.55,
            accent_color="#fb923c",
        )
        self.hide()

    def set_grid(self, cols: int, rows: int) -> None:
        self._cols = max(1, int(cols))
        self._rows = max(1, int(rows))
        self.redraw()

    def get_grid_rect(self) -> tuple[int, int, int, int]:
        return self.get_inner_rect()

    def redraw(self) -> None:
        self.canvas.delete("all")
        w = max(10, self.canvas.winfo_width())
        h = max(10, self.canvas.winfo_height())

        self.canvas.create_rectangle(1, 1, w - 2, h - 2, outline="#f97316", width=2)

        for c in range(1, self._cols):
            x = (c / float(self._cols)) * w
            self.canvas.create_line(x, 0, x, h, fill="#06b6d4", width=1)
        for r in range(1, self._rows):
            y = (r / float(self._rows)) * h
            self.canvas.create_line(0, y, w, y, fill="#06b6d4", width=1)

        # Center crosshairs for precise swatch alignment
        for r in range(self._rows):
            cy = ((r + 0.5) / float(self._rows)) * h
            for c in range(self._cols):
                cx = ((c + 0.5) / float(self._cols)) * w
                self.canvas.create_line(cx - 4, cy, cx + 4, cy, fill="#dc2626", width=1.4)
                self.canvas.create_line(cx, cy - 4, cx, cy + 4, fill="#dc2626", width=1.4)


class TattooDrawerApp:
    """Main Tkinter control window for Rust Tattoo Drawer."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Rust Tattoo Drawer — Авто-рисовальщик тату")
        self.root.geometry("840x650")
        self.root.minsize(780, 600)

        self.config = palette.load_config(CONFIG_PATH)

        self.image_path: str | None = None
        self.img_w = 1
        self.img_h = 1
        self.layers: list[vectorizer.ColorLayer] = []

        self._update_job: str | None = None
        self._is_drawing = False
        self._is_rotating = False
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._f6_was_down = False
        self._f7_was_down = False
        self._f9_was_down = False
        self._f10_was_down = False
        self._overlay_was_visible = True
        self._last_mode = "sketch"

        # Sketch / Mode vars
        self.mode_var = tk.StringVar(value="sketch")
        self.threshold_var = tk.IntVar(value=150)
        self.simplify_var = tk.DoubleVar(value=1.2)
        self.hatch_var = tk.IntVar(value=4)
        self.max_colors_var = tk.IntVar(value=8)
        self.delay_var = tk.IntVar(value=4)
        self.alpha_var = tk.DoubleVar(value=0.45)
        self.keep_aspect_var = tk.BooleanVar(value=True)
        self.ignore_white_var = tk.BooleanVar(value=True)
        self.color_hatch_var = tk.BooleanVar(value=True)

        # Palette vars
        self.pal_cols_var = tk.IntVar(value=self.config.palette_cols)
        self.pal_rows_var = tk.IntVar(value=self.config.palette_rows)
        self.pal_status_var = tk.StringVar(value=self._format_palette_status())

        # Rotation vars
        rot = self.config.rotation
        self.rot_enabled_var = tk.BooleanVar(value=rot.enabled)
        self.rot_slices_var = tk.IntVar(value=rot.slices)
        self.rot_method_var = tk.StringVar(value=METHOD_TO_LABEL.get(rot.method, ROTATION_METHODS[0][0]))
        self.rot_dir_var = tk.IntVar(value=rot.direction)
        self.rot_amount_var = tk.IntVar(value=rot.amount)
        self.rot_settle_var = tk.IntVar(value=rot.settle_ms)

        self.status_var = tk.StringVar(value="Выберите картинку с татуировкой (PNG, JPG, WEBP).")
        self.stats_var = tk.StringVar(value="Цветов: 0 | Штрихов: 0 | Время: ~0 сек")

        self.overlay = OverlayWindow(self.root, alpha=self.alpha_var.get())
        self.overlay.set_geometry_callback(self._refresh_stats)

        self.palette_overlay = PaletteOverlayWindow(
            self.root,
            rect=self.config.palette_rect,
            cols=self.config.palette_cols,
            rows=self.config.palette_rows,
        )

        self._build_ui()
        self._draw_palette_swatches()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll_hotkeys()

    def _format_palette_status(self) -> str:
        n = len(self.config.palette_colors)
        if n == 0:
            return "Палитра не откалибрована"
        return f"Откалибровано цветов: {n}"

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill=tk.BOTH, expand=True)

        # Top row: file picker + file name
        top_bar = ttk.Frame(main)
        top_bar.pack(fill=tk.X, pady=(0, 10))

        self.pick_btn = ttk.Button(top_bar, text="Выбрать картинку...", command=self._choose_file)
        self.pick_btn.pack(side=tk.LEFT)

        self.file_label = ttk.Label(top_bar, text="Файл не выбран", foreground="#64748b")
        self.file_label.pack(side=tk.LEFT, padx=(10, 0), fill=tk.X, expand=True)

        # Middle split: left preview, right tabbed controls
        body = ttk.Frame(main)
        body.pack(fill=tk.BOTH, expand=True)

        left = ttk.LabelFrame(body, text="Предпросмотр штрихов", padding=8)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))

        self.preview_canvas = tk.Canvas(left, bg="#ffffff", highlightthickness=1, highlightbackground="#cbd5e1")
        self.preview_canvas.pack(fill=tk.BOTH, expand=True)
        self.preview_canvas.bind("<Configure>", lambda _e: self._draw_preview())

        ttk.Label(left, textvariable=self.stats_var, font=("Segoe UI", 9)).pack(anchor=tk.W, pady=(6, 0))

        right = ttk.Frame(body, width=355)
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)

        self.notebook = ttk.Notebook(right)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self._build_sketch_tab()
        self._build_palette_tab()
        self._build_rotation_tab()

        # Shared action buttons below tabs
        actions = ttk.Frame(right)
        actions.pack(fill=tk.X, pady=(8, 0))

        self.overlay_btn = ttk.Button(
            actions,
            text="Показать / скрыть рамку наложения",
            command=self._toggle_overlay,
        )
        self.overlay_btn.pack(fill=tk.X, pady=(0, 6))

        btn_row = ttk.Frame(actions)
        btn_row.pack(fill=tk.X)

        self.start_btn = ttk.Button(
            btn_row,
            text="Старт (F6)",
            command=lambda: self.start_drawing(countdown_sec=1.5),
        )
        self.start_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))

        self.pause_btn = ttk.Button(
            btn_row,
            text="Пауза (F7)",
            command=self.toggle_pause,
            state=tk.DISABLED,
        )
        self.pause_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))

        self.stop_btn = ttk.Button(
            btn_row,
            text="Стоп (ESC / F8)",
            command=self.stop_drawing,
            state=tk.DISABLED,
        )
        self.stop_btn.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Bottom tip & status
        tip = ttk.Label(
            main,
            text=(
                "Совет: в Rust включите режим окна «Без рамки» (Borderless) и выберите тонкую кисть. "
                "F6 — старт, F7 — пауза, ESC/F8 — стоп, F9/F10 — ручной поворот игрока."
            ),
            foreground="#475569",
            wraplength=780,
            font=("Segoe UI", 8),
        )
        tip.pack(fill=tk.X, pady=(8, 4))

        status_bar = ttk.Label(
            main,
            textvariable=self.status_var,
            relief=tk.SUNKEN,
            anchor=tk.W,
            padding=(6, 4),
        )
        status_bar.pack(fill=tk.X)

    def _build_sketch_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text="Эскиз")

        mode_frame = ttk.LabelFrame(tab, text="Режим обработки", padding=6)
        mode_frame.pack(fill=tk.X, pady=(0, 6))

        modes = [
            ("Ч/Б эскиз (контуры тёмного)", "sketch"),
            ("Контуры (для любых картинок/фото)", "edges"),
            ("Заливка штриховкой (плотные тату/текст)", "hatch"),
            ("Цветная тату (авто-выбор цветов)", "color"),
        ]
        for label, value in modes:
            ttk.Radiobutton(
                mode_frame,
                text=label,
                variable=self.mode_var,
                value=value,
                command=self._on_mode_changed,
            ).pack(anchor=tk.W, pady=1)

        params = ttk.LabelFrame(tab, text="Параметры", padding=6)
        params.pack(fill=tk.X)

        self.threshold_scale = self._add_slider(
            params,
            "Порог / белый фон:",
            self.threshold_var,
            30,
            245,
            is_float=False,
            cmd=self._schedule_revectorize,
        )
        self._add_slider(
            params,
            "Упрощение линий (px):",
            self.simplify_var,
            0.5,
            4.0,
            is_float=True,
            cmd=self._schedule_revectorize,
        )
        self._add_slider(
            params,
            "Шаг штриховки (px):",
            self.hatch_var,
            2,
            10,
            is_float=False,
            cmd=self._schedule_revectorize,
        )
        self._add_slider(
            params,
            "Макс. цветов (цветной режим):",
            self.max_colors_var,
            2,
            16,
            is_float=False,
            cmd=self._schedule_revectorize,
        )
        self._add_slider(
            params,
            "Задержка шага (мс):",
            self.delay_var,
            1,
            15,
            is_float=False,
            cmd=self._refresh_stats,
        )
        self._add_slider(
            params,
            "Прозрачность рамки:",
            self.alpha_var,
            0.15,
            0.85,
            is_float=True,
            cmd=lambda: self.overlay.set_alpha(self.alpha_var.get()),
        )

        ttk.Checkbutton(
            params,
            text="Сохранять пропорции внутри рамки",
            variable=self.keep_aspect_var,
            command=self._sync_overlay_and_preview,
        ).pack(anchor=tk.W, pady=(4, 0))

        ttk.Checkbutton(
            params,
            text="Игнорировать белый фон (цветной режим)",
            variable=self.ignore_white_var,
            command=self._schedule_revectorize,
        ).pack(anchor=tk.W, pady=(2, 0))

        ttk.Checkbutton(
            params,
            text="Штриховка в цветном режиме",
            variable=self.color_hatch_var,
            command=self._schedule_revectorize,
        ).pack(anchor=tk.W, pady=(2, 0))

    def _build_palette_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text="Палитра")

        ttk.Label(
            tab,
            text=(
                "1. Откройте палитру чернил в Rust.\n"
                "2. Покажите сетку и наведите её точно на ячейки цветов.\n"
                "3. Нажмите «Считать цвета с экрана» — они сохранятся."
            ),
            foreground="#334155",
            font=("Segoe UI", 8),
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 8))

        grid_row = ttk.Frame(tab)
        grid_row.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(grid_row, text="Колонки:").pack(side=tk.LEFT)
        cols_sb = ttk.Spinbox(
            grid_row,
            from_=1,
            to=16,
            width=4,
            textvariable=self.pal_cols_var,
            command=self._on_palette_grid_changed,
        )
        cols_sb.pack(side=tk.LEFT, padx=(4, 12))
        cols_sb.bind("<Return>", lambda _e: self._on_palette_grid_changed())

        ttk.Label(grid_row, text="Строки:").pack(side=tk.LEFT)
        rows_sb = ttk.Spinbox(
            grid_row,
            from_=1,
            to=16,
            width=4,
            textvariable=self.pal_rows_var,
            command=self._on_palette_grid_changed,
        )
        rows_sb.pack(side=tk.LEFT, padx=(4, 0))
        rows_sb.bind("<Return>", lambda _e: self._on_palette_grid_changed())

        self.pal_grid_btn = ttk.Button(
            tab,
            text="Показать / скрыть сетку палитры",
            command=self._toggle_palette_overlay,
        )
        self.pal_grid_btn.pack(fill=tk.X, pady=(0, 6))

        self.sample_btn = ttk.Button(
            tab,
            text="Считать цвета с экрана",
            command=self._sample_palette_start,
        )
        self.sample_btn.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(tab, textvariable=self.pal_status_var, font=("Segoe UI", 9, "bold")).pack(
            anchor=tk.W, pady=(0, 4)
        )

        self.swatch_canvas = tk.Canvas(
            tab,
            height=190,
            bg="#f8fafc",
            highlightthickness=1,
            highlightbackground="#cbd5e1",
        )
        self.swatch_canvas.pack(fill=tk.BOTH, expand=True)
        self.swatch_canvas.bind("<Configure>", lambda _e: self._draw_palette_swatches())

    def _build_rotation_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text="Поворот")

        ttk.Checkbutton(
            tab,
            text="Авто-поворот игрока (обёртка по частям)",
            variable=self.rot_enabled_var,
            command=self._on_rotation_toggle,
        ).pack(anchor=tk.W, pady=(0, 8))

        sec_row = ttk.Frame(tab)
        sec_row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(sec_row, text="Секций поворота (1–5):").pack(side=tk.LEFT)
        sec_sb = ttk.Spinbox(
            sec_row,
            from_=1,
            to=5,
            width=4,
            textvariable=self.rot_slices_var,
            command=self._on_rotation_changed,
        )
        sec_sb.pack(side=tk.RIGHT)
        sec_sb.bind("<Return>", lambda _e: self._on_rotation_changed())

        ttk.Label(tab, text="Способ поворота:").pack(anchor=tk.W)
        method_cb = ttk.Combobox(
            tab,
            textvariable=self.rot_method_var,
            values=[label for label, _ in ROTATION_METHODS],
            state="readonly",
        )
        method_cb.pack(fill=tk.X, pady=(2, 8))
        method_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_rotation_changed())

        dir_row = ttk.Frame(tab)
        dir_row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(dir_row, text="Направление:").pack(side=tk.LEFT)
        ttk.Radiobutton(
            dir_row,
            text="Влево ←",
            variable=self.rot_dir_var,
            value=-1,
            command=self._on_rotation_changed,
        ).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Radiobutton(
            dir_row,
            text="Вправо →",
            variable=self.rot_dir_var,
            value=1,
            command=self._on_rotation_changed,
        ).pack(side=tk.RIGHT)

        self._add_slider(
            tab,
            "Шаг поворота (px для мыши / мс для клавиш):",
            self.rot_amount_var,
            20,
            600,
            is_float=False,
            cmd=self._on_rotation_changed,
        )
        self._add_slider(
            tab,
            "Пауза после поворота (мс):",
            self.rot_settle_var,
            100,
            1000,
            is_float=False,
            cmd=self._on_rotation_changed,
        )

        test_frame = ttk.LabelFrame(tab, text="Проверка / ручной поворот", padding=6)
        test_frame.pack(fill=tk.X, pady=(8, 0))

        row = ttk.Frame(test_frame)
        row.pack(fill=tk.X)
        ttk.Button(
            row,
            text="◀ Тест влево (F9)",
            command=lambda: self._trigger_manual_rotate(-1, delay_sec=1.2),
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        ttk.Button(
            row,
            text="Тест вправо (F10) ▶",
            command=lambda: self._trigger_manual_rotate(1, delay_sec=1.2),
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        ttk.Label(
            test_frame,
            text="При нажатии кнопки есть 1.2 сек на переключение в Rust. Горячие клавиши F9 / F10 работают сразу из игры.",
            foreground="#475569",
            wraplength=310,
            font=("Segoe UI", 8),
        ).pack(anchor=tk.W, pady=(4, 0))

    def _add_slider(
        self,
        parent: ttk.Frame | ttk.LabelFrame,
        title: str,
        var: tk.Variable,
        from_: float,
        to: float,
        is_float: bool,
        cmd: Callable[[], None],
    ) -> tuple[ttk.Scale, Callable[[], None]]:
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(row, text=title, font=("Segoe UI", 8)).pack(side=tk.LEFT)
        val_lbl = ttk.Label(row, text="", font=("Segoe UI", 8, "bold"))
        val_lbl.pack(side=tk.RIGHT)

        def _update_label() -> None:
            v = var.get()
            val_lbl.config(text=f"{v:.2f}" if is_float else f"{int(round(v))}")

        def _on_slide(raw: str) -> None:
            val = float(raw)
            if is_float:
                var.set(round(val, 2))
            else:
                var.set(int(round(val)))
            _update_label()
            cmd()

        _update_label()
        scale = ttk.Scale(parent, from_=from_, to=to, orient=tk.HORIZONTAL, command=_on_slide)
        scale.set(var.get())
        scale.pack(fill=tk.X, pady=(0, 2))
        return scale, _update_label

    def _on_mode_changed(self) -> None:
        new_mode = self.mode_var.get()
        if new_mode == "color" and self._last_mode != "color":
            if self.threshold_var.get() == 150:
                self.threshold_var.set(235)
                scale, refresh_lbl = self.threshold_scale
                scale.set(235)
                refresh_lbl()
            if not self.config.palette_colors:
                self.status_var.set("Для цветного режима откалибруйте цвета на вкладке «Палитра»!")
        elif new_mode != "color" and self._last_mode == "color":
            if self.threshold_var.get() == 235:
                self.threshold_var.set(150)
                scale, refresh_lbl = self.threshold_scale
                scale.set(150)
                refresh_lbl()
        self._last_mode = new_mode
        self._schedule_revectorize()

    def _on_palette_grid_changed(self) -> None:
        try:
            cols = max(1, min(16, int(self.pal_cols_var.get())))
            rows = max(1, min(16, int(self.pal_rows_var.get())))
        except Exception:
            return
        self.pal_cols_var.set(cols)
        self.pal_rows_var.set(rows)
        self.palette_overlay.set_grid(cols, rows)

    def _toggle_palette_overlay(self) -> None:
        self._on_palette_grid_changed()
        visible = self.palette_overlay.toggle()
        self.status_var.set(
            "Сетка палитры показана — наведите её на цвета в Rust."
            if visible
            else "Сетка палитры скрыта."
        )

    def _sample_palette_start(self) -> None:
        self._on_palette_grid_changed()
        if not self.palette_overlay.is_visible():
            self.palette_overlay.show()
        rect = self.palette_overlay.get_grid_rect()
        cols = self.pal_cols_var.get()
        rows = self.pal_rows_var.get()

        # Hide overlays briefly so screen capture reads Rust's actual ink colors underneath
        self._pal_was_vis = self.palette_overlay.is_visible()
        self._main_was_vis = self.overlay.is_visible()
        self.palette_overlay.hide()
        self.overlay.hide()
        self.root.update_idletasks()
        self.root.after(180, self._sample_palette_finish, rect, cols, rows)

    def _sample_palette_finish(
        self,
        rect: tuple[int, int, int, int],
        cols: int,
        rows: int,
    ) -> None:
        try:
            bounds = win_input.get_virtual_screen_bounds()
            colors = palette.sample_palette_from_screen(rect, cols, rows, bounds=bounds)
            self.config.palette_cols = cols
            self.config.palette_rows = rows
            self.config.palette_rect = rect
            self.config.palette_colors = colors
            palette.save_config(CONFIG_PATH, self.config)

            self.pal_status_var.set(self._format_palette_status())
            self._draw_palette_swatches()
            self.status_var.set(f"Палитра сохранена ({len(colors)} цветов).")
            if self.mode_var.get() == "color" and self.image_path:
                self._revectorize()
        except Exception as exc:
            messagebox.showerror("Ошибка калибровки", f"Не удалось считать цвета с экрана:\n{exc}")
        finally:
            if getattr(self, "_main_was_vis", False):
                self.overlay.show()

    def _draw_palette_swatches(self) -> None:
        c = self.swatch_canvas
        c.delete("all")
        w = max(20, c.winfo_width())
        h = max(20, c.winfo_height())
        colors = self.config.palette_colors
        if not colors:
            c.create_text(
                w / 2,
                h / 2,
                text="Цвета ещё не считаны.\nПокажите сетку, наведите на палитру Rust\nи нажмите «Считать цвета с экрана».",
                fill="#64748b",
                font=("Segoe UI", 9),
                justify=tk.CENTER,
            )
            return

        cols = max(1, self.config.palette_cols)
        rows = max(1, self.config.palette_rows)
        pad = 6
        cw = (w - 2 * pad) / float(cols)
        ch = (h - 2 * pad) / float(rows)

        for idx, p_col in enumerate(colors):
            r = idx // cols
            col = idx % cols
            if r >= rows:
                break
            x0 = pad + col * cw + 1
            y0 = pad + r * ch + 1
            x1 = pad + (col + 1) * cw - 1
            y1 = pad + (r + 1) * ch - 1
            c.create_rectangle(x0, y0, x1, y1, fill=_rgb_to_hex(p_col.rgb), outline="#475569")

    def _on_rotation_toggle(self) -> None:
        if self.rot_enabled_var.get() and self.rot_slices_var.get() <= 1:
            self.rot_slices_var.set(3)
        self._on_rotation_changed()

    def _on_rotation_changed(self) -> None:
        try:
            slices = max(1, min(5, int(self.rot_slices_var.get())))
        except Exception:
            slices = 1
        self.rot_slices_var.set(slices)

        method_code = LABEL_TO_METHOD.get(self.rot_method_var.get(), "rmb_drag")
        self.config.rotation = palette.RotationSettings(
            enabled=bool(self.rot_enabled_var.get()),
            slices=slices,
            method=method_code,
            direction=1 if self.rot_dir_var.get() >= 0 else -1,
            amount=int(self.rot_amount_var.get()),
            settle_ms=int(self.rot_settle_var.get()),
        )
        palette.save_config(CONFIG_PATH, self.config)
        self._sync_overlay_and_preview()

    def _effective_slices(self) -> int:
        if not self.rot_enabled_var.get():
            return 1
        return max(1, int(self.rot_slices_var.get()))

    def _choose_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Выберите изображение для татуировки",
            filetypes=[
                ("Изображения", "*.png *.jpg *.jpeg *.webp *.bmp"),
                ("Все файлы", "*.*"),
            ],
        )
        if not path:
            return
        self.image_path = path
        self.file_label.config(text=os.path.basename(path), foreground="#0f172a")
        self._revectorize()
        if not self.overlay.is_visible():
            self.overlay.show()

    def _schedule_revectorize(self) -> None:
        if self._update_job is not None:
            self.root.after_cancel(self._update_job)
        self._update_job = self.root.after(120, self._revectorize)

    def _revectorize(self) -> None:
        self._update_job = None
        if not self.image_path:
            return
        try:
            mode = self.mode_var.get()
            if mode == "color":
                if not self.config.palette_colors:
                    self.layers = []
                    self._sync_overlay_and_preview()
                    self.status_var.set("Откалибруйте палитру на вкладке «Палитра», чтобы рисовать в цвете.")
                    return
                layers, w, h = vectorizer.vectorize_color_image(
                    path=self.image_path,
                    palette_colors=self.config.palette_colors,
                    max_colors=self.max_colors_var.get(),
                    ignore_white=self.ignore_white_var.get(),
                    white_threshold=self.threshold_var.get(),
                    simplify_px=self.simplify_var.get(),
                    hatch_spacing=self.hatch_var.get(),
                    include_hatch=self.color_hatch_var.get(),
                    max_dim=480,
                )
                self.img_w, self.img_h = w, h
                self.layers = layers
            else:
                gray = vectorizer.load_image_gray(self.image_path, max_dim=480)
                self.img_h, self.img_w = gray.shape
                strokes = vectorizer.vectorize_gray(
                    gray=gray,
                    mode=mode,
                    threshold=self.threshold_var.get(),
                    simplify_px=self.simplify_var.get(),
                    hatch_spacing=self.hatch_var.get(),
                )
                self.layers = (
                    [vectorizer.ColorLayer(rgb=(15, 23, 42), swatch_xy=None, strokes=strokes)]
                    if strokes
                    else []
                )

            self._sync_overlay_and_preview()
            if self.layers:
                self.status_var.set("Эскиз готов. Наведите рамку на тело друга и нажмите F6.")
            else:
                self.status_var.set("Штрихи не найдены — попробуйте изменить порог или режим.")
        except Exception as exc:
            messagebox.showerror("Ошибка обработки", f"Не удалось обработать картинку:\n{exc}")

    def _sync_overlay_and_preview(self) -> None:
        self.overlay.set_layers(
            self.layers,
            img_w=self.img_w,
            img_h=self.img_h,
            keep_aspect=self.keep_aspect_var.get(),
            slices=self._effective_slices(),
        )
        self._draw_preview()
        self._refresh_stats()

    def _draw_preview(self) -> None:
        c = self.preview_canvas
        c.delete("all")
        w = max(20, c.winfo_width())
        h = max(20, c.winfo_height())

        if not self.layers:
            c.create_text(
                w / 2,
                h / 2,
                text="Предпросмотр появится здесь\nпосле выбора картинки",
                fill="#94a3b8",
                font=("Segoe UI", 10),
                justify=tk.CENTER,
            )
            return

        pad = 12
        inner_w = max(10, w - 2 * pad)
        inner_h = max(10, h - 2 * pad)
        fitted_layers = vectorizer.fit_color_layers_to_box(
            self.layers,
            img_w=self.img_w,
            img_h=self.img_h,
            box_w=inner_w,
            box_h=inner_h,
            keep_aspect=True,
        )
        for layer in fitted_layers:
            hex_col = _rgb_to_hex(layer.rgb)
            for stroke in layer.strokes:
                if len(stroke) < 2:
                    continue
                flat: list[float] = []
                for nx, ny in stroke:
                    flat.append(pad + nx * inner_w)
                    flat.append(pad + ny * inner_h)
                c.create_line(*flat, fill=hex_col, width=1.5, capstyle=tk.ROUND, joinstyle=tk.ROUND)

        slices = self._effective_slices()
        if slices > 1:
            for k in range(1, slices):
                vx = pad + (k / float(slices)) * inner_w
                c.create_line(vx, pad, vx, h - pad, fill="#f97316", width=1.4, dash=(4, 4))

    def _refresh_stats(self) -> None:
        _, _, rw, rh = self.overlay.get_draw_rect()
        fitted = vectorizer.fit_color_layers_to_box(
            self.layers,
            img_w=self.img_w,
            img_h=self.img_h,
            box_w=rw,
            box_h=rh,
            keep_aspect=self.keep_aspect_var.get(),
        )
        all_strokes = [s for layer in fitted for s in layer.strokes]
        est = vectorizer.estimate_draw_time_sec(
            all_strokes,
            rect_w=rw,
            rect_h=rh,
            step_px=2.5,
            step_delay_ms=self.delay_var.get(),
        )
        slices = self._effective_slices()
        rot_extra = (slices - 1) * (self.rot_settle_var.get() / 1000.0 + 0.35) if slices > 1 else 0.0
        pal_extra = len(self.layers) * slices * 0.1 if self.mode_var.get() == "color" else 0.0
        total_est = est + rot_extra + pal_extra
        self.stats_var.set(
            f"Цветов: {len(self.layers)} | Штрихов: {len(all_strokes)} | Секций: {slices} | Время: ~{total_est:.1f} сек"
        )

    def _toggle_overlay(self) -> None:
        visible = self.overlay.toggle()
        self.status_var.set("Рамка показана." if visible else "Рамка скрыта.")

    def _set_drawing_controls(self, drawing: bool) -> None:
        self._is_drawing = drawing
        self.start_btn.config(state=tk.DISABLED if drawing else tk.NORMAL)
        self.pick_btn.config(state=tk.DISABLED if drawing else tk.NORMAL)
        self.pause_btn.config(state=tk.NORMAL if drawing else tk.DISABLED, text="Пауза (F7)")
        self.stop_btn.config(state=tk.NORMAL if drawing else tk.DISABLED)

    def start_drawing(self, countdown_sec: float = 0.0) -> None:
        if self._is_drawing or self._is_rotating:
            return
        if not self.layers:
            self.status_var.set("Сначала выберите картинку (или откалибруйте палитру)!")
            return

        rect = self.overlay.get_draw_rect()
        _, _, rw, rh = rect
        fitted_layers = vectorizer.fit_color_layers_to_box(
            self.layers,
            img_w=self.img_w,
            img_h=self.img_h,
            box_w=rw,
            box_h=rh,
            keep_aspect=self.keep_aspect_var.get(),
        )

        slices = self._effective_slices()
        section_layers = vectorizer.slice_color_layers(fitted_layers, slices)
        payload_sections: list[list[tuple[tuple[int, int] | None, list[vectorizer.Stroke]]]] = [
            [(layer.swatch_xy, layer.strokes) for layer in sec if layer.strokes]
            for sec in section_layers
        ]
        if not any(payload_sections):
            self.status_var.set("Нет штрихов для рисования!")
            return

        self._stop_event.clear()
        self._pause_event.clear()
        self._set_drawing_controls(True)
        self._overlay_was_visible = self.overlay.is_visible()
        self.overlay.hide()
        self.palette_overlay.hide()
        self.root.update_idletasks()

        delay_ms = self.delay_var.get()
        rot_cfg = palette.RotationSettings(
            enabled=self.rot_enabled_var.get(),
            slices=slices,
            method=LABEL_TO_METHOD.get(self.rot_method_var.get(), "rmb_drag"),
            direction=1 if self.rot_dir_var.get() >= 0 else -1,
            amount=int(self.rot_amount_var.get()),
            settle_ms=int(self.rot_settle_var.get()),
        )

        worker = threading.Thread(
            target=self._draw_worker,
            args=(payload_sections, rect, delay_ms, rot_cfg, countdown_sec),
            daemon=True,
        )
        worker.start()

    def _draw_worker(
        self,
        sections: list[list[tuple[tuple[int, int] | None, list[vectorizer.Stroke]]]],
        rect: tuple[int, int, int, int],
        step_delay_ms: int,
        rot_cfg: palette.RotationSettings,
        countdown_sec: float,
    ) -> None:
        try:
            if countdown_sec > 0:
                end = time.perf_counter() + countdown_sec
                while time.perf_counter() < end:
                    if (
                        self._stop_event.is_set()
                        or win_input.is_key_pressed(win_input.VK_ESCAPE)
                        or win_input.is_key_pressed(win_input.VK_F8)
                    ):
                        self.root.after(0, self._on_draw_finished, "stopped")
                        return
                    rem = max(0.0, end - time.perf_counter())
                    self.root.after(
                        0,
                        self.status_var.set,
                        f"Старт через {rem:.1f} сек... Переключитесь в окно Rust!",
                    )
                    time.sleep(0.05)
            else:
                time.sleep(0.12)

            def _progress(
                sec_i: int,
                sec_n: int,
                col_i: int,
                col_n: int,
                str_i: int,
                str_n: int,
            ) -> None:
                if sec_n > 1:
                    msg = f"Секция {sec_i}/{sec_n} | Цвет {col_i}/{col_n} | Штрих {str_i}/{str_n} (F7 — пауза)"
                elif col_n > 1:
                    msg = f"Цвет {col_i}/{col_n} | Штрих {str_i}/{str_n} (F7 — пауза, ESC — стоп)"
                else:
                    msg = f"Штрих {str_i}/{str_n} (F7 — пауза, ESC/F8 — стоп)"
                self.root.after(0, self.status_var.set, msg)

            result = win_input.draw_color_layers(
                sections=sections,
                rect=rect,
                step_px=2.5,
                step_delay_ms=float(step_delay_ms),
                down_delay_ms=12.0,
                stroke_pause_ms=18.0,
                palette_click_delay_ms=75.0,
                rotation_settings=rot_cfg,
                pause_event=self._pause_event,
                stop_event=self._stop_event,
                progress_cb=_progress,
            )
            self.root.after(0, self._on_draw_finished, result)
        except Exception as exc:
            self.root.after(0, self._on_draw_finished, f"error:{exc}")

    def _on_draw_finished(self, result: str) -> None:
        self._pause_event.clear()
        self._set_drawing_controls(False)
        if self._overlay_was_visible:
            self.overlay.show()

        if result == "done":
            self.status_var.set("Готово! Татуировка полностью нарисована.")
        elif result == "stopped":
            self.status_var.set("Остановлено пользователем (ESC / F8).")
        else:
            self.status_var.set(f"Ошибка при рисовании: {result}")

    def toggle_pause(self) -> None:
        if not self._is_drawing:
            return
        if self._pause_event.is_set():
            self._pause_event.clear()
            self.pause_btn.config(text="Пауза (F7)")
            self.status_var.set("Продолжаю рисование...")
        else:
            self._pause_event.set()
            self.pause_btn.config(text="Продолжить (F7)")
            self.status_var.set("Пауза (нажмите F7, чтобы продолжить, или ESC для отмены).")

    def stop_drawing(self) -> None:
        if self._is_drawing:
            self._pause_event.clear()
            self._stop_event.set()
            self.status_var.set("Останавливаю...")

    def _trigger_manual_rotate(self, direction: int, delay_sec: float = 0.0) -> None:
        if self._is_drawing or self._is_rotating:
            return
        self._is_rotating = True
        rx, ry, rw, rh = self.overlay.get_draw_rect()
        center_xy = (rx + rw // 2, ry + rh // 2)
        method = LABEL_TO_METHOD.get(self.rot_method_var.get(), "rmb_drag")
        amount = int(self.rot_amount_var.get())
        settle_ms = int(self.rot_settle_var.get())

        def _worker() -> None:
            try:
                if delay_sec > 0:
                    self.root.after(0, self.status_var.set, "Переключитесь в окно Rust...")
                    time.sleep(delay_sec)
                else:
                    time.sleep(0.08)
                win_input.rotate_character(
                    method=method,
                    direction=direction,
                    amount=amount,
                    center_xy=center_xy,
                    settle_ms=settle_ms,
                )
                arrow = "вправо" if direction > 0 else "влево"
                self.root.after(0, self.status_var.set, f"Поворот {arrow} выполнен.")
            finally:
                self._is_rotating = False

        threading.Thread(target=_worker, daemon=True).start()

    def _poll_hotkeys(self) -> None:
        f6_down = win_input.is_key_pressed(win_input.VK_F6)
        if f6_down and not self._f6_was_down and not self._is_drawing:
            self.start_drawing(countdown_sec=0.0)
        self._f6_was_down = f6_down

        f7_down = win_input.is_key_pressed(win_input.VK_F7)
        if f7_down and not self._f7_was_down and self._is_drawing:
            self.toggle_pause()
        self._f7_was_down = f7_down

        f9_down = win_input.is_key_pressed(win_input.VK_F9)
        if f9_down and not self._f9_was_down and not self._is_drawing:
            self._trigger_manual_rotate(-1, delay_sec=0.0)
        self._f9_was_down = f9_down

        f10_down = win_input.is_key_pressed(win_input.VK_F10)
        if f10_down and not self._f10_was_down and not self._is_drawing:
            self._trigger_manual_rotate(1, delay_sec=0.0)
        self._f10_was_down = f10_down

        self.root.after(60, self._poll_hotkeys)

    def _on_close(self) -> None:
        self._pause_event.clear()
        self._stop_event.set()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    TattooDrawerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
