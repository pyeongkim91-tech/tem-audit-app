import sys
sys.path.insert(0, '/Users/admin-master/g1_spike2')
import numpy as np
from g1_spike_v2 import gen_fixture, analyze, gt_ecd_stats, intercept_Lbar, intercept_Lbar_reference, D_EXPECTED_NM

img8, gt_labels, boundary, F, N = gen_fixture(300, 1.0, 42)
res = analyze(img8, 1.0, smooth_sigma=1.5, core_frac=0.12, marker_mode='core')
prod = res['labels']
print('F', F, 'GT labels total:', len(np.unique(gt_labels)) - 1, 'PROD labels total:', res['n_all'])
gl = intercept_Lbar_reference(gt_labels, 1.0)
pl = intercept_Lbar(prod, 1.0)
pl_ref = intercept_Lbar_reference(prod, 1.0)
gg = intercept_Lbar(gt_labels, 1.0)
print('GT Lbar ref:', gl, ' GT Lbar prod-fn:', gg)
print('PROD Lbar prod-fn:', pl, ' PROD Lbar ref-fn:', pl_ref)
# label size distribution of production
ids, counts = np.unique(prod, return_counts=True)
sizes = sorted([(int(c), int(i)) for i, c in zip(ids, counts) if i != 0])
print('smallest 15 prod labels (px):', sizes[:15])
print('prod labels < 1000 px:', sum(1 for c, _ in sizes if c < 1000))
gids, gcounts = np.unique(gt_labels, return_counts=True)
gsizes = sorted([(int(c), int(i)) for i, c in zip(gids, gcounts) if i != 0])
print('smallest 5 GT labels (px):', gsizes[:5])
