"""Hierarchical walk-forward Platt calibration and Wilson/Beta confidence tiers."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple


def _clamp_prob(p: float, eps: float = 1e-4) -> float:
    return max(eps, min(1.0 - eps, float(p)))


def _logit(p: float) -> float:
    pc = _clamp_prob(p)
    return math.log(pc / (1.0 - pc))


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-min(50.0, x))
        return 1.0 / (1.0 + z)
    z = math.exp(max(-50.0, x))
    return z / (1.0 + z)


def blend_logit_probabilities(
    p_model: float,
    p_market: Optional[float],
    w_model: float = 0.65,
    w_market: float = 0.35,
    bias: float = 0.0,
) -> float:
    """Blends model and market implied probabilities in logit space (log-odds pooling)."""
    pm = _clamp_prob(p_model, eps=0.02)
    if p_market is None:
        return pm
    mkt_f = float(p_market)
    if not (0.05 < mkt_f < 0.95):
        return pm
    eta = float(w_model) * _logit(pm) + float(w_market) * _logit(mkt_f) + float(bias)
    return _clamp_prob(_sigmoid(eta), eps=0.02)


def calibrated_market_ev_pct(p_cal: float, p_market: Optional[float]) -> Optional[float]:
    """Expected value (%) of p_cal against implied market fair odd (1 / p_market)."""
    if p_market is None:
        return None
    mkt_f = float(p_market)
    if not (0.02 < mkt_f < 0.98):
        return None
    mkt_odd = 1.0 / mkt_f
    return round((float(p_cal) * mkt_odd - 1.0) * 100.0, 2)


def wilson_lower_bound(wins: float, n: float, z: float = 1.2816) -> float:
    """Lower bound of the Wilson score interval (default z=1.2816 ~ 90% one-sided)."""
    n_f = float(n)
    if n_f <= 0.0:
        return 0.0
    p_hat = max(0.0, min(1.0, float(wins) / n_f))
    z2 = z * z
    denom = 1.0 + z2 / n_f
    center = p_hat + z2 / (2.0 * n_f)
    rad = z * math.sqrt((p_hat * (1.0 - p_hat) + z2 / (4.0 * n_f)) / n_f)
    return max(0.0, min(1.0, (center - rad) / denom))


def calibrated_confidence_tier(
    p_cal: float,
    *,
    segment_wins: Optional[float] = None,
    segment_n: Optional[int] = None,
    is_shadow: bool = False,
    is_prop: bool = False,
) -> str:
    """Derives monotonic confidence tier from calibrated probability and segment Wilson lower bound."""
    if is_shadow:
        return "Valor Prop" if is_prop else "Sombra"
    p = float(p_cal)
    lb: Optional[float] = None
    if segment_n is not None and segment_n >= 20 and segment_wins is not None:
        lb = wilson_lower_bound(float(segment_wins), float(segment_n))

    if p >= 0.71 and (lb is None or lb >= 0.63):
        return "Alta"
    if p >= 0.62 and (lb is None or lb >= 0.54):
        return "Media-Alta"
    return "Valor Prop" if is_prop else "Moderada"


@dataclass(frozen=True)
class PlattParams:
    a: float = 1.0
    b: float = 0.0
    n: int = 0

    def predict(self, p_raw: float) -> float:
        return _clamp_prob(_sigmoid(self.a * _logit(p_raw) + self.b), eps=0.02)


def _fit_platt_2d(
    samples: List[Tuple[float, float]],
    prior_a: float = 1.0,
    prior_b: float = 0.0,
    reg_a: float = 4.0,
    reg_b: float = 2.0,
    max_iter: int = 25,
) -> Tuple[float, float]:
    """Fits p = sigmoid(a * logit(p_raw) + b) with L2 prior toward (prior_a, prior_b) via damped Newton-Raphson."""
    if not samples:
        return prior_a, prior_b

    zs = [_logit(p) for p, _ in samples]
    ys = [float(y) for _, y in samples]
    a, b = float(prior_a), float(prior_b)

    def _loss(ca: float, cb: float) -> float:
        tot = 0.5 * reg_a * (ca - prior_a) ** 2 + 0.5 * reg_b * (cb - prior_b) ** 2
        for z, y in zip(zs, ys):
            eta = ca * z + cb
            # stable log(1 + exp(eta)) - y * eta
            if eta > 0:
                tot += eta + math.log1p(math.exp(-min(50.0, eta))) - y * eta
            else:
                tot += math.log1p(math.exp(max(-50.0, eta))) - y * eta
        return tot

    cur_loss = _loss(a, b)
    for _ in range(max_iter):
        g_a = reg_a * (a - prior_a)
        g_b = reg_b * (b - prior_b)
        h_aa = reg_a
        h_ab = 0.0
        h_bb = reg_b

        for z, y in zip(zs, ys):
            p = _sigmoid(a * z + b)
            diff = p - y
            w = max(1e-6, p * (1.0 - p))
            g_a += diff * z
            g_b += diff
            h_aa += w * z * z
            h_ab += w * z
            h_bb += w

        det = h_aa * h_bb - h_ab * h_ab
        if det <= 1e-12:
            break
        step_a = (h_bb * g_a - h_ab * g_b) / det
        step_b = (-h_ab * g_a + h_aa * g_b) / det
        if abs(step_a) < 1e-6 and abs(step_b) < 1e-6:
            break

        alpha = 1.0
        accepted = False
        while alpha >= 1e-3:
            na = max(0.35, min(1.40, a - alpha * step_a))
            nb = max(-1.20, min(1.20, b - alpha * step_b))
            nl = _loss(na, nb)
            if nl <= cur_loss + 1e-9:
                a, b, cur_loss = na, nb, nl
                accepted = True
                break
            alpha *= 0.5
        if not accepted:
            break

    return round(a, 5), round(b, 5)


def _fit_platt_offset(
    samples: List[Tuple[float, float]],
    fixed_a: float,
    prior_b: float,
    reg_b: float = 4.0,
    max_iter: int = 20,
) -> float:
    """Fits intercept b with fixed slope a via 1D Newton-Raphson."""
    if not samples:
        return prior_b
    zs = [fixed_a * _logit(p) for p, _ in samples]
    ys = [float(y) for _, y in samples]
    b = float(prior_b)
    for _ in range(max_iter):
        g = reg_b * (b - prior_b)
        h = reg_b
        for az, y in zip(zs, ys):
            p = _sigmoid(az + b)
            g += p - y
            h += max(1e-6, p * (1.0 - p))
        step = g / h
        nb = max(-1.20, min(1.20, b - step))
        if abs(nb - b) < 1e-6:
            b = nb
            break
        b = nb
    return round(b, 5)


class HierarchicalPlattCalibrator:
    """Three-level hierarchical Platt calibrator: sport -> (sport, category) -> (sport, category, league)."""

    def __init__(
        self,
        sport_params: Optional[Dict[str, PlattParams]] = None,
        category_params: Optional[Dict[Tuple[str, str], PlattParams]] = None,
        league_params: Optional[Dict[Tuple[str, str, str], PlattParams]] = None,
        category_stats: Optional[Dict[Tuple[str, str], Tuple[float, int]]] = None,
    ) -> None:
        self.sport_params = sport_params or {}
        self.category_params = category_params or {}
        self.league_params = league_params or {}
        self.category_stats = category_stats or {}

    @classmethod
    def fit(
        cls,
        rows: Iterable[Dict[str, Any]],
        *,
        min_sport_n: int = 20,
        min_cat_n: int = 12,
        min_league_n: int = 8,
        league_shrinkage_k: float = 50.0,
    ) -> "HierarchicalPlattCalibrator":
        by_sport: Dict[str, List[Tuple[float, float]]] = defaultdict(list)
        by_cat: Dict[Tuple[str, str], List[Tuple[float, float]]] = defaultdict(list)
        by_league: Dict[Tuple[str, str, str], List[Tuple[float, float]]] = defaultdict(list)
        cat_stats: Dict[Tuple[str, str], List[float]] = defaultdict(lambda: [0.0, 0])

        for r in rows:
            status = str(r.get("status") or "").lower()
            if status not in ("won", "lost"):
                continue
            raw_p = r.get("raw_probability")
            if raw_p is None:
                raw_p = r.get("probability")
            if raw_p is None:
                continue
            p_val = _clamp_prob(float(raw_p))
            y = 1.0 if status == "won" else 0.0
            sp = str(r.get("sport") or "").strip().lower()
            cat = str(r.get("category") or "").strip()
            lg = str(r.get("league") or "").strip().upper()
            if not sp or not cat:
                continue

            by_sport[sp].append((p_val, y))
            by_cat[(sp, cat)].append((p_val, y))
            if lg:
                by_league[(sp, cat, lg)].append((p_val, y))
            cat_stats[(sp, cat)][0] += y
            cat_stats[(sp, cat)][1] += 1

        sport_params: Dict[str, PlattParams] = {}
        for sp, smp in by_sport.items():
            if len(smp) >= min_sport_n:
                a_sp, b_sp = _fit_platt_2d(smp, prior_a=1.0, prior_b=0.0, reg_a=5.0, reg_b=3.0)
                sport_params[sp] = PlattParams(a=a_sp, b=b_sp, n=len(smp))
            else:
                sport_params[sp] = PlattParams(a=1.0, b=0.0, n=len(smp))

        category_params: Dict[Tuple[str, str], PlattParams] = {}
        for (sp, cat), smp in by_cat.items():
            parent = sport_params.get(sp, PlattParams())
            if len(smp) >= min_cat_n:
                a_cat, b_cat = _fit_platt_2d(
                    smp,
                    prior_a=parent.a,
                    prior_b=parent.b,
                    reg_a=10.0,
                    reg_b=5.0,
                )
                category_params[(sp, cat)] = PlattParams(a=a_cat, b=b_cat, n=len(smp))
            else:
                category_params[(sp, cat)] = PlattParams(a=parent.a, b=parent.b, n=len(smp))

        league_params: Dict[Tuple[str, str, str], PlattParams] = {}
        for (sp, cat, lg), smp in by_league.items():
            parent = category_params.get((sp, cat)) or sport_params.get(sp, PlattParams())
            n_lg = len(smp)
            if n_lg >= min_league_n:
                b_obs = _fit_platt_offset(smp, fixed_a=parent.a, prior_b=parent.b, reg_b=3.0)
                w = n_lg / (n_lg + league_shrinkage_k)
                b_shrunk = round(parent.b + w * (b_obs - parent.b), 5)
                league_params[(sp, cat, lg)] = PlattParams(a=parent.a, b=b_shrunk, n=n_lg)

        frozen_stats: Dict[Tuple[str, str], Tuple[float, int]] = {
            k: (float(v[0]), int(v[1])) for k, v in cat_stats.items()
        }
        return cls(
            sport_params=sport_params,
            category_params=category_params,
            league_params=league_params,
            category_stats=frozen_stats,
        )

    def get_params(self, sport: str, category: str, league: Optional[str] = None) -> PlattParams:
        sp = (sport or "").strip().lower()
        cat = (category or "").strip()
        lg = (league or "").strip().upper()
        if lg and (sp, cat, lg) in self.league_params:
            return self.league_params[(sp, cat, lg)]
        if (sp, cat) in self.category_params:
            return self.category_params[(sp, cat)]
        if sp in self.sport_params:
            return self.sport_params[sp]
        return PlattParams()

    def predict(self, sport: str, category: str, p_raw: float, league: Optional[str] = None) -> float:
        params = self.get_params(sport, category, league=league)
        return params.predict(p_raw)

    def get_category_stats(self, sport: str, category: str) -> Tuple[Optional[float], Optional[int]]:
        sp = (sport or "").strip().lower()
        cat = (category or "").strip()
        if (sp, cat) in self.category_stats:
            wins, n = self.category_stats[(sp, cat)]
            return wins, n
        return None, None

    def confidence_tier(
        self,
        sport: str,
        category: str,
        p_cal: float,
        *,
        is_shadow: bool = False,
        is_prop: bool = False,
    ) -> str:
        wins, n = self.get_category_stats(sport, category)
        return calibrated_confidence_tier(
            p_cal,
            segment_wins=wins,
            segment_n=n,
            is_shadow=is_shadow,
            is_prop=is_prop,
        )


@dataclass(frozen=True)
class SegmentGateStatus:
    sport: str
    category: str
    n: int
    hit_rate: float
    avg_pred: float
    ece: float
    wilson_lb_80: float
    killed: bool
    promote_ready: bool
    reason: str


def evaluate_segment_gates(
    rows: Iterable[Dict[str, Any]],
    *,
    rolling_n: int = 100,
    min_kill_n: int = 30,
    min_promote_n: int = 40,
) -> Dict[Tuple[str, str], SegmentGateStatus]:
    """Evaluates rolling segment health for automatic kill-switch and shadow-promotion gates."""
    grouped: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        status = str(r.get("status") or "").lower()
        if status not in ("won", "lost"):
            continue
        sp = str(r.get("sport") or "").strip().lower()
        cat = str(r.get("category") or "").strip()
        if not sp or not cat:
            continue
        grouped[(sp, cat)].append(r)

    out: Dict[Tuple[str, str], SegmentGateStatus] = {}
    for (sp, cat), items in grouped.items():
        ordered = sorted(items, key=lambda x: (str(x.get("match_date") or ""), int(x.get("id") or 0)))
        window = ordered[-rolling_n:]
        n = len(window)
        if n == 0:
            continue
        wins = sum(1.0 for x in window if str(x.get("status")).lower() == "won")
        hit_rate = wins / n
        preds = [_clamp_prob(float(x.get("probability") or 0.5)) for x in window]
        avg_pred = sum(preds) / n

        bins: Dict[int, List[Tuple[float, float]]] = defaultdict(list)
        for p, x in zip(preds, window):
            y = 1.0 if str(x.get("status")).lower() == "won" else 0.0
            bins[min(9, int(p * 10.0))].append((p, y))
        ece = sum((len(b) / n) * abs(sum(t[0] for t in b) / len(b) - sum(t[1] for t in b) / len(b)) for b in bins.values())

        lb_80 = wilson_lower_bound(wins, n, z=0.8416)
        z90 = 1.2816
        denom = 1.0 + (z90 * z90) / n
        ub_90 = min(1.0, (hit_rate + (z90 * z90) / (2.0 * n) + z90 * math.sqrt((hit_rate * (1.0 - hit_rate) + (z90 * z90) / (4.0 * n)) / n)) / denom)

        killed = False
        reason = "ok"
        if n >= min_kill_n:
            if hit_rate < 0.52 and ub_90 < 0.59:
                killed = True
                reason = f"low_hit_rate ({hit_rate * 100:.1f}%)"
            elif (avg_pred - hit_rate) > 0.14 and hit_rate < 0.58:
                killed = True
                reason = f"severe_overconfidence ({avg_pred * 100:.1f}% vs {hit_rate * 100:.1f}%)"

        promote_ready = bool((not killed) and n >= min_promote_n and lb_80 >= 0.58 and ece <= 0.08)
        out[(sp, cat)] = SegmentGateStatus(
            sport=sp,
            category=cat,
            n=n,
            hit_rate=round(hit_rate, 4),
            avg_pred=round(avg_pred, 4),
            ece=round(ece, 4),
            wilson_lb_80=round(lb_80, 4),
            killed=killed,
            promote_ready=promote_ready,
            reason=reason,
        )
    return out
