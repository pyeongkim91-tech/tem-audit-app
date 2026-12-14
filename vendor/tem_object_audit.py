#!/usr/bin/env python3
"""Object-audited PSD pipeline for the 2026-07-23 JEM-2100F BMP dataset.

The raw JEOL BMP files contain a 512 px-high STEM image followed by a 56 px
annotation band. Pixel calibration is recovered independently from the 20 nm
scale bar embedded in each BMP. The two 1.5M images are retained as
cross-magnification checks and excluded from the primary 1.2M pooled PSD.

v134 (2026-12-03) adds a second input contract, selected per dataset with the
config key ``input_format``: ``"dm"`` reads Gatan DM4/DM3 files natively.
Pixel calibration then comes from the DM tag pixel size (x direction; the
y size is recorded in the manifest and a >1% x/y mismatch aborts), and the
intensity mapping is a fixed full-range min-max linear map to the 0-255
float scale with no clipping and no quantization — all clipping decisions
remain inside the frozen ``preprocess``. The measurement method
(preprocess/segment/accept thresholds) is unchanged for both contracts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import patheffects
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from scipy import stats
from skimage import feature, measure, morphology, segmentation
from skimage.exposure import rescale_intensity
from skimage.filters import gaussian, threshold_otsu
from skimage.filters.thresholding import apply_hysteresis_threshold


# ---------------------------------------------------------------------------
# DATASET IDENTITY  — populated from --config JSON at runtime (see configs/).
# The MEASUREMENT METHOD (preprocess/segment/accept thresholds) below is FROZEN
# and identical across datasets: it is the benchmarked integrity standard.
# Only these identity globals change per dataset.
# ---------------------------------------------------------------------------
CONDITION_MAP: dict[str, tuple[str, str]] = {}   # prefix -> (code, label)
CONDITIONS: list[str] = []                        # ordered condition codes
COLORS: dict[str, str] = {}                       # code -> hex
DATA_HEIGHT = 512                                 # image rows above the JEOL annotation band
SCALE_NM = 20.0                                   # embedded scale-bar length (nm)
FIELD_EXCLUSIONS: dict[str, str] = {}             # image_key -> reason
PRIMARY_MAG = 1_200_000                           # magnification of the pooled primary set
EXPECTED_COUNT: int | None = None                 # optional sanity count of BMP fields
BMP_SHAPE: tuple[int, int] | None = None          # optional exact (rows, cols) guard
REPRESENTATIVES: dict[str, str] = {}              # code -> image_key for Figure 1
CROSS_MAG: list[str] | None = None                # [primary_key, technical_key] for Figure 3, or None
INPUT_FORMAT = "bmp"                              # "bmp" (JEOL BMP+sidecar) or "dm" (DM4/DM3 native, v134)

_DEFAULT_COLORS = ["#777777", "#2589D9", "#1F9D45", "#F28500", "#EA3636",
                   "#8E44AD", "#16A085", "#D35400", "#2C3E50", "#C0392B"]


def load_config(path: Path) -> dict:
    """Load dataset-identity config and populate module globals. Method params
    are NOT taken from config — they are frozen in code."""
    global CONDITION_MAP, CONDITIONS, COLORS, DATA_HEIGHT, SCALE_NM
    global FIELD_EXCLUSIONS, PRIMARY_MAG, EXPECTED_COUNT, BMP_SHAPE
    global REPRESENTATIVES, CROSS_MAG, INPUT_FORMAT
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    INPUT_FORMAT = str(cfg.get("input_format", "bmp")).strip().lower()
    if INPUT_FORMAT not in ("bmp", "dm"):
        raise ValueError(f"Unknown input_format {INPUT_FORMAT!r} (expected 'bmp' or 'dm')")
    conds = cfg["conditions"]  # list of {prefix, code, label, [color]}
    CONDITION_MAP = {str(c["prefix"]): (c["code"], c["label"]) for c in conds}
    CONDITIONS = [c["code"] for c in conds]
    COLORS = {
        c["code"]: c.get("color", _DEFAULT_COLORS[i % len(_DEFAULT_COLORS)])
        for i, c in enumerate(conds)
    }
    DATA_HEIGHT = int(cfg.get("data_height_px", 512))
    SCALE_NM = float(cfg.get("scale_bar_nm", 20.0))
    FIELD_EXCLUSIONS = dict(cfg.get("field_exclusions", {}))
    PRIMARY_MAG = int(cfg.get("primary_magnification", 1_200_000))
    EXPECTED_COUNT = cfg.get("expected_field_count")
    shape = cfg.get("bmp_shape")
    BMP_SHAPE = tuple(shape) if shape else None
    REPRESENTATIVES = dict(cfg.get("representative_fields", {}))
    CROSS_MAG = cfg.get("cross_magnification_pair")  # or None
    return cfg


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True,
                        help="dataset-identity JSON (see configs/_TEMPLATE.json)")
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--actions", type=Path)
    parser.add_argument("--bootstrap", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=20260723)
    return parser.parse_args()


def configure_plotting() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "DejaVu Sans"],
            "font.size": 7,
            "axes.titlesize": 8,
            "axes.labelsize": 7,
            "xtick.labelsize": 6.5,
            "ytick.labelsize": 6.5,
            "legend.fontsize": 6.5,
            "axes.linewidth": 0.8,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )


def ensure_dirs(root: Path) -> dict[str, Path]:
    dirs = {
        "root": root,
        "config": root / "00_CONFIG_AND_MANIFEST",
        "review": root / "01_OBJECT_AUDIT",
        "qc": root / "01_OBJECT_AUDIT" / "qc_overlays",
        "contact": root / "01_OBJECT_AUDIT" / "contact_sheets",
        "quadrants": root / "01_OBJECT_AUDIT" / "quadrants",
        "risk": root / "01_OBJECT_AUDIT" / "risk_atlas",
        "tables": root / "02_RESULTS" / "tables",
        "masks": root / "02_RESULTS" / "label_masks",
        "figures": root / "03_FIGURES",
        "docs": root / "04_DOCUMENTATION",
        "logs": root / "05_LOGS",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_metadata(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.exists():
        return data
    for line in path.read_text(errors="replace").splitlines():
        match = re.match(r"^\$+([A-Z0-9_]+)\s+(.*)$", line.strip())
        if match:
            data[match.group(1)] = match.group(2).strip()
    return data


def detect_scale_bar(full: np.ndarray) -> tuple[float, dict]:
    """Return nm/px from the white 20 nm JEOL scale bar."""
    band = full[DATA_HEIGHT:, :]
    white = band >= 245
    labels = measure.label(white, connectivity=2)
    candidates = []
    for region in measure.regionprops(labels):
        y0, x0, y1, x1 = region.bbox
        width = x1 - x0
        height = y1 - y0
        if x0 < 240 or width < 55 or width > 150 or height < 2 or height > 18:
            continue
        fill = region.area / (width * height)
        score = width * fill - abs(height - 8) * 2
        candidates.append((score, region))
    if not candidates:
        raise RuntimeError("20 nm scale bar not detected")
    region = max(candidates, key=lambda item: item[0])[1]
    y0, x0, y1, x1 = region.bbox
    width_px = x1 - x0
    return SCALE_NM / width_px, {
        "scale_bar_x0": x0,
        "scale_bar_x1": x1,
        "scale_bar_y0_full": DATA_HEIGHT + y0,
        "scale_bar_y1_full": DATA_HEIGHT + y1,
        "scale_bar_width_px": width_px,
    }


_DM_UNIT_TO_NM = {"pm": 1e-3, "nm": 1.0, "µm": 1e3, "μm": 1e3, "um": 1e3, "mm": 1e6}


def _dm_axis_scale_nm(axis, path: Path) -> float:
    unit = str(axis.units).strip()
    if unit not in _DM_UNIT_TO_NM:
        raise RuntimeError(f"Unsupported DM axis unit {unit!r} in {path}")
    scale = float(axis.scale) * _DM_UNIT_TO_NM[unit]
    if not np.isfinite(scale) or scale <= 0:
        raise RuntimeError(f"Invalid DM pixel size in {path}")
    return scale


def read_dm_field(path: Path) -> dict:
    """Read one DM4/DM3 file (v134 ingest). Returns the raw 2D array plus the
    tag-derived calibration. Pixel size is the measurement basis: a missing
    or unknown-unit axis calibration, >1% x/y anisotropy, a missing 2D
    signal, or non-finite data all abort with an explicit error — there is
    no fallback. Magnification/voltage default like the BMP sidecar path
    (0 / NaN) when the tags are absent."""
    import hyperspy.api as hs

    loaded = hs.load(str(path))
    signals = loaded if isinstance(loaded, list) else [loaded]
    chosen = None
    chosen_index = -1
    for index, sig in enumerate(signals):
        if sig.axes_manager.signal_dimension == 2:
            chosen = sig
            chosen_index = index
            break
    if chosen is None:
        raise RuntimeError(f"No 2D signal in DM file: {path}")
    data = np.asarray(chosen.data)
    if data.ndim != 2:
        raise RuntimeError(f"DM signal is not a 2D array in {path}: shape {data.shape}")
    if not np.all(np.isfinite(data.astype(np.float64))):
        raise RuntimeError(f"DM image contains non-finite values: {path}")
    signal_axes = list(chosen.axes_manager.signal_axes)

    def _pick(name: str, size: int):
        for axis in signal_axes:
            if str(axis.name).strip().lower() == name:
                return axis
        for axis in signal_axes:
            if axis.size == size:
                return axis
        return None

    x_axis = _pick("x", data.shape[1])
    y_axis = _pick("y", data.shape[0])
    if x_axis is None or y_axis is None:
        raise RuntimeError(f"DM file lacks calibrated x/y axes: {path}")
    pixel_x_nm = _dm_axis_scale_nm(x_axis, path)
    pixel_y_nm = _dm_axis_scale_nm(y_axis, path)
    if abs(pixel_y_nm - pixel_x_nm) / pixel_x_nm > 0.01:
        raise RuntimeError(
            f"Anisotropic DM pixel size in {path}: x={pixel_x_nm} nm, y={pixel_y_nm} nm"
        )
    try:
        magnification = int(
            round(float(chosen.metadata.Acquisition_instrument.TEM.magnification))
        )
    except (AttributeError, KeyError, TypeError, ValueError):
        magnification = 0
    if magnification <= 0:
        magnification = 0
    try:
        voltage_kv = float(chosen.metadata.Acquisition_instrument.TEM.beam_energy)
    except (AttributeError, KeyError, TypeError, ValueError):
        voltage_kv = float("nan")
    try:
        signal_name = str(chosen.metadata.General.title)
    except (AttributeError, KeyError, TypeError, ValueError):
        signal_name = ""
    return {
        "data": data,
        "pixel_size_x_nm": pixel_x_nm,
        "pixel_size_y_nm": pixel_y_nm,
        "magnification": magnification,
        "voltage_kv": voltage_kv,
        "signal_name": signal_name,
        "signal_index": chosen_index,
        "n_signals": len(signals),
        "dtype": str(data.dtype),
        "shape": data.shape,
    }


def linear_map_dm(array: np.ndarray) -> np.ndarray:
    """The fixed v134 DM intensity mapping: full-range min-max linear map to
    the 0-255 float scale. No percentile cut, no clipping, no quantization —
    the frozen preprocess owns every clipping decision downstream."""
    x = np.asarray(array, dtype=np.float64)
    if not np.all(np.isfinite(x)):
        raise RuntimeError("DM image contains non-finite values")
    x_min = float(x.min())
    x_max = float(x.max())
    if x_max <= x_min:
        raise RuntimeError("DM image is constant (max == min); linear mapping undefined")
    return ((x - x_min) * (255.0 / (x_max - x_min))).astype(np.float32)


def load_field_array(row: pd.Series) -> np.ndarray:
    """Load one field's data array (annotation band removed). BMP behaviour
    is byte-identical to the frozen pipeline; DM returns the linearly
    mapped float array."""
    if INPUT_FORMAT == "dm":
        return linear_map_dm(read_dm_field(Path(row.bmp_path))["data"])
    full = np.asarray(Image.open(row.bmp_path).convert("L"))
    return full[:DATA_HEIGHT]


def _finalize_inventory(rows: list[dict], dm_fields: dict[str, dict]) -> pd.DataFrame:
    """Guarantee the shared manifest schema (v134 column contract): BMP and
    DM inventories carry the same columns in the same order; the seven
    ingest columns are appended here for both."""
    for row in rows:
        field = dm_fields.get(row["image_key"])
        row["scale_source"] = "dm_tag" if field is not None else "scale_bar"
        row["dm_pixel_size_x_nm"] = (
            field["pixel_size_x_nm"] if field is not None else float("nan")
        )
        row["dm_pixel_size_y_nm"] = (
            field["pixel_size_y_nm"] if field is not None else float("nan")
        )
        row["dm_signal_index"] = field["signal_index"] if field is not None else float("nan")
        row["dm_n_signals"] = field["n_signals"] if field is not None else float("nan")
        row["dm_dtype"] = field["dtype"] if field is not None else ""
        row["dm_shape"] = (
            f"{field['shape'][0]}x{field['shape'][1]}" if field is not None else ""
        )
    return pd.DataFrame(rows)


def _inventory_dm(dataset_root: Path) -> pd.DataFrame:
    stem_dir = dataset_root / "STEM"
    paths = [
        p
        for p in (
            *stem_dir.glob("*.dm4"),
            *stem_dir.glob("*.dm3"),
            *stem_dir.glob("*.DM4"),
            *stem_dir.glob("*.DM3"),
        )
        if re.fullmatch(r"\d+-\d+", p.stem) and p.stem.split("-")[0] in CONDITION_MAP
    ]
    paths.sort(key=lambda p: tuple(int(x) for x in p.stem.split("-")))
    rows = []
    dm_fields: dict[str, dict] = {}
    for path in paths:
        match = re.fullmatch(r"(\d+)-(\d+)", path.stem)
        condition_no, field_no = match.groups()
        condition, label = CONDITION_MAP[condition_no]
        field = read_dm_field(path)
        dm_fields[path.stem] = field
        mag = field["magnification"]
        rows.append(
            {
                "image_key": path.stem,
                "condition_no": int(condition_no),
                "condition": condition,
                "condition_label": label,
                "field_no": int(field_no),
                "bmp_path": str(path.resolve()),
                "txt_path": "",
                "bmp_sha256": sha256_file(path),
                "txt_sha256": "",
                "magnification": mag,
                "accelerating_voltage_kV": field["voltage_kv"],
                "signal": field["signal_name"],
                "pixel_size_nm": field["pixel_size_x_nm"],
                "primary_1p2M": mag == PRIMARY_MAG,
                "analysis_included": mag == PRIMARY_MAG and path.stem not in FIELD_EXCLUSIONS,
                "field_qc_reason": FIELD_EXCLUSIONS.get(
                    path.stem,
                    "" if mag == PRIMARY_MAG else "off-primary-magnification cross-check",
                ),
                "scale_bar_x0": float("nan"),
                "scale_bar_x1": float("nan"),
                "scale_bar_y0_full": float("nan"),
                "scale_bar_y1_full": float("nan"),
                "scale_bar_width_px": float("nan"),
            }
        )
    return _finalize_inventory(rows, dm_fields)


def inventory(dataset_root: Path) -> pd.DataFrame:
    if INPUT_FORMAT == "dm":
        return _inventory_dm(dataset_root)
    stem_dir = dataset_root / "STEM"
    rows = []
    for bmp in sorted(stem_dir.glob("*.bmp"), key=lambda p: tuple(int(x) for x in p.stem.split("-"))):
        match = re.fullmatch(r"(\d+)-(\d+)", bmp.stem)
        if not match or match.group(1) not in CONDITION_MAP:
            continue
        condition_no, field_no = match.groups()
        condition, label = CONDITION_MAP[condition_no]
        txt = bmp.with_suffix(".txt")
        meta = read_metadata(txt)
        full = np.asarray(Image.open(bmp).convert("L"))
        if BMP_SHAPE is not None and full.shape != BMP_SHAPE:
            raise RuntimeError(f"Unexpected BMP shape {full.shape} (expected {BMP_SHAPE}): {bmp}")
        pixel_nm, scale = detect_scale_bar(full)
        mag = int(meta.get("CM_MAG", "0") or 0)
        rows.append(
            {
                "image_key": bmp.stem,
                "condition_no": int(condition_no),
                "condition": condition,
                "condition_label": label,
                "field_no": int(field_no),
                "bmp_path": str(bmp.resolve()),
                "txt_path": str(txt.resolve()) if txt.exists() else "",
                "bmp_sha256": sha256_file(bmp),
                "txt_sha256": sha256_file(txt) if txt.exists() else "",
                "magnification": mag,
                "accelerating_voltage_kV": float(meta.get("CM_ACCEL_VOLT", "nan")),
                "signal": meta.get("CM_SIGNAL", ""),
                "pixel_size_nm": pixel_nm,
                "primary_1p2M": mag == PRIMARY_MAG,
                "analysis_included": mag == PRIMARY_MAG and bmp.stem not in FIELD_EXCLUSIONS,
                "field_qc_reason": FIELD_EXCLUSIONS.get(
                    bmp.stem,
                    "" if mag == PRIMARY_MAG else "off-primary-magnification cross-check",
                ),
                **scale,
            }
        )
    return _finalize_inventory(rows, {})


def preprocess(image: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    raw = image.astype(np.float32)
    low, high = np.percentile(raw, [0.5, 99.7])
    clipped = np.clip(raw, low, high)
    background = gaussian(clipped, sigma=28.0, preserve_range=True)
    corrected = clipped - background
    c_low, c_high = np.percentile(corrected, [2.0, 99.6])
    corrected = rescale_intensity(
        np.clip(corrected, c_low, c_high), in_range=(c_low, c_high), out_range=(0.0, 1.0)
    ).astype(np.float32)
    display = rescale_intensity(clipped, in_range=(low, high), out_range=(0.0, 1.0)).astype(
        np.float32
    )
    return corrected, display


def segment_image(preprocessed: np.ndarray, pixel_nm: float) -> dict:
    smoothed = gaussian(preprocessed, sigma=1.0, preserve_range=True)
    otsu = float(threshold_otsu(smoothed))
    low = max(0.05, otsu * 0.84)
    high = max(low + 0.025, otsu * 1.05)
    foreground = apply_hysteresis_threshold(smoothed, low, min(high, 0.98))
    foreground = morphology.remove_small_objects(foreground, max_size=17)
    foreground = morphology.remove_small_holes(foreground, max_size=19)
    foreground = morphology.closing(foreground, morphology.disk(1))

    components = measure.label(foreground, connectivity=2)
    border = np.unique(
        np.concatenate([components[0], components[-1], components[:, 0], components[:, -1]])
    )
    marker_mask = foreground & ~np.isin(components, border[border > 0])
    distance_px = ndi.distance_transform_edt(foreground)
    distance_nm = distance_px * pixel_nm
    min_distance_px = max(5, int(round(2.7 / pixel_nm)))
    peaks = feature.peak_local_max(
        distance_nm,
        labels=marker_mask,
        min_distance=min_distance_px,
        threshold_abs=1.20,
        exclude_border=False,
    )
    marked_components = set(components[peaks[:, 0], peaks[:, 1]]) if len(peaks) else set()
    supplemental = []
    for region in measure.regionprops(components, intensity_image=distance_px):
        if region.label in border or region.label in marked_components or region.area < 24:
            continue
        coords = region.coords
        radii = distance_px[coords[:, 0], coords[:, 1]]
        if float(radii.max() * pixel_nm) >= 1.20:
            supplemental.append(coords[int(np.argmax(radii))])
    if supplemental:
        peaks = np.vstack([peaks, np.asarray(supplemental)]) if len(peaks) else np.asarray(supplemental)
    if len(peaks) == 0:
        return {
            "smoothed": smoothed,
            "foreground": foreground,
            "distance_px": distance_px,
            "centers": np.empty((0, 2), dtype=int),
            "labels": np.zeros_like(foreground, dtype=np.int32),
            "otsu": otsu,
            "low": low,
            "high": high,
        }
    peaks = np.asarray(sorted((int(y), int(x)) for y, x in peaks), dtype=int)
    markers = np.zeros(foreground.shape, dtype=np.int32)
    for idx, (y, x) in enumerate(peaks, 1):
        markers[y, x] = idx
    active_components = np.unique(components[peaks[:, 0], peaks[:, 1]])
    active_mask = np.isin(components, active_components[active_components > 0])
    distance_norm = distance_px / max(float(distance_px.max()), 1.0)
    elevation = -(0.62 * smoothed + 0.38 * distance_norm)
    labels = segmentation.watershed(
        elevation, markers=markers, mask=active_mask, compactness=0.001
    ).astype(np.int32)
    return {
        "smoothed": smoothed,
        "foreground": foreground,
        "distance_px": distance_px,
        "centers": peaks,
        "labels": labels,
        "otsu": otsu,
        "low": low,
        "high": high,
    }


def local_ring_stats(
    image: np.ndarray, mask: np.ndarray, ring_inner: int = 2, ring_outer: int = 8
) -> tuple[float, float, float]:
    outer = morphology.dilation(mask, morphology.disk(ring_outer))
    inner = morphology.dilation(mask, morphology.disk(ring_inner))
    ring = outer & ~inner
    object_values = image[mask]
    ring_values = image[ring]
    if len(ring_values) < 5:
        return float("nan"), float("nan"), float("nan")
    contrast = float(object_values.mean() - ring_values.mean())
    noise = float(np.std(ring_values, ddof=1))
    snr = contrast / noise if noise > 0 else float("inf")
    return contrast, noise, snr


_PARTICLE_DTYPES = {
    "image_key": object, "condition": object, "condition_label": object,
    "field_no": "int64", "magnification": "int64",
    "primary_1p2M": bool, "analysis_included": bool, "field_qc_reason": object,
    "candidate_mask_label": "int64", "centroid_y_px": "float64",
    "centroid_x_px": "float64", "area_px": "int64", "area_nm2": "float64",
    "equivalent_diameter_nm": "float64", "square_equivalent_edge_nm": "float64",
    "feret_diameter_max_nm": "float64", "major_axis_nm": "float64",
    "minor_axis_nm": "float64", "feret_aspect_ratio": "float64",
    "eccentricity": "float64", "solidity": "float64", "circularity": "float64",
    "mean_intensity": "float64", "local_contrast": "float64",
    "local_noise_sd": "float64", "local_snr": "float64",
    "border_touching": bool, "accepted": bool, "rejection_reasons": object,
    "acceptance_override": object, "acceptance_override_reason": object,
}
_PARTICLE_COLUMNS = list(_PARTICLE_DTYPES)


def measure_particles(labels: np.ndarray, image: np.ndarray, pixel_nm: float, row: pd.Series) -> pd.DataFrame:
    rows = []
    area_factor = pixel_nm**2
    for region in measure.regionprops(labels, intensity_image=image):
        mask = labels == region.label
        area_nm2 = region.area * area_factor
        ecd = math.sqrt(4.0 * area_nm2 / math.pi)
        perimeter_nm = max(region.perimeter * pixel_nm, pixel_nm)
        circularity = 4.0 * math.pi * area_nm2 / (perimeter_nm**2)
        contrast, noise, snr = local_ring_stats(image, mask)
        minr, minc, maxr, maxc = region.bbox
        border_touching = minr == 0 or minc == 0 or maxr == labels.shape[0] or maxc == labels.shape[1]
        solidity = float(region.solidity)
        feret = float(region.feret_diameter_max * pixel_nm)
        minor = float(region.axis_minor_length * pixel_nm)
        major = float(region.axis_major_length * pixel_nm)
        aspect = major / minor if minor > 0 else float("nan")
        reasons = []
        if border_touching:
            reasons.append("border")
        if region.area < 42:
            reasons.append("area<42px")
        if ecd < 3.0:
            reasons.append("ECD<3nm")
        if ecd > 14.0:
            reasons.append("ECD>14nm")
        if circularity < 0.58:
            reasons.append("circularity<0.58")
        if solidity < 0.84:
            reasons.append("solidity<0.84")
        if not np.isfinite(contrast) or contrast < 0.045:
            reasons.append("contrast<0.045")
        if not np.isfinite(snr) or snr < 1.15:
            reasons.append("SNR<1.15")
        rows.append(
            {
                "image_key": row.image_key,
                "condition": row.condition,
                "condition_label": row.condition_label,
                "field_no": row.field_no,
                "magnification": row.magnification,
                "primary_1p2M": row.primary_1p2M,
                "analysis_included": row.analysis_included,
                "field_qc_reason": row.field_qc_reason,
                "candidate_mask_label": int(region.label),
                "centroid_y_px": float(region.centroid[0]),
                "centroid_x_px": float(region.centroid[1]),
                "area_px": int(region.area),
                "area_nm2": area_nm2,
                "equivalent_diameter_nm": ecd,
                "square_equivalent_edge_nm": math.sqrt(area_nm2),
                "feret_diameter_max_nm": feret,
                "major_axis_nm": major,
                "minor_axis_nm": minor,
                "feret_aspect_ratio": aspect,
                "eccentricity": float(region.eccentricity),
                "solidity": solidity,
                "circularity": circularity,
                "mean_intensity": float(region.intensity_mean),
                "local_contrast": contrast,
                "local_noise_sd": noise,
                "local_snr": snr,
                "border_touching": border_touching,
                "accepted": len(reasons) == 0,
                "rejection_reasons": ";".join(reasons),
                "acceptance_override": "",
                "acceptance_override_reason": "",
            }
        )
    if not rows:
        # v134 (C7): an empty candidate set still carries the full schema —
        # names, order AND dtypes — so downstream consumers (overlay,
        # concat, summaries) do not fail on a columnless frame or on
        # object-dtype boolean columns. Non-empty behaviour is unchanged.
        return pd.DataFrame(
            {name: pd.Series(dtype=dtype) for name, dtype in _PARTICLE_DTYPES.items()}
        )
    return pd.DataFrame(rows)


def apply_actions(
    labels: np.ndarray, particles: pd.DataFrame, actions: pd.DataFrame, image_key: str
) -> pd.DataFrame:
    out = particles.copy()
    if actions.empty:
        return out
    selected = actions.loc[actions["image_key"].astype(str) == image_key]
    for _, action in selected.iterrows():
        kind = str(action["action"]).strip().lower()
        y = float(action["y"])
        x = float(action["x"])
        distances = np.sqrt(
            (out["centroid_y_px"].to_numpy() - y) ** 2
            + (out["centroid_x_px"].to_numpy() - x) ** 2
        )
        idx = int(np.argmin(distances))
        if distances[idx] > 12:
            raise ValueError(f"Action target too far: {image_key} {kind} {(y, x)}")
        target = out.index[idx]
        if kind == "force_accept":
            out.loc[target, "accepted"] = True
            out.loc[target, "rejection_reasons"] = ""
        elif kind == "force_reject":
            out.loc[target, "accepted"] = False
            prior = str(out.loc[target, "rejection_reasons"])
            out.loc[target, "rejection_reasons"] = ";".join(
                value for value in [prior, "manual_force_reject"] if value
            )
        else:
            raise ValueError(f"Unsupported action in final pass: {kind}")
        out.loc[target, "acceptance_override"] = kind
        out.loc[target, "acceptance_override_reason"] = str(action.get("reason", ""))
    return out


def add_scale_bar(ax: plt.Axes, shape: tuple[int, int], pixel_nm: float) -> None:
    height, width = shape
    x1 = width * 0.95
    x0 = x1 - SCALE_NM / pixel_nm
    y = height * 0.94
    ax.plot([x0, x1], [y, y], color="white", lw=2.1, solid_capstyle="butt")
    text = ax.text(
        (x0 + x1) / 2,
        y - 7,
        "20 nm",
        color="white",
        ha="center",
        va="bottom",
        fontsize=7,
    )
    text.set_path_effects([patheffects.withStroke(linewidth=1.4, foreground="black")])


def save_overlay(
    path: Path,
    display: np.ndarray,
    labels: np.ndarray,
    particles: pd.DataFrame,
    row: pd.Series,
) -> None:
    fig, ax = plt.subplots(figsize=(5.12, 5.12))
    ax.imshow(display, cmap="gray", vmin=0, vmax=1)
    accepted = particles.set_index("candidate_mask_label")["accepted"].to_dict()
    for label_value in sorted(int(v) for v in np.unique(labels) if v > 0):
        color = "#00FF66" if bool(accepted.get(label_value, False)) else "#FF3B30"
        for contour in measure.find_contours(labels == label_value, 0.5):
            ax.plot(contour[:, 1], contour[:, 0], color=color, lw=0.62)
    add_scale_bar(ax, display.shape, row.pixel_size_nm)
    count = int(particles["accepted"].sum())
    status = "" if bool(row.analysis_included) else " | QC-only"
    ax.text(
        7,
        18,
        f"{row.image_key} | {row.condition} | N={count}{status}",
        color="white",
        fontsize=8,
        ha="left",
        va="top",
        path_effects=[patheffects.withStroke(linewidth=1.7, foreground="black")],
    )
    ax.axis("off")
    fig.subplots_adjust(0, 0, 1, 1)
    fig.savefig(path, dpi=200, facecolor="black")
    plt.close(fig)


def make_contact_sheet(paths: list[Path], out: Path, title: str, cols: int = 5) -> None:
    images = [Image.open(path).convert("RGB") for path in paths]
    if not images:
        return
    tile_w, tile_h = images[0].size
    rows = math.ceil(len(images) / cols)
    header = 40
    canvas = Image.new("RGB", (cols * tile_w, header + rows * tile_h), "white")
    draw = ImageDraw.Draw(canvas)
    draw.text((12, 11), title, fill="black", font=ImageFont.load_default())
    for idx, image in enumerate(images):
        x = (idx % cols) * tile_w
        y = header + (idx // cols) * tile_h
        canvas.paste(image, (x, y))
    canvas.save(out, dpi=(300, 300))


def make_quadrants(overlay: Path, out_dir: Path) -> None:
    image = Image.open(overlay).convert("RGB")
    width, height = image.size
    for idx, (x0, y0, x1, y1) in enumerate(
        [(0, 0, width // 2, height // 2), (width // 2, 0, width, height // 2),
         (0, height // 2, width // 2, height), (width // 2, height // 2, width, height)],
        start=1,
    ):
        crop = image.crop((x0, y0, x1, y1)).resize((width, height), Image.Resampling.NEAREST)
        crop.save(out_dir / f"{overlay.stem}__Q{idx}.png")


def field_summary(particles: pd.DataFrame, inventory_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, field in inventory_df.iterrows():
        group = particles.loc[particles["image_key"] == field.image_key]
        accepted = group.loc[group["accepted"]]
        rows.append(
            {
                "image_key": field.image_key,
                "condition": field.condition,
                "field_no": field.field_no,
                "magnification": field.magnification,
                "primary_1p2M": field.primary_1p2M,
                "analysis_included": field.analysis_included,
                "field_qc_reason": field.field_qc_reason,
                "candidate_count": len(group),
                "accepted_count": len(accepted),
                "rejected_count": int((~group["accepted"]).sum()),
                "accepted_mean_ecd_nm": float(accepted["equivalent_diameter_nm"].mean()),
                "accepted_sd_ecd_nm": float(accepted["equivalent_diameter_nm"].std(ddof=1)),
                "accepted_median_ecd_nm": float(accepted["equivalent_diameter_nm"].median()),
                "accepted_mean_edge_nm": float(accepted["square_equivalent_edge_nm"].mean()),
            }
        )
    return pd.DataFrame(rows)


def cluster_bootstrap(values_by_field: list[np.ndarray], iterations: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    output = np.empty(iterations)
    n_fields = len(values_by_field)
    for i in range(iterations):
        selected = rng.integers(0, n_fields, n_fields)
        means = []
        for field_idx in selected:
            values = values_by_field[int(field_idx)]
            sampled = values[rng.integers(0, len(values), len(values))]
            means.append(float(np.mean(sampled)))
        output[i] = np.mean(means)
    return output


def condition_summary(
    particles: pd.DataFrame, fields: pd.DataFrame, iterations: int, seed: int
) -> pd.DataFrame:
    rows = []
    labels_by_code = {code: label for code, label in CONDITION_MAP.values()}
    primary_particles = particles.loc[particles["analysis_included"] & particles["accepted"]]
    primary_fields = fields.loc[fields["analysis_included"]]
    for cond_idx, condition in enumerate(CONDITIONS):
        accepted = primary_particles.loc[primary_particles["condition"] == condition]
        keys = primary_fields.loc[primary_fields["condition"] == condition, "image_key"]
        values_by_field = [
            accepted.loc[accepted["image_key"] == key, "equivalent_diameter_nm"].to_numpy()
            for key in keys
        ]
        values_by_field = [values for values in values_by_field if len(values)]
        pooled = np.concatenate(values_by_field)
        field_means = np.asarray([np.mean(values) for values in values_by_field])
        boot = cluster_bootstrap(values_by_field, iterations, seed + cond_idx * 1009)
        sem = stats.sem(field_means) if len(field_means) > 1 else float("nan")
        tcrit = stats.t.ppf(0.975, len(field_means) - 1) if len(field_means) > 1 else float("nan")
        rows.append(
            {
                "condition": condition,
                "condition_label": labels_by_code[condition],
                "n_analyzed_fields": len(values_by_field),
                "N_particles": len(pooled),
                "pooled_mean_ecd_nm": float(np.mean(pooled)),
                "pooled_sd_ecd_nm": float(np.std(pooled, ddof=1)),
                "median_ecd_nm": float(np.median(pooled)),
                "D10_ecd_nm": float(np.quantile(pooled, 0.10)),
                "D90_ecd_nm": float(np.quantile(pooled, 0.90)),
                "CV_percent": float(np.std(pooled, ddof=1) / np.mean(pooled) * 100),
                "equal_field_mean_ecd_nm": float(np.mean(field_means)),
                "field_mean_sd_nm": float(np.std(field_means, ddof=1)),
                "field_mean_sem_nm": float(sem),
                "field_t_ci_low_nm": float(np.mean(field_means) - tcrit * sem),
                "field_t_ci_high_nm": float(np.mean(field_means) + tcrit * sem),
                "cluster_bootstrap_ci_low_nm": float(np.quantile(boot, 0.025)),
                "cluster_bootstrap_ci_high_nm": float(np.quantile(boot, 0.975)),
                "pooled_mean_square_edge_nm": float(
                    accepted["square_equivalent_edge_nm"].mean()
                ),
                "median_feret_aspect_ratio": float(
                    accepted["feret_aspect_ratio"].median()
                ),
                "fraction_AR_gt_1p5": float(
                    (accepted["feret_aspect_ratio"] > 1.5).mean()
                ),
            }
        )
    return pd.DataFrame(rows)


def field_level_tests(fields: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    primary = fields.loc[fields["analysis_included"]].dropna(subset=["accepted_mean_ecd_nm"])
    groups = [
        primary.loc[primary["condition"] == condition, "accepted_mean_ecd_nm"].to_numpy()
        for condition in CONDITIONS
    ]
    omnibus = pd.DataFrame(
        [
            {
                "test": "one-way ANOVA on field means (exploratory)",
                "statistic": stats.f_oneway(*groups).statistic,
                "p_value": stats.f_oneway(*groups).pvalue,
                "scope": "fields nested within one synthesis/grid per condition; not batch-level replication",
            },
            {
                "test": "Kruskal-Wallis on field means (exploratory)",
                "statistic": stats.kruskal(*groups).statistic,
                "p_value": stats.kruskal(*groups).pvalue,
                "scope": "fields nested within one synthesis/grid per condition; not batch-level replication",
            },
        ]
    )
    pair_rows = []
    pairs = []
    conditions = CONDITIONS
    for i, left in enumerate(conditions):
        for right in conditions[i + 1 :]:
            a = primary.loc[primary["condition"] == left, "accepted_mean_ecd_nm"].to_numpy()
            b = primary.loc[primary["condition"] == right, "accepted_mean_ecd_nm"].to_numpy()
            result = stats.ttest_ind(a, b, equal_var=False)
            pairs.append((left, right, float(result.statistic), float(result.pvalue), len(a), len(b)))
    ordered = sorted(enumerate(pairs), key=lambda item: item[1][3])
    adjusted = [0.0] * len(pairs)
    running = 0.0
    m = len(pairs)
    for rank, (original_idx, pair) in enumerate(ordered):
        value = min(1.0, pair[3] * (m - rank))
        running = max(running, value)
        adjusted[original_idx] = running
    for idx, pair in enumerate(pairs):
        left, right, statistic, p_value, n_left, n_right = pair
        a = primary.loc[
            primary["condition"] == left, "accepted_mean_ecd_nm"
        ].to_numpy()
        b = primary.loc[
            primary["condition"] == right, "accepted_mean_ecd_nm"
        ].to_numpy()
        difference = float(np.mean(a) - np.mean(b))
        var_a = float(np.var(a, ddof=1))
        var_b = float(np.var(b, ddof=1))
        se = math.sqrt(var_a / len(a) + var_b / len(b))
        welch_df = (var_a / len(a) + var_b / len(b)) ** 2 / (
            (var_a / len(a)) ** 2 / (len(a) - 1)
            + (var_b / len(b)) ** 2 / (len(b) - 1)
        )
        critical = stats.t.ppf(0.975, welch_df)
        pair_rows.append(
            {
                "condition_1": left,
                "condition_2": right,
                "n_fields_1": n_left,
                "n_fields_2": n_right,
                "field_mean_1_nm": float(np.mean(a)),
                "field_mean_2_nm": float(np.mean(b)),
                "difference_1_minus_2_nm": difference,
                "difference_ci_low_nm": difference - critical * se,
                "difference_ci_high_nm": difference + critical * se,
                "welch_t": statistic,
                "p_value": p_value,
                "p_holm": adjusted[idx],
                "scope": "field-level only; not independent synthesis-batch inference",
            }
        )
    return omnibus, pd.DataFrame(pair_rows)


def save_figure(fig: plt.Figure, stem: str, out_dir: Path) -> None:
    fig.savefig(out_dir / f"{stem}.png", dpi=600, facecolor="white")
    fig.savefig(out_dir / f"{stem}.pdf", facecolor="white")
    plt.close(fig)


def plot_size_summary(
    particles: pd.DataFrame, fields: pd.DataFrame, summary: pd.DataFrame, out_dir: Path
) -> None:
    conditions = CONDITIONS
    fig, axes = plt.subplots(
        1, 2, figsize=(7.2, 3.15), constrained_layout=True,
        gridspec_kw={"width_ratios": [1.23, 1.0]}
    )
    ax = axes[0]
    primary = particles.loc[particles["analysis_included"] & particles["accepted"]]
    _ecd = primary["equivalent_diameter_nm"]
    _lo = float(np.floor(_ecd.min() - 0.5)) if len(_ecd) else 2.5
    _hi = float(np.ceil(_ecd.max() + 0.5)) if len(_ecd) else 14.0
    bins = np.linspace(_lo, _hi, 39)
    for condition in conditions:
        values = primary.loc[primary["condition"] == condition, "equivalent_diameter_nm"]
        ax.hist(
            values,
            bins=bins,
            density=True,
            histtype="step",
            lw=1.15,
            color=COLORS[condition],
            label=f"{condition} (N={len(values)})",
        )
    ax.set_xlabel("Equivalent circular diameter (nm)")
    ax.set_ylabel("Probability density")
    ax.set_xlim(_lo, _hi)
    ax.legend(
        frameon=False, loc="upper left", ncol=1, fontsize=5.7,
        handlelength=1.8, handletextpad=0.5, borderaxespad=0.25
    )
    ax.spines[["top", "right"]].set_visible(False)
    ax.text(-0.16, 1.03, "a", transform=ax.transAxes, fontweight="bold", fontsize=9)

    ax = axes[1]
    primary_fields = fields.loc[fields["analysis_included"]]
    for x, condition in enumerate(conditions):
        values = primary_fields.loc[
            primary_fields["condition"] == condition, "accepted_mean_ecd_nm"
        ].to_numpy()
        jitter = np.linspace(-0.09, 0.09, len(values))
        ax.scatter(
            x + jitter,
            values,
            s=20,
            facecolors="white",
            edgecolors=COLORS[condition],
            linewidths=0.8,
            zorder=3,
        )
        row = summary.loc[summary["condition"] == condition].iloc[0]
        mean = row["equal_field_mean_ecd_nm"]
        low = row["cluster_bootstrap_ci_low_nm"]
        high = row["cluster_bootstrap_ci_high_nm"]
        ax.errorbar(
            x,
            mean,
            yerr=[[mean - low], [high - mean]],
            fmt="o",
            ms=5,
            color=COLORS[condition],
            capsize=2.5,
            lw=1.0,
            zorder=4,
        )
    ax.set_xticks(range(len(conditions)), conditions)
    ax.set_ylabel("Field-mean ECD (nm)")
    _fm = primary_fields["accepted_mean_ecd_nm"]
    ax.set_ylim(float(np.floor(_fm.min() - 1.0)), float(np.ceil(_fm.max() + 1.0)))
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#E5E5E5", lw=0.6)
    ax.text(-0.16, 1.03, "b", transform=ax.transAxes, fontweight="bold", fontsize=9)
    save_figure(fig, "Figure_02_PSD_and_field_level_size_summary", out_dir)


def plot_representatives(
    inventory_df: pd.DataFrame, fields: pd.DataFrame, dirs: dict[str, Path]
) -> None:
    conditions = CONDITIONS
    selected = []
    primary = fields.loc[fields["analysis_included"]].copy()
    for condition in conditions:
        group = primary.loc[primary["condition"] == condition].copy()
        preferred = REPRESENTATIVES.get(condition)
        if preferred and (group["image_key"] == preferred).any():
            row = group.loc[group["image_key"] == preferred].iloc[0]
        else:  # fall back to the field closest to the condition's field-mean
            target = group["accepted_mean_ecd_nm"].mean()
            row = group.iloc[(group["accepted_mean_ecd_nm"] - target).abs().argmin()]
        selected.append(row)
    condition_means = (
        primary.groupby("condition", sort=False)["accepted_mean_ecd_nm"].mean()
    )
    fig, axes = plt.subplots(1, len(conditions), figsize=(1.8 * len(conditions), 1.95))
    for ax, selected_row, condition in zip(axes, selected, conditions):
        inv = inventory_df.loc[inventory_df["image_key"] == selected_row.image_key].iloc[0]
        image = load_field_array(inv)
        low, high = np.percentile(image, [1.0, 99.5])
        display = np.clip((image.astype(float) - low) / max(high - low, 1.0), 0, 1)
        ax.imshow(display, cmap="gray", vmin=0, vmax=1)
        add_scale_bar(ax, display.shape, inv.pixel_size_nm)
        text = ax.text(
            0.04, 0.95,
            f"{condition}\n{condition_means[condition]:.2f} nm",
            transform=ax.transAxes, ha="left", va="top",
            color=COLORS[condition],
            fontweight="bold", fontsize=7.5,
        )
        text.set_path_effects(
            [patheffects.withStroke(linewidth=1.8, foreground="white")]
        )
        ax.axis("off")
    fig.subplots_adjust(left=0.006, right=0.994, bottom=0.015, top=0.985, wspace=0.025)
    save_figure(fig, "Figure_01_Representative_JEM2100F_STEM", dirs["figures"])


def shape_filter_sensitivity(particles: pd.DataFrame) -> pd.DataFrame:
    """Quantify whether elongated accepted contours change condition means."""
    primary = particles.loc[
        particles["analysis_included"] & particles["accepted"]
    ].copy()
    rows = []
    for label, limit in [("canonical", None), ("AR<=2.0", 2.0), ("AR<=1.8", 1.8)]:
        selected = primary if limit is None else primary.loc[
            primary["feret_aspect_ratio"] <= limit
        ]
        for condition in CONDITIONS:
            group = selected.loc[selected["condition"] == condition]
            field_means = group.groupby("image_key")["equivalent_diameter_nm"].mean()
            rows.append(
                {
                    "sensitivity_filter": label,
                    "condition": condition,
                    "particle_n": int(len(group)),
                    "field_n": int(field_means.size),
                    "pooled_mean_ecd_nm": float(group["equivalent_diameter_nm"].mean()),
                    "equal_field_mean_ecd_nm": float(field_means.mean()),
                }
            )
    return pd.DataFrame(rows)


def build_risk_table(particles: pd.DataFrame) -> pd.DataFrame:
    accepted = particles.loc[particles["accepted"]].copy()
    if accepted.empty:
        return accepted
    condition_q90 = accepted.groupby("condition")["equivalent_diameter_nm"].transform(
        lambda values: values.quantile(0.90)
    )
    accepted["risk_score"] = (
        (accepted["feret_aspect_ratio"] > 1.45).astype(int) * 2
        + (accepted["solidity"] < 0.84).astype(int) * 2
        + (accepted["equivalent_diameter_nm"] > condition_q90).astype(int)
        + (accepted["circularity"] < 0.55).astype(int)
    )
    return accepted.sort_values(
        ["risk_score", "equivalent_diameter_nm"], ascending=[False, False]
    )


def make_risk_atlases(
    risk: pd.DataFrame, inventory_df: pd.DataFrame, dirs: dict[str, Path]
) -> None:
    """Render high-risk accepted objects for explicit visual audit."""
    crop_size_raw = 88
    tile_w, tile_h = 180, 208
    cols, rows_per_page = 6, 5
    per_page = cols * rows_per_page
    font = ImageFont.load_default()
    for condition in CONDITIONS:
        selected = risk.loc[
            (risk["condition"] == condition) & risk["analysis_included"]
        ].head(60)
        for page_no, start in enumerate(range(0, len(selected), per_page), 1):
            page = selected.iloc[start : start + per_page]
            canvas = Image.new("RGB", (cols * tile_w, rows_per_page * tile_h), "white")
            draw = ImageDraw.Draw(canvas)
            cache: dict[str, Image.Image] = {}
            for slot, (_, particle) in enumerate(page.iterrows()):
                key = str(particle.image_key)
                if key not in cache:
                    cache[key] = Image.open(dirs["qc"] / f"{key}__QC.png").convert("RGB")
                source = cache[key]
                overlay_scale = source.width / DATA_HEIGHT
                x = int(round(particle.centroid_x_px * overlay_scale))
                y = int(round(particle.centroid_y_px * overlay_scale))
                crop_size = int(round(crop_size_raw * overlay_scale))
                half = crop_size // 2
                crop = source.crop((x - half, y - half, x + half, y + half))
                crop = crop.resize((tile_w, tile_w), Image.Resampling.NEAREST)
                crop_draw = ImageDraw.Draw(crop)
                center = tile_w // 2
                crop_draw.line((center - 7, center, center + 7, center), fill="#FFD400", width=2)
                crop_draw.line((center, center - 7, center, center + 7), fill="#FFD400", width=2)
                x0 = (slot % cols) * tile_w
                y0 = (slot // cols) * tile_h
                canvas.paste(crop, (x0, y0))
                caption = (
                    f"{key} L{int(particle.candidate_mask_label)} "
                    f"{particle.equivalent_diameter_nm:.2f} nm\n"
                    f"risk={int(particle.risk_score)} "
                    f"AR={particle.feret_aspect_ratio:.2f}"
                )
                draw.text((x0 + 4, y0 + tile_w + 4), caption, fill="black", font=font)
            out = dirs["risk"] / f"{condition}__accepted_risk_atlas_p{page_no}.png"
            canvas.save(out, dpi=(300, 300))


def plot_magnification_check(
    particles: pd.DataFrame, out_dir: Path
) -> None:
    """Compare the paired H5 field recorded at 1.2M and 1.5M."""
    keys = CROSS_MAG
    labels = [f"primary ({keys[0]})", f"cross-mag ({keys[1]})"]
    fig, axes = plt.subplots(1, 2, figsize=(6.2, 2.65), constrained_layout=True)
    ax = axes[0]
    bins = np.linspace(4.0, 9.5, 24)
    for key, label, color in zip(keys, labels, ["#777777", "#222222"]):
        values = particles.loc[
            (particles["image_key"] == key) & particles["accepted"],
            "equivalent_diameter_nm",
        ]
        ax.hist(
            values, bins=bins, density=True, histtype="step", lw=1.35,
            color=color, label=f"{label}, N={len(values)}"
        )
    ax.set_xlabel("Equivalent circular diameter (nm)")
    ax.set_ylabel("Probability density")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    ax.text(-0.14, 1.04, "a", transform=ax.transAxes, fontweight="bold", fontsize=9)

    ax = axes[1]
    means = []
    sds = []
    for key in keys:
        values = particles.loc[
            (particles["image_key"] == key) & particles["accepted"],
            "equivalent_diameter_nm",
        ]
        means.append(float(values.mean()))
        sds.append(float(values.std(ddof=1)))
    ax.errorbar([0, 1], means, yerr=sds, fmt="o", color="#555555", capsize=3, lw=1)
    ax.plot([0, 1], means, color="#AAAAAA", lw=0.8)
    ax.set_xticks([0, 1], ["1.2M", "1.5M"])
    ax.set_ylabel("Mean ECD ± SD (nm)")
    ax.set_ylim(0, max(np.asarray(means) + np.asarray(sds)) * 1.22)
    delta = (means[1] / means[0] - 1.0) * 100
    ax.text(
        0.5, 0.92, f"Mean difference: {delta:+.1f}%",
        transform=ax.transAxes, ha="center", va="top"
    )
    ax.spines[["top", "right"]].set_visible(False)
    ax.text(-0.14, 1.04, "b", transform=ax.transAxes, fontweight="bold", fontsize=9)
    save_figure(fig, "Figure_03_H5_cross_magnification_check", out_dir)


def main() -> None:
    args = parse_args()
    load_config(args.config)
    configure_plotting()
    dirs = ensure_dirs(args.out)
    inv = inventory(args.dataset_root)
    if EXPECTED_COUNT is not None and len(inv) != EXPECTED_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_COUNT} BMP fields, found {len(inv)}")
    inv.to_csv(dirs["config"] / "image_manifest.csv", index=False)

    actions_path = args.actions or (dirs["review"] / "review_actions.csv")
    if actions_path.exists():
        actions = pd.read_csv(actions_path).dropna(how="all")
    else:
        actions = pd.DataFrame(columns=["action", "image_key", "y", "x", "reason", "review_actor"])
        actions.to_csv(actions_path, index=False)

    particle_frames = []
    for index, row in inv.iterrows():
        raw = load_field_array(row)
        preprocessed, display = preprocess(raw)
        segmented = segment_image(preprocessed, row.pixel_size_nm)
        particles = measure_particles(
            segmented["labels"], preprocessed, row.pixel_size_nm, row
        )
        particles = apply_actions(segmented["labels"], particles, actions, row.image_key)
        particle_frames.append(particles)
        np.savez_compressed(
            dirs["masks"] / f"{row.image_key}__labels.npz",
            labels=segmented["labels"],
            foreground=segmented["foreground"],
            centers=segmented["centers"],
        )
        particles.to_csv(dirs["tables"] / f"{row.image_key}__particles.csv", index=False)
        overlay = dirs["qc"] / f"{row.image_key}__QC.png"
        save_overlay(overlay, display, segmented["labels"], particles, row)
        make_quadrants(overlay, dirs["quadrants"])
        print(
            f"{index + 1:02d}/{len(inv)} {row.image_key} {row.condition}: "
            f"{int(particles.accepted.sum())}/{len(particles)} accepted"
        )

    all_particles = pd.concat(particle_frames, ignore_index=True)
    all_particles.to_csv(dirs["tables"] / "all_candidates.csv", index=False)
    accepted = all_particles.loc[all_particles["accepted"]].copy()
    accepted.to_csv(dirs["tables"] / "accepted_particles.csv", index=False)
    accepted.loc[accepted["analysis_included"]].to_csv(
        dirs["tables"] / "accepted_particles_primary.csv", index=False
    )
    fields = field_summary(all_particles, inv)
    fields.to_csv(dirs["tables"] / "field_summary.csv", index=False)
    summary = condition_summary(all_particles, fields, args.bootstrap, args.seed)
    summary.to_csv(dirs["tables"] / "condition_summary_primary_1p2M.csv", index=False)
    shape_filter_sensitivity(all_particles).to_csv(
        dirs["tables"] / "shape_filter_sensitivity.csv", index=False
    )
    omnibus, pairwise = field_level_tests(fields)
    omnibus.to_csv(dirs["tables"] / "field_level_omnibus_tests.csv", index=False)
    pairwise.to_csv(dirs["tables"] / "field_level_pairwise_welch_holm.csv", index=False)
    risk = build_risk_table(all_particles)
    risk.to_csv(dirs["risk"] / "accepted_object_risk_ranking.csv", index=False)
    make_risk_atlases(risk, inv, dirs)

    for condition in CONDITIONS:
        paths = [
            dirs["qc"] / f"{key}__QC.png"
            for key in inv.loc[inv["condition"] == condition, "image_key"]
        ]
        make_contact_sheet(
            paths,
            dirs["contact"] / f"{condition}__all_fields_QC.png",
            f"{condition} object-audited initial/final QC",
            cols=5,
        )
    plot_representatives(inv, fields, dirs)
    plot_size_summary(all_particles, fields, summary, dirs["figures"])
    if CROSS_MAG:
        plot_magnification_check(all_particles, dirs["figures"])

    params = {
        "dataset_root": str(args.dataset_root.resolve()),
        "output_root": str(args.out.resolve()),
        "ingest": {
            "input_format": INPUT_FORMAT,
            "dm_intensity_mapping": (
                "linear_minmax_full_range_float_0_255" if INPUT_FORMAT == "dm" else None
            ),
            "scale_source": "dm_tag" if INPUT_FORMAT == "dm" else "scale_bar",
        },
        "raw_data_height_px": DATA_HEIGHT,
        "scale_bar_nm": SCALE_NM,
        "primary_magnification": PRIMARY_MAG,
        "excluded_from_primary_pool": inv.loc[~inv["analysis_included"], "image_key"].tolist(),
        "field_exclusion_reasons": {
            row.image_key: row.field_qc_reason
            for _, row in inv.loc[~inv["analysis_included"]].iterrows()
        },
        "uniform_segmentation": {
            "background_sigma_px": 28.0,
            "smoothing_sigma_px": 1.0,
            "hysteresis_low_otsu_scale": 0.84,
            "hysteresis_high_otsu_scale": 1.05,
            "min_center_distance_nm": 2.7,
            "min_center_radius_nm": 1.2,
        },
        "uniform_acceptance": {
            "min_area_px": 42,
            "ecd_nm": [3.0, 14.0],
            "min_circularity": 0.58,
            "min_solidity": 0.84,
            "min_local_contrast": 0.045,
            "min_local_snr": 1.15,
            "exclude_border": True,
        },
        "review_actions_file": str(actions_path.resolve()),
        "bootstrap_iterations": args.bootstrap,
        "seed": args.seed,
    }
    (dirs["config"] / "run_parameters.json").write_text(
        json.dumps(params, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
