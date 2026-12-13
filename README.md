**English** | [Русский](README_RU.md)

![Rust Tattoo Drawer](assets/social-preview.png)

[![Latest Release](https://img.shields.io/github/v/release/KirFedov/rust-tattoo-drawer?style=flat-square&color=06b6d4)](https://github.com/KirFedov/rust-tattoo-drawer/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=flat-square)](https://github.com/KirFedov/rust-tattoo-drawer/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)](LICENSE)
[![GitHub Stars](https://img.shields.io/github/stars/KirFedov/rust-tattoo-drawer?style=flat-square)](https://github.com/KirFedov/rust-tattoo-drawer/stargazers)

A free, open-source **Rust tattoo auto-drawer** built for the **Skin Deep Tattoo Chair** update on Windows.  
Load any image or stencil, drag the translucent positioning overlay onto your friend's character inside Rust, and press `F6` — the tool automatically traces clean, fine-brush strokes using native Win32 input.

---

## Features

- **Translucent Positioning Overlay** — drag and resize the topmost wireframe window directly over Rust (`Borderless` or `Windowed` mode) to align and scale your tattoo before drawing.
- **Three Vectorization Modes:**
  - **Sketch (`Ч/Б эскиз`)** — traces crisp outlines of black-and-white tattoo flash, tribal art, and text (supports transparent PNG stencils).
  - **Edges (`Контуры`)** — extracts Canny line-art from photos or colored illustrations.
  - **Hatch Fill (`Заливка штриховкой`)** — traces outlines plus horizontal scanline hatching for solid blackwork and bold lettering.
- **Shortest-Path Stroke Ordering** — greedy nearest-neighbor sorting minimizes empty cursor travel between strokes.
- **DPI-Aware Win32 `SendInput` Engine** — accurate pixel-to-virtual-desktop mapping across 100%/125%/150%+ Windows display scaling and multi-monitor setups.
- **Instant Emergency Abort (`ESC` / `F8`)** — stops immediately and guarantees the left mouse button is released on exit.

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
3. Select the **thinnest brush** and desired ink color in Rust.
4. Click **«Выбрать картинку...»** in Rust Tattoo Drawer to load a `PNG`, `JPG`, `WEBP`, or `BMP` design.
5. Adjust the mode, threshold, and line simplification sliders while checking the live stroke preview.
6. Drag the translucent overlay window onto your friend's body and resize it from the bottom-right corner (`◢`).
7. Press **`F6`** (works directly from inside Rust) — the overlay automatically hides and drawing begins.
8. Press **`ESC`** or **`F8`** at any time to abort immediately.

---

## Tips & Troubleshooting

- **Broken lines or skipped dots:** Increase **Step Delay (ms)** (`Задержка шага`) from `4` to `6–10` ms.
- **Too many strokes / slow drawing:** Increase **Line Simplification (px)** (`Упрощение линий`) to `2.0–3.0`, or increase **Hatch Spacing (px)** (`Шаг штриховки`) in Hatch mode.
- **Faint output or background noise:** Tune the **Threshold / Sensitivity** (`Порог / чувствительность`) slider.

---

## Disclaimer

Using automated mouse-input utilities alongside games protected by **Easy Anti-Cheat (EAC)** is at your **own risk**. Always check server rules and test on a local, creative, or community server first.

---

## License

Licensed under the [MIT License](LICENSE).
