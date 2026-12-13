"""Image-to-stroke vectorization pipeline for tattoo designs."""

from __future__ import annotations

import math
from typing import Sequence

import cv2
import numpy as np
from PIL import Image

Stroke = list[tuple[float, float]]


def load_image_gray(path: str, max_dim: int = 480) -> np.ndarray:
    """Load an image, composite transparency onto white, resize, and convert to grayscale."""
    with Image.open(path) as img:
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            composited = Image.alpha_composite(bg, rgba)
            gray_img = composited.convert("L")
        else:
            gray_img = img.convert("L")

        w, h = gray_img.size
        longest = max(w, h)
        if longest > max_dim and longest > 0:
            scale = max_dim / float(longest)
            new_w = max(1, int(round(w * scale)))
            new_h = max(1, int(round(h * scale)))
            gray_img = gray_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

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
