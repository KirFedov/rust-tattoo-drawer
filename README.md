**English** | [Русский](README_RU.md)

![Rust Tattoo Drawer](assets/social-preview.png)

[![Latest Release](https://img.shields.io/github/v/release/KirFedov/rust-tattoo-drawer?style=flat-square&color=06b6d4)](https://github.com/KirFedov/rust-tattoo-drawer/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=flat-square)](https://github.com/KirFedov/rust-tattoo-drawer/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)](LICENSE)
[![GitHub Stars](https://img.shields.io/github/stars/KirFedov/rust-tattoo-drawer?style=flat-square)](https://github.com/KirFedov/rust-tattoo-drawer/stargazers)

A free, open-source **Rust tattoo auto-drawer** built for the **Skin Deep Tattoo Chair** update on Windows.  
Load any monochrome or multi-color image, calibrate Rust's ink palette in one click, drag the translucent overlay onto your friend's character, and press `F6` — the tool automatically clicks colors, rotates the character for wrap-around tattoos if enabled, and traces fine-brush strokes via native Win32 input.

---

## Features

- **Translucent Positioning Overlay** — drag and resize the topmost wireframe window directly over Rust (`Borderless` or `Windowed` mode) to align and scale your tattoo before drawing.
- **Four Vectorization Modes:**
  - **Sketch (`Ч/Б эскиз`)** — traces crisp outlines of black-and-white tattoo flash, tribal art, and text (supports transparent PNG stencils).
  - **Edges (`Контуры`)** — extracts Canny line-art from photos or colored illustrations.
  - **Hatch Fill (`Заливка штриховкой`)** — traces outlines plus horizontal scanline hatching for solid blackwork and bold lettering.
  - **Color Tattoo (`Цветная тату`)** — quantizes artwork to your calibrated palette in CIELAB color space, draws lightest shades first and darkest outlines last, and automatically clicks each ink swatch before drawing its strokes.
- **One-Click Palette Calibration (`Палитра` tab)** — align the translucent `8×4` (or custom) grid over Rust's 32-color palette and sample swatch colors + screen coordinates into `config.json`.
- **Character Rotation & Wrap-Around Slicing (`Поворот` tab)** — split wide tattoos into 2–5 horizontal sections and automatically rotate the target player between sections (supports RMB/MMB drag or `A`/`D` and `Q`/`E` key holds), plus **`F9` / `F10`** hotkeys for instant manual turning.
- **Shortest-Path Stroke Ordering** — greedy nearest-neighbor sorting minimizes empty cursor travel between strokes.
- **DPI-Aware Win32 `SendInput` Engine** — accurate pixel-to-virtual-desktop mapping across 100%/125%/150%+ Windows display scaling and multi-monitor setups.
- **Pause (`F7`) & Emergency Abort (`ESC` / `F8`)** — pause/resume mid-drawing or abort immediately with guaranteed mouse button release.

---

## Download (No Python Required)

1. Go to the latest release page: [**Download RustTattooDrawer.exe**](https://github.com/KirFedov/rust-tattoo-drawer/releases/latest)
2. Download `RustTattooDrawer.exe` and double-click to run.

---

## Run from Source

**Requirements:** Windows 10/11, Python 3.10+ (with Tkinter).

```powershell
git clone https://github.com/KirFedov/rust-tattoo-drawer.git
cd rust-tattoo-drawer
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Launch with [`run.bat`](run.bat) or:

```powershell
.venv\Scripts\python.exe tattoo_drawer.py
```

---

## How to Use

1. In Rust video settings, switch screen mode to **Borderless** or **Windowed** (exclusive Fullscreen prevents overlays from appearing on top of the game).
2. Have your friend sit in a **Tattoo Chair** and start the tattoo session.
3. Select the **thinnest brush** in Rust.
4. *(Optional, for color tattoos)* Open the **Палитра** tab, click **«Показать / скрыть сетку палитры»**, align the grid over Rust's ink swatches, and click **«Считать цвета с экрана»**.
5. *(Optional, for wrap-around tattoos)* Open the **Поворот** tab, enable **«Авто-поворот игрока»**, choose the rotation method (`ПКМ + перетаскивание`, `СКМ + перетаскивание`, `A/D`, or `Q/E`), and test the turn step with **`F9` / `F10`**.
6. Load a `PNG`, `JPG`, `WEBP`, or `BMP` design via **«Выбрать картинку...»** and tune mode/sliders on the **Эскиз** tab.
7. Drag the translucent overlay window onto your friend's body and resize it from the bottom-right corner (`◢`).
8. Press **`F6`** (works directly from inside Rust) — the overlay automatically hides and drawing begins.
9. Use **`F7`** to pause/resume or **`ESC` / `F8`** to abort immediately.

---

## Tips & Troubleshooting

- **Broken lines or skipped dots:** Increase **Step Delay (ms)** (`Задержка шага`) from `4` to `6–10` ms.
- **Too many strokes / slow drawing:** Increase **Line Simplification (px)** (`Упрощение линий`) to `2.0–3.0`, or increase **Hatch Spacing (px)** (`Шаг штриховки`) in Hatch/Color mode.
- **Wrap-around sections don't line up cleanly:** Test rotation once with **`F9` / `F10`** and adjust **Шаг поворота** (`amount`) and **Пауза после поворота** (`settle_ms`).

---

## Disclaimer

Using automated mouse/keyboard input utilities alongside games protected by **Easy Anti-Cheat (EAC)** is at your **own risk**. Always check server rules and test on a local, creative, or community server first.

---

## License

Licensed under the [MIT License](LICENSE).
