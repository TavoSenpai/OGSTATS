"""NBA basketball engine: normal-margin / normal-total model with B2B fatigue, splits, market anchoring & high-conviction alt-lines."""

import math
from typing import AbstractSet, Any, Dict, List, Optional

from ogstats.core.config import settings
from ogstats.engines.calibration import (
    HierarchicalPlattCalibrator,
    blend_logit_probabilities,
    calibrated_confidence_tier,
)
from ogstats.engines.statistical_guards import (
    MIN_PUBLISHED_PROB,
    apply_temperature_scaling,
    compute_zscore_regression,
    is_shadow_pick,
)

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
        calibration_temperatures: Optional[Dict[str, float]] = None,
        home_recent_games: Optional[List[Dict[str, Any]]] = None,
        away_recent_games: Optional[List[Dict[str, Any]]] = None,
        platt_calibrator: Optional[HierarchicalPlattCalibrator] = None,
        killed_categories: Optional[AbstractSet[str]] = None,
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

        # Z-Score mean reversion damping on last 5 games (bounded ±2.5 pts)
        h_pts_rec = [float(g["team_score"]) for g in (home_recent_games or []) if g.get("team_score") is not None]
        a_pts_rec = [float(g["team_score"]) for g in (away_recent_games or []) if g.get("team_score") is not None]
        z_nba_h, damp_nba_h = compute_zscore_regression(h_pts_rec, float(home["off"]), 9.5)
        z_nba_a, damp_nba_a = compute_zscore_regression(a_pts_rec, float(away["off"]), 9.5)
        if abs(z_nba_h) >= 1.6:
            pts_h += max(-2.5, min(2.5, pts_h * (damp_nba_h - 1.0)))
        if abs(z_nba_a) >= 1.6:
            pts_a += max(-2.5, min(2.5, pts_a * (damp_nba_a - 1.0)))
        nba_reg_tag: Optional[str] = None
        if max(abs(z_nba_h), abs(z_nba_a)) >= 1.6:
            nba_reg_tag = "Regresión esperada"
        elif 0.6 <= max(z_nba_h, z_nba_a) < 1.6:
            nba_reg_tag = "Ritmo sostenido"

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
        temps = calibration_temperatures or {}

        # Market-anchored win probability (pre-game) to prevent overconfident outliers
        p_home_model = _phi(m_mean / m_sd)
        mkt_p_home = mkt.get("home_win")
        if not live and mkt_p_home is not None and 0.05 < float(mkt_p_home) < 0.95:
            p_home = blend_logit_probabilities(p_home_model, float(mkt_p_home), w_model=0.55, w_market=0.45)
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

        raw_nba_map: Dict[Any, float] = {}

        def _cal_nba(cat: str, p: float) -> float:
            if platt_calibrator is not None:
                raw_p = max(0.05, min(0.94, float(p)))
                cal_p = max(0.05, min(0.94, platt_calibrator.predict("nba", cat, raw_p, league="NBA")))
                raw_nba_map[(cat, round(cal_p, 6))] = round(raw_p, 4)
                return cal_p

            f = float(calib.get(cat, 1.0))
            adj = max(0.05, min(0.94, p * f))
            t = float(temps.get(cat, 1.0))
            if t > 1.0:
                adj = apply_temperature_scaling(adj, t)
            adj = max(0.05, min(0.94, adj))
            raw_nba_map[(cat, round(adj, 6))] = round(float(p), 4)
            return adj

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
                ev_res = pred_fn(g)
                hit = bool(ev_res) if ev_res is not None else None
                items.append({
                    "event_id": str(g.get("id") or "") or None,
                    "date": str(g.get("date") or "")[:10],
                    "matchup": f"{g.get('team', '')} vs {g.get('opponent', '')}".strip(),
                    "score": str(g.get("score") or ""),
                    "stat_label": stat_fn(g) if stat_fn else None,
                    "result": str(g.get("result") or ""),
                    "hit": hit,
                    "competition": "NBA",
                })
            dots = [1 if x["hit"] else 0 for x in items if x["hit"] is not None]
            return items, dots

        home_lbl = str(home.get("short") or home.get("name") or "Local")
        away_lbl = str(away.get("short") or away.get("name") or "Visita")

        def _nba_team_comparison(
            metric_label: str,
            h_pred,
            a_pred,
            stat_fn=None,
            home_condition: Optional[str] = None,
            away_condition: Optional[str] = None,
        ) -> Dict[str, Any]:
            h_items, _ = _nba_recent(h_rec, h_pred, stat_fn)
            a_items, _ = _nba_recent(a_rec, a_pred, stat_fn)
            h_hits = sum(1 for x in h_items if x["hit"] is True)
            h_tot = sum(1 for x in h_items if x["hit"] is not None)
            a_hits = sum(1 for x in a_items if x["hit"] is True)
            a_tot = sum(1 for x in a_items if x["hit"] is not None)
            if home_condition and away_condition and home_condition != away_condition:
                if h_tot > 0 and a_tot > 0:
                    summary_text = f"{home_lbl} {home_condition.lower()} en {h_hits}/{h_tot} · {away_lbl} {away_condition.lower()} en {a_hits}/{a_tot}"
                elif h_tot > 0:
                    summary_text = f"{home_lbl} {home_condition.lower()} en {h_hits}/{h_tot}"
                elif a_tot > 0:
                    summary_text = f"{away_lbl} {away_condition.lower()} en {a_hits}/{a_tot}"
                else:
                    summary_text = "Sin historial suficiente para esta métrica"
            elif h_tot > 0 and a_tot > 0:
                summary_text = f"Se cumplió en {h_hits} de {h_tot} de {home_lbl} y {a_hits} de {a_tot} de {away_lbl}"
            elif h_tot > 0:
                summary_text = f"Se cumplió en {h_hits} de {h_tot} de {home_lbl}"
            elif a_tot > 0:
                summary_text = f"Se cumplió en {a_hits} de {a_tot} de {away_lbl}"
            else:
                summary_text = "Sin historial suficiente para esta métrica"
            home_side: Dict[str, Any] = {"team": home_lbl, "hits": h_hits, "total": h_tot, "matches": h_items}
            away_side: Dict[str, Any] = {"team": away_lbl, "hits": a_hits, "total": a_tot, "matches": a_items}
            if home_condition:
                home_side["condition_label"] = home_condition
            if away_condition:
                away_side["condition_label"] = away_condition
            return {
                "metric_label": metric_label,
                "summary_text": summary_text,
                "home": home_side,
                "away": away_side,
            }

        picks: List[Dict[str, Any]] = []
        fav_home = p_home >= 0.5
        fav_p = _cal_nba("Moneyline", max(p_home, p_away))
        ml_mkt_ok = mkt_p_home is None or ((float(mkt_p_home) >= 0.5) == fav_home)
        ml_conf = _nba_confluence(fav_p, "home" if fav_home else "away", "Moneyline", ml_mkt_ok)
        ml_official = fav_p >= 0.68 and ml_conf >= 64.0 and not (killed_categories and "Moneyline" in killed_categories)
        ml_odd = _odd(fav_p)
        nba_books = mkt.get("book_odds") or {}
        ml_mkt_key = "home_win" if fav_home else "away_win"
        ml_mkt_odd = nba_books.get(ml_mkt_key)
        if ml_mkt_odd is None and mkt_p_home is not None:
            p_side = float(mkt_p_home) if fav_home else (1.0 - float(mkt_p_home))
            if 0.02 < p_side < 0.98:
                ml_mkt_odd = 1.0 / p_side
        ml_ev_pct = round((fav_p * float(ml_mkt_odd) - 1.0) * 100.0, 2) if (ml_mkt_odd and float(ml_mkt_odd) > 1.01) else None
        _ml_stat = lambda g: (
            f"Ganó {int(g.get('team_score', 0)) - int(g.get('opp_score', 0)):+d}"
            if str(g.get("result", "")).upper() == "W"
            else f"Perdió {int(g.get('team_score', 0)) - int(g.get('opp_score', 0)):+d}"
        )
        ml_rec, ml_dots = _nba_recent(
            h_rec if fav_home else a_rec,
            lambda g: str(g.get("result", "")).upper() == "W",
            stat_fn=_ml_stat,
        )
        picks.append({
            "id": "nba_ml",
            "category": "Moneyline",
            "spec": {"kind": "ml", "side": "home" if fav_home else "away"},
            "market": "Ganador (Moneyline)",
            "selection": home["short"] if fav_home else away["short"],
            "probability": round(fav_p, 4),
            "raw_probability": raw_nba_map.get(("Moneyline", round(fav_p, 6)), round(fav_p, 4)),
            "probability_pct": f"{fav_p * 100:.1f}%",
            "fair_odd": ml_odd,
            "market_odd": round(float(ml_mkt_odd), 2) if (ml_mkt_odd and float(ml_mkt_odd) > 1.01) else None,
            "ev_pct": ml_ev_pct,
            "bookmaker_source": mkt.get("provider") if ml_mkt_odd else None,
            "american_odd": _american_odd(fav_p),
            "pick_profile": _classify_profile(ml_odd),
            "confluence_score": ml_conf,
            "is_official": ml_official and fav_p >= MIN_PUBLISHED_PROB,
            "published": ml_official and fav_p >= MIN_PUBLISHED_PROB,
            "confidence_label": (
                platt_calibrator.confidence_tier(
                    "nba",
                    "Moneyline",
                    fav_p,
                    is_shadow=not (ml_official and fav_p >= MIN_PUBLISHED_PROB),
                )
                if platt_calibrator is not None
                else calibrated_confidence_tier(
                    fav_p,
                    is_shadow=not (ml_official and fav_p >= MIN_PUBLISHED_PROB),
                )
            ),
            "trend_dots": ml_dots or None,
            "trend_label": f"{sum(ml_dots)}/{len(ml_dots)} recientes" if ml_dots else None,
            "recent_matches": ml_rec,
            "team_comparison": _nba_team_comparison(
                f"Ganador {home_lbl if fav_home else away_lbl}",
                (lambda g: str(g.get("result", "")).upper() == "W") if fav_home else (lambda g: str(g.get("result", "")).upper() == "L"),
                (lambda g: str(g.get("result", "")).upper() == "L") if fav_home else (lambda g: str(g.get("result", "")).upper() == "W"),
                stat_fn=_ml_stat,
                home_condition="Ganó" if fav_home else "Perdió",
                away_condition="Perdió" if fav_home else "Ganó",
            ),
            "score": fav_p,
        })

        sp_sel_home = p_home_cover >= 0.5
        sp_p = _cal_nba("Hándicap", max(p_home_cover, 1.0 - p_home_cover))
        sp_val = spread_line if sp_sel_home else -spread_line
        sp_conf = _nba_confluence(sp_p, "home" if sp_sel_home else "away", "Hándicap", True)
        sp_official = sp_p >= 0.70 and abs(eff_margin) >= 2.5 and sp_conf >= 64.0
        sp_odd = _odd(sp_p)
        _sp_stat = lambda g, v=sp_val: (
            f"Margen {int(g.get('team_score', 0)) - int(g.get('opp_score', 0)):+d} "
            f"({'cubre' if (int(g.get('team_score', 0)) - int(g.get('opp_score', 0)) + v) > 0 else 'no cubre'})"
        )
        sp_rec, sp_dots = _nba_recent(
            h_rec if sp_sel_home else a_rec,
            lambda g: (int(g.get("team_score", 0)) - int(g.get("opp_score", 0)) + sp_val) > 0,
            stat_fn=_sp_stat,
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
            "is_official": False,
            "published": False,
            "confidence_label": "Sombra" if sp_official else "Radar",
            "trend_dots": sp_dots or None,
            "trend_label": f"{sum(sp_dots)}/{len(sp_dots)} recientes" if sp_dots else None,
            "recent_matches": sp_rec,
            "team_comparison": _nba_team_comparison(
                f"Hándicap {sp_val:+.1f}",
                lambda g: (int(g.get("team_score", 0)) - int(g.get("opp_score", 0)) + sp_val) > 0,
                lambda g: (int(g.get("team_score", 0)) - int(g.get("opp_score", 0)) + (-sp_val)) > 0,
                stat_fn=lambda g: f"Margen {int(g.get('team_score', 0)) - int(g.get('opp_score', 0)):+d}",
                home_condition=f"Cubrió {sp_val:+.1f}" if sp_sel_home else f"No cubrió {-sp_val:+.1f}",
                away_condition=f"No cubrió {-sp_val:+.1f}" if sp_sel_home else f"Cubrió {sp_val:+.1f}",
            ),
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
            "is_official": False,
            "published": False,
            "confidence_label": "Sombra" if tot_official else "Radar",
            "trend_dots": tot_dots or None,
            "trend_label": f"{sum(tot_dots)}/{len(tot_dots)} recientes" if tot_dots else None,
            "recent_matches": tot_rec,
            "team_comparison": _nba_team_comparison(
                f"Total {total_line} pts",
                lambda g: (int(g.get("total", 0)) > total_line) if p_over >= 0.5 else (int(g.get("total", 0)) < total_line),
                lambda g: (int(g.get("total", 0)) > total_line) if p_over >= 0.5 else (int(g.get("total", 0)) < total_line),
                stat_fn=lambda g: f"{int(g.get('total', 0))} pts",
            ),
            "score": ot_p,
        })

        # Optional 1H high-conviction candidate (pre-game only)
        if not live:
            fav_home_1h = p_home_1h >= 0.5
            p_1h_ml = _cal_nba("1ra Mitad", max(p_home_1h, p_away_1h))
            conf_1h = _nba_confluence(p_1h_ml, "home" if fav_home_1h else "away", "1ra Mitad", ml_mkt_ok)
            if p_1h_ml >= 0.68 and conf_1h >= 66.0 and ml_mkt_ok:
                odd_1h = _odd(p_1h_ml)
                ev_1h_win = lambda g: None if (g.get("team_1h_score") is None or g.get("opp_1h_score") is None) else (int(g["team_1h_score"]) > int(g["opp_1h_score"]))
                ev_1h_loss = lambda g: None if (g.get("team_1h_score") is None or g.get("opp_1h_score") is None) else (int(g["team_1h_score"]) < int(g["opp_1h_score"]))
                _stat_1h = lambda g: (
                    f"1H: {int(g['team_1h_score'])}-{int(g['opp_1h_score'])}"
                    if (g.get("team_1h_score") is not None and g.get("opp_1h_score") is not None)
                    else "Sin dato 1H"
                )
                rec_1h, dots_1h = _nba_recent(
                    h_rec if fav_home_1h else a_rec,
                    ev_1h_win,
                    stat_fn=_stat_1h,
                )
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
                    "is_official": False,
                    "published": False,
                    "confidence_label": "Sombra",
                    "trend_dots": dots_1h or None,
                    "trend_label": f"{sum(dots_1h)}/{len(dots_1h)} recientes" if dots_1h else None,
                    "recent_matches": rec_1h,
                    "team_comparison": _nba_team_comparison(
                        f"1H {home_lbl if fav_home_1h else away_lbl}",
                        ev_1h_win if fav_home_1h else ev_1h_loss,
                        ev_1h_loss if fav_home_1h else ev_1h_win,
                        stat_fn=_stat_1h,
                        home_condition="Ganó 1H" if fav_home_1h else "Perdió 1H",
                        away_condition="Perdió 1H" if fav_home_1h else "Ganó 1H",
                    ),
                    "score": p_1h_ml,
                })

        picks.sort(key=lambda p: (1 if p["is_official"] else 0, p["confluence_score"], p["score"]), reverse=True)
        low_odd_thr = float(settings.LOW_ODD_THRESHOLD)
        high_risk_odd = float(settings.HIGH_RISK_MIN_ODD)
        for p in picks:
            p["probability"] = round(p.pop("score"), 4)
            f_odd = float(p.get("fair_odd") or 9.0)
            p["risk_tier"] = (
                "alto"
                if (f_odd >= high_risk_odd or float(p["probability"]) < 0.52)
                else ("conservador" if f_odd < low_odd_thr or float(p["probability"]) >= 0.69 else "equilibrado")
            )
            if is_shadow_pick("nba", str(p.get("category") or ""), float(p["probability"])):
                p["is_official"] = False
                p["published"] = False
            else:
                p.setdefault("published", bool(p.get("is_official")))
            if nba_reg_tag:
                p["evidence_tags"] = [nba_reg_tag]
            tc = p.get("team_comparison")
            if tc:
                p["home_recent_matches"] = (tc.get("home") or {}).get("matches") or []
                p["away_recent_matches"] = (tc.get("away") or {}).get("matches") or []

        # F24A: Ensure every NBA game with clear edge exposes one coherent high-risk line (>= HIGH_RISK_MIN_ODD, prob >= 0.42)
        if not any(p.get("risk_tier") == "alto" for p in picks):
            hr_pick: Optional[Dict[str, Any]] = None
            if abs(eff_margin) >= 3.0:
                hr_side = "home" if eff_margin >= 0 else "away"
                # Shift line ~2 pts harder than projected margin -> prob typically 0.43-0.49 (fair odd ~2.04-2.32)
                hr_line = _half(-eff_margin - 1.5) if hr_side == "home" else _half(-eff_margin + 1.5)
                p_hr_raw = (1.0 - _phi((-hr_line - eff_margin) / MARGIN_SD)) if hr_side == "home" else _phi((-hr_line - eff_margin) / MARGIN_SD)
                if p_hr_raw < 0.42:
                    hr_line = _half(-eff_margin - 0.5) if hr_side == "home" else _half(-eff_margin + 0.5)
                    p_hr_raw = (1.0 - _phi((-hr_line - eff_margin) / MARGIN_SD)) if hr_side == "home" else _phi((-hr_line - eff_margin) / MARGIN_SD)
                p_hr = round(max(0.05, min(0.94, p_hr_raw)), 4)
                odd_hr = _odd(p_hr)
                if 0.42 <= p_hr <= (1.0 / high_risk_odd) and odd_hr >= high_risk_odd:
                    hr_disp = hr_line if hr_side == "home" else -hr_line
                    hr_team_sh = home["short"] if hr_side == "home" else away["short"]
                    hr_conf = _nba_confluence(p_hr, hr_side, "Hándicap", True)
                    _hr_sp_stat = lambda g, v=hr_disp: (
                        f"Margen {int(g.get('team_score', 0)) - int(g.get('opp_score', 0)):+d} "
                        f"({'cubre' if (int(g.get('team_score', 0)) - int(g.get('opp_score', 0)) + v) > 0 else 'no cubre'})"
                    )
                    hr_rec, hr_dots = _nba_recent(
                        h_rec if hr_side == "home" else a_rec,
                        lambda g, v=hr_disp: (int(g.get("team_score", 0)) - int(g.get("opp_score", 0)) + v) > 0,
                        stat_fn=_hr_sp_stat,
                    )
                    hr_pick = {
                        "id": "nba_spread_hr",
                        "category": "Hándicap",
                        "spec": {"kind": "spread", "side": hr_side, "line": hr_line},
                        "market": "Hándicap Exigente",
                        "selection": f"{hr_team_sh} {hr_disp:+.1f}",
                        "probability": p_hr,
                        "raw_probability": round(p_hr_raw, 4),
                        "probability_pct": f"{p_hr * 100:.1f}%",
                        "fair_odd": odd_hr,
                        "american_odd": _american_odd(p_hr),
                        "pick_profile": "plus_money",
                        "risk_tier": "alto",
                        "confluence_score": max(60.0, hr_conf),
                        "is_official": False,
                        "published": False,
                        "confidence_label": "Mayor riesgo",
                        "trend_dots": hr_dots or None,
                        "trend_label": f"{sum(hr_dots)}/{len(hr_dots)} recientes" if hr_dots else None,
                        "recent_matches": hr_rec,
                        "team_comparison": _nba_team_comparison(
                            f"Hándicap {hr_disp:+.1f}",
                            lambda g, v=hr_disp: (int(g.get("team_score", 0)) - int(g.get("opp_score", 0)) + v) > 0,
                            lambda g, v=hr_disp: (int(g.get("team_score", 0)) - int(g.get("opp_score", 0)) + (-v)) > 0,
                            stat_fn=lambda g: f"Margen {int(g.get('team_score', 0)) - int(g.get('opp_score', 0)):+d}",
                            home_condition=f"Cubrió {hr_disp:+.1f}" if hr_side == "home" else f"No cubrió {-hr_disp:+.1f}",
                            away_condition=f"No cubrió {-hr_disp:+.1f}" if hr_side == "home" else f"Cubrió {hr_disp:+.1f}",
                        ),
                    }
            if hr_pick is None:
                hr_tot_side = "over" if lean_over else "under"
                hr_tot_line = _half(t_mean + 2.0) if hr_tot_side == "over" else _half(t_mean - 2.0)
                p_hr_raw = (1.0 - _phi((hr_tot_line - t_mean) / TOTAL_SD)) if hr_tot_side == "over" else _phi((hr_tot_line - t_mean) / TOTAL_SD)
                if p_hr_raw < 0.42:
                    hr_tot_line = _half(t_mean + 1.0) if hr_tot_side == "over" else _half(t_mean - 1.0)
                    p_hr_raw = (1.0 - _phi((hr_tot_line - t_mean) / TOTAL_SD)) if hr_tot_side == "over" else _phi((hr_tot_line - t_mean) / TOTAL_SD)
                p_hr = round(max(0.05, min(0.94, p_hr_raw)), 4)
                odd_hr = _odd(p_hr)
                if 0.42 <= p_hr <= (1.0 / high_risk_odd) and odd_hr >= high_risk_odd:
                    hr_conf = _nba_confluence(p_hr, hr_tot_side, "Total", True)
                    hr_rec, hr_dots = _nba_recent(
                        combined_rec,
                        lambda g, l=hr_tot_line, s=hr_tot_side: (int(g.get("total", 0)) > l) if s == "over" else (int(g.get("total", 0)) < l),
                        stat_fn=lambda g: f"{int(g.get('total', 0))} pts",
                    )
                    hr_pick = {
                        "id": "nba_total_hr",
                        "category": "Total",
                        "spec": {"kind": "total", "side": hr_tot_side, "line": hr_tot_line},
                        "market": "Total Exigente",
                        "selection": f"{'Más' if hr_tot_side == 'over' else 'Menos'} de {hr_tot_line}",
                        "probability": p_hr,
                        "raw_probability": round(p_hr_raw, 4),
                        "probability_pct": f"{p_hr * 100:.1f}%",
                        "fair_odd": odd_hr,
                        "american_odd": _american_odd(p_hr),
                        "pick_profile": "plus_money",
                        "risk_tier": "alto",
                        "confluence_score": max(60.0, hr_conf),
                        "is_official": False,
                        "published": False,
                        "confidence_label": "Mayor riesgo",
                        "trend_dots": hr_dots or None,
                        "trend_label": f"{sum(hr_dots)}/{len(hr_dots)} recientes" if hr_dots else None,
                        "recent_matches": hr_rec,
                        "team_comparison": _nba_team_comparison(
                            f"Total {hr_tot_line} pts",
                            lambda g, l=hr_tot_line, s=hr_tot_side: (int(g.get("total", 0)) > l) if s == "over" else (int(g.get("total", 0)) < l),
                            lambda g, l=hr_tot_line, s=hr_tot_side: (int(g.get("total", 0)) > l) if s == "over" else (int(g.get("total", 0)) < l),
                            stat_fn=lambda g: f"{int(g.get('total', 0))} pts",
                        ),
                    }
            if hr_pick is not None:
                if nba_reg_tag:
                    hr_pick["evidence_tags"] = [nba_reg_tag]
                tc_hr = hr_pick.get("team_comparison")
                if tc_hr:
                    hr_pick["home_recent_matches"] = (tc_hr.get("home") or {}).get("matches") or []
                    hr_pick["away_recent_matches"] = (tc_hr.get("away") or {}).get("matches") or []
                picks.append(hr_pick)

        # Coherent value_alternative for NBA picks with fair_odd < LOW_ODD_THRESHOLD
        for p in picks:
            if float(p.get("fair_odd") or 9.0) >= low_odd_thr:
                continue
            alt_cands = [
                c for c in picks
                if c.get("id") != p.get("id")
                and float(c.get("fair_odd") or 0.0) >= low_odd_thr
                and float(c.get("probability") or 0.0) >= 0.44
            ]
            # For low-odd ML favorite, also synthesize a tighter spread line from the Normal margin model
            if p.get("id") == "nba_ml":
                ml_side = (p.get("spec") or {}).get("side", "home")
                alt_line = _half(-eff_margin)
                if (ml_side == "home" and alt_line < -1.0) or (ml_side == "away" and alt_line > 1.0):
                    p_cov = (1.0 - _phi((-alt_line - eff_margin) / MARGIN_SD)) if ml_side == "home" else _phi((-alt_line - eff_margin) / MARGIN_SD)
                    if 0.44 <= p_cov <= (1.0 / low_odd_thr):
                        team_sh = home["short"] if ml_side == "home" else away["short"]
                        line_disp = alt_line if ml_side == "home" else -alt_line
                        alt_cands.insert(0, {
                            "id": "nba_spread_alt",
                            "category": "Hándicap",
                            "market": "Hándicap Exigente",
                            "selection": f"{team_sh} {line_disp:+.1f}",
                            "probability": round(p_cov, 4),
                            "probability_pct": f"{p_cov * 100:.1f}%",
                            "fair_odd": _odd(p_cov),
                            "american_odd": _american_odd(p_cov),
                            "spec": {"kind": "spread", "side": ml_side, "line": alt_line},
                            "rationale": f"Margen proyectado {eff_margin:+.1f} pts frente a línea más exigente.",
                        })
            if alt_cands:
                alt = alt_cands[0]
                p["value_alternative"] = {
                    "pick_key": str(alt.get("id") or ""),
                    "category": str(alt.get("category") or ""),
                    "spec": alt.get("spec"),
                    "selection": alt["selection"],
                    "market_label": alt.get("market") or alt.get("market_label") or "",
                    "probability": alt["probability"],
                    "probability_pct": alt["probability_pct"],
                    "fair_odd": alt["fair_odd"],
                    "american_odd": alt.get("american_odd"),
                    "rationale": alt.get("rationale", ""),
                }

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
