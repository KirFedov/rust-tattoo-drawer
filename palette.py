"""Palette grid calibration, screen color sampling, and JSON config persistence."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from typing import Sequence

import numpy as np
from PIL import ImageGrab


@dataclass
class PaletteColor:
    """Single calibrated swatch on the in-game color palette."""

    rgb: tuple[int, int, int]
    screen_x: int
    screen_y: int


@dataclass
class RotationSettings:
    """Character rotation settings for wrap-around tattoos and quick turn."""

    enabled: bool = False
    slices: int = 1
    method: str = "rmb_drag"  # rmb_drag | mmb_drag | keys_ad | keys_qe
    direction: int = 1  # +1 right, -1 left
    amount: int = 160  # pixels for mouse drag, milliseconds for key hold
    settle_ms: int = 300


@dataclass
class AppConfig:
    """Persistent user configuration for palette and rotation."""

    palette_cols: int = 8
    palette_rows: int = 4
    palette_rect: tuple[int, int, int, int] = (200, 500, 320, 160)
    palette_colors: list[PaletteColor] = field(default_factory=list)
    rotation: RotationSettings = field(default_factory=RotationSettings)


def compute_grid_points(
    rect: tuple[int, int, int, int],
    cols: int,
    rows: int,
) -> list[tuple[int, int]]:
    """Return center (sx, sy) coordinates for each cell in a cols x rows grid."""
    rx, ry, rw, rh = rect
    cols = max(1, int(cols))
    rows = max(1, int(rows))
    rw = max(1, int(rw))
    rh = max(1, int(rh))

    points: list[tuple[int, int]] = []
    for row in range(rows):
        sy = int(round(ry + (row + 0.5) * rh / rows))
        for col in range(cols):
            sx = int(round(rx + (col + 0.5) * rw / cols))
            points.append((sx, sy))
    return points


def sample_palette_from_screen(
    rect: tuple[int, int, int, int],
    cols: int,
    rows: int,
    bounds: tuple[int, int, int, int],
) -> list[PaletteColor]:
    """Capture the virtual desktop and sample median 3x3 RGB at each grid cell center."""
    vx, vy, _, _ = bounds
    shot = ImageGrab.grab(all_screens=True)
    arr = np.array(shot.convert("RGB"), dtype=np.uint8)
    img_h, img_w, _ = arr.shape

    colors: list[PaletteColor] = []
    for sx, sy in compute_grid_points(rect, cols, rows):
        ix = max(0, min(img_w - 1, int(sx - vx)))
        iy = max(0, min(img_h - 1, int(sy - vy)))

        x0 = max(0, ix - 1)
        x1 = min(img_w, ix + 2)
        y0 = max(0, iy - 1)
        y1 = min(img_h, iy + 2)

        patch = arr[y0:y1, x0:x1]
        med = np.median(patch.reshape(-1, 3), axis=0)
        rgb = (int(round(med[0])), int(round(med[1])), int(round(med[2])))
        colors.append(PaletteColor(rgb=rgb, screen_x=sx, screen_y=sy))

    return colors


def load_config(path: str) -> AppConfig:
    """Load AppConfig from JSON file, returning defaults if missing or invalid."""
    if not os.path.exists(path):
        return AppConfig()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return AppConfig()

    raw_rect = data.get("palette_rect", [200, 500, 320, 160])
    if not isinstance(raw_rect, (list, tuple)) or len(raw_rect) != 4:
        raw_rect = [200, 500, 320, 160]
    rect = (int(raw_rect[0]), int(raw_rect[1]), int(raw_rect[2]), int(raw_rect[3]))

    colors: list[PaletteColor] = []
    for item in data.get("palette_colors", []):
        try:
            rgb = item["rgb"]
            colors.append(
                PaletteColor(
                    rgb=(int(rgb[0]), int(rgb[1]), int(rgb[2])),
                    screen_x=int(item["screen_x"]),
                    screen_y=int(item["screen_y"]),
                )
            )
        except Exception:
            continue

    rot_data = data.get("rotation", {})
    rotation = RotationSettings(
        enabled=bool(rot_data.get("enabled", False)),
        slices=max(1, int(rot_data.get("slices", 1))),
        method=str(rot_data.get("method", "rmb_drag")),
        direction=1 if int(rot_data.get("direction", 1)) >= 0 else -1,
        amount=max(10, int(rot_data.get("amount", 160))),
        settle_ms=max(0, int(rot_data.get("settle_ms", 300))),
    )

    return AppConfig(
        palette_cols=max(1, int(data.get("palette_cols", 8))),
        palette_rows=max(1, int(data.get("palette_rows", 4))),
        palette_rect=rect,
        palette_colors=colors,
        rotation=rotation,
    )


def save_config(path: str, cfg: AppConfig) -> None:
    """Persist AppConfig to JSON file."""
    payload = {
        "palette_cols": int(cfg.palette_cols),
        "palette_rows": int(cfg.palette_rows),
        "palette_rect": list(cfg.palette_rect),
        "palette_colors": [
            {
                "rgb": list(c.rgb),
                "screen_x": int(c.screen_x),
                "screen_y": int(c.screen_y),
            }
            for c in cfg.palette_colors
        ],
        "rotation": asdict(cfg.rotation),
    }
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
