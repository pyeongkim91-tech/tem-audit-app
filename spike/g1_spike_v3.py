#!/usr/bin/env python3
"""G1 feasibility spike: implement FEATURE_SPEC v39 fixture generator + grain
pipeline exactly as specified, evaluate recovery per section 2.6 rules.
Standalone prototype - NOT the production core."""
import json, math, sys, time
import numpy as np
from scipy import ndimage
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree
from skimage import exposure, filters, measure, morphology, segmentation
from skimage.feature import peak_local_max

D_EXPECTED_NM = 300.0  # frozen batch prior (not used inside analyze except gates via param)

# ---------------- fixture generator (spec 2.6) ----------------

def ceil64(x):
    return int(math.ceil(x / 64.0) * 64)

def gen_fixture(target_nm, nm_per_px, seed):
    """Returns (image_uint8, gt_labels, boundary_mask, F, N_sites) or None if fixture invalid (F cap)."""
    target_px = target_nm / nm_per_px
    n_scale = 1.15 if seed == 43 else 1.0  # second image: N2 = round(N x 1.15)
    F = ceil64(max(1024, 6 * target_px))
    if F > 16384:
        return None
    while True:
        rng = np.random.default_rng(seed)
        N_base = int(round(F * F / (math.pi / 4 * target_px ** 2)))
        N = int(round(N_base * n_scale)) if n_scale != 1.0 else N_base
        sites = rng.random((N, 2)) * F
        # rasterize: pixel centers (x+0.5, y+0.5), nearest site, ties -> lowest index (KDTree returns first)
        yy, xx = np.mgrid[0:F, 0:F]
        pts = np.stack([xx.ravel() + 0.5, yy.ravel() + 0.5], axis=1)
        _, idx = cKDTree(sites).query(pts, k=1)
        labels = (idx + 1).reshape(F, F).astype(np.int32)
        # boundary: pixel whose 4-neighbourhood has a different label, dilated by disk(1)
        diff = np.zeros((F, F), bool)
        diff[:-1, :] |= labels[:-1, :] != labels[1:, :]
        diff[1:, :] |= labels[:-1, :] != labels[1:, :]
        diff[:, :-1] |= labels[:, :-1] != labels[:, 1:]
        diff[:, 1:] |= labels[:, :-1] != labels[:, 1:]
        boundary = morphology.dilation(diff, morphology.disk(1))
        # GT population check (spec 2.6 validity): both ECD populations N >= 30, gate = production gate (d_expected 300)
        gt = gt_ecd_stats(labels, boundary, nm_per_px, D_EXPECTED_NM)
        if gt['border_excluded']['n'] >= 30 and gt['border_included']['n'] >= 30:
            break
        F_next = ceil64(F * 1.5)
        if F_next > 16384:
            return None
        F = F_next
    # intensity, fixed order
    img = np.ones((F, F), dtype=np.float64)
    img[boundary] *= 0.65
    ramp = np.linspace(1.00, 0.85, F)[None, :].repeat(F, axis=0)
    img = img * ramp
    img = ndimage.gaussian_filter(img, sigma=1.2, mode='reflect', truncate=4.0)
    noise = rng.normal(0.0, 0.04, size=(F, F))  # drawn after site draw, same rng
    img = np.clip(img + noise, 0.0, 1.0)
    img8 = np.round(img * 255).astype(np.uint8)
    return img8, labels, boundary, F, N

# ---------------- shared stat helpers ----------------

def min_area_px(d_expected_px):
    return math.pi * (0.3 * d_expected_px) ** 2 / 4.0

def ecd_stats_from_areas(areas_px, nm_per_px):
    if len(areas_px) == 0:
        return {'n': 0, 'mean_nm': None}
    ecds = 2.0 * np.sqrt(np.asarray(areas_px, float) / math.pi) * nm_per_px
    return {'n': int(len(ecds)), 'mean_nm': float(np.mean(ecds)), 'median_nm': float(np.median(ecds))}

def border_touching(labels):
    edge = set(np.unique(labels[0, :])) | set(np.unique(labels[-1, :])) | \
           set(np.unique(labels[:, 0])) | set(np.unique(labels[:, -1]))
    edge.discard(0)
    return edge

def gt_ecd_stats(gt_labels, boundary_mask, nm_per_px, d_expected_nm):
    """Test-side truth (spec 2.6/2.4): area excludes generator boundary mask."""
    dpx = d_expected_nm / nm_per_px
    ma = min_area_px(dpx)
    bt = border_touching(gt_labels)
    areas = {}
    ids, counts = np.unique(gt_labels[~boundary_mask], return_counts=True)
    for i, c in zip(ids, counts):
        if i != 0:
            areas[int(i)] = int(c)
    excl, incl, excl_ids, incl_ids = [], [], [], []
    for lab, a in areas.items():
        if a >= ma:
            incl.append(a); incl_ids.append(lab)
            if lab not in bt:
                excl.append(a); excl_ids.append(lab)
    r = {'border_excluded': ecd_stats_from_areas(excl, nm_per_px),
         'border_included': ecd_stats_from_areas(incl, nm_per_px)}
    r['border_excluded']['ids'] = excl_ids
    r['border_included']['ids'] = incl_ids
    return r

def intercept_Lbar(labels, nm_per_px):
    """Production rule (spec 2.4): plain segment counting, spacing = max(1, round(min(H,W)/8))."""
    H, W = labels.shape
    sp = max(1, round(min(H, W) / 8))
    total_len_px = 0
    total_seg = 0
    off = sp // 2
    for y in range(off, H, sp):
        row = labels[y, :]
        total_seg += 1 + int(np.sum(row[1:] != row[:-1]))
        total_len_px += W
    for x in range(off, W, sp):
        col = labels[:, x]
        total_seg += 1 + int(np.sum(col[1:] != col[:-1]))
        total_len_px += H
    if total_seg < 50:
        return {'status': 'insufficient_intercepts', 'segments': int(total_seg), 'Lbar_nm': None}
    return {'status': 'ok', 'segments': int(total_seg),
            'Lbar_nm': float(total_len_px * nm_per_px / total_seg)}

def intercept_Lbar_reference(labels, nm_per_px):
    """Independent naive reference (tests-side, spec 2.4): explicit run counting loops."""
    H, W = labels.shape
    sp = max(1, round(min(H, W) / 8))
    total_len_px = 0
    total_seg = 0
    off = sp // 2
    lines = []
    for y in range(off, H, sp):
        lines.append(labels[y, :]); total_len_px += W
    for x in range(off, W, sp):
        lines.append(labels[:, x]); total_len_px += H
    for line in lines:
        runs = 1
        prev = line[0]
        for v in line[1:]:
            if v != prev:
                runs += 1; prev = v
        total_seg += runs
    if total_seg < 50:
        return {'status': 'insufficient_intercepts', 'segments': int(total_seg), 'Lbar_nm': None}
    return {'status': 'ok', 'segments': int(total_seg),
            'Lbar_nm': float(total_len_px * nm_per_px / total_seg)}

# ---------------- production pipeline (spec 2.3) ----------------

def percentile_rescale(a):
    p1, p99 = np.percentile(a, 1), np.percentile(a, 99)
    if p99 - p1 == 0:
        return np.zeros_like(a)
    return np.clip((a - p1) / (p99 - p1), 0.0, 1.0)

def analyze(img8, nm_per_px, d_expected_nm=D_EXPECTED_NM, smooth_sigma=1.5,
            core_frac=0.12, marker_mode='core', surface='B', core_tau_frac=0.35):
    I = img8.astype(np.float64) / 255.0  # uint8 input conversion to [0,1]
    H, W = I.shape
    # step 2: flat-field + CLAHE
    sigma = min(H, W) * 0.08
    bg = ndimage.gaussian_filter(I, sigma=sigma, mode='reflect', truncate=4.0)
    safe = np.where((bg <= 0) | ~np.isfinite(bg), 1.0, bg)
    D = I / safe
    Rp = D.copy()  # R' for groove mask: pre-rescale, pre-CLAHE ratio
    I_n0 = percentile_rescale(D)
    ks = (max(8, H // 8), max(8, W // 8))
    I_f = exposure.equalize_adapthist(I_n0, clip_limit=0.01, kernel_size=ks, nbins=256)
    # step 3: boundary evidence map B (watershed surface only)
    I_norm = percentile_rescale(I_f)
    G = morphology.dilation(I_f, morphology.disk(1)) - morphology.erosion(I_f, morphology.disk(1))
    G_norm = percentile_rescale(G)
    B = 0.5 * (1.0 - I_norm) + 0.5 * G_norm
    if B.max() - B.min() == 0:
        return {'status': 'no_grains_detected'}
    # step 4 (v2 design iteration): groove mask from smoothed R' + core markers
    Rs = ndimage.gaussian_filter(Rp, sigma=smooth_sigma, mode='reflect', truncate=4.0)
    t_R = filters.threshold_otsu(Rs)
    groove = Rs < t_R
    fg = ~groove
    if not fg.any():
        return {'status': 'no_grains_detected'}
    dt = ndimage.distance_transform_edt(fg)
    dpx = d_expected_nm / nm_per_px
    if marker_mode == 'core_adaptive':
        peaks = peak_local_max(dt, min_distance=3, exclude_border=False)
        if len(peaks) == 0:
            return {'status': 'no_grains_detected'}
        heights = dt[peaks[:, 0], peaks[:, 1]]
        tau = core_tau_frac * float(np.median(heights))
        core = dt >= tau
        markers = measure.label(core, connectivity=1).astype(np.int32)
        if markers.max() == 0:
            return {'status': 'no_grains_detected'}
    elif marker_mode == 'core':
        core = dt >= core_frac * dpx
        markers = measure.label(core, connectivity=1).astype(np.int32)
        if markers.max() == 0:
            return {'status': 'no_grains_detected'}
    else:  # 'peak' (v39 design)
        md = max(1, round(0.25 * dpx))
        peaks = peak_local_max(dt, min_distance=md, exclude_border=False)
        if len(peaks) == 0:
            return {'status': 'no_grains_detected'}
        peaks_sorted = sorted(map(tuple, peaks))
        markers = np.zeros((H, W), np.int32)
        for i, (y, x) in enumerate(peaks_sorted, start=1):
            markers[y, x] = i
    # step 5: watershed
    surf = B if surface == 'B' else percentile_rescale(1.0 - Rs)
    labels = segmentation.watershed(surf, markers, mask=np.ones((H, W), bool),
                                    connectivity=1, compactness=0.001)
    # step 6: populations with groove-excluded areas
    bt = border_touching(labels)
    ids, counts_all = np.unique(labels, return_counts=True)
    total = dict(zip(ids.tolist(), counts_all.tolist()))
    gid, gcounts = np.unique(labels[groove], return_counts=True)
    garea = dict(zip(gid.tolist(), gcounts.tolist()))
    ma = min_area_px(dpx)
    excl, incl, excl_ids, incl_ids = [], [], [], []
    for lab, tot in total.items():
        if lab == 0:
            continue
        a = tot - garea.get(lab, 0)
        if a >= ma:
            incl.append(a); incl_ids.append(lab)
            if lab not in bt:
                excl.append(a); excl_ids.append(lab)
    be = ecd_stats_from_areas(excl, nm_per_px); be['ids'] = excl_ids
    bi = ecd_stats_from_areas(incl, nm_per_px); bi['ids'] = incl_ids
    res = {'status': 'ok', 'n_all': int(len([k for k in total if k != 0])),
           'groove_frac': float(groove.mean()),
           'border_excluded': be,
           'border_included': bi,
           'labels': labels}
    lb = intercept_Lbar(labels, nm_per_px)
    res['Lbar'] = lb
    return res

# ---------------- object matching (spec 2.6) ----------------

def match_objects(prod_labels, gt_labels, pids, gids):
    """Per-population matching (spec 2.6): square-padded cost matrix, dummy = 1e6."""
    pids = list(pids); gids = list(gids)
    if not pids or not gids:
        return {'matched_frac_gt': 0.0, 'mean_iou': 0.0, 'n_gt': len(gids), 'n_prod': len(pids)}
    # IoU via contingency on combined key
    both = (prod_labels > 0) & (gt_labels > 0)
    pv = prod_labels[both]; gv = gt_labels[both]
    key = pv.astype(np.int64) * (max(gids) + 1) + gv.astype(np.int64)
    uk, uc = np.unique(key, return_counts=True)
    inter = {}
    for k, c in zip(uk.tolist(), uc.tolist()):
        inter[(k // (max(gids) + 1), k % (max(gids) + 1))] = c
    _pu, _pc = np.unique(prod_labels, return_counts=True)
    _gu, _gc = np.unique(gt_labels, return_counts=True)
    p_area = {int(l): int(c) for l, c in zip(_pu.tolist(), _pc.tolist()) if l != 0}
    g_area = {int(l): int(c) for l, c in zip(_gu.tolist(), _gc.tolist()) if l != 0}
    cost = np.full((len(gids), len(pids)), 1e6)
    iou_mat = np.zeros((len(gids), len(pids)))
    for gi, g in enumerate(gids):
        for pj, p in enumerate(pids):
            inter_v = inter.get((p, g), 0)
            if inter_v:
                union = p_area[p] + g_area[g] - inter_v
                iou = inter_v / union
                iou_mat[gi, pj] = iou
                if iou >= 0.5:
                    cost[gi, pj] = 1.0 - iou
    n = max(len(gids), len(pids))
    sq = np.full((n, n), 1e6)
    sq[:len(gids), :len(pids)] = cost
    rows, cols = linear_sum_assignment(sq)
    matched, ious = 0, []
    for r, c in zip(rows, cols):
        if r < len(gids) and c < len(pids) and sq[r, c] < 1e6:
            matched += 1; ious.append(iou_mat[r, c])
    return {'matched_frac_gt': matched / len(gids),
            'mean_iou': float(np.mean(ious)) if ious else 0.0,
            'n_gt': len(gids), 'n_prod': len(pids)}

# ---------------- main ----------------

CONFIGS = [
    {'name': 'D_adaptive_B', 'marker_mode': 'core_adaptive', 'surface': 'B', 'smooth_sigma': 1.5},
    {'name': 'E_adaptive_Rsurf', 'marker_mode': 'core_adaptive', 'surface': 'R', 'smooth_sigma': 1.5},
    {'name': 'F_core012_Rsurf', 'marker_mode': 'core', 'core_frac': 0.12, 'surface': 'R', 'smooth_sigma': 1.5},
]

def run_config(cfg, cache):
    npass = 0
    for (target_nm, nmpx, seed), (img8, gt_labels, boundary) in cache.items():
        gt = gt_ecd_stats(gt_labels, boundary, nmpx, D_EXPECTED_NM)
        gt_lb = intercept_Lbar_reference(gt_labels, nmpx)
        res = analyze(img8, nmpx, **{k: v for k, v in cfg.items() if k != 'name'})
        ok = False
        detail = ''
        if res.get('status') == 'ok':
            errs = {}
            for pop in ('border_excluded', 'border_included'):
                gm, pm = gt[pop]['mean_nm'], res[pop]['mean_nm']
                gn, pn = gt[pop]['n'], res[pop]['n']
                errs[pop] = (abs(pm - gm) / gm if gm and pm else 9.9,
                             abs(pn - gn) / gn if gn else 9.9, pn < 30)
            gl, pl = gt_lb['Lbar_nm'], res['Lbar']['Lbar_nm']
            lerr = abs(pl - gl) / gl if gl and pl else 9.9
            m = {pop: match_objects(res['labels'], gt_labels, res[pop]['ids'], gt[pop]['ids'])
                 for pop in ('border_excluded', 'border_included')}
            ok = all(e[0] <= 0.10 and e[1] <= 0.10 and not e[2] for e in errs.values()) \
                 and lerr <= 0.10 \
                 and all(m[p]['matched_frac_gt'] >= 0.90 and m[p]['mean_iou'] >= 0.7 for p in m)
            detail = (f"ECDerr ex={errs['border_excluded'][0]:.3f} in={errs['border_included'][0]:.3f} "
                      f"Nerr ex={errs['border_excluded'][1]:.3f} in={errs['border_included'][1]:.3f} "
                      f"Lbar={lerr:.3f} groove={res['groove_frac']:.3f} "
                      f"match ex={m['border_excluded']['matched_frac_gt']:.2f}/{m['border_excluded']['mean_iou']:.2f} "
                      f"in={m['border_included']['matched_frac_gt']:.2f}/{m['border_included']['mean_iou']:.2f}")
        else:
            detail = f"status={res.get('status')}"
        npass += bool(ok)
        print(f"[{cfg['name']}] {target_nm}nm @{nmpx} seed{seed} pass={ok} {detail}", flush=True)
    print(f"[{cfg['name']}] TOTAL {npass}/12", flush=True)
    return npass

def main():
    conditions = [(150, 1.0), (150, 2.5), (300, 1.0), (300, 2.5), (600, 1.0), (600, 2.5)]
    cache = {}
    for target_nm, nmpx in conditions:
        for seed in (42, 43):
            gen = gen_fixture(target_nm, nmpx, seed)
            if gen is None:
                print(f"FIXTURE INVALID {target_nm} @{nmpx} seed{seed}", flush=True)
                continue
            img8, gt_labels, boundary, F, N = gen
            cache[(target_nm, nmpx, seed)] = (img8, gt_labels, boundary)
            print(f"generated {target_nm} @{nmpx} seed{seed} F={F} N={N}", flush=True)
    for cfg in CONFIGS:
        run_config(cfg, cache)

def main_old():
    conditions = [(150, 1.0), (150, 2.5), (300, 1.0), (300, 2.5), (600, 1.0), (600, 2.5)]
    out = []
    for target_nm, nmpx in conditions:
        for seed in (42, 43):
            t0 = time.time()
            gen = gen_fixture(target_nm, nmpx, seed)
            if gen is None:
                row = {'target_nm': target_nm, 'nm_per_px': nmpx, 'seed': seed,
                       'prod': {'status': 'fixture_invalid'}, 'G1_image_pass': False}
                out.append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
                continue
            img8, gt_labels, boundary, F, N = gen
            gt = gt_ecd_stats(gt_labels, boundary, nmpx, D_EXPECTED_NM)
            gt_lb = intercept_Lbar_reference(gt_labels, nmpx)
            res = analyze(img8, nmpx)  # d_expected frozen at 300 nm (spec 2.6)
            row = {'target_nm': target_nm, 'nm_per_px': nmpx, 'seed': seed,
                   'F': F, 'N_sites': N, 'secs': round(time.time() - t0, 1),
                   'gt': {p: {k: v for k, v in gt[p].items() if k != 'ids'} for p in ('border_excluded', 'border_included')},
                   'gt_Lbar': gt_lb}
            if res.get('status') == 'ok':
                m = {pop: match_objects(res['labels'], gt_labels,
                                        res[pop]['ids'], gt[pop]['ids'])
                     for pop in ('border_excluded', 'border_included')}
                row['prod'] = {k: ({kk: vv for kk, vv in v.items() if kk != 'ids'}
                                   if isinstance(v, dict) else v)
                               for k, v in res.items() if k != 'labels'}
                row['match'] = m
                # recovery errors; production population N < 30 -> insufficient_grains -> G1 fail
                errs = {}
                for pop in ('border_excluded', 'border_included'):
                    gm, pm = gt[pop]['mean_nm'], res[pop]['mean_nm']
                    gn, pn = gt[pop]['n'], res[pop]['n']
                    errs[pop] = {
                        'ecd_err': abs(pm - gm) / gm if gm and pm else None,
                        'n_err': abs(pn - gn) / gn if gn else None,
                        'insufficient': pn < 30}
                gl, pl = gt_lb['Lbar_nm'], res['Lbar']['Lbar_nm']
                errs['Lbar_err'] = abs(pl - gl) / gl if gl and pl else None
                ok = all(e['ecd_err'] is not None and e['ecd_err'] <= 0.10 and
                         e['n_err'] is not None and e['n_err'] <= 0.10 and
                         not e['insufficient']
                         for e in (errs['border_excluded'], errs['border_included'])) \
                     and errs['Lbar_err'] is not None and errs['Lbar_err'] <= 0.10 \
                     and all(m[p]['matched_frac_gt'] >= 0.90 and m[p]['mean_iou'] >= 0.7
                             for p in ('border_excluded', 'border_included'))
                row['errors'] = errs
                row['G1_image_pass'] = bool(ok)
            else:
                row['prod'] = {'status': res.get('status')}
                row['G1_image_pass'] = False
            out.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    npass = sum(r['G1_image_pass'] for r in out)
    print(f"SUMMARY: {npass}/{len(out)} images pass")

if __name__ == '__main__':
    main()
