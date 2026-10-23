import sys
sys.path.insert(0, '/Users/admin-master/g1_spike2')
import numpy as np
from scipy import ndimage
from skimage import filters
from g1_spike_v2 import gen_fixture, analyze, gt_ecd_stats, D_EXPECTED_NM

img8, gt_labels, boundary, F, N = gen_fixture(150, 2.5, 42)
res = analyze(img8, 2.5, smooth_sigma=1.5, core_frac=0.12, marker_mode='core')
prod = res['labels']
print('groove_frac', res['groove_frac'], 'GT boundary frac', float(boundary.mean()))
print('GT total labels', len(np.unique(gt_labels))-1, 'PROD total', res['n_all'])
nsplit = 0
for g in sorted(np.unique(gt_labels)):
    if g == 0: continue
    mask = gt_labels == g
    vals, counts = np.unique(prod[mask], return_counts=True)
    big = [(int(v), int(c)) for v, c in zip(vals, counts) if c > 300]
    if len(big) > 1:
        nsplit += 1
        if nsplit <= 5:
            print(f"GT {g} area {int(mask.sum())} split -> {big}")
print('split GT cells (>300px pieces):', nsplit)
nmerged = 0
for p in sorted(np.unique(prod)):
    if p == 0: continue
    mask = prod == p
    vals, counts = np.unique(gt_labels[mask], return_counts=True)
    big = [(int(v), int(c)) for v, c in zip(vals, counts) if c > 300]
    if len(big) > 1:
        nmerged += 1
print('prod labels spanning >1 GT (>300px):', nmerged)
