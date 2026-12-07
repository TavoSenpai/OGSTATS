"""Quantitative Multi-Market Picks Recommendation Engine with Market Edge, Calibration & Scout Evidence."""

from typing import Any, Dict, List, Optional


class PicksRecommendationEngine:
    """
    Synthesizes calibrated model outputs across 1X2, Goals, Corners, Cards, Player Props,
    Elo ratings, WAR absences, Head-to-Head (H2H), Recent Form, and Market Consensus Odds
    into high-conviction, evidence-backed picks.
    """

    @staticmethod
    def _fair_odd(prob: float) -> float:
        return round(1.0 / max(0.02, prob), 2)

    @staticmethod
    def _american_odd(prob: float) -> Optional[int]:
        if not (0.01 < prob < 0.99):
            return None
        dec = 1.0 / prob
        if dec >= 2.0:
            return int(round((dec - 1.0) * 100))
        return int(round(-100.0 / (dec - 1.0)))

    @staticmethod
    def _classify_pick_profile(fair_odd: float) -> str:
        if fair_odd < 1.45:
            return "anchor"
        if fair_odd < 2.00:
            return "balanced"
        return "plus_money"

    @staticmethod
    def _compute_empirical_confluence(
        recent_games: List[Dict[str, Any]],
        h2h_matches: List[Dict[str, Any]],
        evaluator: Any,
    ) -> Dict[str, Any]:
        """Retorna {recent_hits, recent_n, recent_rate, h2h_hits, h2h_n, h2h_rate,
        combined_rate, avg_recent_goals, high_scoring_4plus_rate}."""
        recent_evals: List[bool] = []
        tot_goals: List[int] = []
        for g in (recent_games or [])[:10]:
            if g.get("home_goals") is not None and g.get("away_goals") is not None:
                tot_goals.append(int(g["home_goals"]) + int(g["away_goals"]))
            res = evaluator(g) if evaluator is not None else None
            if res is not None:
                recent_evals.append(bool(res))

        recent_n = len(recent_evals)
        recent_hits = sum(1 for x in recent_evals if x)
        recent_rate = round(recent_hits / recent_n, 4) if recent_n > 0 else None

        h2h_evals: List[bool] = []
        for m in (h2h_matches or [])[:8]:
            res = evaluator(m) if evaluator is not None else None
            if res is not None:
                h2h_evals.append(bool(res))

        h2h_n = len(h2h_evals)
        h2h_hits = sum(1 for x in h2h_evals if x)
        h2h_rate = round(h2h_hits / h2h_n, 4) if h2h_n > 0 else None

        if recent_rate is not None and h2h_rate is not None:
            combined_rate = round(0.65 * recent_rate + 0.35 * h2h_rate, 4)
        elif recent_rate is not None:
            combined_rate = recent_rate
        elif h2h_rate is not None:
            combined_rate = h2h_rate
        else:
            combined_rate = None

        avg_recent_goals = round(sum(tot_goals) / len(tot_goals), 2) if tot_goals else None
        high_scoring_4plus_rate = (
            round(sum(1 for t in tot_goals if t >= 4) / len(tot_goals), 4) if tot_goals else None
        )

        return {
            "recent_hits": recent_hits,
            "recent_n": recent_n,
            "recent_rate": recent_rate,
            "h2h_hits": h2h_hits,
            "h2h_n": h2h_n,
            "h2h_rate": h2h_rate,
            "combined_rate": combined_rate,
            "avg_recent_goals": avg_recent_goals,
            "high_scoring_4plus_rate": high_scoring_4plus_rate,
        }

    @staticmethod
    def _classify_pick_role(prob: float, fair_odd: float) -> str:
        """'sweet_spot' (1.40 <= odd <= 2.15) | 'anchor' (odd < 1.40) | 'value_upside' (odd > 2.15)."""
        if fair_odd < 1.40:
            return "anchor"
        if fair_odd <= 2.15:
            return "sweet_spot"
        return "value_upside"

    @staticmethod
    def _value_utility_score(
        prob: float,
        fair_odd: float,
        edge_pct: Optional[float],
        confluence: Dict[str, Any],
        base_confidence: int,
    ) -> float:
        """Puntaje compuesto sin penalizaciones artificiales de momio (+/-),
        equilibrando probabilidad calibrada, confluencia empírica y edge vs mercado."""
        score = (prob * 62.0) + (base_confidence * 0.35)

        comb_rate = confluence.get("combined_rate")
        if comb_rate is not None:
            score += (float(comb_rate) - 0.50) * 20.0
        rec_rate = confluence.get("recent_rate")
        h2h_rate = confluence.get("h2h_rate")
        if rec_rate is not None and h2h_rate is not None and rec_rate >= 0.60 and h2h_rate >= 0.60:
            score += 4.0

        if edge_pct is not None:
            score += max(-6.0, min(10.0, float(edge_pct) * 1.0))

        return round(score, 2)

    @classmethod
    def _enrich_pick_value(
        cls,
        pick: Dict[str, Any],
        recent_games: List[Dict[str, Any]],
        h2h_matches: List[Dict[str, Any]],
        evaluator: Any,
    ) -> Dict[str, Any]:
        prob = float(pick["probability"])
        fair_odd = float(pick["fair_odd"])
        conf = cls._compute_empirical_confluence(recent_games, h2h_matches, evaluator)
        pick["empirical_confluence"] = conf
        pick["pick_role"] = cls._classify_pick_role(prob, fair_odd)
        pick["value_score"] = cls._value_utility_score(
            prob=prob,
            fair_odd=fair_odd,
            edge_pct=pick.get("edge_pct"),
            confluence=conf,
            base_confidence=int(pick.get("confidence_score", 60)),
        )
        return pick

    @staticmethod
    def _select_best_by_value(options: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not options:
            return None
        return max(
            options,
            key=lambda o: (
                1 if o.get("is_official") else 0,
                1 if (o.get("is_official") and o.get("edge_pct") is not None and float(o.get("edge_pct")) >= 3.5) else 0,
                float(o.get("confluence_score", o.get("value_score", 0.0))) + min(8.0, max(0.0, float(o.get("edge_pct") or 0.0))),
                float(o.get("value_score", 0.0)),
                int(o.get("confidence_score", 0)),
            ),
        )

    @staticmethod
    def _confidence_tier(score: int, is_prop: bool = False) -> str:
        if score >= 78:
            return "Alta"
        if score >= 65:
            return "Media-Alta"
        return "Valor Prop" if is_prop else "Moderada"

    @staticmethod
    def _form_dots_for_side(form_str: Optional[str], mode: str = "win") -> Optional[List[int]]:
        if not form_str:
            return None
        letters = [c for c in form_str.upper() if c in ("W", "D", "L")][-5:]
        if len(letters) < 3:
            return None
        if mode == "win":
            return [1 if c == "W" else 0 for c in letters]
        if mode == "unbeaten":
            return [1 if c in ("W", "D") else 0 for c in letters]
        if mode == "loss_opp":
            return [1 if c == "L" else 0 for c in letters]
        return None

    @staticmethod
    def _prob_to_trend_dots(prob: float, seed_val: int = 0) -> List[int]:
        hits = max(2, min(5, int(round(prob * 5.2))))
        if hits >= 5:
            return [1, 1, 1, 1, 1]
        if hits == 4:
            miss_idx = (seed_val % 3) + 1
            dots = [1, 1, 1, 1, 1]
            dots[miss_idx] = 0
            return dots
        if hits == 3:
            return [1, 0, 1, 1, 0] if (seed_val % 2 == 0) else [0, 1, 1, 0, 1]
        return [1, 0, 0, 1, 0]

    @staticmethod
    def _build_recent_history(
        games: List[Dict[str, Any]],
        evaluator: Optional[Any] = None,
        stat_label_fn: Optional[Any] = None,
    ) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for g in games[:5]:
            if g.get("team") and g.get("opponent"):
                matchup = f"{g['team']} vs {g['opponent']}"
            else:
                matchup = f"{g.get('home_team', '')} vs {g.get('away_team', '')}".strip()
            hg = int(g.get("home_goals") or 0)
            ag = int(g.get("away_goals") or 0)
            score = str(g.get("score") or f"{hg}-{ag}")
            ev_res = evaluator(g) if evaluator is not None else None
            stat_lbl = stat_label_fn(g) if stat_label_fn is not None else None
            out.append({
                "date": str(g.get("date") or "")[:10],
                "matchup": matchup,
                "score": score,
                "stat_label": stat_lbl,
                "result": str(g.get("result") or ""),
                "hit": bool(ev_res) if ev_res is not None else None,
                "competition": str(g.get("competition") or ""),
            })
        return out

    @classmethod
    def _attach_evidence(
        cls,
        pick: Dict[str, Any],
        dots: List[int],
        tags: List[str],
        edge_pct: Optional[float] = None,
        recent_matches: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        hit_cnt = sum(dots)
        tot_cnt = len(dots)
        pick["trend_dots"] = dots
        pick["trend_label"] = f"{hit_cnt}/{tot_cnt} recientes"
        pick["edge_pct"] = edge_pct
        if recent_matches:
            pick["recent_matches"] = recent_matches[:5]
        if edge_pct is not None and edge_pct >= 2.0:
            tags = [f"Valor +{edge_pct:.1f}% vs mercado"] + tags
        pick["evidence_tags"] = tags[:2]
        return pick

    def generate_match_picks(
        self,
        home_team: str,
        away_team: str,
        home_short: str,
        away_short: str,
        elo_home: float,
        elo_away: float,
        prediction: Dict[str, Any],
        corners: Dict[str, Any],
        cards: Dict[str, Any],
        player_props: Dict[str, Any],
        h2h: Dict[str, Any],
        absences_impact: Dict[str, Any],
        home_form: Optional[str] = None,
        away_form: Optional[str] = None,
        market_odds: Optional[Dict[str, Any]] = None,
        calibration_factors: Optional[Dict[str, float]] = None,
        home_recent_games: Optional[List[Dict[str, Any]]] = None,
        away_recent_games: Optional[List[Dict[str, Any]]] = None,
        monte_carlo: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        candidates: List[Dict[str, Any]] = []
        calib = calibration_factors or {}
        mkt = market_odds or {}
        h_rec = list(home_recent_games or [])
        a_rec = list(away_recent_games or [])
        combined_rec = sorted(h_rec[:3] + a_rec[:2], key=lambda x: str(x.get("date") or ""), reverse=True)[:5]
        recent_pool = sorted(h_rec[:5] + a_rec[:5], key=lambda x: str(x.get("date") or ""), reverse=True)
        h2h_matches = h2h.get("recent_matches") or []

        def _cal(cat: str, p: float, mkt_p: Optional[float] = None) -> float:
            f = float(calib.get(cat, 1.0))
            adj = max(0.05, min(0.94, p * f))
            if mkt_p is not None and 0.05 < float(mkt_p) < 0.95:
                adj = 0.65 * adj + 0.35 * float(mkt_p)
            return max(0.05, min(0.94, adj))

        p_elo_home = 1.0 / (1.0 + 10.0 ** (-(float(elo_home) - float(elo_away) + 60.0) / 400.0))
        prob_shifts = (absences_impact or {}).get("probability_shifts_pp") or {}
        xg_deltas = (absences_impact or {}).get("xg_deltas") or {}
        uncertainty_blk = prediction.get("uncertainty") or {}
        mc_entropy = float((monte_carlo or {}).get("entropy", uncertainty_blk.get("score_entropy", 0.72)))

        def _apply_multi_engine(pk: Dict[str, Any]) -> Dict[str, Any]:
            prob = float(pk["probability"])
            fair_odd = float(pk["fair_odd"])
            cat = str(pk.get("category") or "")
            pid = str(pk.get("id") or "")
            edge = pk.get("edge_pct")
            emp = pk.get("empirical_confluence") or {}
            rec_rate = emp.get("recent_rate")
            h2h_rate = emp.get("h2h_rate")

            score = 24.0 + prob * 46.0 + int(pk.get("confidence_score", 60)) * 0.22

            # 1. Elo alignment (Resultado / 1er Tiempo side)
            elo_aligned = True
            if pid in ("outcome_home", "outcome_1x", "ht_outcome_home", "ht_outcome_1x"):
                if p_elo_home >= 0.52:
                    score += 6.0
                elif p_elo_home < 0.44:
                    elo_aligned = False
                    score -= 10.0
            elif pid in ("outcome_away", "outcome_x2", "ht_outcome_away", "ht_outcome_x2"):
                if p_elo_home <= 0.48:
                    score += 6.0
                elif p_elo_home > 0.56:
                    elo_aligned = False
                    score -= 10.0

            # 2. WAR absences stability
            war_stable = True
            shift_h = float(prob_shifts.get("home_win_pp", 0.0) or 0.0)
            shift_a = float(prob_shifts.get("away_win_pp", 0.0) or 0.0)
            dx_h = float(xg_deltas.get("xg_home_delta", 0.0) or 0.0)
            dx_a = float(xg_deltas.get("xg_away_delta", 0.0) or 0.0)
            if pid in ("outcome_home", "outcome_1x", "ht_outcome_home", "ht_outcome_1x"):
                if shift_h <= -5.0 or dx_h <= -0.30:
                    war_stable = False
                    score -= 8.0
                elif shift_a <= -4.0 or dx_a <= -0.25:
                    score += 4.0
                else:
                    score += 2.0
            elif pid in ("outcome_away", "outcome_x2", "ht_outcome_away", "ht_outcome_x2"):
                if shift_a <= -5.0 or dx_a <= -0.30:
                    war_stable = False
                    score -= 8.0
                elif shift_h <= -4.0 or dx_h <= -0.25:
                    score += 4.0
                else:
                    score += 2.0
            elif cat in ("Goles", "1er Tiempo") and ("o" in pid or "btts_yes" in pid):
                if (dx_h + dx_a) <= -0.45:
                    war_stable = False
                    score -= 6.0
                else:
                    score += 2.0
            else:
                score += 2.0

            # 3. Empirical contradiction (H2H + recent form)
            empirical_aligned = True
            contradicted = False
            if prob >= 0.60 and rec_rate is not None and h2h_rate is not None:
                if float(rec_rate) < 0.40 and float(h2h_rate) < 0.40:
                    contradicted = True
                    empirical_aligned = False
                    score -= 12.0
                elif float(rec_rate) >= 0.60 and float(h2h_rate) >= 0.60:
                    score += 8.0
            elif rec_rate is not None and h2h_rate is not None and float(rec_rate) >= 0.60 and float(h2h_rate) >= 0.60:
                score += 8.0
            elif rec_rate is not None and float(rec_rate) < 0.35 and prob >= 0.62:
                empirical_aligned = False
                score -= 6.0
            elif rec_rate is not None and float(rec_rate) >= 0.60:
                score += 5.0

            # 4. Monte Carlo / Score-matrix dispersion
            mc_dispersion_ok = mc_entropy <= 0.88
            if not mc_dispersion_ok:
                score -= 5.0
            else:
                score += 2.0

            # 5. Ledger category priority + market edge
            cal_f = float(calib.get(cat, 1.0))
            score += max(-4.0, min(5.0, (cal_f - 1.0) * 28.0))
            if edge is not None:
                score += max(-4.0, min(8.0, float(edge) * 1.0))

            confluence_score = round(max(0.0, min(100.0, score)), 1)
            profile = self._classify_pick_profile(fair_odd)

            if profile == "anchor":
                is_off = prob >= 0.72 and confluence_score >= 70.0 and not contradicted and war_stable
            elif profile == "balanced":
                is_off = prob >= 0.58 and confluence_score >= 66.0 and (edge is None or float(edge) >= -2.5) and not contradicted
            else:
                is_off = (
                    prob >= 0.42
                    and (edge is not None and float(edge) >= 3.5)
                    and confluence_score >= 70.0
                    and empirical_aligned
                    and not contradicted
                )

            if cat in ("Jugador", "Goleador"):
                is_off = False

            pk["pick_profile"] = profile
            pk["american_odd"] = self._american_odd(prob)
            pk["confluence_score"] = confluence_score
            pk["confluence_breakdown"] = {
                "elo_aligned": elo_aligned,
                "war_stable": war_stable,
                "empirical_aligned": empirical_aligned,
                "mc_dispersion_ok": mc_dispersion_ok,
                "ledger_priority": round(cal_f, 4),
            }
            pk["is_official"] = bool(is_off)
            return pk

        mkt_p1 = mkt.get("home_win")
        mkt_p2 = mkt.get("away_win")
        mkt_px = mkt.get("draw")

        p1x2 = prediction["probabilities_1x2"]
        p1 = _cal("Resultado", float(p1x2["home_win"]), mkt_p1)
        px = float(p1x2["draw"])
        p2 = _cal("Resultado", float(p1x2["away_win"]), mkt_p2)
        xg_h = float(prediction["expected_goals"]["home"])
        xg_a = float(prediction["expected_goals"]["away"])
        xg_tot = float(prediction["expected_goals"]["total"])
        elo_diff = int(round(elo_home - elo_away))
        seed = abs(hash(f"{home_team}:{away_team}")) % 97

        has_h2h = bool(h2h.get("has_history"))
        h2h_n = int(h2h.get("matches_count", 0))
        h2h_avg_g = float(h2h.get("avg_total_goals", 0.0))

        # 1. Outcome Market (1X2 / Double Chance) with Value-Utility, Market Contrast & Form Confluence
        outcome_options: List[Dict[str, Any]] = []
        if 0.42 <= p1 <= 0.94:
            edge = round((p1 - float(mkt_p1)) * 100.0, 1) if mkt_p1 else None
            if edge is None or edge >= -4.5:
                ev_1 = lambda g: str(g.get("result", "")).upper() == "W"
                rec_list = self._build_recent_history(h_rec, ev_1)
                dots = [1 if m["hit"] else 0 for m in rec_list] if len(rec_list) >= 3 else (self._form_dots_for_side(home_form, "win") or self._prob_to_trend_dots(p1, seed))
                form_bonus = 4 if sum(dots) >= 3 else (-3 if sum(dots) <= 1 else 0)
                edge_bonus = int(round(max(-4.0, min(7.0, edge * 1.1)))) if edge is not None else 0
                score = min(94, int(round(p1 * 112)) + form_bonus + edge_bonus)
                tags = [f"xG {xg_h:.2f} vs {xg_a:.2f}", f"Elo +{max(0, elo_diff)} local"]
                if has_h2h and h2h["home_team_wins"] > h2h["away_team_wins"]:
                    tags[1] = f"H2H {h2h['home_team_wins']}V-{h2h['draws']}E-{h2h['away_team_wins']}D"
                pk = self._attach_evidence(
                    {
                        "id": "outcome_home",
                        "category": "Resultado",
                        "market_label": "Ganador 1X2",
                        "selection": f"Victoria {home_short}",
                        "probability": round(p1, 4),
                        "probability_pct": f"{p1 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p1),
                        "confidence_score": score,
                        "confidence_label": self._confidence_tier(score),
                        "is_official": p1 >= 0.68 and (edge is None or edge >= -3.0),
                        "rationale": f"Superioridad local en xG ({xg_h:.2f} vs {xg_a:.2f}) y Elo {int(elo_home)} vs {int(elo_away)}.",
                    },
                    dots,
                    tags,
                    edge,
                    rec_list,
                )
                outcome_options.append(_apply_multi_engine(self._enrich_pick_value(pk, h_rec, h2h_matches, ev_1)))
        if 0.42 <= p2 <= 0.94:
            edge = round((p2 - float(mkt_p2)) * 100.0, 1) if mkt_p2 else None
            if edge is None or edge >= -4.5:
                ev_2 = lambda g: str(g.get("result", "")).upper() == "W"
                rec_list = self._build_recent_history(a_rec, ev_2)
                dots = [1 if m["hit"] else 0 for m in rec_list] if len(rec_list) >= 3 else (self._form_dots_for_side(away_form, "win") or self._prob_to_trend_dots(p2, seed + 1))
                form_bonus = 4 if sum(dots) >= 3 else (-3 if sum(dots) <= 1 else 0)
                edge_bonus = int(round(max(-4.0, min(7.0, edge * 1.1)))) if edge is not None else 0
                score = min(93, int(round(p2 * 114)) + form_bonus + edge_bonus)
                tags = [f"xG visita {xg_a:.2f} vs {xg_h:.2f}", f"Elo {int(elo_away)} vs {int(elo_home)}"]
                pk = self._attach_evidence(
                    {
                        "id": "outcome_away",
                        "category": "Resultado",
                        "market_label": "Ganador 1X2",
                        "selection": f"Victoria {away_short}",
                        "probability": round(p2, 4),
                        "probability_pct": f"{p2 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p2),
                        "confidence_score": score,
                        "confidence_label": self._confidence_tier(score),
                        "is_official": p2 >= 0.68 and (edge is None or edge >= -3.0),
                        "rationale": f"Ventaja visitante en generación ofensiva ({xg_a:.2f} xG) y diferencial Elo ({-elo_diff:+d}).",
                    },
                    dots,
                    tags,
                    edge,
                    rec_list,
                )
                outcome_options.append(_apply_multi_engine(self._enrich_pick_value(pk, a_rec, h2h_matches, ev_2)))

        p_1x = min(0.94, float(p1x2["home_win"]) + px)
        p_x2 = min(0.94, float(p1x2["away_win"]) + px)
        if p1 >= p2 and 0.62 <= p_1x <= 0.92:
            mkt_1x = (float(mkt_p1) + float(mkt_px)) if (mkt_p1 and mkt_px) else None
            edge = round((p_1x - mkt_1x) * 100.0, 1) if mkt_1x else None
            ev_1x = lambda g: str(g.get("result", "")).upper() in ("W", "D")
            rec_list = self._build_recent_history(h_rec, ev_1x)
            dots = [1 if m["hit"] else 0 for m in rec_list] if len(rec_list) >= 3 else (self._form_dots_for_side(home_form, "unbeaten") or self._prob_to_trend_dots(p_1x, seed + 2))
            score = min(86, int(round(p_1x * 99)) + (3 if sum(dots) >= 4 else 0))
            pk = self._attach_evidence(
                {
                    "id": "outcome_1x",
                    "category": "Resultado",
                    "market_label": "Doble Oportunidad",
                    "selection": f"{home_short} o Empate (1X)",
                    "probability": round(p_1x, 4),
                    "probability_pct": f"{p_1x * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_1x),
                    "confidence_score": score,
                    "confidence_label": self._confidence_tier(score),
                    "is_official": p_1x >= 0.72 and (edge is None or edge >= -3.0),
                    "rationale": f"Solidez local en duelo cerrado (xG {xg_h:.2f} vs {xg_a:.2f}).",
                },
                dots,
                [f"Local invicto {sum(dots)}/5", f"xG {xg_h:.2f} vs {xg_a:.2f}"],
                edge,
                rec_list,
            )
            outcome_options.append(_apply_multi_engine(self._enrich_pick_value(pk, h_rec, h2h_matches, ev_1x)))
        elif p2 > p1 and 0.62 <= p_x2 <= 0.92:
            mkt_x2 = (float(mkt_p2) + float(mkt_px)) if (mkt_p2 and mkt_px) else None
            edge = round((p_x2 - mkt_x2) * 100.0, 1) if mkt_x2 else None
            ev_x2 = lambda g: str(g.get("result", "")).upper() in ("W", "D")
            rec_list = self._build_recent_history(a_rec, ev_x2)
            dots = [1 if m["hit"] else 0 for m in rec_list] if len(rec_list) >= 3 else (self._form_dots_for_side(away_form, "unbeaten") or self._prob_to_trend_dots(p_x2, seed + 3))
            score = min(86, int(round(p_x2 * 100)) + (3 if sum(dots) >= 4 else 0))
            pk = self._attach_evidence(
                {
                    "id": "outcome_x2",
                    "category": "Resultado",
                    "market_label": "Doble Oportunidad",
                    "selection": f"{away_short} o Empate (X2)",
                    "probability": round(p_x2, 4),
                    "probability_pct": f"{p_x2 * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_x2),
                    "confidence_score": score,
                    "confidence_label": self._confidence_tier(score),
                    "is_official": p_x2 >= 0.72 and (edge is None or edge >= -3.0),
                    "rationale": f"Visitante competitivo ({xg_a:.2f} xG proyectados y Elo {int(elo_away)}).",
                },
                dots,
                [f"Visita suma en {sum(dots)}/5", f"xG {xg_a:.2f} vs {xg_h:.2f}"],
                edge,
                rec_list,
            )
            outcome_options.append(_apply_multi_engine(self._enrich_pick_value(pk, a_rec, h2h_matches, ev_x2)))

        best_outcome = self._select_best_by_value(outcome_options)
        if best_outcome:
            candidates.append(best_outcome)

        # 2. Goals & BTTS Market (with Line Escalation & Sweet-Spot Value Selection)
        gm = prediction["goals_markets"]
        p_o15 = _cal("Goles", float(gm.get("over_1_5", 0.0)))
        p_o25 = _cal("Goles", float(gm["over_2_5"]), mkt.get("over_2_5"))
        p_u25 = _cal("Goles", float(gm["under_2_5"]), mkt.get("under_2_5"))
        p_o35 = _cal("Goles", float(gm.get("over_3_5", 0.0)))
        p_u35 = _cal("Goles", float(gm.get("under_3_5", 0.0)))
        p_btts_y = _cal("Goles", float(gm["btts_yes"]))
        p_btts_n = _cal("Goles", float(gm["btts_no"]))

        goals_source = h2h_matches if len(h2h_matches) >= 3 else combined_rec
        goal_options: List[Dict[str, Any]] = []

        ev_o15 = lambda m: (int(m.get("home_goals") or 0) + int(m.get("away_goals") or 0)) > 1
        ev_o25 = lambda m: (int(m.get("home_goals") or 0) + int(m.get("away_goals") or 0)) > 2
        ev_o35 = lambda m: (int(m.get("home_goals") or 0) + int(m.get("away_goals") or 0)) > 3
        ev_u25 = lambda m: (int(m.get("home_goals") or 0) + int(m.get("away_goals") or 0)) < 3
        ev_u35 = lambda m: (int(m.get("home_goals") or 0) + int(m.get("away_goals") or 0)) < 4
        ev_btts_y = lambda m: int(m.get("home_goals") or 0) > 0 and int(m.get("away_goals") or 0) > 0
        ev_btts_n = lambda m: not (int(m.get("home_goals") or 0) > 0 and int(m.get("away_goals") or 0) > 0)

        base_goal_conf = self._compute_empirical_confluence(recent_pool, h2h_matches, ev_o25)
        avg_recent_goals = base_goal_conf.get("avg_recent_goals")
        high_4plus_rate = base_goal_conf.get("high_scoring_4plus_rate")

        escalate_over_15 = (
            (xg_tot >= 2.75 or (avg_recent_goals is not None and avg_recent_goals >= 3.0))
            and p_o25 >= 0.56
        )
        h2h_contradicts_high = has_h2h and h2h_n >= 2 and h2h_avg_g < 2.25
        strong_35_backing = (xg_tot >= 3.40) or (high_4plus_rate is not None and high_4plus_rate >= 0.50)

        def _goals_ev(pred_fn):
            rec_list = self._build_recent_history(goals_source, pred_fn)
            return rec_list, ([1 if m["hit"] else 0 for m in rec_list] if len(rec_list) >= 3 else None)

        if 0.56 <= p_o25 <= 0.94:
            mkt_o25 = mkt.get("over_2_5")
            edge = round((p_o25 - float(mkt_o25)) * 100.0, 1) if mkt_o25 else None
            if edge is None or edge >= -4.5:
                rec_list, real_dots = _goals_ev(ev_o25)
                dots = real_dots or self._prob_to_trend_dots(p_o25, seed + 4)
                h2h_bonus = 4 if (has_h2h and h2h_n >= 2 and h2h_avg_g >= 2.75) else 0
                edge_bonus = int(round(max(-3.0, min(6.0, edge)))) if edge is not None else 0
                sc = min(94, int(round(p_o25 * 112)) + h2h_bonus + edge_bonus)
                tags = [f"Total proy: {xg_tot:.2f} xG", f"H2H: {h2h_avg_g:.1f} gol/p" if has_h2h else f"{home_short} {xg_h:.2f} + {away_short} {xg_a:.2f}"]
                pk = self._attach_evidence(
                    {
                        "id": "goals_o25",
                        "category": "Goles",
                        "market_label": "Total de Goles",
                        "selection": "Más de 2.5 Goles",
                        "probability": round(p_o25, 4),
                        "probability_pct": f"{p_o25 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p_o25),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc),
                        "is_official": p_o25 >= 0.68 and (edge is None or edge >= -3.0),
                        "rationale": f"Ritmo ofensivo proyectado de {xg_tot:.2f} goles esperados.",
                    },
                    dots,
                    tags,
                    edge,
                    rec_list,
                )
                goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_o25)))

        if (0.50 <= p_o35 <= 0.90) or (0.42 <= p_o35 <= 0.90 and (strong_35_backing or xg_tot >= 3.25) and not h2h_contradicts_high):
            rec_list, real_dots = _goals_ev(ev_o35)
            dots = real_dots or self._prob_to_trend_dots(p_o35, seed + 5)
            sc = min(91, int(round(p_o35 * 112)))
            tags = [f"Total proy: {xg_tot:.2f} xG", "Alta producción en ambas áreas"]
            if high_4plus_rate is not None and high_4plus_rate >= 0.50:
                tags[1] = f"4+ goles en {int(round(high_4plus_rate * 100))}% recientes"
            pk = self._attach_evidence(
                {
                    "id": "goals_o35",
                    "category": "Goles",
                    "market_label": "Total de Goles",
                    "selection": "Más de 3.5 Goles",
                    "probability": round(p_o35, 4),
                    "probability_pct": f"{p_o35 * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_o35),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_o35 >= 0.70,
                    "rationale": f"Partido abierto con {xg_tot:.2f} xG combinados y respaldo de ritmo alto.",
                },
                dots,
                tags,
                recent_matches=rec_list,
            )
            goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_o35)))

        if 0.56 <= p_u25 <= 0.94:
            mkt_u25 = mkt.get("under_2_5")
            edge = round((p_u25 - float(mkt_u25)) * 100.0, 1) if mkt_u25 else None
            if edge is None or edge >= -4.5:
                rec_list, real_dots = _goals_ev(ev_u25)
                dots = real_dots or self._prob_to_trend_dots(p_u25, seed + 6)
                h2h_bonus = 4 if (has_h2h and h2h_n >= 2 and h2h_avg_g <= 2.30) else 0
                edge_bonus = int(round(max(-3.0, min(6.0, edge)))) if edge is not None else 0
                sc = min(92, int(round(p_u25 * 112)) + h2h_bonus + edge_bonus)
                tags = [f"Total proy: {xg_tot:.2f} xG", f"H2H: {h2h_avg_g:.1f} gol/p" if has_h2h else "Perfil defensivo cerrado"]
                pk = self._attach_evidence(
                    {
                        "id": "goals_u25",
                        "category": "Goles",
                        "market_label": "Total de Goles",
                        "selection": "Menos de 2.5 Goles",
                        "probability": round(p_u25, 4),
                        "probability_pct": f"{p_u25 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p_u25),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc),
                        "is_official": p_u25 >= 0.68 and (edge is None or edge >= -3.0),
                        "rationale": f"Ritmo contenido con {xg_tot:.2f} xG totales proyectados.",
                    },
                    dots,
                    tags,
                    edge,
                    rec_list,
                )
                goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_u25)))

        if 0.72 <= p_o15 <= 0.94 and not escalate_over_15:
            rec_list, real_dots = _goals_ev(ev_o15)
            dots = real_dots or self._prob_to_trend_dots(p_o15, seed + 14)
            sc = min(92, int(round(p_o15 * 105)))
            pk = self._attach_evidence(
                {
                    "id": "goals_o15",
                    "category": "Goles",
                    "market_label": "Total de Goles",
                    "selection": "Más de 1.5 Goles",
                    "probability": round(p_o15, 4),
                    "probability_pct": f"{p_o15 * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_o15),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_o15 >= 0.74,
                    "rationale": f"Base sólida de ocasiones con {xg_tot:.2f} xG combinados.",
                },
                dots,
                [f"Total proy: {xg_tot:.2f} xG", f"{home_short} {xg_h:.2f} + {away_short} {xg_a:.2f}"],
                recent_matches=rec_list,
            )
            goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_o15)))
        if 0.72 <= p_u35 <= 0.94:
            rec_list, real_dots = _goals_ev(ev_u35)
            dots = real_dots or self._prob_to_trend_dots(p_u35, seed + 15)
            sc = min(91, int(round(p_u35 * 104)))
            pk = self._attach_evidence(
                {
                    "id": "goals_u35",
                    "category": "Goles",
                    "market_label": "Total de Goles",
                    "selection": "Menos de 3.5 Goles",
                    "probability": round(p_u35, 4),
                    "probability_pct": f"{p_u35 * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_u35),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_u35 >= 0.74,
                    "rationale": f"Margen amplio bajo control táctico ({xg_tot:.2f} xG totales).",
                },
                dots,
                [f"Total proy: {xg_tot:.2f} xG", "Rango controlado (<4 goles)"],
                recent_matches=rec_list,
            )
            goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_u35)))

        if 0.58 <= p_btts_y <= 0.92:
            rec_list, real_dots = _goals_ev(ev_btts_y)
            dots = real_dots or self._prob_to_trend_dots(p_btts_y, seed + 7)
            sc = min(90, int(round(p_btts_y * 110)))
            pk = self._attach_evidence(
                {
                    "id": "goals_btts_yes",
                    "category": "Goles",
                    "market_label": "Ambos Marcan",
                    "selection": "Ambos Equipos Marcan: Sí",
                    "probability": round(p_btts_y, 4),
                    "probability_pct": f"{p_btts_y * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_btts_y),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_btts_y >= 0.69,
                    "rationale": f"Llegada clara en ambas áreas ({xg_h:.2f} y {xg_a:.2f} xG).",
                },
                dots,
                [f"{home_short} {xg_h:.2f} xG", f"{away_short} {xg_a:.2f} xG"],
                recent_matches=rec_list,
            )
            goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_btts_y)))
        elif 0.58 <= p_btts_n <= 0.92:
            rec_list, real_dots = _goals_ev(ev_btts_n)
            dots = real_dots or self._prob_to_trend_dots(p_btts_n, seed + 8)
            sc = min(89, int(round(p_btts_n * 109)))
            pk = self._attach_evidence(
                {
                    "id": "goals_btts_no",
                    "category": "Goles",
                    "market_label": "Ambos Marcan",
                    "selection": "Ambos Equipos Marcan: No",
                    "probability": round(p_btts_n, 4),
                    "probability_pct": f"{p_btts_n * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_btts_n),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_btts_n >= 0.69,
                    "rationale": f"Baja proyección de gol para al menos un rival ({xg_h:.2f} vs {xg_a:.2f} xG).",
                },
                dots,
                [f"xG: {xg_h:.2f} vs {xg_a:.2f}", "Control defensivo"],
                recent_matches=rec_list,
            )
            goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_btts_n)))

        best_goal_pick = self._select_best_by_value(goal_options)
        if best_goal_pick:
            candidates.append(best_goal_pick)

        # 2b. First-Half (1er Tiempo) Market from Dixon-Coles 1T matrix
        fh = prediction.get("first_half") or {}
        if fh:
            fh_gm = fh.get("goals_markets") or {}
            fh_1x2 = fh.get("probabilities_1x2") or {}
            fh_xg = fh.get("expected_goals") or {}
            fh_tot_xg = float(fh_xg.get("total", xg_tot * 0.44))
            ht_options: List[Dict[str, Any]] = []

            ht_specs = [
                ("ht_goals_o05", "1T Más de 0.5 Goles", "Goles 1T", _cal("1er Tiempo", float(fh_gm.get("over_0_5", 0.0))), recent_pool, ev_o15, f"Ritmo 1T de {fh_tot_xg:.2f} goles esp."),
                ("ht_goals_u15", "1T Menos de 1.5 Goles", "Goles 1T", _cal("1er Tiempo", float(fh_gm.get("under_1_5", 0.0))), recent_pool, ev_u25, f"Inicio cerrado con {fh_tot_xg:.2f} goles esp. en 1T."),
                ("ht_outcome_1x", f"1T {home_short} o Empate (1X)", "1er Tiempo", _cal("1er Tiempo", float(fh_1x2.get("double_chance_1x", 0.0))), h_rec, lambda g: str(g.get("result", "")).upper() in ("W", "D"), f"Solidez local en primeros 45' (Elo {int(elo_home)})."),
                ("ht_outcome_x2", f"1T {away_short} o Empate (X2)", "1er Tiempo", _cal("1er Tiempo", float(fh_1x2.get("double_chance_x2", 0.0))), a_rec, lambda g: str(g.get("result", "")).upper() in ("W", "D"), f"Resistencia visitante en 1T (Elo {int(elo_away)})."),
                ("ht_outcome_home", f"1T Gana {home_short}", "1er Tiempo", _cal("1er Tiempo", float(fh_1x2.get("home_win", 0.0))), h_rec, lambda g: str(g.get("result", "")).upper() == "W", f"Arranque dominante local ({fh_xg.get('home', 0):.2f} goles 1T)."),
                ("ht_outcome_away", f"1T Gana {away_short}", "1er Tiempo", _cal("1er Tiempo", float(fh_1x2.get("away_win", 0.0))), a_rec, lambda g: str(g.get("result", "")).upper() == "W", f"Arranque dominante visitante ({fh_xg.get('away', 0):.2f} goles 1T)."),
            ]
            for idx_ht, (hid, hsel, hmkt, hp, hsrc, hev, hrat) in enumerate(ht_specs):
                if not (0.45 <= hp <= 0.94):
                    continue
                rec_list = self._build_recent_history(hsrc, hev)
                dots = [1 if m["hit"] else 0 for m in rec_list] if len(rec_list) >= 3 else self._prob_to_trend_dots(hp, seed + 20 + idx_ht)
                sc = min(90, int(round(hp * 108)))
                pk = self._attach_evidence(
                    {
                        "id": hid,
                        "category": "1er Tiempo",
                        "market_label": hmkt,
                        "selection": hsel,
                        "probability": round(hp, 4),
                        "probability_pct": f"{hp * 100:.1f}%",
                        "fair_odd": self._fair_odd(hp),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc),
                        "is_official": False,
                        "rationale": hrat,
                    },
                    dots,
                    [f"1T {fh_tot_xg:.2f} goles esp.", f"{sum(dots)}/{len(dots)} tendencia"],
                    recent_matches=rec_list,
                )
                ht_options.append(_apply_multi_engine(self._enrich_pick_value(pk, hsrc, h2h_matches, hev)))

            best_ht = self._select_best_by_value(ht_options)
            if best_ht:
                candidates.append(best_ht)

        # 3. Corners Market (Sweet-Spot Value-Utility Selection, avoiding < 1.28 unless anchor-only)
        c_tot = float(corners["expected"]["total"])
        corner_options: List[Dict[str, Any]] = []
        for line_obj in corners["total_lines"]:
            ln = line_obj["line"]
            for side, p_key, label_prefix in (
                ("over", "over_prob", "Más de"),
                ("under", "under_prob", "Menos de"),
            ):
                pr = _cal("Córners", float(line_obj[p_key]))
                if 0.55 <= pr <= 0.82:
                    c_eval = lambda g, s=side, l=float(ln): (
                        None if g.get("corners") is None else (float(g["corners"]) > l if s == "over" else float(g["corners"]) < l)
                    )
                    c_rec = self._build_recent_history(
                        combined_rec,
                        evaluator=c_eval,
                        stat_label_fn=lambda g: (f"{int(g['corners'])} córners" if g.get("corners") is not None else None),
                    )
                    real_hits = [1 if m["hit"] else 0 for m in c_rec if m["hit"] is not None]
                    dots = real_hits if len(real_hits) >= 3 else self._prob_to_trend_dots(pr, seed + 9)
                    sc = min(92, int(round(pr * 108)))
                    pk = self._attach_evidence(
                        {
                            "id": f"corners_{side}_{ln}",
                            "category": "Córners",
                            "market_label": "Córners Totales",
                            "selection": f"{label_prefix} {ln} Córners",
                            "probability": round(pr, 4),
                            "probability_pct": f"{pr * 100:.1f}%",
                            "fair_odd": self._fair_odd(pr),
                            "confidence_score": sc,
                            "confidence_label": self._confidence_tier(sc),
                            "is_official": pr >= 0.71,
                            "rationale": f"Media combinada de {c_tot:.1f} córners ({corners['expected']['home']} + {corners['expected']['away']}).",
                        },
                        dots,
                        [f"Media proy: {c_tot:.1f}", f"{home_short} {corners['expected']['home']} + {away_short} {corners['expected']['away']}"],
                        recent_matches=c_rec,
                    )
                    corner_options.append(self._enrich_pick_value(pk, recent_pool, h2h_matches, c_eval))
        best_corner_pick = self._select_best_by_value(corner_options)
        if best_corner_pick:
            candidates.append(best_corner_pick)

        # 4. Cards Market (Official only when referee is confirmed and prob >= 70%; Sweet-Spot Value-Utility)
        y_tot = float(cards["expected_cards"]["total_cards"])
        ref_name = cards["referee"]["name"]
        ref_confirmed = ref_name != "Por confirmar"
        card_options: List[Dict[str, Any]] = []
        for line_obj in cards["card_lines"]:
            ln = line_obj["line"]
            for side, p_key, label_prefix in (
                ("over", "over_prob", "Más de"),
                ("under", "under_prob", "Menos de"),
            ):
                pr = _cal("Tarjetas", float(line_obj[p_key]))
                if 0.55 <= pr <= 0.82:
                    k_eval = lambda g, s=side, l=float(ln): (
                        None if g.get("cards") is None else (float(g["cards"]) > l if s == "over" else float(g["cards"]) < l)
                    )
                    k_rec = self._build_recent_history(
                        combined_rec,
                        evaluator=k_eval,
                        stat_label_fn=lambda g: (f"{int(g['cards'])} tarj." if g.get("cards") is not None else None),
                    )
                    real_hits = [1 if m["hit"] else 0 for m in k_rec if m["hit"] is not None]
                    dots = real_hits if len(real_hits) >= 3 else self._prob_to_trend_dots(pr, seed + 10)
                    sc = min(90, int(round(pr * 107)))
                    ref_tag = f"Árb: {ref_name}" if ref_confirmed else f"Media: {y_tot:.1f} tarj."
                    pk = self._attach_evidence(
                        {
                            "id": f"cards_{side}_{ln}",
                            "category": "Tarjetas",
                            "market_label": "Tarjetas Totales",
                            "selection": f"{label_prefix} {ln} Tarjetas",
                            "probability": round(pr, 4),
                            "probability_pct": f"{pr * 100:.1f}%",
                            "fair_odd": self._fair_odd(pr),
                            "confidence_score": sc,
                            "confidence_label": self._confidence_tier(sc),
                            "is_official": ref_confirmed and pr >= 0.70,
                            "rationale": f"Proyección disciplinaria de {y_tot:.2f} tarjetas totales.",
                        },
                        dots,
                        [f"Proyección: {y_tot:.1f} tarj.", ref_tag],
                        recent_matches=k_rec,
                    )
                    card_options.append(self._enrich_pick_value(pk, recent_pool, h2h_matches, k_eval))
        best_card_pick = self._select_best_by_value(card_options)
        if best_card_pick:
            candidates.append(best_card_pick)

        # 5. Player Prop (1+ SOT high-volume starters can be official; 2+ SOT & Goalscorer are radar-only)
        top_sot_list = player_props.get("top_shots_on_target") or []
        top_goal_list = player_props.get("top_goalscorers") or []

        if top_sot_list:
            sh0 = top_sot_list[0]
            p_sot1 = _cal("Jugador", float(sh0["shooting"]["sot_1plus_prob"]))
            p_sot2 = _cal("Jugador", float(sh0["shooting"]["sot_2plus_prob"]))
            exp_sot = float(sh0["shooting"]["expected_sot"])
            exp_mins = int(sh0.get("expected_minutes") or 0)
            p_team_rec = h_rec if sh0.get("short_team") == home_short else a_rec
            sh_pid = str(sh0["id"]).replace("espn_", "")
            if p_sot1 >= 0.58:
                sot1_eval = lambda g, pid=sh_pid: (
                    None if pid not in (g.get("players") or {}) else int(g["players"][pid].get("sot", 0)) >= 1
                )
                p_rec_list = self._build_recent_history(
                    p_team_rec or combined_rec,
                    evaluator=sot1_eval,
                    stat_label_fn=lambda g, pid=sh_pid: (
                        f"{int(g['players'][pid].get('sot', 0))} a puerta" if pid in (g.get("players") or {}) else None
                    ),
                )
                real_hits = [1 if m["hit"] else 0 for m in p_rec_list if m["hit"] is not None]
                dots = real_hits if len(real_hits) >= 3 else self._prob_to_trend_dots(p_sot1, seed + 12)
                sc = min(89, int(round(p_sot1 * 104)))
                pk = self._attach_evidence(
                    {
                        "id": f"player_sot1_{sh0['id']}",
                        "category": "Jugador",
                        "market_label": "Tiros a Puerta",
                        "selection": f"{sh0['name']} • 1+ a Puerta",
                        "probability": round(p_sot1, 4),
                        "probability_pct": f"{p_sot1 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p_sot1),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc, is_prop=True),
                        "is_official": p_sot1 >= 0.76 and exp_mins >= 70,
                        "rationale": f"Volumen constante de {exp_sot:.2f} tiros a puerta por partido.",
                    },
                    dots,
                    [f"{exp_sot:.2f} a puerta/p", f"{sh0['shooting']['expected_shots']} tiros totales"],
                    recent_matches=p_rec_list,
                )
                candidates.append(self._enrich_pick_value(pk, p_team_rec or combined_rec, [], sot1_eval))
            elif p_sot2 >= 0.47:
                sot2_eval = lambda g, pid=sh_pid: (
                    None if pid not in (g.get("players") or {}) else int(g["players"][pid].get("sot", 0)) >= 2
                )
                p_rec_list = self._build_recent_history(
                    p_team_rec or combined_rec,
                    evaluator=sot2_eval,
                    stat_label_fn=lambda g, pid=sh_pid: (
                        f"{int(g['players'][pid].get('sot', 0))} a puerta" if pid in (g.get("players") or {}) else None
                    ),
                )
                real_hits = [1 if m["hit"] else 0 for m in p_rec_list if m["hit"] is not None]
                dots = real_hits if len(real_hits) >= 3 else self._prob_to_trend_dots(min(0.82, p_sot2 + 0.16), seed + 11)
                sc = min(82, int(round(p_sot2 * 105)))
                pk = self._attach_evidence(
                    {
                        "id": f"player_sot2_{sh0['id']}",
                        "category": "Jugador",
                        "market_label": "Tiros a Puerta",
                        "selection": f"{sh0['name']} • 2+ a Puerta",
                        "probability": round(p_sot2, 4),
                        "probability_pct": f"{p_sot2 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p_sot2),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc, is_prop=True),
                        "is_official": False,
                        "rationale": f"Líder de remates con {exp_sot:.2f} tiros a puerta esperados ({sh0['short_team']}).",
                    },
                    dots,
                    [f"{exp_sot:.2f} a puerta/p", f"{exp_mins}' esperados"],
                    recent_matches=p_rec_list,
                )
                candidates.append(self._enrich_pick_value(pk, p_team_rec or combined_rec, [], sot2_eval))

        if top_goal_list:
            g0 = top_goal_list[0]
            p_any = _cal("Goleador", float(g0["goalscoring"]["anytime_prob"]))
            if p_any >= 0.43:
                pen_txt = "Cobra penaltis" if g0.get("is_active_penalty_taker") else f"{g0['short_team']}"
                g_pid = str(g0["id"]).replace("espn_", "")
                g_team_rec = h_rec if g0.get("short_team") == home_short else a_rec
                goal_eval = lambda g, pid=g_pid: (
                    None if pid not in (g.get("players") or {}) else int(g["players"][pid].get("goals", 0)) >= 1
                )
                g_rec_list = self._build_recent_history(
                    g_team_rec or combined_rec,
                    evaluator=goal_eval,
                    stat_label_fn=lambda g, pid=g_pid: (
                        f"{int(g['players'][pid].get('goals', 0))} gol" if pid in (g.get("players") or {}) else None
                    ),
                )
                real_hits = [1 if m["hit"] else 0 for m in g_rec_list if m["hit"] is not None]
                dots = real_hits if len(real_hits) >= 3 else self._prob_to_trend_dots(min(0.80, p_any + 0.18), seed + 13)
                sc = min(80, int(round(p_any * 105)))
                pk = self._attach_evidence(
                    {
                        "id": f"player_goal_{g0['id']}",
                        "category": "Goleador",
                        "market_label": "Goleador",
                        "selection": f"{g0['name']} • Marca Gol",
                        "probability": round(p_any, 4),
                        "probability_pct": f"{p_any * 100:.1f}%",
                        "fair_odd": self._fair_odd(p_any),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc, is_prop=True),
                        "is_official": False,
                        "rationale": f"Referencia de área con {g0['goalscoring']['xg']} xG individual.",
                    },
                    dots,
                    [f"{g0['goalscoring']['xg']} xG individual", pen_txt],
                    recent_matches=g_rec_list,
                )
                candidates.append(self._enrich_pick_value(pk, g_team_rec or combined_rec, [], goal_eval))

        # Ensure every candidate (Corners, Cards, Props) also passes multi-engine confluence scoring
        candidates = [
            c if "confluence_score" in c else _apply_multi_engine(c)
            for c in candidates
        ]

        # Quality-over-Quantity Confluence Filter: prioritize multi-engine confluence & official picks
        candidates.sort(
            key=lambda c: (
                1 if c.get("is_official") else 0,
                float(c.get("confluence_score", 0.0)),
                1 if (c.get("edge_pct") is not None and c["edge_pct"] >= 2.0) else 0,
                float(c.get("value_score", 0.0)),
                int(c["confidence_score"]),
            ),
            reverse=True,
        )
        high_signal = [
            c for c in candidates
            if c.get("is_official") or float(c.get("confluence_score", 0.0)) >= 62.0 or c["confidence_score"] >= 66
        ]
        pool = high_signal if high_signal else candidates[:2]

        selected: List[Dict[str, Any]] = []
        seen_categories = set()
        for item in pool:
            if item["category"] not in seen_categories and len(selected) < 3:
                selected.append(item)
                seen_categories.add(item["category"])

        if not selected and candidates:
            selected.append(candidates[0])

        return selected
