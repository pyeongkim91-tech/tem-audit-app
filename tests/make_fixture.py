#!/usr/bin/env python3
"""Synthesize a minimal dataset the frozen analyzer accepts (we hope).

Layout (mirrors the analyzer's preconditions, vendor/RUNBOOK.md Stage 0):
  tests/fixture_dataset/STEM/<prefix>-<field>.bmp + .txt sidecar
  tests/fixture_dataset/fixture_config.json

BMP: 512 cols x 568 rows, 8-bit. Data area = top 512 rows (bright squares /
circles, ECD ~5-11 nm at 0.2 nm/px, on dark noisy background). Annotation
band = bottom 56 rows carrying a white scale-bar run (x0=380 >= 240,
width 100 px -> 20.0 nm, height 8 px) as detect_scale_bar() requires.
Sidecars carry $CM_MAG 1200000 (== config primary_magnification) and
$CM_ACCEL_VOLT 200 in the analyzer's $-prefixed metadata format.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent / "fixture_dataset"
STEM = ROOT / "STEM"
STEM.mkdir(parents=True, exist_ok=True)

W, H, DATA_H = 512, 568, 512
PRIMARY_MAG = 1_200_000


def make_field(seed: int, doublet: bool) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = 35.0 + rng.normal(0, 3.0, size=(H, W))
    img[DATA_H:, :] = 20.0  # annotation band
    draw_img = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "L")
    draw = ImageDraw.Draw(draw_img)
    # Scale bar: white run, width 100 px (= 20 nm at 0.2 nm/px), height 8 px.
    draw.rectangle([380, 536, 479, 543], fill=255)
    # Particles on a jittered grid (spacing ~100 px keeps them separated).
    sizes = [26, 32, 38, 30, 42, 28, 36, 24, 40, 33, 29, 37, 25, 34, 39, 27]
    k = 0
    for gy in (70, 170, 270, 370):
        for gx in (70, 175, 280, 390):
            size = sizes[k % len(sizes)]
            k += 1
            cx = gx + int(rng.integers(-12, 13))
            cy = gy + int(rng.integers(-12, 13))
            value = int(225 + rng.integers(0, 25))
            if k % 3 == 0:  # circle
                r = size / 2
                draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=value)
            else:  # square (cuboid-like)
                h = size / 2
                draw.rectangle([cx - h, cy - h, cx + h, cy + h], fill=value)
    if doublet:
        # Two overlapping circles -> one merged, high-AR object.
        draw.ellipse([200, 440, 240, 480], fill=240)
        draw.ellipse([222, 440, 262, 480], fill=240)
    return np.asarray(draw_img)


FIELDS = [("1", 1, 101, False), ("1", 2, 102, False), ("2", 1, 201, True), ("2", 2, 202, False)]
for prefix, field_no, seed, doublet in FIELDS:
    key = f"{prefix}-{field_no}"
    arr = make_field(seed, doublet)
    Image.fromarray(arr, "L").save(STEM / f"{key}.bmp")
    (STEM / f"{key}.txt").write_text(
        f"$CM_MAG {PRIMARY_MAG}\n$CM_ACCEL_VOLT 200\n$CM_SIGNAL DF\n",
        encoding="utf-8",
    )
    print("wrote", key)

config = {
    "dataset_name": "synthetic_fixture_gui_e2e",
    "instrument": "Synthetic fixture (GUI end-to-end test)",
    "conditions": [
        {"prefix": "1", "code": "SQA", "label": "Synthetic A", "color": "#2589D9"},
        {"prefix": "2", "code": "SQB", "label": "Synthetic B", "color": "#1F9D45"},
    ],
    "data_height_px": DATA_H,
    "scale_bar_nm": 20.0,
    "bmp_shape": [H, W],
    "primary_magnification": PRIMARY_MAG,
    "expected_field_count": 4,
    "field_exclusions": {},
    "representative_fields": {"SQA": "1-1", "SQB": "2-1"},
    "cross_magnification_pair": None,
}
(ROOT / "fixture_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
print("config:", ROOT / "fixture_config.json")
