"""Walk-forward evaluation & cluster-bootstrap diagnostic harness for OGSTATS picks_ledger.db.

Usage:
    python scripts/evaluate_picks.py
    python scripts/evaluate_picks.py --db data/picks_ledger.db --sport football --folds 4
"""

from __future__ import annotations

import argparse
import math
import random
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ogstats.engines.calibration import HierarchicalPlattCalibrator, evaluate_segment_gates  # noqa: E402

SHADOW_FOOTBALL_CATS = {"Jugador", "Goleador", "1er Tiempo"}
SHADOW_NBA_CATS = {"Hándicap", "Total"}
MIN_PUBLISHED_PROB = 0.58


def is_phase1_published(row: Dict[str, Any]) -> bool:
    """Evaluates whether a pick passes Phase-1 quality gates (excluding shadow segments and < 58%)."""
    if "published" in row and row["published"] is not None and int(row["published"]) == 0:
        return False
    sport = str(row.get("sport") or "").lower()
    cat = str(row.get("category") or "")
    prob = float(row.get("probability") or 0.0)
    if prob < MIN_PUBLISHED_PROB:
        return False
    if sport == "football" and cat in SHADOW_FOOTBALL_CATS:
        return False
    if sport == "nba" and cat in SHADOW_NBA_CATS:
        return False
    return True


def compute_metrics(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Computes Hit Rate, Avg Pred, Brier, Log-Loss, and 10-bin ECE."""
    n = len(rows)
    if n == 0:
        return {
            "n": 0,
            "matches": 0,
            "won": 0,
            "hit_rate": None,
            "avg_pred": None,
            "brier": None,
            "log_loss": None,
            "ece": None,
        }

    won = 0
    pred_sum = 0.0
    brier_sum = 0.0
    ll_sum = 0.0
    net_units = 0.0
    clv_vals: List[float] = []
    bins: Dict[int, List[Tuple[float, float]]] = defaultdict(list)
    match_keys = set()

    for r in rows:
        p = max(1e-4, min(1.0 - 1e-4, float(r["probability"])))
        y = 1.0 if r["status"] == "won" else 0.0
        won += int(y)
        pred_sum += p
        brier_sum += (p - y) ** 2
        ll_sum += -(y * math.log(p) + (1.0 - y) * math.log(1.0 - p))
        if y == 1.0:
            op_odd = r.get("opening_market_odds")
            if op_odd is not None and float(op_odd) > 1.01:
                eff_odd = float(op_odd)
            else:
                fair = float(r.get("fair_odd") or (1.0 / p))
                eff_odd = max(1.18, fair * 0.96)
            net_units += eff_odd - 1.0
        else:
            net_units -= 1.0
        if r.get("clv_pct") is not None:
            clv_vals.append(float(r["clv_pct"]))
        b_idx = min(9, int(p * 10.0))
        bins[b_idx].append((p, y))
        match_keys.add((r.get("sport"), r.get("match_id")))

    ece = 0.0
    for items in bins.values():
        bn = len(items)
        avg_p = sum(x[0] for x in items) / bn
        avg_y = sum(x[1] for x in items) / bn
        ece += (bn / n) * abs(avg_p - avg_y)

    return {
        "n": n,
        "matches": len(match_keys),
        "won": won,
        "hit_rate": round((won / n) * 100.0, 1),
        "avg_pred": round((pred_sum / n) * 100.0, 1),
        "brier": round(brier_sum / n, 4),
        "log_loss": round(ll_sum / n, 4),
        "ece": round(ece, 4),
        "roi_pct": round((net_units / n) * 100.0, 1),
        "clv_n": len(clv_vals),
        "avg_clv_pct": round(sum(clv_vals) / len(clv_vals), 2) if clv_vals else None,
    }


def cluster_bootstrap_ci(
    rows: Sequence[Dict[str, Any]],
    iters: int = 500,
    seed: int = 42,
) -> Tuple[Optional[float], Optional[float]]:
    """Computes 95% confidence interval for hit rate (%) resampling clusters by (sport, match_id)."""
    if not rows:
        return None, None
    clusters: Dict[Tuple[Any, Any], List[float]] = defaultdict(list)
    for r in rows:
        clusters[(r.get("sport"), r.get("match_id"))].append(
            1.0 if r["status"] == "won" else 0.0
        )
    keys = list(clusters.keys())
    k_len = len(keys)
    if k_len < 2:
        return None, None

    rng = random.Random(seed)
    rates: List[float] = []
    for _ in range(iters):
        wins = 0.0
        total = 0
        for _ in range(k_len):
            vals = clusters[keys[rng.randrange(k_len)]]
            wins += sum(vals)
            total += len(vals)
        if total > 0:
            rates.append((wins / total) * 100.0)
    rates.sort()
    lo_idx = max(0, int(0.025 * len(rates)))
    hi_idx = min(len(rates) - 1, int(0.975 * len(rates)))
    return round(rates[lo_idx], 1), round(rates[hi_idx], 1)


def walk_forward_report(
    rows: Sequence[Dict[str, Any]],
    folds: int = 4,
) -> List[Dict[str, Any]]:
    """Chronological walk-forward blocks (sorted by match_date)."""
    ordered = sorted(rows, key=lambda r: (str(r.get("match_date") or ""), int(r.get("id") or 0)))
    n = len(ordered)
    if n < folds * 5:
        return []
    step = n // folds
    out = []
    for i in range(folds):
        start = i * step
        end = n if i == folds - 1 else (i + 1) * step
        chunk = ordered[start:end]
        m = compute_metrics(chunk)
        out.append({
            "fold": i + 1,
            "from": str(chunk[0]["match_date"])[:10],
            "to": str(chunk[-1]["match_date"])[:10],
            **m,
        })
    return out


def load_graded_rows(db_path: Path, sport: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        q = "SELECT * FROM picks WHERE status IN ('won', 'lost')"
        params: List[Any] = []
        if sport:
            q += " AND sport = ?"
            params.append(sport)
        q += " ORDER BY match_date ASC, id ASC"
        return [dict(r) for r in conn.execute(q, params).fetchall()]
    finally:
        conn.close()


def _print_summary(title: str, rows: Sequence[Dict[str, Any]], iters: int, seed: int) -> None:
    m = compute_metrics(rows)
    lo, hi = cluster_bootstrap_ci(rows, iters=iters, seed=seed)
    ci_str = f"[{lo:.1f}%, {hi:.1f}%]" if lo is not None and hi is not None else "[n/a]"
    clv_str = f" | CLV={m['avg_clv_pct']:+.2f}% (n={m['clv_n']})" if m.get("avg_clv_pct") is not None else ""
    print(f"\n=== {title} ===")
    print(
        f"n={m['n']} (partidos={m['matches']}) | aciertos={m['won']} ({m['hit_rate']}%) | "
        f"IC95%_cluster={ci_str} | pred_media={m['avg_pred']}% | "
        f"Brier={m['brier']} | LogLoss={m['log_loss']} | ECE={m['ece']} | ROI={m.get('roi_pct')}%{clv_str}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Walk-forward & cluster-bootstrap evaluation for OGSTATS.")
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "picks_ledger.db",
    )
    parser.add_argument("--sport", type=str, default=None, choices=["football", "nba"])
    parser.add_argument("--folds", type=int, default=4)
    parser.add_argument("--bootstrap-iters", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rows = load_graded_rows(args.db, args.sport)
    if not rows:
        print("No graded picks found.")
        return

    _print_summary("UNIVERSO COMPLETO (Historico)", rows, args.bootstrap_iters, args.seed)

    pub_rows = [r for r in rows if is_phase1_published(r)]
    _print_summary("POLITICA FASE 1 (Publicados sin sombra y >= 58%)", pub_rows, args.bootstrap_iters, args.seed)

    shadow_rows = [r for r in rows if not is_phase1_published(r)]
    _print_summary("MODO SOMBRA FASE 1 (Filtrados)", shadow_rows, args.bootstrap_iters, args.seed)

    print("\n=== WALK-FORWARD (Politica Fase 1) ===")
    for f in walk_forward_report(pub_rows, folds=args.folds):
        print(
            f"Fold {f['fold']} ({f['from']} -> {f['to']}): n={f['n']:3d} | "
            f"hit={f['hit_rate']}% | pred={f['avg_pred']}% | Brier={f['brier']} | ECE={f['ece']}"
        )

    print("\n=== SEGMENTOS PUBLICADOS FASE 1 ===")
    by_seg: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for r in pub_rows:
        by_seg[(r["sport"], r["category"])].append(r)
    for (sp, cat), grp in sorted(by_seg.items(), key=lambda kv: len(kv[1]), reverse=True):
        m = compute_metrics(grp)
        lo, hi = cluster_bootstrap_ci(grp, iters=args.bootstrap_iters, seed=args.seed)
        print(
            f"{sp:8s} | {cat:12s} | n={m['n']:3d} | hit={m['hit_rate']:5.1f}% "
            f"[{lo}%, {hi}%] | pred={m['avg_pred']:5.1f}% | Brier={m['brier']}"
        )

    # Phase 2: strictly chronological walk-forward Platt calibration (fit on past folds only)
    ordered_all = sorted(rows, key=lambda r: (str(r.get("match_date") or ""), int(r.get("id") or 0)))
    n_all = len(ordered_all)
    if n_all >= args.folds * 10:
        step_all = n_all // args.folds
        wf_eval_rows: List[Dict[str, Any]] = []
        for idx in range(1, args.folds):
            split_at = idx * step_all
            end_at = n_all if idx == args.folds - 1 else (idx + 1) * step_all
            train_slice = ordered_all[:split_at]
            test_slice = ordered_all[split_at:end_at]
            cal = HierarchicalPlattCalibrator.fit(train_slice)
            for r in test_slice:
                raw_p = float(r.get("raw_probability") if r.get("raw_probability") is not None else r["probability"])
                p_cal = cal.predict(str(r["sport"]), str(r["category"]), raw_p, league=str(r.get("league") or ""))
                tier = cal.confidence_tier(str(r["sport"]), str(r["category"]), p_cal)
                row_copy = dict(r)
                row_copy["raw_probability"] = raw_p
                row_copy["probability"] = p_cal
                row_copy["calibrated_tier"] = tier
                wf_eval_rows.append(row_copy)

        raw_oos = [dict(r, probability=float(r.get("raw_probability") if r.get("raw_probability") is not None else r["probability"])) for r in ordered_all[step_all:]]
        raw_oos_p1 = [r for r in raw_oos if is_phase1_published(r)]
        cal_oos_p1 = [r for r in wf_eval_rows if is_phase1_published(r)]
        cal_oos_p2 = [r for r in cal_oos_p1 if float(r["probability"]) >= 0.62]

        _print_summary("OOS FASE 1 (Sin calibrar, folds 2..K)", raw_oos_p1, args.bootstrap_iters, args.seed)
        _print_summary("OOS FASE 2 (Platt walk-forward sobre set Fase 1)", cal_oos_p1, args.bootstrap_iters, args.seed)
        _print_summary("OOS FASE 2 (Platt walk-forward + piso p_cal >= 62%)", cal_oos_p2, args.bootstrap_iters, args.seed)

        print("\n=== TIERS CALIBRADOS FASE 2 (OOS set Fase 1) ===")
        by_tier: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in cal_oos_p1:
            by_tier[str(r.get("calibrated_tier") or "Moderada")].append(r)
        for tier_name in ("Alta", "Media-Alta", "Moderada"):
            grp = by_tier.get(tier_name, [])
            if not grp:
                continue
            m = compute_metrics(grp)
            print(
                f"{tier_name:10s} | n={m['n']:3d} | hit={m['hit_rate']:5.1f}% | "
                f"pred={m['avg_pred']:5.1f}% | Brier={m['brier']} | ECE={m['ece']}"
            )

    print("\n=== GATES Y KILL-SWITCH RODANTE POR SEGMENTO (ultimos 100) ===")
    gates = evaluate_segment_gates(rows)
    for (sp, cat), st in sorted(gates.items(), key=lambda kv: (kv[0][0], -kv[1].n)):
        status_lbl = "KILLED->SOMBRA" if st.killed else ("PROMOTE_READY" if st.promote_ready else "ACTIVE/HOLD")
        print(
            f"{sp:8s} | {cat:12s} | n={st.n:3d} | hit={st.hit_rate * 100:5.1f}% | "
            f"LB80={st.wilson_lb_80 * 100:5.1f}% | ECE={st.ece:.4f} | {status_lbl} ({st.reason})"
        )


if __name__ == "__main__":
    main()
