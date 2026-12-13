"""Statistical guardrails for calibration, mean reversion, shadow gates, and cross-market adjustments."""

import math
from typing import AbstractSet, Dict, Optional, Sequence, Tuple

SHADOW_FOOTBALL_CATEGORIES = frozenset({"Jugador", "Goleador", "1er Tiempo"})
SHADOW_NBA_CATEGORIES = frozenset({"Hándicap", "Total", "1ra Mitad"})
SMALL_SAMPLE_LEAGUES = frozenset({"FL1", "DED", "ECL", "PPL"})
MIN_PUBLISHED_PROB = 0.58
MIN_SMALL_LEAGUE_PROB = 0.62


def is_shadow_pick(
    sport: str,
    category: str,
    probability: float,
    edge_pct: Optional[float] = None,
    league: Optional[str] = None,
    killed_categories: Optional[AbstractSet[str]] = None,
) -> bool:
    """Returns True when a pick belongs to a shadow/killed segment or falls below its probability floor."""
    sp = (sport or "").strip().lower()
    cat = (category or "").strip()
    if killed_categories and cat in killed_categories:
        return True
    if sp == "football" and cat in SHADOW_FOOTBALL_CATEGORIES:
        return True
    if sp == "nba" and cat in SHADOW_NBA_CATEGORIES:
        return True
    lg = (league or "").strip().upper()
    floor = MIN_SMALL_LEAGUE_PROB if (sp == "football" and lg in SMALL_SAMPLE_LEAGUES) else MIN_PUBLISHED_PROB
    prob = float(probability)
    if prob < floor:
        if edge_pct is not None and float(edge_pct) >= 5.0 and prob >= 0.42:
            return False
        return True
    return False

LEAGUE_MARKET_CORRELATIONS: Dict[str, Dict[str, float]] = {
    "PL": {"goals_corners": 0.42, "goals_cards_rigor": 0.34, "corners_dominance": 0.52},
    "CL": {"goals_corners": 0.44, "goals_cards_rigor": 0.38, "corners_dominance": 0.54},
    "PD": {"goals_corners": 0.36, "goals_cards_rigor": 0.46, "corners_dominance": 0.48},
    "SA": {"goals_corners": 0.38, "goals_cards_rigor": 0.44, "corners_dominance": 0.47},
    "BL1": {"goals_corners": 0.48, "goals_cards_rigor": 0.32, "corners_dominance": 0.55},
    "EL": {"goals_corners": 0.40, "goals_cards_rigor": 0.39, "corners_dominance": 0.50},
    "FL1": {"goals_corners": 0.37, "goals_cards_rigor": 0.40, "corners_dominance": 0.49},
    "ECL": {"goals_corners": 0.39, "goals_cards_rigor": 0.37, "corners_dominance": 0.49},
    "DED": {"goals_corners": 0.47, "goals_cards_rigor": 0.31, "corners_dominance": 0.56},
    "PPL": {"goals_corners": 0.38, "goals_cards_rigor": 0.45, "corners_dominance": 0.50},
    "MX": {"goals_corners": 0.39, "goals_cards_rigor": 0.48, "corners_dominance": 0.48},
    "DEFAULT": {"goals_corners": 0.40, "goals_cards_rigor": 0.40, "corners_dominance": 0.50},
}


def compute_cross_market_bonus(
    league_code: str,
    xg_h: float,
    xg_a: float,
    corners_h: float,
    corners_a: float,
    rigor_index: float,
    pick_id: str,
    category: str,
) -> float:
    """Rewards (+2.0 to +4.5) when two independent match signals align."""
    corr = LEAGUE_MARKET_CORRELATIONS.get((league_code or "").upper(), LEAGUE_MARKET_CORRELATIONS["DEFAULT"])
    corners_diff = float(corners_h) - float(corners_a)
    corners_tot = float(corners_h) + float(corners_a)
    xg_diff = float(xg_h) - float(xg_a)
    xg_tot = float(xg_h) + float(xg_a)
    pid = str(pick_id or "")

    if category == "Resultado":
        if ("home" in pid or "1x" in pid) and corners_diff >= 2.0 and xg_diff >= 0.45:
            return round(min(4.5, 2.0 + 2.5 * corr["corners_dominance"] + 1.5 * corr["goals_corners"]), 2)
        if ("away" in pid or "x2" in pid) and (-corners_diff) >= 2.0 and (-xg_diff) >= 0.45:
            return round(min(4.5, 2.0 + 2.5 * corr["corners_dominance"] + 1.5 * corr["goals_corners"]), 2)
    elif category == "Goles" and ("_o" in pid or "btts_yes" in pid):
        if corners_tot >= 10.2 and xg_tot >= 2.75:
            return round(min(4.5, 2.0 + 3.0 * corr["goals_corners"]), 2)
    elif category == "Tarjetas" and "_over_" in pid:
        if float(rigor_index) >= 1.12 and abs(xg_diff) <= 0.45:
            return round(min(4.5, 2.0 + 3.0 * corr["goals_cards_rigor"]), 2)
    return 0.0


def are_picks_redundant(pick_a_id: str, pick_b_id: str) -> bool:
    """Detects when a secondary pick mirrors the same risk vector as the primary pick."""
    a, b = str(pick_a_id or ""), str(pick_b_id or "")
    home_vec = ("outcome_home", "outcome_1x", "outcome_dnb_home", "ht_outcome_home", "ht_outcome_1x")
    away_vec = ("outcome_away", "outcome_x2", "outcome_dnb_away", "ht_outcome_away", "ht_outcome_x2")
    over_vec = ("goals_o15", "goals_o25", "goals_o35", "ht_goals_o05", "ht_goals_o15")
    under_vec = ("goals_u25", "goals_u35", "ht_goals_u15")
    for vec in (home_vec, away_vec, over_vec, under_vec):
        if a in vec and b in vec and a != b:
            return True
    return False


def apply_temperature_scaling(p: float, temperature: float = 1.0) -> float:
    """Applies bounded Temperature Scaling sigmoid(logit(p) / T) with T in [1.0, 1.45]."""
    t = max(1.0, min(1.45, float(temperature)))
    p_clamped = max(1e-4, min(1.0 - 1e-4, float(p)))
    if t <= 1.0 + 1e-6:
        return p_clamped
    logit = math.log(p_clamped / (1.0 - p_clamped))
    return 1.0 / (1.0 + math.exp(-logit / t))


def compute_zscore_regression(
    recent_values: Sequence[float],
    baseline_mean: float,
    sd_floor: float,
) -> Tuple[float, float]:
    """Computes Z-score over last 5 games (n >= 4) and bounded damping factor in [0.92, 1.08]."""
    vals = [float(v) for v in list(recent_values)[:5]]
    n = len(vals)
    if n < 4:
        return 0.0, 1.0
    mean_5 = sum(vals) / n
    var = sum((v - mean_5) ** 2 for v in vals) / max(1, n - 1)
    sd = max(math.sqrt(var), float(sd_floor))
    z = (mean_5 - float(baseline_mean)) / sd
    if abs(z) >= 1.6:
        sign = 1.0 if z > 0 else -1.0
        damp = 1.0 - sign * min(0.08, (abs(z) - 1.6) * 0.045)
        damp = max(0.92, min(1.08, damp))
    else:
        damp = 1.0
    return round(z, 3), round(damp, 4)
