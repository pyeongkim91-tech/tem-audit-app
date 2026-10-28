"""Grain-size analysis core (Qt-free).

Implements FEATURE_SPEC (i18n + grain) sections 2.2-2.6:
input conversion, calibration, ROI input validation, the frozen
segmentation pipeline (flat-field ratio groove mask + adaptive-core
markers + ratio-surface watershed), ECD populations, plain segment
intercept (L-bar), per-grain measurements, and the synthetic fixture
generator used by gate G1.

Loader note: images are loaded with PIL (Image.open) rather than
skimage.io.imread because the spec's palette/tRNS contract (palette
transparency composited over black, like RGBA) requires the raw PIL
mode; the imageio/PIL plugin path behind imread collapses palette
transparency into palette colours. All conversion semantics follow
spec step 0 exactly.
"""
import hashlib
import json
import math

# Both micro spellings occur in print: U+00B5 (micro sign) and U+03BC
# (Greek mu). Accept both everywhere a unit is parsed.
MICRO_UNITS = ("µm", "μm", "um")


def unit_factor_nm(unit):
    """nm multiplier for a parsed unit token (None means nm). An
    unrecognized unit is an ERROR, never a silent nm: treating 'mm'
    or a typo as nm would judge a value at the wrong scale (r67)."""
    if unit is None or unit == "nm":
        return 1.0
    if unit in MICRO_UNITS:
        return 1000.0
    raise GrainError("bad_verbatim", f"unsupported unit token: {unit!r}")

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree
from skimage import filters, measure, morphology, segmentation
from skimage.feature import peak_local_max

DEFAULT_D_EXPECTED_NM = 300.0
DEFAULT_PRIOR_UPPER_NM = 2000.0
BG_SIGMA_FRAC = 0.08
SMOOTH_SIGMA_PX = 1.5
PEAK_MIN_DISTANCE = 3
CORE_TAU_FRAC = 0.35
WATERSHED_COMPACTNESS = 0.001
GATE_FRAC = 0.3
MIN_POPULATION_N = 30
MIN_SEGMENTS = 50


# The frozen error-code registry (spec 1.4): every GrainError code
# raised anywhere in the grain modules must be a member, asserted at
# construction time so an unregistered code can never reach a user —
# the i18n layer renders messages by code and treats unknown codes
# fail-closed, so a code invented at a raise site would surface as an
# unrenderable error exactly when the user needs the message.
ERROR_CODES = frozenset({
    "bad_calibration", "bad_config", "bad_digitization", "bad_json",
    "bad_roi", "bad_run_kind", "bad_verbatim", "batch_config_not_frozen",
    "calibration_image_mismatch", "float_range", "git_failed",
    "image_load_failed", "ineligible_image", "input_output_alias",
    "missing_input",
    "missing_modality", "modality_mismatch", "output_cleanup_failed",
    "registered_input_changed", "roi_image_mismatch",
    "signed_int_image", "tool_unavailable", "unsupported_image_format",
    "unsupported_image_mode",
})


class GrainError(Exception):
    """Hard error with a stable machine-readable code."""

    def __init__(self, code, message):
        if code not in ERROR_CODES:
            raise ValueError(f"unregistered GrainError code: {code!r}")
        super().__init__(message)
        self.code = code
        self.message = message


def rhu(x):
    """Round half up (spec operator freeze; never banker's rounding)."""
    return int(math.floor(float(x) + 0.5))


def canonical_json_bytes(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def labels_canonical_hash(labels):
    """Canonical label-array identity (spec 2.5): dtype | shape | raw bytes.

    Never the TIFF container bytes — serialization may vary across
    library versions while the segmentation is identical.
    """
    h = hashlib.sha256()
    h.update(str(labels.dtype).encode("ascii"))
    h.update(b"|")
    h.update(",".join(str(d) for d in labels.shape).encode("ascii"))
    h.update(b"|")
    h.update(np.ascontiguousarray(labels).tobytes())
    return h.hexdigest()


# ---------------------------------------------------------------- images

def load_image_gray(path):
    """Spec step 0: returns float array in [0, 1] (grayscale, BT.601 luma).

    Signed integer inputs are rejected; float inputs must already lie in
    [0, 1]; RGBA and palette-with-transparency are composited over black
    in [0, 1] space before luma.
    """
    try:
        im = Image.open(path)
    except Exception as e:
        raise GrainError("image_load_failed", f"cannot open image: {e}")
    if im.format not in ("PNG", "TIFF", "JPEG", "BMP"):
        # the frozen input contract (spec 2.3 step 0) names the
        # container formats; anything else (GIF, WebP, ...) is refused
        # rather than silently decoded (r73)
        raise GrainError("unsupported_image_format",
                         f"image format {im.format} is not in the "
                         f"registered set (PNG, TIFF, JPEG, BMP)")
    try:
        return _gray_from_open_image(im)
    except GrainError:
        raise
    except Exception as e:
        # a readable header with a truncated or corrupt payload
        # fails HERE, at decode time (np.asarray forces the load) --
        # that is the same coded load failure as an unopenable file,
        # never a raw Pillow/OSError leak (r79)
        raise GrainError("image_load_failed",
                         f"cannot decode image data: {e}")


def _gray_from_open_image(im):
    mode = im.mode
    if mode in ("I;16S", "I;16BS"):
        raise GrainError("signed_int_image",
                         f"signed integer image mode {mode} is rejected")
    if mode == "I":
        # PIL's plain "I" is a 32-bit signed CONTAINER that in practice
        # carries unsigned 16-bit rasters; judge the data, not the
        # container (spec step 0 rejects signed DATA). Values confined
        # to the uint16 range are accepted as such; a negative value
        # proves signed data; anything above the 16-bit range is
        # outside the frozen input scope.
        a = np.asarray(im)
        if a.size and int(a.min()) < 0:
            raise GrainError("signed_int_image",
                             "signed integer image data is rejected")
        if a.size and int(a.max()) > 65535:
            raise GrainError("unsupported_image_mode",
                             "image mode I with values above the 16-bit "
                             "range is outside the supported input scope")
        return a.astype(np.float64) / 65535.0
    if mode == "F":
        a = np.asarray(im, dtype=np.float64)
        if not np.all(np.isfinite(a)) or a.min() < 0.0 or a.max() > 1.0:
            raise GrainError("float_range",
                             "float image values must be finite and in [0,1]")
        return a
    if mode == "P":
        if "transparency" in im.info:
            rgba = np.asarray(im.convert("RGBA"), dtype=np.float64) / 255.0
            rgb = rgba[..., :3] * rgba[..., 3:4]
        else:
            rgb = np.asarray(im.convert("RGB"), dtype=np.float64) / 255.0
        return _luma(rgb)
    if mode in ("RGBA", "LA"):
        rgba = np.asarray(im.convert("RGBA"), dtype=np.float64) / 255.0
        rgb = rgba[..., :3] * rgba[..., 3:4]
        return _luma(rgb)
    if mode == "RGB":
        return _luma(np.asarray(im, dtype=np.float64) / 255.0)
    if mode in ("L", "I;16", "I;16B", "I;16L"):
        a = np.asarray(im)
        if a.dtype.kind == "i":
            raise GrainError("signed_int_image",
                             "signed integer image data is rejected")
        return a.astype(np.float64) / float(np.iinfo(a.dtype).max)
    if mode == "1":
        return np.asarray(im).astype(np.float64)
    # Everything else (CMYK, YCbCr, HSV, ...) is outside the frozen
    # step-0 scope (grayscale / RGB / RGBA / palette only) — fail closed.
    raise GrainError("unsupported_image_mode", f"unsupported image mode {mode}")


def _luma(rgb):
    return 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]


# ---------------------------------------------------------------- config

def default_config():
    return {
        "d_expected_nm": DEFAULT_D_EXPECTED_NM,
        "prior_upper_nm": DEFAULT_PRIOR_UPPER_NM,
        "bg_sigma_frac": BG_SIGMA_FRAC,
        "smooth_sigma_px": SMOOTH_SIGMA_PX,
        "peak_min_distance": PEAK_MIN_DISTANCE,
        "core_tau_frac": CORE_TAU_FRAC,
        "watershed_compactness": WATERSHED_COMPACTNESS,
        "gate_frac": GATE_FRAC,
    }


def config_hash(cfg):
    return sha256_hex(canonical_json_bytes(cfg))


def effective_calibration_hash(nm_per_px, u, method):
    """Hash of the effective calibration record {nm_per_px, u,
    method} (spec 2.5): the single formula the summary writer, the
    audit loader and finalize all use, so recorded provenance is
    always recomputed from values, never trusted as a string."""
    return sha256_hex(canonical_json_bytes(
        {"nm_per_px": float(nm_per_px), "u": float(u),
         "method": method}))


def validate_config(cfg):
    """Reject a config whose values cannot drive the frozen pipeline
    (spec 2.3, v84): every field must be a finite number inside its
    physical range. A NaN gate fraction or expected size otherwise
    flows into comparisons that all evaluate False and silently
    yields empty or partial populations instead of a coded error."""
    if not isinstance(cfg, dict):
        raise GrainError("bad_config", "config must be a JSON object")
    for key in ("d_expected_nm", "prior_upper_nm", "bg_sigma_frac",
                "smooth_sigma_px", "peak_min_distance", "core_tau_frac",
                "watershed_compactness", "gate_frac"):
        v = cfg.get(key)
        if not _is_finite_number(v):
            raise GrainError(
                "bad_config", f"config field {key} must be a finite number")
    if float(cfg["d_expected_nm"]) <= 0:
        raise GrainError("bad_config", "d_expected_nm must be positive")
    if float(cfg["prior_upper_nm"]) <= 0:
        raise GrainError("bad_config", "prior_upper_nm must be positive")
    if float(cfg["bg_sigma_frac"]) <= 0:
        raise GrainError("bad_config", "bg_sigma_frac must be positive")
    if float(cfg["smooth_sigma_px"]) <= 0:
        raise GrainError("bad_config", "smooth_sigma_px must be positive")
    if float(cfg["peak_min_distance"]) < 1:
        raise GrainError("bad_config", "peak_min_distance must be at least 1")
    if float(cfg["peak_min_distance"]) != int(float(cfg["peak_min_distance"])):
        raise GrainError(
            "bad_config",
            "peak_min_distance must be integral (it is an exact "
            "recorded parameter, not a derived pixel quantity)")
    if not 0.0 < float(cfg["core_tau_frac"]) < 1.0:
        raise GrainError("bad_config", "core_tau_frac must lie in (0, 1)")
    if float(cfg["watershed_compactness"]) < 0:
        raise GrainError("bad_config", "watershed_compactness must be >= 0")
    if not 0.0 < float(cfg["gate_frac"]) <= 1.0:
        raise GrainError("bad_config", "gate_frac must lie in (0, 1]")


# ---------------------------------------------------------------- calibration

def _is_finite_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def compute_calibration(cal, image_sha256, image_w, image_h):
    """Validate a per-image sidecar; returns (nm_per_px, u, method, bar_px).

    cal keys: {nm_per_px} (direct) or {bar: {px, value, unit, endpoints}},
    plus source / uncertainty_rel / image_sha256 / image_width / image_height.
    """
    if not isinstance(cal, dict):
        raise GrainError("bad_calibration", "calibration sidecar must be a JSON object")
    if cal.get("image_sha256") != image_sha256:
        raise GrainError("calibration_image_mismatch",
                         "sidecar image_sha256 does not match the image")
    if cal.get("image_width") != image_w or cal.get("image_height") != image_h:
        raise GrainError("calibration_image_mismatch",
                         "sidecar image dimensions do not match the image")
    if "bar" in cal and cal["bar"] is not None \
            and cal.get("nm_per_px") is not None:
        # the two methods are exclusive (spec 2.2): a sidecar
        # carrying both lets conflicting scale data pass silently
        raise GrainError("bad_calibration",
                         "sidecar must not carry both bar and nm_per_px")
    if "bar" in cal and cal["bar"] is not None:
        bar = cal["bar"]
        if not isinstance(bar, dict):
            raise GrainError("bad_calibration",
                             "bar must be a JSON object")
        px = bar.get("px")
        value = bar.get("value")
        unit = bar.get("unit")
        endpoints = bar.get("endpoints")
        if not _is_finite_number(px) or px <= 0:
            raise GrainError("bad_calibration", "bar px must be a positive finite number")
        if not _is_finite_number(value) or value <= 0:
            raise GrainError("bad_calibration", "bar value must be a positive finite number")
        if unit not in ("nm",) + MICRO_UNITS:
            raise GrainError("bad_calibration", "bar unit must be nm or µm")
        if not (isinstance(endpoints, (list, tuple)) and len(endpoints) == 2):
            raise GrainError("bad_calibration", "bar endpoints are required")
        pts = []
        for ep in endpoints:
            if not (isinstance(ep, (list, tuple)) and len(ep) == 2
                    and _is_finite_number(ep[0]) and _is_finite_number(ep[1])):
                raise GrainError("bad_calibration", "bar endpoints must be [x, y] numbers")
            x, y = float(ep[0]), float(ep[1])
            if not (0.0 <= x < image_w and 0.0 <= y < image_h):
                raise GrainError("bad_calibration",
                                 "bar endpoint lies outside the image domain")
            pts.append((x, y))
        dist = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
        if abs(dist - float(px)) > 0.01:
            raise GrainError("bad_calibration",
                             "bar endpoint distance does not match declared px")
        length_nm = float(value) * unit_factor_nm(unit)
        nm_per_px = length_nm / float(px)
        # endpoint click bound is +/-2 px PER COORDINATE (spec 2.2):
        # each endpoint may be off by up to 2*sqrt(2) px in magnitude,
        # so the separation can change by up to 4*sqrt(2) px worst case
        u = 4.0 * math.sqrt(2.0) / float(px)
        method = "bar"
        bar_px = float(px)
        declared = cal.get("uncertainty_rel")
        if declared is not None and (not _is_finite_number(declared)
                                     or abs(float(declared) - u) > 1e-9):
            raise GrainError("bad_calibration",
                             "declared uncertainty_rel disagrees with "
                             "u = 4*sqrt(2)/bar_px")
    elif _is_finite_number(cal.get("nm_per_px")):
        nm_per_px = float(cal["nm_per_px"])
        if nm_per_px <= 0:
            raise GrainError("bad_calibration", "nm_per_px must be positive")
        u = cal.get("uncertainty_rel")
        if not _is_finite_number(u):
            # the direct method's uncertainty must be DECLARED
            # (spec 2.2: "데이터셋에 선언된 추정 불확도" -- the 1%
            # figure is the UI/dataset declaration default, not a
            # core-level silent fallback; the frozen suite's
            # "direct without u" case fixes this reading)
            raise GrainError("bad_calibration",
                             "direct calibration requires a declared uncertainty_rel")
        u = float(u)
        method = "direct"
        bar_px = None
    else:
        raise GrainError("bad_calibration",
                         "sidecar must carry either bar or nm_per_px")
    if not (math.isfinite(nm_per_px) and nm_per_px > 0):
        raise GrainError("bad_calibration", "nm_per_px must be finite and positive")
    if not (0.0 <= u < 1.0) or not math.isfinite(u):
        raise GrainError("bad_calibration", "calibration uncertainty u must satisfy 0 <= u < 1")
    return nm_per_px, u, method, bar_px


def compute_dataset_calibration(cal):
    """Validate a dataset-default calibration (spec 2.2): a separate
    schema from the per-image sidecar -- scope must be "dataset" and
    image-binding fields must be ABSENT (their presence means the two
    kinds are being confused). Returns (nm_per_px, u, method, bar_px)
    like compute_calibration, except u is the DECLARED uncertainty:
    no bar endpoints exist at dataset level to derive it from."""
    if not isinstance(cal, dict):
        raise GrainError("bad_calibration",
                         "dataset calibration must be a JSON object")
    if cal.get("scope") != "dataset":
        raise GrainError("bad_calibration",
                         'dataset calibration must declare scope: "dataset"')
    if any(k in cal for k in ("image_sha256", "image_width", "image_height")):
        raise GrainError("bad_calibration",
                         "dataset calibration must not carry image binding fields")
    if "bar" in cal and cal["bar"] is not None \
            and cal.get("nm_per_px") is not None:
        raise GrainError("bad_calibration",
                         "dataset calibration must not carry both "
                         "bar and nm_per_px")
    if "bar" in cal and cal["bar"] is not None:
        bar = cal["bar"]
        if not isinstance(bar, dict):
            raise GrainError("bad_calibration",
                             "bar must be a JSON object")
        px, value, unit = bar.get("px"), bar.get("value"), bar.get("unit")
        if not _is_finite_number(px) or px <= 0:
            raise GrainError("bad_calibration", "bar px must be a positive finite number")
        if not _is_finite_number(value) or value <= 0:
            raise GrainError("bad_calibration", "bar value must be a positive finite number")
        if unit not in ("nm",) + MICRO_UNITS:
            raise GrainError("bad_calibration", "bar unit must be nm or µm")
        nm_per_px = float(value) * unit_factor_nm(unit) / float(px)
        method, bar_px = "bar", float(px)
    elif _is_finite_number(cal.get("nm_per_px")):
        nm_per_px = float(cal["nm_per_px"])
        method, bar_px = "direct", None
    else:
        raise GrainError("bad_calibration",
                         "dataset calibration must carry either bar or nm_per_px")
    u = cal.get("declared_uncertainty_rel", cal.get("uncertainty_rel"))
    if not _is_finite_number(u):
        raise GrainError("bad_calibration",
                         "dataset calibration requires declared_uncertainty_rel")
    u = float(u)
    if not (math.isfinite(nm_per_px) and nm_per_px > 0):
        raise GrainError("bad_calibration", "nm_per_px must be finite and positive")
    if not (0.0 <= u < 1.0) or not math.isfinite(u):
        raise GrainError("bad_calibration", "calibration uncertainty u must satisfy 0 <= u < 1")
    return nm_per_px, u, method, bar_px


def perturb_nm_per_px(nm_per_px, u, kind):
    """Frozen calibration perturbation (spec 4.4): the reciprocal interval
    endpoints. perturb_plus scales sizes UP: nm / (1 - u); perturb_minus
    scales them DOWN: nm / (1 + u). Single definition used by batch and
    finalize so the two can never drift apart."""
    if kind == "perturb_plus":
        return nm_per_px / (1.0 - u)
    if kind == "perturb_minus":
        return nm_per_px / (1.0 + u)
    raise GrainError("bad_run_kind", f"unknown perturbation kind {kind}")


# ---------------------------------------------------------------- ROI input

def validate_roi_input(roi_doc, image_w, image_h, primary=True):
    """Validate an ROI input document (spec 2.9).

    Returns (rect, doc) where rect = (x0, y0, x1, y1) in original pixels.
    """
    if not isinstance(roi_doc, dict):
        raise GrainError("bad_roi", "ROI input must be a JSON object")
    if roi_doc.get("image_sha256") is not None:
        # binding fields are checked by the caller against the actual image
        pass
    modality = roi_doc.get("modality")
    if modality is None:
        raise GrainError("missing_modality", "ROI input must declare modality")
    if primary and modality != "SE-SEM-top-view":
        raise GrainError("modality_mismatch",
                         "primary measurement requires modality SE-SEM-top-view")
    if "eligibility" not in roi_doc:
        elig = {}
    elif not isinstance(roi_doc["eligibility"], dict):
        raise GrainError("bad_roi",
                         "eligibility must be a JSON object")
    else:
        elig = roi_doc["eligibility"]
    if not (elig.get("grooves_continuous") is True and elig.get("full_coverage") is True):
        raise GrainError("ineligible_image",
                         "eligibility requires grooves_continuous and full_coverage")
    H, W = image_h, image_w
    roi = roi_doc.get("roi")
    strip = roi_doc.get("annotation_strip_bbox")
    confirmed = roi_doc.get("annotation_free_confirmed") is True

    def _check_rect(r, name):
        if not (isinstance(r, (list, tuple)) and len(r) == 4):
            raise GrainError("bad_roi", f"{name} must be [x0, y0, x1, y1]")
        vals = []
        for v in r:
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise GrainError("bad_roi", f"{name} coordinates must be finite numbers")
            if float(v) != int(v):
                raise GrainError("bad_roi", f"{name} coordinates must be integers")
            vals.append(int(v))
        x0, y0, x1, y1 = vals
        if not (0 <= x0 < x1 <= W and 0 <= y0 < y1 <= H):
            raise GrainError("bad_roi", f"{name} rectangle is outside the image domain")
        return (x0, y0, x1, y1)

    if primary:
        if strip is None:
            if not confirmed:
                raise GrainError("bad_roi",
                                 "full-panel primary ROI requires annotation_free_confirmed")
            if roi is not None:
                rect = _check_rect(roi, "roi")
                if rect != (0, 0, W, H):
                    raise GrainError("bad_roi",
                                     "primary ROI without a strip must be the full panel")
            rect = (0, 0, W, H)
        else:
            srect = _check_rect(strip, "annotation_strip_bbox")
            expanded = _expand_strip(srect, W, H)
            complement = _strip_complement(expanded, W, H)
            if complement is None:
                raise GrainError("bad_roi",
                                 "annotation strip must lie along a panel edge")
            if roi is None:
                raise GrainError("bad_roi",
                                 "ROI is required when an annotation strip is excluded")
            rect = _check_rect(roi, "roi")
            if rect != complement:
                raise GrainError("bad_roi",
                                 "primary ROI must equal the strip complement rectangle")
    else:
        if roi is None:
            if not confirmed:
                raise GrainError("bad_roi",
                                 "roi = null requires annotation_free_confirmed")
            rect = (0, 0, W, H)
        else:
            rect = _check_rect(roi, "roi")
    return rect, roi_doc


def _expand_strip(srect, W, H, pad=8):
    """Expand the stored (minimal, unexpanded) annotation bbox into the
    strip it excludes (spec 4.2, v65 edge rule): the strip lies along
    the panel edge with the LONGEST contact segment -- ties resolve in
    the fixed order bottom > right > top > left -- spans that edge in
    full, and reaches pad px inward from the bbox's inner edge. A bbox
    touching no panel edge is not a strip and is returned unchanged
    (the complement lookup then rejects it)."""
    x0, y0, x1, y1 = srect
    contacts = []
    # an edge is a candidate when the pad expansion REACHES it
    # (gap <= pad): the strip is the expanded box, so an inset bbox
    # within pad of an edge still defines a strip on that edge
    # (r95). The contact length is the bbox's projection on the edge
    if H - y1 <= pad:
        contacts.append((x1 - x0, 0, "bottom"))
    if W - x1 <= pad:
        contacts.append((y1 - y0, 1, "right"))
    if y0 <= pad:
        contacts.append((x1 - x0, 2, "top"))
    if x0 <= pad:
        contacts.append((y1 - y0, 3, "left"))
    if not contacts:
        return srect
    contacts.sort(key=lambda c: (-c[0], c[1]))
    edge = contacts[0][2]
    if edge == "bottom":
        return (0, max(0, y0 - pad), W, H)
    if edge == "right":
        return (max(0, x0 - pad), 0, W, H)
    if edge == "top":
        return (0, 0, W, min(H, y1 + pad))
    return (0, 0, min(W, x1 + pad), H)


def _strip_complement(expanded, W, H):
    x0, y0, x1, y1 = expanded
    if x0 == 0 and x1 == W and y0 == 0 and y1 < H:
        return (0, y1, W, H)
    if x0 == 0 and x1 == W and y1 == H and y0 > 0:
        return (0, 0, W, y0)
    if y0 == 0 and y1 == H and x0 == 0 and x1 < W:
        return (x1, 0, W, H)
    if y0 == 0 and y1 == H and x1 == W and x0 > 0:
        return (0, 0, x0, H)
    return None


# ---------------------------------------------------------------- pipeline

def _percentile_rescale(a, lo=1.0, hi=99.0):
    p_lo, p_hi = np.percentile(a, lo), np.percentile(a, hi)
    if p_hi - p_lo == 0:
        return np.zeros_like(a)
    return np.clip((a - p_lo) / (p_hi - p_lo), 0.0, 1.0)


def _surface_or_none(inv_ratio):
    """Watershed surface, or None when the percentile span is exactly
    zero (spec 2.3 step 4): a constant surface would make watershed
    invent marker-geometry labels with plausible-looking statistics."""
    p_lo, p_hi = np.percentile(inv_ratio, [1.0, 99.0])
    if not (p_hi > p_lo):
        return None
    return _percentile_rescale(inv_ratio)


def _border_touching(labels):
    edge = set(np.unique(labels[0, :])) | set(np.unique(labels[-1, :])) | \
        set(np.unique(labels[:, 0])) | set(np.unique(labels[:, -1]))
    edge.discard(0)
    return edge


def _ecd_block(areas_nm2):
    """One ECD population block with the pre-registered minimum sample rule."""
    n = len(areas_nm2)
    if n == 0:
        return {"status": "insufficient_grains", "N": 0,
                "mean": None, "median": None, "sd": None}
    if n < MIN_POPULATION_N:
        return {"status": "insufficient_grains", "N": int(n),
                "mean": None, "median": None, "sd": None}
    ecds = 2.0 * np.sqrt(np.asarray(areas_nm2, dtype=np.float64) / math.pi)
    return {"status": "ok", "N": int(n),
            "mean": float(np.mean(ecds)),
            "median": float(np.median(ecds)),
            "sd": float(np.std(ecds, ddof=1)) if n > 1 else None}


def analyze_gray(gray, nm_per_px, cfg, roi_rect, roi_offset=(0, 0)):
    """Run the frozen pipeline on a grayscale float image.

    gray: full image array in [0, 1]; roi_rect selects the analysis domain.
    Returns a result dict (labels/groove are ROI-domain arrays).
    """
    validate_config(cfg)
    x0, y0, x1, y1 = roi_rect
    roi = np.ascontiguousarray(gray[y0:y1, x0:x1], dtype=np.float64)
    H, W = roi.shape
    d_expected_nm = float(cfg["d_expected_nm"])
    dpx = d_expected_nm / nm_per_px
    min_area = math.pi * (cfg["gate_frac"] * dpx) ** 2 / 4.0

    # step 2: flat-field ratio, smoothed ratio, groove mask
    sigma_bg = min(H, W) * float(cfg["bg_sigma_frac"])
    bg = ndimage.gaussian_filter(roi, sigma=sigma_bg, mode="reflect", truncate=4.0)
    safe_bg = np.where((bg > 0) & np.isfinite(bg), bg, 1.0)
    ratio = roi / safe_bg
    ratio_s = ndimage.gaussian_filter(ratio, sigma=float(cfg["smooth_sigma_px"]),
                                      mode="reflect", truncate=4.0)
    empty_block = {"status": "no_grains_detected", "N": 0,
                   "mean": None, "median": None, "sd": None}

    def _no_grains(reason, groove_mask=None):
        gm = groove_mask if groove_mask is not None else np.zeros((H, W), bool)
        return {"status": "no_grains_detected", "reason": reason,
                "labels": np.zeros((H, W), np.int32),
                "groove_mask": gm,
                "groove_area_fraction": float(gm.mean()) if gm.size else 0.0,
                "n_all": 0,
                "ecd": {"border_excluded": dict(empty_block),
                        "border_included": dict(empty_block)},
                "lbar": {"status": "insufficient_intercepts", "lbar_nm": None,
                         "segment_total": 0, "line_count": 0, "line_length_total": 0.0},
                "grains": [], "tau_px": None,
                "operating_range": "in_range"}

    if float(ratio_s.max() - ratio_s.min()) == 0.0:
        return _no_grains("uniform_roi")
    t_r = filters.threshold_otsu(ratio_s)
    groove = ratio_s < t_r
    if not (~groove).any():
        return _no_grains("foreground_empty", groove)

    # step 3: adaptive-core markers, plus one seed per foreground
    # component (spec 2.3, v68). Tau-cores split merged domains, but
    # a groove-bounded component whose DT peak stays below tau is
    # still a domain of its own: without a seed the watershed would
    # silently absorb it into neighbouring labels. The v65-v67
    # dispositions (fail-closed, then masking) fenced that off, but
    # the G1 probe (2026-10-24) showed 4 of the 12 frozen fixtures
    # contain such components and they are whole legitimate GT cells
    # (one of 55,822 px, DT max 62.3 against tau 72.3) -- the fence
    # rejected in-regime images. Root fix: every foreground component
    # receives at least one marker, its DT argmax when no tau-core
    # falls inside it. The ECD gate, not the marker rule, decides
    # which labels enter the reported populations.
    dt = ndimage.distance_transform_edt(~groove)
    peaks = peak_local_max(dt, min_distance=int(cfg["peak_min_distance"]),
                           exclude_border=False)
    if len(peaks) == 0:
        return _no_grains("no_dt_peaks", groove)
    heights = dt[peaks[:, 0], peaks[:, 1]]
    tau = float(cfg["core_tau_frac"]) * float(np.median(heights))
    markers = measure.label(dt >= tau, connectivity=1).astype(np.int32)
    fg_components = measure.label(~groove, connectivity=1)
    seeded = np.zeros(int(fg_components.max()) + 1, dtype=bool)
    seeded[np.unique(fg_components[markers > 0])] = True
    next_id = int(markers.max())
    for cid in range(1, int(fg_components.max()) + 1):
        if seeded[cid]:
            continue
        next_id += 1
        pr, pc = ndimage.maximum_position(dt, labels=fg_components, index=cid)
        markers[pr, pc] = next_id
    if markers.max() == 0:
        return _no_grains("no_cores", groove)

    # step 4: watershed on the inverted-ratio surface (None = collapsed
    # percentile span, spec 2.3 step 4 termination)
    surface = _surface_or_none(1.0 - ratio_s)
    if surface is None:
        return _no_grains("flat_surface", groove)
    labels = segmentation.watershed(surface, markers,
                                    mask=np.ones((H, W), bool),
                                    connectivity=1,
                                    compactness=float(cfg["watershed_compactness"])
                                    ).astype(np.int32)

    # step 5: gates and ECD populations (groove-excluded areas)
    ids_total, counts_total = np.unique(labels, return_counts=True)
    total_area = {int(i): int(c) for i, c in zip(ids_total, counts_total) if i != 0}
    ids_g, counts_g = np.unique(labels[groove], return_counts=True)
    groove_area = {int(i): int(c) for i, c in zip(ids_g, counts_g) if i != 0}
    bt = _border_touching(labels)
    excl_areas, incl_areas = [], []
    incl_ids, excl_ids = [], []
    for lab, tot in total_area.items():
        a = tot - groove_area.get(lab, 0)
        if a >= min_area:
            incl_areas.append(a * nm_per_px ** 2)
            incl_ids.append(lab)
            if lab not in bt:
                excl_areas.append(a * nm_per_px ** 2)
                excl_ids.append(lab)
    n_all = len(total_area)
    if n_all == 0:
        return _no_grains("no_labels", groove)
    ecd = {"border_excluded": _ecd_block(excl_areas),
           "border_included": _ecd_block(incl_areas)}

    # step 6 (intercept) and per-grain measurements
    lbar = intercept_lbar(labels, nm_per_px)
    grains = _grain_table(labels, groove, total_area, groove_area, min_area, bt,
                          nm_per_px, roi_offset)
    median_ecd = ecd["border_excluded"]["median"]
    operating = "in_range"
    if median_ecd is not None and median_ecd > float(cfg["prior_upper_nm"]):
        operating = "above_declared_prior"
    overall = "ok"
    if any(b["status"] != "ok" for b in ecd.values()) or lbar["status"] != "ok":
        overall = "partial"
    return {"status": overall, "labels": labels, "groove_mask": groove,
            "groove_area_fraction": float(groove.mean()),
            "n_all": int(n_all), "ecd": ecd, "lbar": lbar,
            "grains": grains, "tau_px": tau, "operating_range": operating,
            "population_ids": {"border_excluded": excl_ids,
                               "border_included": incl_ids}}


def groove_excluded_counts(labels, groove_mask):
    """Per-label pixel counts outside the groove mask -- the exact
    areas the grain table is built from (total minus groove overlap,
    spec 2.3). The audit view recomputes these from the persisted
    labels + groove mask to authenticate every recorded area and
    gate membership (spec 2.5)."""
    keep = np.where(groove_mask, 0, labels)
    counts = np.bincount(keep.ravel(),
                         minlength=int(labels.max(initial=0)) + 1)
    return {int(lab): int(counts[lab])
            for lab in range(1, len(counts)) if counts[lab] > 0}


def _grain_table(labels, groove, total_area, groove_area, min_area, border_set,
                 nm_per_px, roi_offset):
    props = {p.label: p for p in measure.regionprops(labels)}
    rows = []
    ox, oy = roi_offset
    for lab in sorted(total_area):
        a_px = total_area[lab] - groove_area.get(lab, 0)
        area_nm2 = a_px * nm_per_px ** 2
        ecd_nm = 2.0 * math.sqrt(area_nm2 / math.pi) if area_nm2 > 0 else 0.0
        p = props.get(lab)
        major = getattr(p, "axis_major_length", None) if p else None
        if major is None and p:
            major = p.major_axis_length
        minor = getattr(p, "axis_minor_length", None) if p else None
        if minor is None and p:
            minor = p.minor_axis_length
        rows.append({
            "grain_label": int(lab),
            "area_nm2": float(area_nm2),
            "ecd_nm": float(ecd_nm),
            "feret_diameter_max": float(p.feret_diameter_max * nm_per_px) if p else None,
            "axis_major_length": float(major * nm_per_px) if major is not None else None,
            "axis_minor_length": float(minor * nm_per_px) if minor is not None else None,
            "centroid_x_px": float(p.centroid[1] + ox) if p else None,
            "centroid_y_px": float(p.centroid[0] + oy) if p else None,
            "solidity": float(p.solidity) if p and p.solidity == p.solidity else None,
            "touches_border": bool(lab in border_set),
            "used": bool(a_px >= min_area),
        })
    return rows


# ---------------------------------------------------------------- intercept

def intercept_lbar(labels, nm_per_px):
    """Production intercept (spec 2.4): plain segment counting."""
    H, W = labels.shape
    sp = max(1, rhu(min(H, W) / 8))
    off = sp // 2
    total_seg = 0
    line_count = 0
    total_len_px = 0
    for y in range(off, H, sp):
        row = labels[y, :]
        total_seg += 1 + int(np.sum(row[1:] != row[:-1]))
        total_len_px += W
        line_count += 1
    for x in range(off, W, sp):
        col = labels[:, x]
        total_seg += 1 + int(np.sum(col[1:] != col[:-1]))
        total_len_px += H
        line_count += 1
    if total_seg < MIN_SEGMENTS:
        return {"status": "insufficient_intercepts", "lbar_nm": None,
                "segment_total": int(total_seg), "line_count": int(line_count),
                "line_length_total": float(total_len_px * nm_per_px)}
    return {"status": "ok", "lbar_nm": float(total_len_px * nm_per_px / total_seg),
            "segment_total": int(total_seg), "line_count": int(line_count),
            "line_length_total": float(total_len_px * nm_per_px)}


# ---------------------------------------------------------------- fixture

def ceil64(x):
    return int(math.ceil(x / 64.0) * 64)


def fixture_gt_populations(gt_labels, boundary_mask, nm_per_px, d_expected_nm):
    """GT ECD populations for fixture validity (generator boundary excluded).

    Production-side gate applied to ground-truth areas; areas exclude the
    generator's recorded boundary mask (spec 2.6 truth population).
    """
    dpx = d_expected_nm / nm_per_px
    min_area = math.pi * (GATE_FRAC * dpx) ** 2 / 4.0
    bt = _border_touching(gt_labels)
    ids, counts = np.unique(gt_labels[~boundary_mask], return_counts=True)
    areas = {int(i): int(c) for i, c in zip(ids, counts) if i != 0}
    excl, incl, excl_ids, incl_ids = [], [], [], []
    for lab, a in areas.items():
        if a >= min_area:
            incl.append(a * nm_per_px ** 2)
            incl_ids.append(lab)
            if lab not in bt:
                excl.append(a * nm_per_px ** 2)
                excl_ids.append(lab)
    return {"border_excluded": _ecd_block(excl), "border_included": _ecd_block(incl),
            "border_excluded_ids": excl_ids, "border_included_ids": incl_ids}


def voronoi_labels(sites, F):
    """Rasterize the nearest-site labelling on the F x F pixel-centre
    grid ((col + 0.5, row + 0.5), spec 2.6). cKDTree does not specify
    which site it returns for an exactly equidistant pixel; the
    frozen rule is the LOWEST site index, so exact ties (bitwise
    equal distances to the two nearest sites) are resolved by an
    explicit exact computation whose argmin takes the first minimum.
    Non-tie pixels keep the KDTree result, which is a true nearest
    site."""
    yy, xx = np.mgrid[0:F, 0:F]
    pts = np.stack([xx.ravel() + 0.5, yy.ravel() + 0.5], axis=1)
    dists, idx = cKDTree(sites).query(pts, k=2)
    first = idx[:, 0].copy()
    tie = dists[:, 1] == dists[:, 0]
    if tie.any():
        tie_pts = pts[tie]
        resolved = np.empty(len(tie_pts), dtype=np.int64)
        for lo in range(0, len(tie_pts), 4096):
            chunk = tie_pts[lo:lo + 4096]
            d2 = ((chunk[:, None, :] - sites[None, :, :]) ** 2).sum(-1)
            resolved[lo:lo + len(chunk)] = np.argmin(d2, axis=1)
        first[tie] = resolved
    return (first + 1).reshape(F, F).astype(np.int32)


def generate_fixture(target_nm, nm_per_px, seed, validity_fn=None):
    """Spec 2.6 generator. Returns (image_uint8, gt_labels, boundary, F,
    n_sites, enlargement_steps) or None when the field cap makes the
    condition's fixture invalid. The enlargement validity decision uses
    validity_fn(labels, boundary, nm_per_px) -> bool when given — the
    G1 command passes the independent reference implementation so the
    gate never rests on the production code it is checking."""
    target_px = target_nm / nm_per_px
    n_scale = 1.15 if seed == 43 else 1.0
    F = ceil64(max(1024, 6 * target_px))
    if F > 16384:
        return None
    steps = 0
    while True:
        rng = np.random.default_rng(seed)
        n_base = rhu(F * F / (math.pi / 4 * target_px ** 2))
        n_sites = rhu(n_base * n_scale) if n_scale != 1.0 else n_base
        sites = rng.random((n_sites, 2)) * F
        labels = voronoi_labels(sites, F)
        diff = np.zeros((F, F), bool)
        diff[:-1, :] |= labels[:-1, :] != labels[1:, :]
        diff[1:, :] |= labels[:-1, :] != labels[1:, :]
        diff[:, :-1] |= labels[:, :-1] != labels[:, 1:]
        diff[:, 1:] |= labels[:, :-1] != labels[:, 1:]
        boundary = morphology.dilation(diff, morphology.disk(1))
        if validity_fn is not None:
            valid = validity_fn(labels, boundary, nm_per_px)
        else:
            gt = fixture_gt_populations(labels, boundary, nm_per_px,
                                         DEFAULT_D_EXPECTED_NM)
            valid = gt["border_excluded"]["N"] >= 30 and gt["border_included"]["N"] >= 30
        if valid:
            break
        F_next = ceil64(F * 1.5)
        if F_next > 16384:
            return None
        F = F_next
        steps += 1
    img = np.ones((F, F), dtype=np.float64)
    img[boundary] *= 0.65
    ramp = np.linspace(1.00, 0.85, F)[None, :].repeat(F, axis=0)
    img = img * ramp
    img = ndimage.gaussian_filter(img, sigma=1.2, mode="reflect", truncate=4.0)
    noise = rng.normal(0.0, 0.04, size=(F, F))
    img = np.clip(img + noise, 0.0, 1.0)
    # quantization is round-half-up like every frozen rounding (spec 2.3)
    img8 = np.floor(img * 255.0 + 0.5).astype(np.uint8)
    return img8, labels, boundary, F, n_sites, steps


# ---------------------------------------------------------------- matching

def matched_label_pairs(a_labels, b_labels, a_ids, b_ids):
    """1:1 matched label pairs under the frozen matching construction
    (spec 2.6): IoU >= 0.5 cost matrix, square padding, Hungarian.
    Returns [(a_id, b_id, iou)]."""
    aids = sorted(int(i) for i in a_ids)
    bids = sorted(int(i) for i in b_ids)
    if not aids or not bids:
        return []
    both = (a_labels > 0) & (b_labels > 0)
    av = a_labels[both].astype(np.int64)
    bv = b_labels[both].astype(np.int64)
    stride = int(b_labels.max()) + 1
    key = av * stride + bv
    uk, cnt = np.unique(key, return_counts=True)
    inter = {(int(k // stride), int(k % stride)): int(c) for k, c in zip(uk, cnt)}
    a_area = {int(i): int(c) for i, c in zip(*np.unique(a_labels, return_counts=True))}
    b_area = {int(i): int(c) for i, c in zip(*np.unique(b_labels, return_counts=True))}
    iou_mat = np.zeros((len(aids), len(bids)))
    for ai, a in enumerate(aids):
        for bj, b in enumerate(bids):
            inter_n = inter.get((a, b), 0)
            if inter_n:
                union = a_area[a] + b_area[b] - inter_n
                iou_mat[ai, bj] = inter_n / union
    cost = np.where(iou_mat >= 0.5, 1.0 - iou_mat, 1e6)
    n = max(len(aids), len(bids))
    sq = np.full((n, n), 1e6)
    sq[:len(aids), :len(bids)] = cost
    rows, cols = linear_sum_assignment(sq)
    out = []
    for r, c in zip(rows, cols):
        if r < len(aids) and c < len(bids) and sq[r, c] < 1e6:
            out.append((aids[r], bids[c], float(iou_mat[r, c])))
    return out


def match_populations(prod_labels, gt_labels, prod_ids, gt_ids):
    """Object matching summary (spec 2.6), built on matched_label_pairs."""
    pids = sorted(int(i) for i in prod_ids)
    gids = sorted(int(i) for i in gt_ids)
    if not gids:
        return {"matched_frac": 0.0, "mean_iou": 0.0, "n_gt": 0, "n_prod": len(pids)}
    if not pids:
        return {"matched_frac": 0.0, "mean_iou": 0.0, "n_gt": len(gids), "n_prod": 0}
    pairs = matched_label_pairs(gt_labels, prod_labels, gids, pids)
    ious = [iou for _g, _p, iou in pairs]
    return {"matched_frac": len(pairs) / len(gids),
            "mean_iou": float(np.mean(ious)) if ious else 0.0,
            "n_gt": len(gids), "n_prod": len(pids)}


def symmetric_rel_diff(a, b):
    if a is None or b is None:
        return None
    try:
        fa, fb = float(a), float(b)
    except (TypeError, ValueError):
        return math.inf
    if not (math.isfinite(fa) and math.isfinite(fb)):
        return math.inf
    denom = (abs(fa) + abs(fb)) / 2.0
    if denom == 0:
        return 0.0
    return abs(fa - fb) / denom
