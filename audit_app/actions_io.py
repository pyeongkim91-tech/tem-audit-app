"""Read/write of the Stage-4 audit ledger (review_actions.csv).

The schema matches the frozen analyzer (vendor/tem_object_audit.py) EXACTLY:

* The analyzer creates an empty ledger with columns, in this order:
  ``action, image_key, y, x, reason, review_actor``
  (see ``main()`` in tem_object_audit.py).
* It reads the ledger with ``pd.read_csv(path).dropna(how="all")``.
* ``apply_actions()`` selects rows by ``image_key`` (string compare), reads
  ``action`` (stripped, lower-cased), ``y``/``x`` as floats, targets the
  particle whose centroid is nearest to (y, x) and raises if that distance
  is > 12 px. ``force_reject`` flips ``accepted`` to False and records the
  row's ``reason`` as ``acceptance_override_reason``.

So every row written here must carry the object's centroid coordinates in
pixels (``centroid_y_px`` / ``centroid_x_px`` from the per-field particles
table) under the column names ``y`` and ``x``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Mapping

import pandas as pd

#: Exact column order of the analyzer's ledger.
COLUMNS = ["action", "image_key", "y", "x", "reason", "review_actor"]

#: Action value understood by the analyzer's apply_actions().
FORCE_REJECT = "force_reject"
FORCE_ACCEPT = "force_accept"


def empty_frame() -> pd.DataFrame:
    """An empty ledger frame with the analyzer's exact columns."""
    return pd.DataFrame(columns=COLUMNS)


def read_actions(path: str | Path) -> pd.DataFrame:
    """Read a ledger exactly the way the analyzer does.

    Missing file -> empty frame (the analyzer creates one on first run).
    """
    path = Path(path)
    if not path.exists():
        return empty_frame()
    # Explicit encoding: pandas' implicit default is not contractual, and
    # a UTF-8 BOM (Windows editors) must not corrupt the first column name.
    frame = pd.read_csv(path, encoding="utf-8-sig").dropna(how="all")
    for column in COLUMNS:
        if column not in frame.columns:
            frame[column] = ""
    return frame[COLUMNS]


def write_actions(path: str | Path, rows: Iterable[Mapping]) -> Path:
    """Write ledger rows with the analyzer's exact header/order.

    Each row is a mapping with keys: action, image_key, y, x, reason,
    review_actor. Missing keys default to "" (action defaults to
    ``force_reject``, review_actor to ``"gui"``). Parent directories are
    created as needed. Returns the written path.
    """
    path = Path(path)
    records = []
    for row in rows:
        records.append(
            {
                "action": str(row.get("action", FORCE_REJECT)),
                "image_key": str(row.get("image_key", "")),
                "y": float(row.get("y", 0.0)),
                "x": float(row.get("x", 0.0)),
                "reason": str(row.get("reason", "")),
                "review_actor": str(row.get("review_actor", "gui")),
            }
        )
    frame = pd.DataFrame.from_records(records, columns=COLUMNS)
    path.parent.mkdir(parents=True, exist_ok=True)
    # UTF-8 explicitly: Korean reasons must round-trip identically on a
    # cp949-locale Windows machine and on macOS/Linux.
    frame.to_csv(path, index=False, encoding="utf-8")
    return path
