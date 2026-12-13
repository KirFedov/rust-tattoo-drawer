"""Image-to-stroke vectorization pipeline for monochrome and multi-color tattoo designs."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

import cv2
import numpy as np
from PIL import Image

from palette import PaletteColor

Stroke = list[tuple[float, float]]


@dataclass
class ColorLayer:
    """Ordered strokes belonging to a single calibrated ink color."""

    rgb: tuple[int, int, int]
    swatch_xy: tuple[int, int] | None
    strokes: list[Stroke]


def load_image_rgba(path: str, max_dim: int = 480) -> np.ndarray:
    """Load an image, resize so longest side <= `max_dim`, and return (H, W, 4) uint8 RGBA."""
    with Image.open(path) as img:
        rgba = img.convert("RGBA")
        w, h = rgba.size
        longest = max(w, h)
        if longest > max_dim and longest > 0:
            scale = max_dim / float(longest)
            new_w = max(1, int(round(w * scale)))
            new_h = max(1, int(round(h * scale)))
            rgba = rgba.resize((new_w, new_h), Image.Resampling.LANCZOS)
        return np.array(rgba, dtype=np.uint8)


def load_image_gray(path: str, max_dim: int = 480) -> np.ndarray:
    """Load an image, composite transparency onto white, resize, and convert to grayscale."""
    rgba_arr = load_image_rgba(path, max_dim=max_dim)
    rgba = Image.fromarray(rgba_arr, mode="RGBA")
    bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    composited = Image.alpha_composite(bg, rgba)
    gray_img = composited.convert("L")
    return np.array(gray_img, dtype=np.uint8)


def _polyline_length(pts: Sequence[tuple[float, float]]) -> float:
    total = 0.0
    for i in range(1, len(pts)):
        total += math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
    return total


def _contours_to_strokes(
    contours: Sequence[np.ndarray],
    w: int,
    h: int,
    simplify_px: float,
    min_length_px: float,
    close_loops: bool,
) -> list[Stroke]:
    strokes: list[Stroke] = []
    denom_x = float(max(1, w - 1))
    denom_y = float(max(1, h - 1))
    epsilon = max(0.1, float(simplify_px))

    for contour in contours:
        if len(contour) < 2:
            continue

        approx = cv2.approxPolyDP(contour, epsilon, closed=close_loops)
        pts = [(float(p[0][0]), float(p[0][1])) for p in approx]
        if len(pts) < 2:
            continue

        if close_loops and len(pts) >= 3 and pts[0] != pts[-1]:
            pts.append(pts[0])

        if _polyline_length(pts) < min_length_px:
            continue

        norm_pts = [
            (
                max(0.0, min(1.0, x / denom_x)),
                max(0.0, min(1.0, y / denom_y)),
            )
            for x, y in pts
        ]
        strokes.append(norm_pts)

    return strokes


def _extract_hatch_strokes(
    mask: np.ndarray,
    hatch_spacing: int,
    min_length_px: float,
) -> list[Stroke]:
    """Generate horizontal scanline strokes across dark pixels in `mask`."""
    h, w = mask.shape
    denom_x = float(max(1, w - 1))
    denom_y = float(max(1, h - 1))
    step_y = max(2, int(hatch_spacing))
    strokes: list[Stroke] = []

    for y in range(0, h, step_y):
        row = mask[y]
        in_run = False
        start_x = 0

        for x in range(w):
            dark = row[x] > 0
            if dark and not in_run:
                in_run = True
                start_x = x
            elif not dark and in_run:
                end_x = x - 1
                if (end_x - start_x) >= min_length_px:
                    ny = max(0.0, min(1.0, y / denom_y))
                    strokes.append([
                        (max(0.0, min(1.0, start_x / denom_x)), ny),
                        (max(0.0, min(1.0, end_x / denom_x)), ny),
                    ])
                in_run = False

        if in_run:
            end_x = w - 1
            if (end_x - start_x) >= min_length_px:
                ny = max(0.0, min(1.0, y / denom_y))
                strokes.append([
                    (max(0.0, min(1.0, start_x / denom_x)), ny),
                    (max(0.0, min(1.0, end_x / denom_x)), ny),
                ])

    return strokes


def optimize_stroke_order(strokes: Sequence[Stroke]) -> list[Stroke]:
    """Order strokes via greedy nearest-neighbor traversal (reversing when closer)."""
    remaining = [list(s) for s in strokes if len(s) >= 2]
    if len(remaining) <= 1:
        return remaining

    ordered: list[Stroke] = []
    cur_x, cur_y = remaining[0][0]

    while remaining:
        best_idx = 0
        best_reverse = False
        best_dist = float("inf")

        for i, stroke in enumerate(remaining):
            sx, sy = stroke[0]
            d_start = (sx - cur_x) ** 2 + (sy - cur_y) ** 2
            if d_start < best_dist:
                best_dist = d_start
                best_idx = i
                best_reverse = False

            ex, ey = stroke[-1]
            d_end = (ex - cur_x) ** 2 + (ey - cur_y) ** 2
            if d_end < best_dist:
                best_dist = d_end
                best_idx = i
                best_reverse = True

        chosen = remaining.pop(best_idx)
        if best_reverse:
            chosen = list(reversed(chosen))
        ordered.append(chosen)
        cur_x, cur_y = chosen[-1]

    return ordered


def vectorize_gray(
    gray: np.ndarray,
    mode: str = "sketch",
    threshold: int = 150,
    simplify_px: float = 1.2,
    hatch_spacing: int = 4,
    min_length_px: float = 4.0,
) -> list[Stroke]:
    """Vectorize a grayscale numpy image into ordered normalized polylines in [0, 1]."""
    h, w = gray.shape
    if w < 2 or h < 2:
        return []

    mode = mode.lower().strip()
    if mode == "edges":
        blurred = cv2.GaussianBlur(gray, (3, 3), 0)
        high = max(20, min(250, int(threshold)))
        low = max(10, int(high * 0.45))
        edges = cv2.Canny(blurred, low, high)
        contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
        strokes = _contours_to_strokes(
            contours,
            w=w,
            h=h,
            simplify_px=simplify_px,
            min_length_px=min_length_px,
            close_loops=False,
        )
    elif mode in ("sketch", "hatch"):
        mask = np.where(gray < int(threshold), 255, 0).astype(np.uint8)
        contours, _ = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        strokes = _contours_to_strokes(
            contours,
            w=w,
            h=h,
            simplify_px=simplify_px,
            min_length_px=min_length_px,
            close_loops=True,
        )
        if mode == "hatch":
            strokes.extend(
                _extract_hatch_strokes(
                    mask=mask,
                    hatch_spacing=hatch_spacing,
                    min_length_px=min_length_px,
                )
            )
    else:
        raise ValueError(f"Unknown vectorization mode: {mode!r}")

    return optimize_stroke_order(strokes)


def vectorize_image(
    path: str,
    mode: str = "sketch",
    threshold: int = 150,
    simplify_px: float = 1.2,
    hatch_spacing: int = 4,
    max_dim: int = 480,
    min_length_px: float = 4.0,
) -> list[Stroke]:
    """Load an image from `path` and return optimized normalized strokes in [0, 1]."""
    gray = load_image_gray(path, max_dim=max_dim)
    return vectorize_gray(
        gray=gray,
        mode=mode,
        threshold=threshold,
        simplify_px=simplify_px,
        hatch_spacing=hatch_spacing,
        min_length_px=min_length_px,
    )


def _nearest_lab_indices(fg_lab: np.ndarray, pal_lab: np.ndarray) -> np.ndarray:
    """Return index of nearest `pal_lab` row for each `fg_lab` pixel in chunks."""
    n = fg_lab.shape[0]
    out = np.empty(n, dtype=np.int32)
    chunk = 40000
    for start in range(0, n, chunk):
        part = fg_lab[start : start + chunk]
        diff = part[:, None, :] - pal_lab[None, :, :]
        dist2 = np.sum(diff * diff, axis=2)
        out[start : start + chunk] = np.argmin(dist2, axis=1)
    return out


def vectorize_color_image(
    path: str,
    palette_colors: Sequence[PaletteColor],
    max_colors: int = 8,
    ignore_white: bool = True,
    white_threshold: int = 235,
    simplify_px: float = 1.2,
    hatch_spacing: int = 4,
    include_hatch: bool = True,
    max_dim: int = 480,
    min_length_px: float = 4.0,
) -> tuple[list[ColorLayer], int, int]:
    """Quantize image into calibrated palette colors (CIELAB) sorted light-to-dark."""
    rgba = load_image_rgba(path, max_dim=max_dim)
    h, w, _ = rgba.shape
    if w < 2 or h < 2 or not palette_colors:
        return [], w, h

    rgb = rgba[:, :, :3]
    alpha = rgba[:, :, 3]
    fg_mask = alpha >= 128
    if ignore_white:
        fg_mask = fg_mask & (np.min(rgb, axis=2) < int(white_threshold))

    fg_ys, fg_xs = np.where(fg_mask)
    if len(fg_xs) == 0:
        return [], w, h

    fg_rgb = rgb[fg_ys, fg_xs].reshape(1, -1, 3)
    fg_lab = cv2.cvtColor(fg_rgb, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)

    pal_rgb = np.array([c.rgb for c in palette_colors], dtype=np.uint8).reshape(1, -1, 3)
    pal_lab = cv2.cvtColor(pal_rgb, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)

    nearest = _nearest_lab_indices(fg_lab, pal_lab)
    max_colors = max(1, min(len(palette_colors), int(max_colors)))

    unique_idx, counts = np.unique(nearest, return_counts=True)
    order_by_freq = np.argsort(-counts)
    chosen_indices = unique_idx[order_by_freq[:max_colors]]

    if len(chosen_indices) < len(unique_idx):
        sub_pal_lab = pal_lab[chosen_indices]
        sub_nearest = _nearest_lab_indices(fg_lab, sub_pal_lab)
        assigned = chosen_indices[sub_nearest]
    else:
        assigned = nearest

    # Sort chosen palette colors from lightest (highest L*) to darkest (lowest L*)
    present_indices = np.unique(assigned)
    sorted_indices = sorted(present_indices.tolist(), key=lambda i: float(pal_lab[i, 0]), reverse=True)

    label_map = np.full((h, w), -1, dtype=np.int32)
    label_map[fg_ys, fg_xs] = assigned

    layers: list[ColorLayer] = []
    for pal_idx in sorted_indices:
        mask = np.where(label_map == pal_idx, 255, 0).astype(np.uint8)
        contours, _ = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        strokes = _contours_to_strokes(
            contours,
            w=w,
            h=h,
            simplify_px=simplify_px,
            min_length_px=min_length_px,
            close_loops=True,
        )
        if include_hatch:
            strokes.extend(
                _extract_hatch_strokes(
                    mask=mask,
                    hatch_spacing=hatch_spacing,
                    min_length_px=min_length_px,
                )
            )
        ordered_strokes = optimize_stroke_order(strokes)
        if ordered_strokes:
            p_color = palette_colors[pal_idx]
            layers.append(
                ColorLayer(
                    rgb=p_color.rgb,
                    swatch_xy=(p_color.screen_x, p_color.screen_y),
                    strokes=ordered_strokes,
                )
            )

    return layers, w, h


def _clip_segment_x(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    x0: float,
    x1: float,
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Clip segment A->B against vertical strip [x0, x1] using parametric clipping."""
    dx = bx - ax
    dy = by - ay
    t0, t1 = 0.0, 1.0

    for p, q in ((-dx, ax - x0), (dx, x1 - ax)):
        if abs(p) < 1e-12:
            if q < 0.0:
                return None
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return None
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return None
                if r < t1:
                    t1 = r

    if t1 - t0 < 1e-9:
        return None

    p0 = (ax + t0 * dx, ay + t0 * dy)
    p1 = (ax + t1 * dx, ay + t1 * dy)
    if math.hypot(p1[0] - p0[0], p1[1] - p0[1]) < 1e-6:
        return None
    return p0, p1


def slice_strokes_horizontal(
    strokes: Sequence[Stroke],
    num_slices: int,
) -> list[list[Stroke]]:
    """Split normalized [0, 1] strokes into `num_slices` vertical bands, remapping x to [0, 1]."""
    k = max(1, int(num_slices))
    if k == 1:
        return [[list(s) for s in strokes if len(s) >= 2]]

    result: list[list[Stroke]] = []
    for i in range(k):
        x0 = i / float(k)
        x1 = (i + 1) / float(k)
        band_w = x1 - x0
        band_strokes: list[Stroke] = []

        for stroke in strokes:
            if len(stroke) < 2:
                continue
            current_poly: Stroke = []
            for idx in range(1, len(stroke)):
                ax, ay = stroke[idx - 1]
                bx, by = stroke[idx]
                clipped = _clip_segment_x(ax, ay, bx, by, x0, x1)
                if clipped is None:
                    if len(current_poly) >= 2:
                        band_strokes.append(current_poly)
                    current_poly = []
                    continue

                (cx0, cy0), (cx1, cy1) = clipped
                rx0 = max(0.0, min(1.0, (cx0 - x0) / band_w))
                ry0 = max(0.0, min(1.0, cy0))
                rx1 = max(0.0, min(1.0, (cx1 - x0) / band_w))
                ry1 = max(0.0, min(1.0, cy1))

                if current_poly and math.hypot(current_poly[-1][0] - rx0, current_poly[-1][1] - ry0) < 1e-4:
                    current_poly.append((rx1, ry1))
                else:
                    if len(current_poly) >= 2:
                        band_strokes.append(current_poly)
                    current_poly = [(rx0, ry0), (rx1, ry1)]

            if len(current_poly) >= 2:
                band_strokes.append(current_poly)

        result.append(optimize_stroke_order(band_strokes))

    return result


def slice_color_layers(
    layers: Sequence[ColorLayer],
    num_slices: int,
) -> list[list[ColorLayer]]:
    """Slice multi-color layers horizontally across `num_slices` rotation bands."""
    k = max(1, int(num_slices))
    if k == 1:
        return [[
            ColorLayer(rgb=layer.rgb, swatch_xy=layer.swatch_xy, strokes=[list(s) for s in layer.strokes])
            for layer in layers
            if layer.strokes
        ]]

    sections: list[list[ColorLayer]] = [[] for _ in range(k)]
    for layer in layers:
        sliced = slice_strokes_horizontal(layer.strokes, k)
        for sec_idx, sec_strokes in enumerate(sliced):
            if sec_strokes:
                sections[sec_idx].append(
                    ColorLayer(
                        rgb=layer.rgb,
                        swatch_xy=layer.swatch_xy,
                        strokes=sec_strokes,
                    )
                )
    return sections


def fit_strokes_to_box(
    strokes: Sequence[Stroke],
    img_w: int,
    img_h: int,
    box_w: int,
    box_h: int,
    keep_aspect: bool = True,
) -> list[Stroke]:
    """Remap [0, 1] image strokes into [0, 1] coordinates of a target box."""
    if not keep_aspect or img_w <= 0 or img_h <= 0 or box_w <= 0 or box_h <= 0:
        return [list(s) for s in strokes]

    img_aspect = img_w / float(img_h)
    box_aspect = box_w / float(box_h)

    if img_aspect > box_aspect:
        scale_x = 1.0
        scale_y = box_aspect / img_aspect
    else:
        scale_x = img_aspect / box_aspect
        scale_y = 1.0

    off_x = (1.0 - scale_x) * 0.5
    off_y = (1.0 - scale_y) * 0.5

    return [
        [(off_x + nx * scale_x, off_y + ny * scale_y) for nx, ny in stroke]
        for stroke in strokes
    ]


def fit_color_layers_to_box(
    layers: Sequence[ColorLayer],
    img_w: int,
    img_h: int,
    box_w: int,
    box_h: int,
    keep_aspect: bool = True,
) -> list[ColorLayer]:
    """Fit all ColorLayer strokes into [0, 1] coordinates of a target box."""
    return [
        ColorLayer(
            rgb=layer.rgb,
            swatch_xy=layer.swatch_xy,
            strokes=fit_strokes_to_box(
                layer.strokes,
                img_w=img_w,
                img_h=img_h,
                box_w=box_w,
                box_h=box_h,
                keep_aspect=keep_aspect,
            ),
        )
        for layer in layers
    ]


def estimate_draw_time_sec(
    strokes: Sequence[Stroke],
    rect_w: int,
    rect_h: int,
    step_px: float = 2.5,
    step_delay_ms: float = 4.0,
    down_delay_ms: float = 12.0,
    stroke_pause_ms: float = 18.0,
) -> float:
    """Estimate total drawing duration in seconds for UI display."""
    if not strokes:
        return 0.0

    step_px = max(1.0, float(step_px))
    total_steps = 0
    for stroke in strokes:
        for i in range(1, len(stroke)):
            dx = (stroke[i][0] - stroke[i - 1][0]) * rect_w
            dy = (stroke[i][1] - stroke[i - 1][1]) * rect_h
            dist = math.hypot(dx, dy)
            if dist >= 0.2:
                total_steps += max(1, int(math.ceil(dist / step_px)))

    per_stroke_ms = 8.0 + 2.0 * down_delay_ms + stroke_pause_ms
    total_ms = total_steps * step_delay_ms + len(strokes) * per_stroke_ms
    return total_ms / 1000.0
