import sys
sys.path.insert(0, '/Users/admin-master/g1_spike2')
import numpy as np
from g1_spike_v2 import gen_fixture, analyze

img8, gt_labels, boundary, F, N = gen_fixture(300, 1.0, 42)
res = analyze(img8, 1.0, smooth_sigma=1.5, core_frac=0.12, marker_mode='core')
prod = res['labels']
# overlap analysis
for g in sorted(np.unique(gt_labels)):
    if g == 0: continue
    mask = gt_labels == g
    vals, counts = np.unique(prod[mask], return_counts=True)
    big = [(int(v), int(c)) for v, c in zip(vals, counts) if c > 500]
    if len(big) > 1:
        print(f"GT {g} (area {int(mask.sum())}) split into prod {big}")
print('--- reverse: prod labels spanning multiple GT')
for p in sorted(np.unique(prod)):
    if p == 0: continue
    mask = prod == p
    vals, counts = np.unique(gt_labels[mask], return_counts=True)
    big = [(int(v), int(c)) for v, c in zip(vals, counts) if c > 500]
    if len(big) > 1:
        print(f"PROD {p} (area {int(mask.sum())}) spans GT {big}")
# where are the 1-3px labels?
for p in (34, 25, 47):
    ys, xs = np.where(prod == p)
    print(f"tiny label {p} at y={ys.tolist()} x={xs.tolist()}")
