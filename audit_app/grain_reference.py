"""Test-side independent reference implementations (spec 2.4/2.6).

These are deliberately naive, loop-based re-implementations used to score
the production core on ground truth. They share no code with grain_core's
vectorized paths, so a defect in one implementation cannot hide in both.
"""
import math

import numpy as np


def reference_intercept_lbar(labels, nm_per_px):
    """Naive per-line run counting, spec 2.4 sampling (round-half-up spacing)."""
    H, W = labels.shape
    sp = max(1, int(math.floor(min(H, W) / 8 + 0.5)))
    off = sp // 2
    total_seg = 0
    total_len_px = 0
    lines = 0

    def count_runs(seq):
        runs = 0
        prev = None
        for v in seq:
            if prev is None or v != prev:
                runs += 1
                prev = v
        return runs

    y = off
    while y < H:
        total_seg += count_runs(labels[y, :].tolist())
        total_len_px += W
        lines += 1
        y += sp
    x = off
    while x < W:
        total_seg += count_runs(labels[:, x].tolist())
        total_len_px += H
        lines += 1
        x += sp
    if total_seg < 50:
        return {"status": "insufficient_intercepts", "lbar_nm": None,
                "segment_total": int(total_seg), "line_count": int(lines),
                "line_length_total": float(total_len_px * nm_per_px)}
    return {"status": "ok", "lbar_nm": float(total_len_px * nm_per_px / total_seg),
            "segment_total": int(total_seg), "line_count": int(lines),
            "line_length_total": float(total_len_px * nm_per_px)}


def reference_ecd_populations(labels, excluded_mask, nm_per_px, d_expected_nm):
    """Naive GT ECD populations: per-label pixel counting with an exclusion
    mask (generator boundary or groove mask), production gate applied."""
    gate_frac = 0.3
    dpx = d_expected_nm / nm_per_px
    min_area = math.pi * (gate_frac * dpx) ** 2 / 4.0
    edge = set(np.unique(labels[0, :])) | set(np.unique(labels[-1, :])) | \
        set(np.unique(labels[:, 0])) | set(np.unique(labels[:, -1]))
    edge.discard(0)
    kept = labels[~excluded_mask]
    counts = np.bincount(kept.ravel(), minlength=int(labels.max()) + 1)
    areas = {int(i): int(c) for i, c in enumerate(counts) if i != 0 and c > 0}

    def block(id_list):
        ecds = [2.0 * math.sqrt(areas[i] * nm_per_px ** 2 / math.pi) for i in id_list]
        n = len(ecds)
        if n == 0 or n < 30:
            return {"status": "insufficient_grains", "N": int(n),
                    "mean": None, "median": None, "sd": None}
        mean = sum(ecds) / n
        srt = sorted(ecds)
        median = srt[n // 2] if n % 2 == 1 else (srt[n // 2 - 1] + srt[n // 2]) / 2.0
        var = sum((e - mean) ** 2 for e in ecds) / (n - 1) if n > 1 else 0.0
        return {"status": "ok", "N": int(n), "mean": mean,
                "median": median, "sd": math.sqrt(var)}

    incl_ids = [lab for lab, a in areas.items() if a >= min_area]
    excl_ids = [lab for lab in incl_ids if lab not in edge]
    return {"border_excluded": block(excl_ids), "border_included": block(incl_ids),
            "border_excluded_ids": excl_ids, "border_included_ids": incl_ids}
