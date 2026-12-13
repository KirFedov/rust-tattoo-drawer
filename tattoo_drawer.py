"""Rust Tattoo Drawer — translucent overlay + fine-brush Win32 auto-painter."""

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

import vectorizer  # noqa: E402


class OverlayWindow:
    """Borderless topmost translucent overlay for positioning & sizing the tattoo."""

    MIN_WIDTH = 140
    MIN_HEIGHT = 140
    HEADER_H = 26

    def __init__(self, master: tk.Tk, alpha: float = 0.45) -> None:
        self.master = master
        self.top = tk.Toplevel(master)
        self.top.title("Рамка тату")
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        self.top.attributes("-alpha", alpha)
        self.top.geometry("360x386+220+180")
        self.top.configure(bg="#111827")

        self._drag_x = 0
        self._drag_y = 0
        self._resize_start_x = 0
        self._resize_start_y = 0
        self._resize_start_w = 0
        self._resize_start_h = 0

        self._strokes: list[vectorizer.Stroke] = []
        self._img_w = 1
        self._img_h = 1
        self._keep_aspect = True
        self._on_geometry_change: Callable[[], None] | None = None

        # Top drag handle
        self.header = tk.Frame(self.top, bg="#0f172a", height=self.HEADER_H, cursor="fleur")
        self.header.pack(fill=tk.X, side=tk.TOP)
        self.header.pack_propagate(False)

        self.header_label = tk.Label(
            self.header,
            text="Перетащите рамку на тело • Угол — размер • F6 — Старт",
            bg="#0f172a",
            fg="#38bdf8",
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

        # Inner drawing area
        self.canvas = tk.Canvas(
            self.top,
            bg="#ffffff",
            highlightthickness=0,
            bd=0,
            cursor="fleur",
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # Bottom-right resize grip
        self.grip = tk.Label(
            self.canvas,
            text="◢",
            bg="#0f172a",
            fg="#38bdf8",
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

    def get_draw_rect(self) -> tuple[int, int, int, int]:
        """Return physical screen coordinates (x, y, w, h) of the inner canvas."""
        self.top.update_idletasks()
        x = self.canvas.winfo_rootx()
        y = self.canvas.winfo_rooty()
        w = max(10, self.canvas.winfo_width())
        h = max(10, self.canvas.winfo_height())
        return x, y, w, h

    def set_strokes(
        self,
        strokes: list[vectorizer.Stroke],
        img_w: int,
        img_h: int,
        keep_aspect: bool,
    ) -> None:
        self._strokes = strokes
        self._img_w = max(1, img_w)
        self._img_h = max(1, img_h)
        self._keep_aspect = keep_aspect
        self.redraw()

    def redraw(self) -> None:
        self.canvas.delete("all")
        w = max(10, self.canvas.winfo_width())
        h = max(10, self.canvas.winfo_height())

        # Bright double border so frame edges stand out over dark/light Rust skin tones
        self.canvas.create_rectangle(1, 1, w - 2, h - 2, outline="#06b6d4", width=2)
        self.canvas.create_rectangle(3, 3, w - 4, h - 4, outline="#ef4444", width=1, dash=(6, 4))

        if not self._strokes:
            self.canvas.create_text(
                w / 2,
                h / 2,
                text="Выберите картинку\nв окне управления",
                fill="#334155",
                font=("Segoe UI", 11, "bold"),
                justify=tk.CENTER,
            )
            return

        fitted = vectorizer.fit_strokes_to_box(
            self._strokes,
            img_w=self._img_w,
            img_h=self._img_h,
            box_w=w,
            box_h=h,
            keep_aspect=self._keep_aspect,
        )
        for stroke in fitted:
            if len(stroke) < 2:
                continue
            flat: list[float] = []
            for nx, ny in stroke:
                flat.append(nx * w)
                flat.append(ny * h)
            self.canvas.create_line(*flat, fill="#0f172a", width=1.5, capstyle=tk.ROUND, joinstyle=tk.ROUND)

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


class TattooDrawerApp:
    """Main Tkinter control window for Rust Tattoo Drawer."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Rust Tattoo Drawer — Авто-рисовальщик тату")
        self.root.geometry("760x580")
        self.root.minsize(700, 540)

        self.image_path: str | None = None
        self.img_w = 1
        self.img_h = 1
        self.strokes: list[vectorizer.Stroke] = []

        self._update_job: str | None = None
        self._is_drawing = False
        self._stop_event = threading.Event()
        self._f6_was_down = False
        self._overlay_was_visible = True

        # Tk variables
        self.mode_var = tk.StringVar(value="sketch")
        self.threshold_var = tk.IntVar(value=150)
        self.simplify_var = tk.DoubleVar(value=1.2)
        self.hatch_var = tk.IntVar(value=4)
        self.delay_var = tk.IntVar(value=4)
        self.alpha_var = tk.DoubleVar(value=0.45)
        self.keep_aspect_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="Выберите картинку с татуировкой (PNG, JPG, WEBP).")
        self.stats_var = tk.StringVar(value="Штрихов: 0 | Примерное время: ~0 сек")

        self.overlay = OverlayWindow(self.root, alpha=self.alpha_var.get())
        self.overlay.set_geometry_callback(self._refresh_stats)

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll_hotkeys()

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill=tk.BOTH, expand=True)

        # Top row: file picker + hint
        top_bar = ttk.Frame(main)
        top_bar.pack(fill=tk.X, pady=(0, 10))

        self.pick_btn = ttk.Button(top_bar, text="Выбрать картинку...", command=self._choose_file)
        self.pick_btn.pack(side=tk.LEFT)

        self.file_label = ttk.Label(top_bar, text="Файл не выбран", foreground="#64748b")
        self.file_label.pack(side=tk.LEFT, padx=(10, 0), fill=tk.X, expand=True)

        # Middle split: left preview, right settings
        body = ttk.Frame(main)
        body.pack(fill=tk.BOTH, expand=True)

        left = ttk.LabelFrame(body, text="Предпросмотр штрихов", padding=8)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))

        self.preview_canvas = tk.Canvas(left, bg="#ffffff", highlightthickness=1, highlightbackground="#cbd5e1")
        self.preview_canvas.pack(fill=tk.BOTH, expand=True)
        self.preview_canvas.bind("<Configure>", lambda _e: self._draw_preview())

        ttk.Label(left, textvariable=self.stats_var, font=("Segoe UI", 9)).pack(anchor=tk.W, pady=(6, 0))

        right = ttk.Frame(body, width=300)
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)

        # Mode selection
        mode_frame = ttk.LabelFrame(right, text="Режим обработки", padding=8)
        mode_frame.pack(fill=tk.X, pady=(0, 8))

        modes = [
            ("Ч/Б эскиз (контуры тёмного)", "sketch"),
            ("Контуры (для любых картинок/фото)", "edges"),
            ("Заливка штриховкой (плотные тату/текст)", "hatch"),
        ]
        for label, value in modes:
            ttk.Radiobutton(
                mode_frame,
                text=label,
                variable=self.mode_var,
                value=value,
                command=self._schedule_revectorize,
            ).pack(anchor=tk.W, pady=2)

        # Sliders
        params = ttk.LabelFrame(right, text="Параметры", padding=8)
        params.pack(fill=tk.X, pady=(0, 8))

        self._add_slider(
            params,
            "Порог / чувствительность:",
            self.threshold_var,
            30,
            230,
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
            command=self._on_aspect_toggle,
        ).pack(anchor=tk.W, pady=(6, 0))

        # Action buttons
        actions = ttk.Frame(right)
        actions.pack(fill=tk.X, pady=(4, 0))

        self.overlay_btn = ttk.Button(
            actions,
            text="Показать / скрыть рамку наложения",
            command=self._toggle_overlay,
        )
        self.overlay_btn.pack(fill=tk.X, pady=(0, 6))

        self.start_btn = ttk.Button(
            actions,
            text="Старт рисования (F6)",
            command=lambda: self.start_drawing(countdown_sec=1.5),
        )
        self.start_btn.pack(fill=tk.X, pady=(0, 6))

        self.stop_btn = ttk.Button(
            actions,
            text="Стоп (ESC / F8)",
            command=self.stop_drawing,
            state=tk.DISABLED,
        )
        self.stop_btn.pack(fill=tk.X)

        # Bottom tip & status
        tip = ttk.Label(
            main,
            text=(
                "Совет: в Rust включите режим окна «Без рамки» (Borderless) и выберите тонкую кисть. "
                "Наведите рамку на тело друга и нажмите F6. Экстренная остановка: ESC или F8."
            ),
            foreground="#475569",
            wraplength=720,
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

    def _add_slider(
        self,
        parent: ttk.Frame,
        title: str,
        var: tk.Variable,
        from_: float,
        to: float,
        is_float: bool,
        cmd: Callable[[], None],
    ) -> None:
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
            gray = vectorizer.load_image_gray(self.image_path, max_dim=480)
            self.img_h, self.img_w = gray.shape
            self.strokes = vectorizer.vectorize_gray(
                gray=gray,
                mode=self.mode_var.get(),
                threshold=self.threshold_var.get(),
                simplify_px=self.simplify_var.get(),
                hatch_spacing=self.hatch_var.get(),
            )
            self.overlay.set_strokes(
                self.strokes,
                img_w=self.img_w,
                img_h=self.img_h,
                keep_aspect=self.keep_aspect_var.get(),
            )
            self._draw_preview()
            self._refresh_stats()
            if self.strokes:
                self.status_var.set("Эскиз готов. Подгоните рамку на тело друга и нажмите F6.")
            else:
                self.status_var.set("Штрихи не найдены — попробуйте изменить порог или режим.")
        except Exception as exc:
            messagebox.showerror("Ошибка обработки", f"Не удалось обработать картинку:\n{exc}")

    def _on_aspect_toggle(self) -> None:
        self.overlay.set_strokes(
            self.strokes,
            img_w=self.img_w,
            img_h=self.img_h,
            keep_aspect=self.keep_aspect_var.get(),
        )
        self._draw_preview()
        self._refresh_stats()

    def _draw_preview(self) -> None:
        c = self.preview_canvas
        c.delete("all")
        w = max(20, c.winfo_width())
        h = max(20, c.winfo_height())

        if not self.strokes:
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
        fitted = vectorizer.fit_strokes_to_box(
            self.strokes,
            img_w=self.img_w,
            img_h=self.img_h,
            box_w=inner_w,
            box_h=inner_h,
            keep_aspect=True,
        )
        for stroke in fitted:
            if len(stroke) < 2:
                continue
            flat: list[float] = []
            for nx, ny in stroke:
                flat.append(pad + nx * inner_w)
                flat.append(pad + ny * inner_h)
            c.create_line(*flat, fill="#0f172a", width=1.4, capstyle=tk.ROUND, joinstyle=tk.ROUND)

    def _refresh_stats(self) -> None:
        _, _, rw, rh = self.overlay.get_draw_rect()
        fitted = vectorizer.fit_strokes_to_box(
            self.strokes,
            img_w=self.img_w,
            img_h=self.img_h,
            box_w=rw,
            box_h=rh,
            keep_aspect=self.keep_aspect_var.get(),
        )
        est = vectorizer.estimate_draw_time_sec(
            fitted,
            rect_w=rw,
            rect_h=rh,
            step_px=2.5,
            step_delay_ms=self.delay_var.get(),
        )
        self.stats_var.set(f"Штрихов: {len(self.strokes)} | Примерное время: ~{est:.1f} сек")

    def _toggle_overlay(self) -> None:
        visible = self.overlay.toggle()
        self.status_var.set("Рамка показана." if visible else "Рамка скрыта.")

    def _set_drawing_controls(self, drawing: bool) -> None:
        self._is_drawing = drawing
        self.start_btn.config(state=tk.DISABLED if drawing else tk.NORMAL)
        self.pick_btn.config(state=tk.DISABLED if drawing else tk.NORMAL)
        self.stop_btn.config(state=tk.NORMAL if drawing else tk.DISABLED)

    def start_drawing(self, countdown_sec: float = 0.0) -> None:
        if self._is_drawing:
            return
        if not self.strokes:
            self.status_var.set("Сначала выберите картинку со штрихами!")
            return

        rect = self.overlay.get_draw_rect()
        rx, ry, rw, rh = rect
        fitted = vectorizer.fit_strokes_to_box(
            self.strokes,
            img_w=self.img_w,
            img_h=self.img_h,
            box_w=rw,
            box_h=rh,
            keep_aspect=self.keep_aspect_var.get(),
        )

        self._stop_event.clear()
        self._set_drawing_controls(True)
        self._overlay_was_visible = self.overlay.is_visible()
        self.overlay.hide()
        self.root.update_idletasks()

        delay_ms = self.delay_var.get()
        worker = threading.Thread(
            target=self._draw_worker,
            args=(fitted, rect, delay_ms, countdown_sec),
            daemon=True,
        )
        worker.start()

    def _draw_worker(
        self,
        strokes: list[vectorizer.Stroke],
        rect: tuple[int, int, int, int],
        step_delay_ms: int,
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
                # Brief settle so F6 release doesn't collide with first click
                time.sleep(0.12)

            def _progress(idx: int, total: int) -> None:
                self.root.after(
                    0,
                    self.status_var.set,
                    f"Рисую: штрих {idx} / {total} (ESC или F8 — стоп)",
                )

            result = win_input.draw_strokes(
                strokes=strokes,
                rect=rect,
                step_px=2.5,
                step_delay_ms=float(step_delay_ms),
                down_delay_ms=12.0,
                stroke_pause_ms=18.0,
                stop_event=self._stop_event,
                progress_cb=_progress,
            )
            self.root.after(0, self._on_draw_finished, result)
        except Exception as exc:
            self.root.after(0, self._on_draw_finished, f"error:{exc}")

    def _on_draw_finished(self, result: str) -> None:
        self._set_drawing_controls(False)
        if self._overlay_was_visible:
            self.overlay.show()

        if result == "done":
            self.status_var.set("Готово! Татуировка полностью нарисована.")
        elif result == "stopped":
            self.status_var.set("Остановлено пользователем (ESC / F8).")
        else:
            self.status_var.set(f"Ошибка при рисовании: {result}")

    def stop_drawing(self) -> None:
        if self._is_drawing:
            self._stop_event.set()
            self.status_var.set("Останавливаю...")

    def _poll_hotkeys(self) -> None:
        f6_down = win_input.is_key_pressed(win_input.VK_F6)
        if f6_down and not self._f6_was_down and not self._is_drawing:
            self.start_drawing(countdown_sec=0.0)
        self._f6_was_down = f6_down
        self.root.after(60, self._poll_hotkeys)

    def _on_close(self) -> None:
        self._stop_event.set()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    TattooDrawerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
