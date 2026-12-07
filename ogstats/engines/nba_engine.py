"""NBA basketball engine: normal-margin / normal-total model with B2B fatigue, splits, market anchoring & high-conviction alt-lines."""

import math
from typing import Any, Dict, List, Optional

MARGIN_SD = 12.0
TOTAL_SD = 17.5
HOME_COURT_PTS = 2.6
GAME_MINUTES = 48.0


def _phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _odd(p: float) -> Optional[float]:
    return round(1.0 / p, 2) if 0.01 < p < 0.99 else None


def _american_odd(p: float) -> Optional[int]:
    if not (0.01 < p < 0.99):
        return None
    dec = 1.0 / p
    if dec >= 2.0:
        return int(round((dec - 1.0) * 100))
    return int(round(-100.0 / (dec - 1.0)))


def _classify_profile(fair_odd: Optional[float]) -> str:
    if fair_odd is None or fair_odd < 1.45:
        return "anchor"
    if fair_odd < 2.00:
        return "balanced"
    return "plus_money"


def _half(x: float) -> float:
    return math.floor(x) + 0.5


class NBAEngine:
    def analyze_game(
        self,
        home: Dict[str, Any],
        away: Dict[str, Any],
        league_avg: float,
        live: Optional[Dict[str, Any]] = None,
        market_odds: Optional[Dict[str, Any]] = None,
        calibration_factors: Optional[Dict[str, float]] = None,
        home_recent_games: Optional[List[Dict[str, Any]]] = None,
        away_recent_games: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        # Pre-game expected points: blend each offense with opponent defensive allowance
        pts_h = 0.5 * (home["off"] + away["allowed"]) + HOME_COURT_PTS / 2
        pts_a = 0.5 * (away["off"] + home["allowed"]) - HOME_COURT_PTS / 2

        # Recent form (L10) & Home/Road splits adjustment (bounded ±1.8 pts)
        h_l10 = home.get("l10_win_pct")
        h_split = home.get("home_win_pct")
        if h_l10 is not None:
            pts_h += max(-1.2, min(1.2, (h_l10 - 0.5) * 2.4))
        if h_split is not None:
            pts_h += max(-0.8, min(0.8, (h_split - 0.55) * 1.8))

        a_l10 = away.get("l10_win_pct")
        a_split = away.get("road_win_pct")
        if a_l10 is not None:
            pts_a += max(-1.2, min(1.2, (a_l10 - 0.5) * 2.4))
        if a_split is not None:
            pts_a += max(-0.8, min(0.8, (a_split - 0.45) * 1.8))

        # Back-to-back fatigue penalty (offense drops, defense softens)
        if home.get("is_b2b"):
            pts_h -= 2.0
            pts_a += 0.7
        if away.get("is_b2b"):
            pts_a -= 2.8
            pts_h += 0.9

        exp_margin = pts_h - pts_a
        exp_total = pts_h + pts_a

        cur_h = cur_a = 0
        rem_frac = 1.0
        if live:
            cur_h, cur_a = live["home_score"], live["away_score"]
            elapsed = live["elapsed_minutes"]
            rem_frac = max(0.01, (GAME_MINUTES - elapsed) / GAME_MINUTES)
            if live["period"] > 4:
                rem_frac = max(0.01, 2.5 / GAME_MINUTES)

        m_mean = (cur_h - cur_a) + exp_margin * rem_frac
        m_sd = MARGIN_SD * math.sqrt(rem_frac)
        t_mean = (cur_h + cur_a) + exp_total * rem_frac
        t_sd = TOTAL_SD * math.sqrt(rem_frac)

        mkt = market_odds or {}
        calib = calibration_factors or {}

        # Market-anchored win probability (pre-game) to prevent overconfident outliers
        p_home_model = _phi(m_mean / m_sd)
        mkt_p_home = mkt.get("home_win")
        if not live and mkt_p_home is not None and 0.05 < float(mkt_p_home) < 0.95:
            p_home = 0.55 * p_home_model + 0.45 * float(mkt_p_home)
        else:
            p_home = p_home_model
        p_away = 1.0 - p_home

        # Anchor expected margin & total gently toward market lines when pre-game
        eff_margin = m_mean
        if not live and mkt.get("home_spread") is not None:
            mkt_margin = -float(mkt["home_spread"])
            eff_margin = 0.60 * m_mean + 0.40 * mkt_margin

        eff_total = t_mean
        if not live and mkt.get("total") is not None:
            eff_total = 0.60 * t_mean + 0.40 * float(mkt["total"])

        # Alt-Spread: shift 6.5 pts in favor of the projected winner for ~70-75% conviction
        if eff_margin >= 0:
            spread_line = _half(-eff_margin + 6.5)
        else:
            spread_line = _half(-eff_margin - 6.5)
        # home covers if margin > -spread  (spread_line is the home handicap)
        p_home_cover = 1.0 - _phi((-spread_line - eff_margin) / m_sd)

        # Alt-Total: shift 9.5 pts toward the favored side (Over if high-scoring, Under if low-scoring)
        lean_over = (t_mean >= eff_total) if (not live and mkt.get("total") is not None) else (exp_total >= 2.0 * league_avg)
        total_line = _half(eff_total - 9.5) if lean_over else _half(eff_total + 9.5)
        p_over = 1.0 - _phi((total_line - eff_total) / t_sd)

        proj_h = (eff_total + eff_margin) / 2
        proj_a = (eff_total - eff_margin) / 2

        def _cal_nba(cat: str, p: float) -> float:
            f = float(calib.get(cat, 1.0))
            return max(0.05, min(0.94, p * f))

        def _nba_confluence(
            p_val: float,
            side: str,  # "home" | "away" | "over" | "under"
            cat: str,
            mkt_aligned: bool = True,
        ) -> float:
            score = p_val * 72.0
            if mkt_aligned:
                score += 8.0
            else:
                score -= 10.0

            if side == "home":
                if away.get("is_b2b"):
                    score += 5.0
                if home.get("is_b2b"):
                    score -= 6.0
                if (home.get("l10_win_pct") or 0.5) >= 0.6 and (home.get("home_win_pct") or 0.5) >= 0.55:
                    score += 4.0
            elif side == "away":
                if home.get("is_b2b"):
                    score += 5.0
                if away.get("is_b2b"):
                    score -= 6.0
                if (away.get("l10_win_pct") or 0.5) >= 0.6 and (away.get("road_win_pct") or 0.5) >= 0.5:
                    score += 4.0

            cal_f = float(calib.get(cat, 1.0))
            score += max(-4.0, min(5.0, (cal_f - 1.0) * 30.0))
            return round(max(0.0, min(100.0, score)), 1)

        # First-half (1H) Normal model (24 min)
        m_mean_1h = eff_margin * 0.50
        m_sd_1h = MARGIN_SD * math.sqrt(0.50)
        t_mean_1h = eff_total * 0.50
        t_sd_1h = TOTAL_SD * math.sqrt(0.50)
        p_home_1h = _phi(m_mean_1h / m_sd_1h)
        p_away_1h = 1.0 - p_home_1h
        spread_line_1h = _half(-m_mean_1h + 3.5) if m_mean_1h >= 0 else _half(-m_mean_1h - 3.5)
        p_home_cover_1h = 1.0 - _phi((-spread_line_1h - m_mean_1h) / m_sd_1h)
        total_line_1h = _half(t_mean_1h - 5.0) if lean_over else _half(t_mean_1h + 5.0)
        p_over_1h = 1.0 - _phi((total_line_1h - t_mean_1h) / t_sd_1h)

        h_rec = list(home_recent_games or [])
        a_rec = list(away_recent_games or [])
        combined_rec = sorted(h_rec[:3] + a_rec[:2], key=lambda x: str(x.get("date") or ""), reverse=True)[:5]

        def _nba_recent(games: List[Dict[str, Any]], pred_fn, stat_fn=None) -> tuple:
            items = []
            for g in games[:5]:
                hit = bool(pred_fn(g))
                items.append({
                    "date": str(g.get("date") or "")[:10],
                    "matchup": f"{g.get('team', '')} vs {g.get('opponent', '')}".strip(),
                    "score": str(g.get("score") or ""),
                    "stat_label": stat_fn(g) if stat_fn else None,
                    "result": str(g.get("result") or ""),
                    "hit": hit,
                    "competition": "NBA",
                })
            dots = [1 if x["hit"] else 0 for x in items]
            return items, dots

        picks: List[Dict[str, Any]] = []
        fav_home = p_home >= 0.5
        fav_p = _cal_nba("Moneyline", max(p_home, p_away))
        ml_mkt_ok = mkt_p_home is None or ((float(mkt_p_home) >= 0.5) == fav_home)
        ml_conf = _nba_confluence(fav_p, "home" if fav_home else "away", "Moneyline", ml_mkt_ok)
        ml_official = fav_p >= 0.68 and ml_conf >= 64.0
        ml_odd = _odd(fav_p)
        ml_rec, ml_dots = _nba_recent(h_rec if fav_home else a_rec, lambda g: str(g.get("result", "")).upper() == "W")
        picks.append({
            "id": "nba_ml",
            "category": "Moneyline",
            "spec": {"kind": "ml", "side": "home" if fav_home else "away"},
            "market": "Ganador (Moneyline)",
            "selection": home["short"] if fav_home else away["short"],
            "probability_pct": f"{fav_p * 100:.1f}%",
            "fair_odd": ml_odd,
            "american_odd": _american_odd(fav_p),
            "pick_profile": _classify_profile(ml_odd),
            "confluence_score": ml_conf,
            "is_official": ml_official,
            "confidence_label": "Alta" if fav_p >= 0.73 else ("Media-Alta" if ml_official else "Radar"),
            "trend_dots": ml_dots or None,
            "trend_label": f"{sum(ml_dots)}/{len(ml_dots)} recientes" if ml_dots else None,
            "recent_matches": ml_rec,
            "score": fav_p,
        })

        sp_sel_home = p_home_cover >= 0.5
        sp_p = _cal_nba("Hándicap", max(p_home_cover, 1.0 - p_home_cover))
        sp_val = spread_line if sp_sel_home else -spread_line
        sp_conf = _nba_confluence(sp_p, "home" if sp_sel_home else "away", "Hándicap", True)
        sp_official = sp_p >= 0.70 and abs(eff_margin) >= 2.5 and sp_conf >= 64.0
        sp_odd = _odd(sp_p)
        sp_rec, sp_dots = _nba_recent(
            h_rec if sp_sel_home else a_rec,
            lambda g: (int(g.get("team_score", 0)) - int(g.get("opp_score", 0)) + sp_val) > 0,
        )
        picks.append({
            "id": "nba_spread",
            "category": "Hándicap",
            "spec": {"kind": "spread", "side": "home" if sp_sel_home else "away", "line": spread_line},
            "market": "Hándicap Alternativo",
            "selection": f"{home['short'] if sp_sel_home else away['short']} {sp_val:+.1f}",
            "probability_pct": f"{sp_p * 100:.1f}%",
            "fair_odd": sp_odd,
            "american_odd": _american_odd(sp_p),
            "pick_profile": _classify_profile(sp_odd),
            "confluence_score": sp_conf,
            "is_official": sp_official,
            "confidence_label": "Alta" if sp_p >= 0.74 else ("Media-Alta" if sp_official else "Radar"),
            "trend_dots": sp_dots or None,
            "trend_label": f"{sum(sp_dots)}/{len(sp_dots)} recientes" if sp_dots else None,
            "recent_matches": sp_rec,
            "score": sp_p,
        })

        ot_p = _cal_nba("Total", max(p_over, 1.0 - p_over))
        total_gap = abs(t_mean - float(mkt["total"])) if mkt.get("total") is not None else abs(exp_total - 2.0 * league_avg)
        tot_conf = _nba_confluence(ot_p, "over" if p_over >= 0.5 else "under", "Total", True)
        tot_official = ot_p >= 0.70 and total_gap >= 2.0 and tot_conf >= 64.0
        tot_odd = _odd(ot_p)
        tot_rec, tot_dots = _nba_recent(
            combined_rec,
            lambda g: (int(g.get("total", 0)) > total_line) if p_over >= 0.5 else (int(g.get("total", 0)) < total_line),
            stat_fn=lambda g: f"{int(g.get('total', 0))} pts",
        )
        picks.append({
            "id": "nba_total",
            "category": "Total",
            "spec": {"kind": "total", "side": "over" if p_over >= 0.5 else "under", "line": total_line},
            "market": "Total Alternativo",
            "selection": f"{'Más' if p_over >= 0.5 else 'Menos'} de {total_line}",
            "probability_pct": f"{ot_p * 100:.1f}%",
            "fair_odd": tot_odd,
            "american_odd": _american_odd(ot_p),
            "pick_profile": _classify_profile(tot_odd),
            "confluence_score": tot_conf,
            "is_official": tot_official,
            "confidence_label": "Alta" if ot_p >= 0.74 else ("Media-Alta" if tot_official else "Radar"),
            "trend_dots": tot_dots or None,
            "trend_label": f"{sum(tot_dots)}/{len(tot_dots)} recientes" if tot_dots else None,
            "recent_matches": tot_rec,
            "score": ot_p,
        })

        # Optional 1H high-conviction candidate (pre-game only)
        if not live:
            fav_home_1h = p_home_1h >= 0.5
            p_1h_ml = _cal_nba("1ra Mitad", max(p_home_1h, p_away_1h))
            conf_1h = _nba_confluence(p_1h_ml, "home" if fav_home_1h else "away", "1ra Mitad", ml_mkt_ok)
            if p_1h_ml >= 0.68 and conf_1h >= 66.0 and ml_mkt_ok:
                odd_1h = _odd(p_1h_ml)
                picks.append({
                    "id": "nba_1h_ml",
                    "category": "1ra Mitad",
                    "spec": {"kind": "ml", "side": "home" if fav_home_1h else "away", "period": "1h"},
                    "market": "Ganador 1ra Mitad (1H)",
                    "selection": f"1H {home['short'] if fav_home_1h else away['short']}",
                    "probability_pct": f"{p_1h_ml * 100:.1f}%",
                    "fair_odd": odd_1h,
                    "american_odd": _american_odd(p_1h_ml),
                    "pick_profile": _classify_profile(odd_1h),
                    "confluence_score": conf_1h,
                    "is_official": True,
                    "confidence_label": "Alta" if p_1h_ml >= 0.74 else "Media-Alta",
                    "trend_dots": ml_dots or None,
                    "trend_label": f"{sum(ml_dots)}/{len(ml_dots)} recientes" if ml_dots else None,
                    "recent_matches": ml_rec,
                    "score": p_1h_ml,
                })

        picks.sort(key=lambda p: (1 if p["is_official"] else 0, p["confluence_score"], p["score"]), reverse=True)
        for p in picks:
            p["probability"] = round(p.pop("score"), 4)

        return {
            "projected_score": {"home": round(proj_h, 1), "away": round(proj_a, 1), "total": round(eff_total, 1)},
            "expected_margin": round(eff_margin, 1),
            "win_probability": {
                "home": round(p_home, 4), "home_pct": f"{p_home * 100:.1f}%", "home_odd": _odd(p_home),
                "away": round(p_away, 4), "away_pct": f"{p_away * 100:.1f}%", "away_odd": _odd(p_away),
            },
            "spread": {
                "home_line": spread_line,
                "home_cover_pct": f"{p_home_cover * 100:.1f}%",
                "away_cover_pct": f"{(1 - p_home_cover) * 100:.1f}%",
            },
            "total": {
                "line": total_line,
                "over_pct": f"{p_over * 100:.1f}%",
                "under_pct": f"{(1 - p_over) * 100:.1f}%",
                "over_odd": _odd(p_over),
                "under_odd": _odd(1 - p_over),
            },
            "first_half": {
                "expected_margin": round(m_mean_1h, 1),
                "expected_total": round(t_mean_1h, 1),
                "win_probability": {
                    "home": round(p_home_1h, 4),
                    "away": round(p_away_1h, 4),
                },
                "spread": {
                    "home_line": spread_line_1h,
                    "home_cover": round(p_home_cover_1h, 4),
                },
                "total": {
                    "line": total_line_1h,
                    "over": round(p_over_1h, 4),
                    "under": round(1.0 - p_over_1h, 4),
                },
            },
            "picks": picks,
        }
