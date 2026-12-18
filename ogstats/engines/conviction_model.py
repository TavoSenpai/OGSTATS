"""Temporal-validated scikit-learn meta-model for pick conviction scoring."""

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[2] / "data" / "conviction_model.joblib"
CAT_COLS = ["sport", "league", "category"]
EXTRA_NUM_COLS = [
    "elo_diff",
    "xg_total",
    "mc_entropy",
    "corners_total",
    "ref_rigor",
    "absences_shift_pp",
    "recent_hits_rate",
    "h2h_rate",
    "zscore_max",
    "market_edge",
]
NUM_COLS = ["probability", "fair_odd", "implied_edge", "recent_hit_rate"] + EXTRA_NUM_COLS
MIN_SAMPLES = 80
HGB_MIN_SAMPLES = 150


@dataclass
class ConvictionTrainResult:
    activated: bool
    n: int
    reason: str
    model_brier: Optional[float] = None
    base_brier: Optional[float] = None
    model_logloss: Optional[float] = None
    base_logloss: Optional[float] = None
    model_type: Optional[str] = None


def map_conviction_tier(prob: Optional[float]) -> str:
    if prob is None:
        return "Estándar"
    if prob >= 0.66:
        return "Alta convicción"
    if prob >= 0.54:
        return "Estándar"
    return "Cautela"


def _safe_float(val: Any, default: float) -> float:
    try:
        v = float(val)
        return v if np.isfinite(v) else default
    except (TypeError, ValueError):
        return default


def _parse_extra_features(raw: Any) -> Dict[str, float]:
    defaults = {
        "elo_diff": 0.0,
        "xg_total": 2.6,
        "mc_entropy": 0.72,
        "corners_total": 9.5,
        "ref_rigor": 1.0,
        "absences_shift_pp": 0.0,
        "recent_hits_rate": 0.55,
        "h2h_rate": 0.5,
        "zscore_max": 0.0,
        "market_edge": 0.0,
    }
    if not raw:
        return defaults
    data: Dict[str, Any] = {}
    if isinstance(raw, dict):
        data = raw
    elif isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                data = parsed
        except Exception:
            return defaults
    return {k: _safe_float(data.get(k), dval) for k, dval in defaults.items()}


def _build_training_frame(rows: List[Dict[str, Any]]) -> Tuple[pd.DataFrame, np.ndarray]:
    graded = [r for r in rows if str(r.get("status") or "").lower() in ("won", "lost")]
    graded.sort(key=lambda r: (str(r.get("match_date") or ""), int(r.get("id") or 0)))

    rolling: Dict[Tuple[str, str], Deque[float]] = defaultdict(lambda: deque(maxlen=20))
    records: List[Dict[str, Any]] = []
    targets: List[int] = []

    for r in graded:
        sport = str(r.get("sport") or "football")
        league = str(r.get("league") or "UNKNOWN")
        category = str(r.get("category") or "Resultado")
        prob = max(0.01, min(0.99, _safe_float(r.get("probability"), 0.55)))
        fair_odd = max(1.02, _safe_float(r.get("fair_odd"), round(1.0 / prob, 4)))
        open_odd = _safe_float(r.get("opening_market_odds"), 0.0)
        implied_edge = (prob - (1.0 / open_odd)) if open_odd > 1.01 else 0.0

        hist = rolling[(sport, category)]
        recent_hr = (sum(hist) / len(hist)) if hist else 0.55
        extras = _parse_extra_features(r.get("features_json"))

        rec: Dict[str, Any] = {
            "sport": sport,
            "league": league,
            "category": category,
            "probability": prob,
            "fair_odd": fair_odd,
            "implied_edge": implied_edge,
            "recent_hit_rate": recent_hr,
        }
        rec.update(extras)
        records.append(rec)
        y = 1 if str(r.get("status")).lower() == "won" else 0
        targets.append(y)
        hist.append(float(y))

    return pd.DataFrame(records), np.asarray(targets, dtype=int)


def _make_pipeline(n_samples: int = MIN_SAMPLES) -> Tuple[Pipeline, str]:
    pre = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT_COLS),
            ("num", StandardScaler(), NUM_COLS),
        ]
    )
    if n_samples >= HGB_MIN_SAMPLES:
        base_clf = HistGradientBoostingClassifier(
            max_iter=120,
            max_depth=4,
            learning_rate=0.06,
            min_samples_leaf=15,
            l2_regularization=1.0,
            random_state=42,
        )
        clf: Any = CalibratedClassifierCV(estimator=base_clf, method="isotonic", cv=3)
        return Pipeline(steps=[("pre", pre), ("clf", clf)]), "hgb_isotonic"
    return (
        Pipeline(
            steps=[
                ("pre", pre),
                ("clf", LogisticRegression(C=0.75, max_iter=500)),
            ]
        ),
        "logistic_regression",
    )


def train_conviction_model(
    rows: List[Dict[str, Any]],
    artifact_path: Path = DEFAULT_MODEL_PATH,
    min_samples: int = MIN_SAMPLES,
) -> ConvictionTrainResult:
    df, y = _build_training_frame(rows)
    n = len(df)
    if n < min_samples or len(np.unique(y)) < 2:
        return ConvictionTrainResult(
            activated=False,
            n=n,
            reason="insufficient_samples",
        )

    n_splits = min(5, max(2, n // 25))
    tscv = TimeSeriesSplit(n_splits=n_splits)

    oof_preds: List[float] = []
    oof_base: List[float] = []
    oof_y: List[int] = []
    model_type = "hgb_isotonic" if n >= HGB_MIN_SAMPLES else "logistic_regression"

    for train_idx, val_idx in tscv.split(df):
        y_tr = y[train_idx]
        if len(np.unique(y_tr)) < 2:
            continue
        # Ensure enough minority samples for isotonic CV=3 inside HistGradientBoosting
        fold_n = len(train_idx) if (np.bincount(y_tr).min() >= 6) else min(len(train_idx), HGB_MIN_SAMPLES - 1)
        fold_pipe, _ = _make_pipeline(n_samples=fold_n)
        fold_pipe.fit(df.iloc[train_idx], y_tr)
        preds = np.clip(fold_pipe.predict_proba(df.iloc[val_idx])[:, 1], 1e-4, 1.0 - 1e-4)
        base = np.clip(df.iloc[val_idx]["probability"].to_numpy(dtype=float), 1e-4, 1.0 - 1e-4)
        oof_preds.extend(preds.tolist())
        oof_base.extend(base.tolist())
        oof_y.extend(y[val_idx].tolist())

    if not oof_y or len(np.unique(oof_y)) < 2:
        return ConvictionTrainResult(activated=False, n=n, reason="insufficient_cv_folds")

    m_brier = float(brier_score_loss(oof_y, oof_preds))
    b_brier = float(brier_score_loss(oof_y, oof_base))
    m_ll = float(log_loss(oof_y, oof_preds, labels=[0, 1]))
    b_ll = float(log_loss(oof_y, oof_base, labels=[0, 1]))

    if m_brier > b_brier or m_ll > (b_ll + 0.005):
        return ConvictionTrainResult(
            activated=False,
            n=n,
            reason="no_cv_improvement",
            model_brier=round(m_brier, 4),
            base_brier=round(b_brier, 4),
            model_logloss=round(m_ll, 4),
            base_logloss=round(b_ll, 4),
            model_type=model_type,
        )

    eff_n = n if (np.bincount(y).min() >= 6) else min(n, HGB_MIN_SAMPLES - 1)
    full_pipe, final_model_type = _make_pipeline(n_samples=eff_n)
    full_pipe.fit(df, y)
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "pipeline": full_pipe,
            "model_type": final_model_type,
            "n": n,
            "model_brier": round(m_brier, 4),
            "base_brier": round(b_brier, 4),
            "trained_at": datetime.now(timezone.utc).isoformat(),
        },
        artifact_path,
    )
    return ConvictionTrainResult(
        activated=True,
        n=n,
        reason="activated",
        model_brier=round(m_brier, 4),
        base_brier=round(b_brier, 4),
        model_logloss=round(m_ll, 4),
        base_logloss=round(b_ll, 4),
        model_type=final_model_type,
    )


class ConvictionModel:
    def __init__(self, artifact_path: Path = DEFAULT_MODEL_PATH) -> None:
        self.artifact_path = artifact_path
        self._pipeline: Any = None
        self._loaded_mtime: Optional[float] = None

    def _ensure_loaded(self) -> bool:
        if not self.artifact_path.is_file():
            self._pipeline = None
            return False
        try:
            mtime = self.artifact_path.stat().st_mtime
            if self._pipeline is None or self._loaded_mtime != mtime:
                payload = joblib.load(self.artifact_path)
                self._pipeline = payload.get("pipeline")
                self._loaded_mtime = mtime
            return self._pipeline is not None
        except Exception:
            self._pipeline = None
            return False

    def predict_conviction(self, features: Dict[str, Any]) -> Tuple[str, Optional[float]]:
        if not self._ensure_loaded():
            return "Estándar", None
        prob = max(0.01, min(0.99, _safe_float(features.get("probability"), 0.55)))
        fair_odd = max(1.02, _safe_float(features.get("fair_odd"), round(1.0 / prob, 4)))
        edge_pct = features.get("edge_pct")
        implied_edge = _safe_float(edge_pct, 0.0) / 100.0 if edge_pct is not None else 0.0
        recent_hr = _safe_float(features.get("recent_hit_rate"), 0.55)
        extras = _parse_extra_features(features.get("features_json") or features)

        rec: Dict[str, Any] = {
            "sport": str(features.get("sport") or "football"),
            "league": str(features.get("league") or "UNKNOWN"),
            "category": str(features.get("category") or "Resultado"),
            "probability": prob,
            "fair_odd": fair_odd,
            "implied_edge": implied_edge,
            "recent_hit_rate": recent_hr,
        }
        rec.update(extras)
        row = pd.DataFrame([rec])
        try:
            pred = float(self._pipeline.predict_proba(row)[0][1])
            pred = round(max(0.01, min(0.99, pred)), 4)
            return map_conviction_tier(pred), pred
        except Exception:
            return "Estándar", None
