"""Grain tab (feature spec sections 2.3/2.5): single-image grain-size
analysis with the audit transplant.

The analysis itself is the frozen CLI path
(``grain_cli._run_analyze_with_scale``), so the GUI produces exactly
the CLI artifacts (summary.json, labels.tif, grains.csv, content-derived
run_id). On top of that this view implements the section 2.5 audit
contract: a risk-ranked review list (flags and sort key frozen by the
spec), an exclude-only ledger bound to the run_id (stale ledgers are
refused), and ECD-only recomputation -- the intercept block is never
recomputed, and the original summary.json is preserved untouched
(the audited blocks go to summary_audited.json).
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import shutil

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from audit_app import grain_cli as cli
from audit_app import grain_core as gc

ACTIONS_FILENAME = "review_actions_grain.csv"
ACTION_COLUMNS = ["run_id", "image_key", "grain_label", "action",
                  "reason", "review_actor"]


# ----------------------------------------------------------------------
# pure helpers (unit-tested headlessly)

def _strict_bool(tok):
    """A grains.csv Boolean cell is exactly "True" or "False";
    any other token is corruption, never a silent False (r87)."""
    if tok == "True":
        return True
    if tok == "False":
        return False
    raise ValueError(f"bad boolean token: {tok!r}")


def parse_flags(text: str) -> list[str]:
    return [t for t in (text or "").split(";") if t]


def risk_sort_key(grain: dict, median: float | None) -> tuple:
    """Spec 2.5 ranking: flag count desc, |log2(ECD/median)| desc
    (0 when the grain carries no ECD flag), solidity asc, label asc."""
    flags = grain["flags"]
    dev = 0.0
    if median and ("large" in flags or "small" in flags) \
            and grain["ecd_nm"]:
        dev = abs(math.log2(grain["ecd_nm"] / median))
    sol = grain["solidity"]
    return (-len(flags), -dev, sol if sol is not None else 1.0,
            grain["grain_label"])


def ranked_grains(grain_rows: list[dict]) -> list[dict]:
    """Review population = the border_excluded gate-passed snapshot
    (used and not border-touching), ranked by the frozen key. The
    snapshot is taken before any audit exclusion is applied."""
    pop = [g for g in grain_rows if g["used"] and not g["touches_border"]]
    ecds = sorted(g["ecd_nm"] for g in pop if g["ecd_nm"] is not None)
    median = float(np.median(ecds)) if ecds else None
    return sorted(pop, key=lambda g: risk_sort_key(g, median))


def recompute_ecd_blocks(grain_rows: list[dict],
                         excluded: set[int]) -> dict:
    """ECD blocks before/after applying the exclude ledger, for both
    populations. Only ECD is recomputed (spec 2.5); the caller keeps
    the intercept block from the original summary."""
    def block(rows):
        areas = [math.pi * (g["ecd_nm"] / 2.0) ** 2 for g in rows
                 if g["ecd_nm"] is not None]
        return gc._ecd_block(areas)

    # a terminated run (no grains at all) keeps its termination
    # status in both populations instead of degrading to
    # insufficient_grains (Codex r90 MINOR)
    if not grain_rows:
        _term = {"status": "no_grains_detected", "N": 0,
                 "mean": None, "median": None, "sd": None}
        return {pn: {"pre": dict(_term), "post": dict(_term)}
                for pn in ("border_excluded", "border_included")}
    out = {}
    for pop_name, keep in (
            ("border_excluded", lambda g: g["used"]
             and not g["touches_border"]),
            ("border_included", lambda g: g["used"])):
        pre = [g for g in grain_rows if keep(g)]
        post = [g for g in pre if g["grain_label"] not in excluded]
        out[pop_name] = {"pre": block(pre), "post": block(post)}
    return out


def expected_run_id(summary: dict) -> str:
    """Recompute the content-derived run_id from a summary's recorded
    components (spec 2.5); a ledger whose run_id differs is stale.
    The formula is the section 2.3 one the CLI writes with: SHA-256
    over the plain ASCII concatenation of the seven component hashes
    (an earlier JSON-list form here disagreed with the CLI and made
    every run look stale)."""
    try:
        parts = [
            summary["image"]["sha256"], summary["roi"]["file_sha256"],
            summary["calibration"]["effective_hash"],
            summary["experiment_identity"]["config_hash"],
            summary["experiment_identity"]["core_set_hash"],
            summary["labels_sha256"], summary["groove_mask_sha256"]]
    except (KeyError, TypeError):
        # a pre-v81 summary has no groove-mask component: it cannot
        # authenticate under the current formula (fail-closed)
        return ""
    if not all(isinstance(x, str) for x in parts):
        # a corrupt non-string component cannot authenticate (r98)
        return ""
    try:
        return gc.sha256_hex("".join(parts).encode("ascii"))
    except UnicodeEncodeError:
        return ""


class LedgerUnreadable(Exception):
    """The audit ledger cannot be decoded or parsed at all; the
    caller treats it as a discarded ledger (fail-closed, r94)."""


def load_actions(path: str) -> list[dict]:
    if not os.path.isfile(path):
        return []
    try:
        with open(path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except (UnicodeDecodeError, csv.Error, OSError) as e:
        raise LedgerUnreadable(str(e)) from e


def _action_label(a: dict):
    """Ledger grain_label as an int, or None when unparseable."""
    try:
        return int(a["grain_label"])
    except (TypeError, ValueError):
        return None


def excluded_labels(actions: list[dict], run_id: str) -> set[int]:
    return {int(a["grain_label"]) for a in actions
            if a["run_id"] == run_id and a["action"] == "exclude"}


# ----------------------------------------------------------------------

class GrainView(QWidget):
    """Grain analysis + audit page."""

    run_loaded = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.summary: dict | None = None
        self.grain_rows: list[dict] = []
        self.run_dir: str = ""
        self._rect_ok: bool = False
        self._discarded_ledger_sha: str | None = None
        self._build_ui()

    # ------------------------------------------------------------ UI --

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        form = QFormLayout()
        self.image_edit = QLineEdit()
        browse_img = QPushButton("찾기…")
        browse_img.clicked.connect(self._browse_image)
        row = QHBoxLayout()
        row.addWidget(self.image_edit, 1)
        row.addWidget(browse_img)
        form.addRow("이미지", row)

        self.cal_edit = QLineEdit()
        browse_cal = QPushButton("찾기…")
        browse_cal.clicked.connect(self._browse_cal)
        row = QHBoxLayout()
        row.addWidget(self.cal_edit, 1)
        row.addWidget(browse_cal)
        form.addRow("캘리브레이션 sidecar (.cal.json)", row)

        self.roi_edit = QLineEdit()
        browse_roi = QPushButton("찾기…")
        browse_roi.clicked.connect(self._browse_roi)
        row = QHBoxLayout()
        row.addWidget(self.roi_edit, 1)
        row.addWidget(browse_roi)
        form.addRow("ROI 입력 (.roi.json)", row)

        self.out_edit = QLineEdit()
        browse_out = QPushButton("찾기…")
        browse_out.clicked.connect(self._browse_out)
        row = QHBoxLayout()
        row.addWidget(self.out_edit, 1)
        row.addWidget(browse_out)
        form.addRow("결과 디렉터리", row)
        root.addLayout(form)

        self.run_btn = QPushButton("분석 실행")
        self.run_btn.clicked.connect(self._run_analysis)
        root.addWidget(self.run_btn)

        self.stats_label = QLabel("아직 분석 결과가 없습니다.")
        self.stats_label.setWordWrap(True)
        root.addWidget(self.stats_label)

        self.overlay_label = QLabel()
        self.overlay_label.setAlignment(Qt.AlignCenter)
        root.addWidget(self.overlay_label, 1)

        root.addWidget(QLabel(
            "감사 목록 (위험도 순 — 플래그: large / small / low_solidity). "
            "제외는 ECD 통계에만 적용되며 L̄는 재계산하지 않습니다."))
        self.table = QTableWidget(0, 7)
        self.table.itemSelectionChanged.connect(
            self._on_table_selection)
        self.table.setHorizontalHeaderLabels(
            ["grain", "ECD (nm)", "solidity", "flags", "제외", "사유",
             "검토자"])
        root.addWidget(self.table, 2)

        self.save_btn = QPushButton("감사 액션 저장 + ECD 재계산")
        self.save_btn.clicked.connect(self._save_actions)
        root.addWidget(self.save_btn)

    # -------------------------------------------------------- browse --

    def _browse(self, edit: QLineEdit, caption: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, caption)
        if path:
            edit.setText(path)

    def _browse_image(self) -> None:
        self._browse(self.image_edit, "이미지 선택")
        img = self.image_edit.text()
        if img and not self.cal_edit.text() \
                and os.path.isfile(img + ".cal.json"):
            self.cal_edit.setText(img + ".cal.json")

    def _browse_cal(self) -> None:
        self._browse(self.cal_edit, "캘리브레이션 sidecar 선택")

    def _browse_roi(self) -> None:
        self._browse(self.roi_edit, "ROI 입력 선택")

    def _browse_out(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "결과 디렉터리 선택")
        if path:
            self.out_edit.setText(path)

    # ----------------------------------------------------------- run --

    def _run_analysis(self) -> None:
        image = self.image_edit.text().strip()
        cal = self.cal_edit.text().strip()
        roi = self.roi_edit.text().strip()
        out = self.out_edit.text().strip()
        if not all([image, cal, roi, out]):
            QMessageBox.warning(self, "입력 부족",
                                "이미지·캘리브레이션·ROI·결과 디렉터리를 "
                                "모두 지정해야 합니다.")
            return
        # a new analysis invalidates the previously loaded review:
        # its artifacts are about to be cleared, so its audit state
        # must not survive to be saved against them (r113)
        self.summary = None
        self.grain_rows = []
        self.run_dir = None
        self._loaded_actions = []
        self._displayed_labels = set()
        self.table.setRowCount(0)
        self.stats_label.setText("")
        self.overlay_label.clear()
        try:
            cli._clear_run_artifacts(out, inputs=(image, cal, roi))
            cal_doc = cli._load_json(cal)
            image_sha = gc.file_sha256(image)
            gray = gc.load_image_gray(image)
            height, width = gray.shape
            nm_per_px, _u, _m, _b = gc.compute_calibration(
                cal_doc, image_sha, width, height)
            cfg = gc.default_config()
            code, summary, _res = cli._run_analyze_with_scale(
                image, cal, roi, cfg, nm_per_px, out, primary=True)
        except gc.GrainError as e:
            QMessageBox.critical(self, "분석 거부",
                                 f"{e.code}: {e.message}")
            return
        except Exception as e:  # hard errors surface, never silently
            QMessageBox.critical(self, "분석 오류", str(e))
            return
        self.load_run(out)
        if code != 0:
            self.stats_label.setText(
                self.stats_label.text()
                + "  [경고: 일부 통계 블록이 무검출/부족 상태입니다]")

    def _note_discarded_ledger(self, path):
        """Record a discarded ledger's hash for the save-time
        preservation check (r117): a hash failure must not escape --
        the ledger is then marked unauthenticated and a later save
        refuses to replace it."""
        try:
            self._discarded_ledger_sha = gc.file_sha256(path)
        except OSError:
            self._discarded_ledger_sha = None
            self._discarded_ledger_unauthenticated = True

    # ---------------------------------------------------------- load --

    def load_run(self, run_dir: str) -> None:
        if os.path.isfile(os.path.join(
                run_dir, "audit_pair_inconsistent.json")):
            QMessageBox.warning(
                self, "불러오기 실패",
                "감사 쌍(원장과 감사 요약)이 일치하지 않는 상태입니다. "
                "audit_pair_inconsistent.json을 확인하고 수동으로 "
                "맞춘 뒤 다시 시도하세요.")
            return
        self._highlight_label = None
        summary_path = os.path.join(run_dir, "summary.json")
        grains_path = os.path.join(run_dir, "grains.csv")
        labels_path = os.path.join(run_dir, "labels.tif")
        if not os.path.isfile(summary_path) \
                or not os.path.isfile(grains_path):
            QMessageBox.warning(self, "불러오기 실패",
                                "summary.json / grains.csv가 없습니다.")
            return
        try:
            with open(summary_path, encoding="utf-8") as f:
                summary = json.load(f)
        except (OSError, ValueError, UnicodeDecodeError):
            QMessageBox.warning(self, "불러오기 실패",
                                "summary.json을 읽을 수 없습니다.")
            return
        if not isinstance(summary, dict):
            QMessageBox.warning(self, "불러오기 실패",
                                "summary.json이 객체가 아닙니다.")
            return
        # the summary's own config and calibration values are
        # validated before any comparison consumes them: a NaN
        # operand makes tolerance comparisons silently false
        # (Kiro r89 HIGH)
        try:
            gc.validate_config(summary["config"])
            _nm = float(summary["calibration"]["nm_per_px"])
            _u = float(summary["calibration"]["u"])
            if not (math.isfinite(_nm) and _nm > 0
                    and math.isfinite(_u) and 0 <= _u < 1):
                raise ValueError("calibration range")
        except (KeyError, TypeError, ValueError,
                gc.GrainError):
            QMessageBox.critical(
                self, "summary 값 범위 오류",
                "summary의 config·calibration 값이 유효 범위를 "
                "벗어나 이 실행을 신뢰할 수 없어 불러오지 "
                "않습니다.")
            return
        if not expected_run_id(summary) \
                or expected_run_id(summary) != summary.get("run_id"):
            QMessageBox.critical(
                self, "stale 실행",
                "summary의 run_id가 기록된 구성 요소에서 재계산한 값과 "
                "다릅니다. 이 실행은 신뢰할 수 없어 불러오지 않습니다.")
            return
        # the identity hashes are recomputed from the VALUES they
        # bind before any of those values are used (spec 2.5, v82):
        # expected_run_id concatenates the recorded hash strings, so
        # a config or calibration edited in place (with used, N,
        # median and flags updated to match) would otherwise keep
        # its recorded hashes and pass -- the r79 counterexample
        # changed gate membership wholesale that way
        _cal_v = summary.get("calibration") or {}
        _eff_v = gc.sha256_hex(gc.canonical_json_bytes({
            "nm_per_px": _cal_v.get("nm_per_px"), "u": _cal_v.get("u"),
            "method": _cal_v.get("method")}))
        if _eff_v != _cal_v.get("effective_hash") or gc.config_hash(
                summary.get("config") or {}) != (
                summary.get("experiment_identity") or {}
                ).get("config_hash"):
            QMessageBox.critical(
                self, "정체성 해시 불일치",
                "summary의 캘리브레이션·config 값이 기록된 정체성 "
                "해시와 다릅니다. 이 실행은 신뢰할 수 없어 불러오지 "
                "않습니다.")
            return
        # artifact authentication (spec 2.5): the run_id check above
        # only binds hashes DECLARED in the summary -- the label array
        # itself must hash to the declared labels_sha256, and the
        # audit rows must describe exactly that array's labels,
        # before any ledger action is applied to them
        if not os.path.isfile(labels_path):
            QMessageBox.critical(
                self, "labels.tif 없음",
                "labels.tif가 없어 실행 산출물을 인증할 수 없습니다. "
                "액션을 적용하지 않습니다 (fail-closed).")
            return
        try:
            import tifffile
            labels_arr = tifffile.imread(labels_path)
        except Exception:
            QMessageBox.critical(
                self, "labels.tif 손상",
                "labels.tif를 읽을 수 없어 실행을 불러오지 않습니다.")
            return
        if gc.labels_canonical_hash(labels_arr) \
                != summary.get("labels_sha256"):
            QMessageBox.critical(
                self, "labels 불일치",
                "labels.tif의 정본 해시가 summary의 labels_sha256와 "
                "다릅니다. 이 실행은 신뢰할 수 없어 불러오지 않습니다.")
            return
        # the groove mask is authenticated the same way (spec 2.5,
        # v81): without it the recorded areas and gate membership
        # rest on the summary's own text alone
        groove_path = os.path.join(run_dir, "groove_mask.tif")
        if not os.path.isfile(groove_path):
            QMessageBox.critical(
                self, "groove_mask.tif 없음",
                "groove_mask.tif가 없어 면적과 게이트 멤버십을 인증할 "
                "수 없습니다. 액션을 적용하지 않습니다 (fail-closed).")
            return
        try:
            groove_arr = tifffile.imread(groove_path)
        except Exception:
            QMessageBox.critical(
                self, "groove_mask.tif 손상",
                "groove_mask.tif를 읽을 수 없어 실행을 불러오지 "
                "않습니다.")
            return
        if gc.labels_canonical_hash(groove_arr) \
                != summary.get("groove_mask_sha256"):
            QMessageBox.critical(
                self, "groove mask 불일치",
                "groove_mask.tif의 정본 해시가 summary의 "
                "groove_mask_sha256와 다릅니다. 이 실행은 신뢰할 수 "
                "없어 불러오지 않습니다.")
            return
        if labels_arr.ndim != 2 or groove_arr.shape != labels_arr.shape:
            QMessageBox.critical(
                self, "마스크 형태 불일치",
                "labels.tif와 groove_mask.tif의 배열 형태가 서로 달라 "
                "재인증할 수 없습니다. 이 실행은 신뢰할 수 없어 "
                "불러오지 않습니다.")
            return
        groove_counts = gc.groove_excluded_counts(
            labels_arr, groove_arr.astype(bool))
        rows = []
        try:
            with open(grains_path, newline="",
                      encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    rows.append({
                        "grain_label": int(r["grain_label"]),
                        "area_nm2": float(r["area_nm2"]),
                        "ecd_nm": float(r["ecd_nm"]),
                        "solidity": float(r["solidity"])
                        if r["solidity"] else None,
                        "touches_border": _strict_bool(
                            r["touches_border"]),
                        "used": _strict_bool(r["used"]),
                        "flags": parse_flags(r["risk_flags"]),
                    })
        except (KeyError, TypeError, ValueError, OSError,
                csv.Error):
            QMessageBox.critical(
                self, "grains.csv 손상",
                "grains.csv의 행을 해석할 수 없습니다 (불리언 "
                "토큰 포함). 이 실행은 신뢰할 수 없어 불러오지 "
                "않습니다.")
            return
        if any(not math.isfinite(r["area_nm2"])
               or not math.isfinite(r["ecd_nm"])
               or (r["solidity"] is not None
                   and not math.isfinite(r["solidity"])) for r in rows):
            QMessageBox.critical(
                self, "grains.csv 불일치",
                "grains.csv에 유한하지 않은 측정값이 있습니다. 이 실행은 "
                "신뢰할 수 없어 불러오지 않습니다.")
            return
        # the audit rows must agree with the run's own authenticated
        # records (spec 2.5): grains.csv is compared field by field
        # with the summary's grain list (ascending label order), and
        # both are compared against the label array itself -- its
        # label set, border contact, region solidity, and the
        # full-area ECD bound. Duplicating a row to inflate N, or
        # editing a CSV value, breaks the agreement (r70)
        sg = summary.get("grains")
        arr_labels = {int(v) for v in np.unique(labels_arr) if v != 0}
        bad = not isinstance(sg, list) or len(sg) != len(rows) \
            or arr_labels != set(range(1, len(sg) + 1)) \
            or (isinstance(sg, list)
                and any(not isinstance(g, dict) for g in sg))
        if not bad:
            from skimage import measure as _measure
            border_labels = {int(v) for v in np.unique(np.concatenate([
                labels_arr[0, :], labels_arr[-1, :],
                labels_arr[:, 0], labels_arr[:, -1]])) if v != 0}
            props = {p.label: p
                     for p in _measure.regionprops(labels_arr)}
            nm = float((summary.get("calibration") or {})
                       .get("nm_per_px") or 0.0)
            def _finite_num(v):
                try:
                    return math.isfinite(float(v))
                except (TypeError, ValueError):
                    return False
            for i, (r, g) in enumerate(zip(
                    sorted(rows, key=lambda x: x["grain_label"]), sg)):
                pr = props.get(r["grain_label"])
                sol = None
                if pr is not None and pr.solidity == pr.solidity:
                    sol = float(pr.solidity)
                if r["grain_label"] != i + 1 or pr is None \
                        or g.get("grain_label") != r["grain_label"] \
                        or not _finite_num(g.get("ecd_nm")) \
                        or not _finite_num(g.get("area_nm2")) \
                        or r["touches_border"] != (
                            r["grain_label"] in border_labels) \
                        or bool(g.get("touches_border")) \
                        != r["touches_border"] \
                        or bool(g.get("used")) != r["used"] \
                        or abs(float(g.get("ecd_nm")) - r["ecd_nm"]) \
                        > 1e-9 \
                        or g.get("area_nm2") is None \
                        or abs(float(g.get("area_nm2")) - r["area_nm2"]) \
                        > 1e-9 * max(1.0, r["area_nm2"]) \
                        or abs(r["area_nm2"] - math.pi
                               * (r["ecd_nm"] / 2.0) ** 2) \
                        > 1e-6 * max(1.0, r["area_nm2"]) \
                        or (sol is None) != (r["solidity"] is None) \
                        or (sol is not None
                            and abs(sol - r["solidity"]) > 1e-9) \
                        or (nm > 0 and float(g.get("ecd_nm")) > 2.0
                            * math.sqrt(pr.area * nm * nm / math.pi)
                            + 1e-6):
                    bad = True
                    break
        if bad:
            QMessageBox.critical(
                self, "grains.csv 불일치",
                "grains.csv의 측정값이 summary의 입자 목록·labels.tif와 "
                "다릅니다. 이 실행은 신뢰할 수 없어 불러오지 않습니다.")
            return
        # risk flags are part of the authenticated record too: they
        # are recomputed here from the verified measurements with
        # the writer's rule (spec 2.5) -- a CSV whose flags were
        # cleared or invented is refused like any other field
        # mismatch, because the flags decide which grains the audit
        # table shows at all (r76)
        # every recorded area and gate membership is recomputed
        # from the authenticated labels + groove mask (spec 2.5,
        # v81): the estimand no longer rests on the summary's text.
        # The gate mirrors the core's pixel-space rule exactly --
        # integer counts against pi*(gate_frac*d_px)^2/4.
        _nmpp = float(summary["calibration"]["nm_per_px"])
        _cfgv = summary.get("config") or {}
        _gate_px = math.pi * (
            float(_cfgv["gate_frac"])
            * (float(_cfgv["d_expected_nm"]) / _nmpp)) ** 2 / 4.0
        for r in rows:
            _cnt = groove_counts.get(r["grain_label"], 0)
            _exp_area = _cnt * _nmpp ** 2
            if abs(r["area_nm2"] - _exp_area) > 1e-6 * max(
                    1.0, _exp_area) or r["used"] != (_cnt >= _gate_px):
                QMessageBox.critical(
                    self, "면적·게이트 멤버십 불일치",
                    "입자 목록의 면적 또는 게이트 멤버십이 인증된 "
                    "분할 (labels + groove mask)에서 다시 계산한 값과 "
                    "다릅니다. 이 실행은 신뢰할 수 없어 불러오지 "
                    "않습니다.")
                return
        _pop = [r for r in rows
                if r["used"] and not r["touches_border"]]
        # both recorded ECD blocks are recomputed in full from the
        # authenticated rows (spec 2.5, v82): N, status, mean,
        # median and SD for the border-excluded AND border-included
        # populations -- a forged block statistic (either
        # population, any field) is refused like any other mismatch.
        # The block rules mirror the core's: below 30 grains the
        # statistics are None under insufficient_grains.
        def _expected_block(vals):
            if len(vals) < 30:
                return {"status": "insufficient_grains",
                        "N": len(vals), "mean": None, "median": None,
                        "sd": None}
            return {"status": "ok", "N": len(vals),
                    "mean": float(np.mean(vals)),
                    "median": float(np.median(vals)),
                    "sd": float(np.std(vals, ddof=1))}
        if not rows and summary.get("status") == "no_grains_detected":
            # a terminated run records the no-grains block shape
            # (spec 2.3); there is nothing to audit but the record
            # itself is well-formed
            _term = {"status": "no_grains_detected", "N": 0,
                     "mean": None, "median": None, "sd": None}
            _exp_blocks = {"border_excluded": dict(_term),
                           "border_included": dict(_term)}
        else:
            _exp_blocks = {
                "border_excluded": _expected_block(
                    [r["ecd_nm"] for r in _pop]),
                "border_included": _expected_block(
                    [r["ecd_nm"] for r in rows if r["used"]])}
        def _is_finite(v):
            try:
                return math.isfinite(float(v))
            except (TypeError, ValueError):
                return False
        _blocks_ok = True
        _ecd_blk = summary.get("ecd")
        if not isinstance(_ecd_blk, dict):
            _blocks_ok = False
            _ecd_blk = {}
        for _name, _exp in _exp_blocks.items():
            _got = _ecd_blk.get(_name)
            if not isinstance(_got, dict):
                _blocks_ok = False
                break
            try:
                _gn = int(_got.get("N"))
            except (TypeError, ValueError):
                _gn = None
            if _got.get("status") != _exp["status"] or _gn != _exp["N"]:
                _blocks_ok = False
                break
            for _f in ("mean", "median", "sd"):
                _gv, _ev = _got.get(_f), _exp[_f]
                if (_gv is None) != (_ev is None) or (
                        _gv is not None and (
                            not _is_finite(_gv) or abs(
                                float(_gv) - _ev)
                            > 1e-9 * max(1.0, abs(_ev)))):
                    _blocks_ok = False
                    break
            if not _blocks_ok:
                break
        if not _blocks_ok:
            QMessageBox.critical(
                self, "summary 모집단 불일치",
                "summary의 ECD 모집단 통계가 인증된 입자 목록에서 다시 "
                "계산한 값과 다릅니다. 이 실행은 신뢰할 수 없어 "
                "불러오지 않습니다.")
            return
        # the remaining displayed quantities are recomputed from
        # the authenticated artifacts too (spec 2.5, v83): the
        # groove area fraction is the authenticated mask's mean, and
        # the intercept block is recomputed from the authenticated
        # labels at the authenticated scale -- a terminated run
        # records the core's fixed empty intercept shape instead
        _frac = summary.get("groove_area_fraction")
        if not _is_finite(_frac) or abs(
                float(_frac) - float(groove_arr.mean())) > 1e-9:
            QMessageBox.critical(
                self, "groove 면적 분율 불일치",
                "summary의 groove 면적 분율이 인증된 groove mask에서 "
                "다시 계산한 값과 다릅니다. 이 실행은 신뢰할 수 없어 "
                "불러오지 않습니다.")
            return
        _got_lbar = summary.get("lbar")
        if not isinstance(_got_lbar, dict):
            _lbar_ok = False
        elif summary.get("status") == "no_grains_detected":
            _lbar_ok = (
                _got_lbar.get("status") == "insufficient_intercepts"
                and _got_lbar.get("lbar_nm") is None
                and _got_lbar.get("segment_total") == 0
                and _got_lbar.get("line_count") == 0
                and _got_lbar.get("line_length_total") == 0.0)
        else:
            _exp_lbar = gc.intercept_lbar(labels_arr, _nmpp)
            _lbar_ok = (
                _got_lbar.get("status") == _exp_lbar["status"]
                and _got_lbar.get("segment_total")
                == _exp_lbar["segment_total"]
                and _got_lbar.get("line_count")
                == _exp_lbar["line_count"])
            if _lbar_ok:
                for _f in ("lbar_nm", "line_length_total"):
                    _gv2, _ev2 = _got_lbar.get(_f), _exp_lbar[_f]
                    if (_gv2 is None) != (_ev2 is None) or (
                            _gv2 is not None and (
                                not _is_finite(_gv2) or abs(
                                    float(_gv2) - _ev2)
                                > 1e-9 * max(1.0, abs(_ev2)))):
                        _lbar_ok = False
                        break
        if not _lbar_ok:
            QMessageBox.critical(
                self, "절편 블록 불일치",
                "summary의 절편(L̄) 블록이 인증된 labels에서 다시 계산한 "
                "값과 다릅니다. 이 실행은 신뢰할 수 없어 불러오지 "
                "않습니다.")
            return
        # the ROI rectangle that frames the montage is authenticated
        # against the ROI document the run_id binds (spec 2.5, v83):
        # when the document is present and hashes to the recorded
        # value, the rectangle must re-derive from it exactly -- a
        # shifted rectangle would place the labels over the wrong
        # source pixels. When the document cannot be authenticated
        # the montage falls back to labels-only (the render checks
        # this flag), like an unauthenticated source image (r76)
        self._rect_ok = False
        _roi_rec = summary.get("roi") or {}
        _roi_gp = _roi_rec.get("given_path")
        if not isinstance(_roi_gp, str):
            _roi_gp = None
        _roi_sha = None
        if _roi_gp:
            try:
                if os.path.isfile(_roi_gp):
                    _roi_sha = gc.file_sha256(_roi_gp)
            except OSError:
                _roi_sha = None
        if _roi_sha is not None and _roi_sha == _roi_rec.get(
                "file_sha256"):
            try:
                with open(_roi_gp, encoding="utf-8") as _rf:
                    _roi_doc = json.load(_rf)
                _wh = summary.get("image") or {}
                _rects = []
                for _prim in (True, False):
                    try:
                        _rects.append(gc.validate_roi_input(
                            _roi_doc, int(_wh["width"]),
                            int(_wh["height"]), primary=_prim)[0])
                    except Exception:
                        pass
                if [int(v) for v in (
                        _roi_rec.get("rect") or [])] in [
                        [int(v) for v in _r] for _r in _rects]:
                    self._rect_ok = True
                else:
                    QMessageBox.critical(
                        self, "ROI 직사각형 불일치",
                        "summary의 ROI 직사각형이 인증된 ROI 문서에서 "
                        "도출되는 값과 다릅니다. 이 실행은 신뢰할 수 "
                        "없어 불러오지 않습니다.")
                    return
            except Exception:
                self._rect_ok = False
        # the flags' reference median is the recomputed one (the
        # writer's rule: a block that reports no median produced no
        # ECD flags either)
        _med = _exp_blocks["border_excluded"]["median"]
        _sols = sorted(r["solidity"] for r in rows
                       if r["used"] and not r["touches_border"]
                       and r["solidity"] is not None)
        _cut = float(np.percentile(_sols, 10)) if _sols else None
        for r in rows:
            _exp = []
            if r["used"] and not r["touches_border"]:
                if _med and r["ecd_nm"] > 1.8 * _med:
                    _exp.append("large")
                if _med and r["ecd_nm"] < 0.4 * _med:
                    _exp.append("small")
                if _cut is not None and r["solidity"] is not None \
                        and r["solidity"] < _cut:
                    _exp.append("low_solidity")
            if sorted(r["flags"]) != sorted(_exp):
                QMessageBox.critical(
                    self, "risk flag 불일치",
                    "grains.csv의 risk_flags가 검증된 측정값에서 다시 "
                    "계산한 플래그와 다릅니다. 이 실행은 신뢰할 수 "
                    "없어 불러오지 않습니다.")
                return
        self.summary = summary
        self.grain_rows = rows
        self.run_dir = run_dir
        _ledger_path = os.path.join(run_dir, ACTIONS_FILENAME)
        _unreadable = False
        try:
            actions = load_actions(_ledger_path)
        except LedgerUnreadable:
            QMessageBox.critical(
                self, "감사 원장 형식 오류",
                "원장을 읽을 수 없습니다 (복호·해석 실패). 원장을 "
                "적용하지 않습니다 (fail-closed).")
            _unreadable = True
            actions = []
        self._discarded_ledger_sha = None
        self._discarded_ledger_unauthenticated = False
        if _unreadable and os.path.isfile(_ledger_path):
            self._note_discarded_ledger(_ledger_path)
        if not _unreadable and os.path.isfile(_ledger_path):
            # a ledger whose header lacks the mandatory columns is
            # malformed even with zero data rows (a header-only file
            # parses to [] and would otherwise be overwritten
            # silently at save)
            try:
                with open(_ledger_path, newline="",
                          encoding="utf-8") as _lf:
                    _fields = csv.DictReader(_lf).fieldnames or []
            except (UnicodeDecodeError, csv.Error, OSError):
                _fields = []
            if not set(ACTION_COLUMNS) <= set(_fields):
                QMessageBox.critical(
                    self, "감사 원장 형식 오류",
                    "원장의 머리글이 필수 열을 갖추지 못했습니다. "
                    "원장을 적용하지 않습니다 (fail-closed).")
                if os.path.isfile(_ledger_path):
                    self._note_discarded_ledger(_ledger_path)
                actions = []
            elif not actions:
                # a header-only ledger (complete header, zero data
                # rows) is malformed under the frozen contract: it
                # would otherwise be overwritten silently at save
                QMessageBox.critical(
                    self, "감사 원장 형식 오류",
                    "원장에 데이터 행이 없습니다 (머리글만 있는 "
                    "원장). 원장을 적용하지 않습니다 (fail-closed).")
                if os.path.isfile(_ledger_path):
                    self._note_discarded_ledger(_ledger_path)
                actions = []

        def _mark_discarded():
            if os.path.isfile(_ledger_path):
                self._note_discarded_ledger(_ledger_path)
        if any(any(a.get(_k) is None
                   for _k in ("run_id", "grain_label", "action"))
               for a in actions):
            QMessageBox.critical(
                self, "감사 원장 형식 오류",
                "원장에 필수 열이 없는 행이 있습니다. 원장을 적용하지 "
                "않습니다 (fail-closed).")
            _mark_discarded()
            actions = []
        stale = [a for a in actions
                 if a["run_id"] != summary["run_id"]]
        if stale:
            QMessageBox.critical(
                self, "stale 감사 원장",
                "원장에 현재 run_id와 다른 액션이 있습니다. 원장을 "
                "적용하지 않습니다 (fail-closed).")
            _mark_discarded()
            actions = []
        if any(_action_label(a) not in arr_labels
               for a in actions if a["run_id"] == summary["run_id"]):
            QMessageBox.critical(
                self, "감사 원장 라벨 불일치",
                "원장에 이 실행에 존재하지 않는 입자 라벨의 액션이 "
                "있습니다. 원장을 적용하지 않습니다 (fail-closed).")
            _mark_discarded()
            actions = []
        if any(a.get("action") != "exclude"
               for a in actions if a["run_id"] == summary["run_id"]):
            QMessageBox.critical(
                self, "감사 원장 액션 오류",
                "원장에 지원하지 않는 액션이 있습니다. 원장을 적용하지 "
                "않습니다 (fail-closed).")
            _mark_discarded()
            actions = []
        self._loaded_actions = actions
        excluded = excluded_labels(actions, summary["run_id"])
        self._fill_table(excluded, actions)
        self._refresh_stats(excluded)
        self._render_overlay(run_dir)
        self.run_loaded.emit(run_dir)

    def _fill_table(self, excluded: set[int],
                    actions: list[dict]) -> None:
        by_label = {a["grain_label"]: a for a in actions
                    if a["action"] == "exclude"}
        ranked = ranked_grains(self.grain_rows)
        flagged = [g for g in ranked if g["flags"]] or ranked
        self._displayed_labels = {g["grain_label"] for g in flagged}
        self.table.setRowCount(len(flagged))
        for i, g in enumerate(flagged):
            lab = QTableWidgetItem(str(g["grain_label"]))
            lab.setData(Qt.UserRole, g["grain_label"])
            self.table.setItem(i, 0, lab)
            self.table.setItem(i, 1, QTableWidgetItem(
                f"{g['ecd_nm']:.1f}"))
            self.table.setItem(i, 2, QTableWidgetItem(
                f"{g['solidity']:.3f}" if g["solidity"] is not None
                else ""))
            self.table.setItem(i, 3, QTableWidgetItem(
                ";".join(g["flags"])))
            chk = QCheckBox()
            prev = by_label.get(str(g["grain_label"]))
            chk.setChecked(g["grain_label"] in excluded)
            self.table.setCellWidget(i, 4, chk)
            self.table.setItem(i, 5, QTableWidgetItem(
                (prev.get("reason") or "") if prev else ""))
            self.table.setItem(i, 6, QTableWidgetItem(
                (prev.get("review_actor") or "") if prev else ""))

    def _refresh_stats(self, excluded: set[int]) -> None:
        s = self.summary
        blocks = recompute_ecd_blocks(self.grain_rows, excluded)
        def fmt(name, b):
            if b["status"] != "ok":
                return f"{name}: {b['status']} (N={b['N']})"
            return (f"{name}: N={b['N']}, mean={b['mean']:.1f} nm, "
                    f"median={b['median']:.1f} nm, sd={b['sd']:.1f} nm")
        lines = [
            f"run_id: {s['run_id'][:16]}…  "
            f"groove 면적 분율: {s['groove_area_fraction']:.3f}  "
            f"제외된 grain: {len(excluded)}개",
            fmt("ECD border_excluded (감사 전)",
                blocks["border_excluded"]["pre"]),
            fmt("ECD border_excluded (감사 후)",
                blocks["border_excluded"]["post"]),
            fmt("ECD border_included (감사 후)",
                blocks["border_included"]["post"]),
        ]
        lb = s["lbar"]
        if lb["status"] == "ok":
            lines.append(f"L̄ (재계산하지 않음): {lb['lbar_nm']:.1f} nm "
                         f"(segments {lb['segment_total']})")
        else:
            lines.append(f"L̄: {lb['status']}")
        self.stats_label.setText("\n".join(lines))

    def _on_table_selection(self) -> None:
        rows = {i.row() for i in self.table.selectedIndexes()}
        if len(rows) != 1 or not getattr(self, "run_dir", None):
            # no single selection: no region is highlighted (r99)
            if getattr(self, "_highlight_label", None) is not None:
                self._highlight_label = None
                if getattr(self, "run_dir", None):
                    self._render_overlay(self.run_dir)
            return
        item = self.table.item(rows.pop(), 0)
        if item is None:
            return
        self._highlight_label = item.data(Qt.UserRole)
        self._render_overlay(self.run_dir)

    def _render_overlay(self, run_dir: str) -> None:
        labels_path = os.path.join(run_dir, "labels.tif")
        if not os.path.isfile(labels_path):
            return
        try:
            import tifffile
            labels = tifffile.imread(labels_path)
        except Exception:
            return
        rng = np.random.default_rng(20261024)
        palette = rng.integers(40, 255, size=(4096, 3), dtype=np.uint8)
        palette[0] = (0, 0, 0)
        rgb = palette[labels.astype(np.int64) % 4096]
        # underlay: the source SEM grayscale, when the path recorded
        # at execution resolves from here -- the audit decision is
        # about grooves and necks IN the image, so the montage shows
        # the labels over it (spec 2.5); labels-only is the fallback
        try:
            given = (self.summary.get("image") or {}).get("given_path")
            if not isinstance(given, str):
                given = None
            src = None
            for cand in (given, os.path.join(
                    os.path.dirname(run_dir), given or "")):
                if cand and os.path.isfile(cand):
                    src = cand
                    break
            if src:
                from . import grain_core as _gc
                if _gc.file_sha256(src) != (
                        self.summary.get("image") or {}).get("sha256"):
                    src = None  # not the recorded image: the declared
                                # labels-only fallback applies (r76)
            if src:
                gray = _gc.load_image_gray(src)
                rect = (self.summary.get("roi") or {}).get("rect") \
                    if getattr(self, "_rect_ok", False) else None
                _usable = False
                if rect and len(rect) == 4:
                    x0, y0, x1, y1 = (int(v) for v in rect)
                    gray = gray[y0:y1, x0:x1]
                    _usable = gray.shape == labels.shape
                if not _usable:
                    # the recorded source is present and authenticated
                    # but its recorded crop cannot frame the labels:
                    # a surfaced failure, not the declared fallback
                    # (r77)
                    raise ValueError(
                        "ROI crop does not match the labels shape")
                g8 = np.clip(gray * 255.0, 0, 255).astype(np.float32)
                base = np.repeat(g8[:, :, None], 3, axis=2)
                tint = rgb.astype(np.float32)
                mask = (labels > 0)[:, :, None]
                rgb = np.where(
                    mask, 0.45 * base + 0.55 * tint,
                    base).astype(np.uint8)
        except Exception as _e:
            # a resolvable, hash-matching source that fails to decode
            # or crop is not the declared fallback situation: the
            # audit must not proceed on a silently degraded montage
            # (r76)
            QMessageBox.warning(
                self, "underlay 표시 실패",
                f"원본 SEM underlay를 표시하지 못했습니다: {_e}. "
                f"라벨만으로 표시합니다.")
        # row-to-region correspondence (spec 2.5, r98): the label
        # selected in the table is painted pure yellow over the
        # montage, so the operator sees exactly which region a
        # table exclusion would affect
        _hl = getattr(self, "_highlight_label", None)
        if _hl is not None:
            try:
                rgb[labels == int(_hl)] = (255, 255, 0)
            except (TypeError, ValueError):
                pass
        h, w, _ = rgb.shape
        img = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888)
        pix = QPixmap.fromImage(img.copy())
        self.overlay_label.setPixmap(pix.scaled(
            640, 480, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    # ---------------------------------------------------------- save --

    def _commit_audit_pair(self, ledger_path, ledger_bytes, audited):
        """Commit the audit pair (ledger, audited summary) as one
        decision (r115), under a marker-first quarantine (r117):
        the audit_pair_inconsistent.json marker is established
        BEFORE either member is replaced and is cleared only after
        a successful commit or a successful restoration, so a pair
        whose consistency is in doubt is never loadable. If the
        marker cannot be established the save is refused with the
        pair untouched. A run that already carries the marker is
        refused outright (r118): a retry must never snapshot an
        inconsistent pair and call restoring it a success.
        ledger_bytes=None means the new ledger state is NO file."""
        import hashlib
        audited_path = os.path.join(self.run_dir,
                                    "summary_audited.json")
        marker_path = os.path.join(self.run_dir,
                                   "audit_pair_inconsistent.json")
        if os.path.isfile(marker_path):
            raise RuntimeError(
                "audit save refused: this run is quarantined "
                "(audit_pair_inconsistent.json present) -- reconcile "
                "the audit pair manually before saving again")

        def _old(pth):
            if os.path.isfile(pth):
                with open(pth, "rb") as f:
                    return f.read()
            return None

        def _lift():
            try:
                os.remove(marker_path)
            except FileNotFoundError:
                pass
            except OSError as _e_lift:
                raise RuntimeError(
                    "the audit pair state changed, but the "
                    "quarantine marker could not be removed "
                    f"({_e_lift}); the run stays quarantined until "
                    "audit_pair_inconsistent.json is removed "
                    "manually") from _e_lift

        def _cleanup(*paths):
            for _t in paths:
                if _t and os.path.isfile(_t):
                    try:
                        os.remove(_t)
                    except OSError:
                        pass

        old_ledger, old_audited = _old(ledger_path), _old(audited_path)
        _payload = {
            "ledger_file": os.path.basename(ledger_path),
            "audited_file": "summary_audited.json",
            "previous_ledger_sha256": (
                hashlib.sha256(old_ledger).hexdigest()
                if old_ledger is not None else None),
            "previous_audited_sha256": (
                hashlib.sha256(old_audited).hexdigest()
                if old_audited is not None else None),
            "detail": "commit in progress",
        }
        try:
            cli._write_json(_payload, marker_path)
        except Exception as _e_mark:
            raise RuntimeError(
                "audit save refused: could not establish the "
                f"quarantine marker ({_e_mark})") from _e_mark
        tmp_aud = None
        tmp_led = None
        swapped = False
        audited_swapped = False
        try:
            tmp_aud = cli._stage_json(audited, audited_path)
            if ledger_bytes is not None:
                tmp_led = f"{ledger_path}.tmp-{os.getpid()}"
                with open(tmp_led, "wb") as f:
                    f.write(ledger_bytes)
            if ledger_bytes is None:
                if os.path.isfile(ledger_path):
                    os.remove(ledger_path)
                    swapped = True
            else:
                os.replace(tmp_led, ledger_path)
                swapped = True
            os.replace(tmp_aud, audited_path)
            audited_swapped = True
        except BaseException:
            if not swapped:
                # nothing was replaced (staging or the first swap
                # step failed before any destination changed): the
                # pair is untouched, so the quarantine has nothing
                # to protect and is lifted again (r118)
                _lift()
                _cleanup(tmp_aud, tmp_led)
                raise
            try:
                if old_ledger is None:
                    if os.path.isfile(ledger_path):
                        os.remove(ledger_path)
                else:
                    _rst = f"{ledger_path}.restore-{os.getpid()}"
                    with open(_rst, "wb") as f:
                        f.write(old_ledger)
                    os.replace(_rst, ledger_path)
                if audited_swapped:
                    if old_audited is None:
                        if os.path.isfile(audited_path):
                            os.remove(audited_path)
                    else:
                        _rst_a = (f"{audited_path}.restore-"
                                  f"{os.getpid()}")
                        with open(_rst_a, "wb") as f:
                            f.write(old_audited)
                        os.replace(_rst_a, audited_path)
            except OSError as _e_rst:
                raise RuntimeError(
                    "audit pair inconsistent: restore failed "
                    f"({_e_rst}); see audit_pair_inconsistent.json"
                    ) from _e_rst
            _lift()
            _cleanup(tmp_aud, tmp_led)
            raise
        _lift()
        _cleanup(tmp_aud, tmp_led)

    def _preserve_discarded(self, path):
        """Preserve the discarded ledger before it is replaced or
        removed: the copy counts as preservation only when its hash
        equals the original's, and an existing preservation file is
        trusted on the same equality -- never on its mere existence
        (r119). Any failure raises into the save's error boundary."""
        _keep = os.path.join(
            self.run_dir,
            f"review_actions_grain.discarded-"
            f"{self._discarded_ledger_sha[:8]}.csv")
        _src_sha = gc.file_sha256(path)
        if os.path.isfile(_keep):
            try:
                if gc.file_sha256(_keep) == _src_sha:
                    return
            except OSError:
                pass
        _tmp = f"{_keep}.tmp-{os.getpid()}"
        try:
            shutil.copyfile(path, _tmp)
            os.replace(_tmp, _keep)
        except OSError as _e_cp:
            try:
                os.remove(_tmp)
            except OSError:
                pass
            raise RuntimeError(
                "discarded-ledger preservation failed "
                f"({_e_cp})") from _e_cp
        if gc.file_sha256(_keep) != _src_sha:
            raise RuntimeError(
                "discarded-ledger preservation is not byte-identical")

    def _save_actions(self) -> None:
        if not self.summary or not self.run_dir:
            QMessageBox.warning(self, "저장 불가",
                                "먼저 분석 결과를 불러오세요.")
            return
        # loaded exclusions for grains NOT shown in the table (the
        # table shows flagged grains only) survive a save verbatim:
        # saving must never silently drop an audited exclusion the
        # operator did not see and decide on (r72)
        displayed = getattr(self, "_displayed_labels", set())
        actions = [{**a, "grain_label": _action_label(a)}
                   for a in getattr(self, "_loaded_actions", [])
                   if a["run_id"] == self.summary["run_id"]
                   and _action_label(a) not in displayed]
        for i in range(self.table.rowCount()):
            chk = self.table.cellWidget(i, 4)
            if not (chk and chk.isChecked()):
                continue
            label_item = self.table.item(i, 0)
            reason_item = self.table.item(i, 5)
            actor_item = self.table.item(i, 6)
            actions.append({
                "run_id": self.summary["run_id"],
                "image_key": self.summary["image"]["path"],
                "grain_label": label_item.data(Qt.UserRole),
                "action": "exclude",
                "reason": reason_item.text() if reason_item else "",
                "review_actor": actor_item.text() if actor_item else "",
            })
        path = os.path.join(self.run_dir, ACTIONS_FILENAME)
        _cur_sha = None
        if os.path.isfile(path):
            try:
                _cur_sha = gc.file_sha256(path)
            except OSError:
                _cur_sha = None
        if os.path.isfile(path) and (
                getattr(self, "_discarded_ledger_unauthenticated",
                        False)
                or (self._discarded_ledger_sha
                    and _cur_sha != self._discarded_ledger_sha)):
            QMessageBox.critical(
                self, "저장 거부",
                "폐기된 원장을 인증할 수 없거나 원장이 불러온 뒤 "
                "바뀌어, 보존 없이 덮어쓸 수 없습니다. 원장 파일을 "
                "확인한 뒤 다시 시도하세요.")
            return
        if not actions:
            # zero exclusions are represented by NO ledger file:
            # a header-only file is malformed by the loader's own
            # contract, so the writer never creates one (r87). A
            # DISCARDED ledger is preserved before removal -- the
            # preservation duty survives the zero case (r88)
            _preserve = bool(
                self._discarded_ledger_sha and os.path.isfile(path)
                and _cur_sha == self._discarded_ledger_sha)
            try:
                _blocks = recompute_ecd_blocks(self.grain_rows, set())
                _audited = dict(self.summary)
                _audited["audit"] = {
                    "pre": self.summary["ecd"],
                    "post": {k: v["post"] for k, v in _blocks.items()},
                    "n_excluded": 0,
                    "excluded_labels": [],
                }
                if _preserve:
                    self._preserve_discarded(path)
                self._commit_audit_pair(path, None, _audited)
            except Exception as _e_save:
                QMessageBox.critical(
                    self, "저장 실패",
                    f"감사 쌍을 저장하지 못했습니다: {_e_save}")
                return
            self._discarded_ledger_sha = None
            try:
                self._refresh_stats(set())
            except Exception as _e_ref:
                QMessageBox.critical(
                    self, "표시 갱신 실패",
                    f"감사 쌍은 저장됐지만 결과 표시를 갱신하지 "
                    f"못했습니다: {_e_ref}")
                return
            QMessageBox.information(
                self, "저장 완료",
                "제외 0건으로 저장했습니다 (원장 파일 없음).")
            return
        _preserve = bool(
            self._discarded_ledger_sha and os.path.isfile(path)
            and _cur_sha == self._discarded_ledger_sha)
        # retained rows are projected onto the frozen writer schema:
        # the loader tolerates extra columns, the writer never emits
        # them, and serialization itself sits inside the error
        # boundary like every other fallible save step (r120)
        _rows = [{k: a.get(k, "") for k in ACTION_COLUMNS}
                 for a in actions]
        try:
            _buf = io.StringIO(newline="")
            _w = csv.DictWriter(_buf, fieldnames=ACTION_COLUMNS)
            _w.writeheader()
            _w.writerows(_rows)
            excluded = {a["grain_label"] for a in actions}
            blocks = recompute_ecd_blocks(self.grain_rows, excluded)
            audited = dict(self.summary)
            audited["audit"] = {
                "pre": self.summary["ecd"],
                "post": {k: v["post"] for k, v in blocks.items()},
                "n_excluded": len(excluded),
                "excluded_labels": sorted(excluded),
            }
            if _preserve:
                self._preserve_discarded(path)
            self._commit_audit_pair(
                path, _buf.getvalue().encode("utf-8"), audited)
        except Exception as _e_save:
            QMessageBox.critical(
                self, "저장 실패",
                f"감사 쌍을 저장하지 못했습니다: {_e_save}")
            return
        self._discarded_ledger_sha = None
        try:
            self._refresh_stats(excluded)
        except Exception as _e_ref:
            QMessageBox.critical(
                self, "표시 갱신 실패",
                f"감사 쌍은 저장됐지만 결과 표시를 갱신하지 "
                f"못했습니다: {_e_ref}")
            return
        QMessageBox.information(
            self, "저장 완료",
            f"감사 액션 {len(actions)}건을 저장하고 ECD를 재계산했습니다 "
            f"(원본 summary.json은 보존됩니다).")
