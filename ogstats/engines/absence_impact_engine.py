"""Player Availability & Squad Absence Impact Engine (WAR-based xG / xGA / Corners adjustment)."""

from typing import Dict, Any, List, Optional, Set, Tuple
from ogstats.domain.entities import TeamTacticalProfile, PlayerProfile
from ogstats.core.config import LeagueMetadata


class AbsenceImpactEngine:
    """
    Quantifies how injuries, suspensions, and doubtful players shift team attacking output,
    defensive vulnerability, and corner generation compared to full-strength lineups.
    """

    @staticmethod
    def _resolve_absent_players(
        squad: List[PlayerProfile],
        override_ids: Optional[Set[str]] = None,
    ) -> List[Tuple[PlayerProfile, float]]:
        """
        Returns list of (player, absence_weight) where:
        - INJURED or SUSPENDED (or manually toggled out) -> weight 1.0
        - DOUBTFUL (when not manually overridden) -> weight 0.55
        """
        absent: List[Tuple[PlayerProfile, float]] = []
        for p in squad:
            if override_ids is not None:
                if p.id in override_ids:
                    absent.append((p, 1.0))
            else:
                if p.status in ("INJURED", "SUSPENDED"):
                    absent.append((p, 1.0))
                elif p.status == "DOUBTFUL":
                    absent.append((p, 0.55))
        return absent

    def compute_adjusted_intensities(
        self,
        home_profile: TeamTacticalProfile,
        away_profile: TeamTacticalProfile,
        league_meta: LeagueMetadata,
        base_lambda_home: Optional[float] = None,
        base_mu_away: Optional[float] = None,
        unavailable_override_ids: Optional[List[str]] = None,
        include_absences: bool = True,
    ) -> Dict[str, Any]:
        # 1. Full-strength baseline expected goals & corners
        full_lambda_h = (
            base_lambda_home
            if base_lambda_home is not None
            else league_meta.avg_home_goals * home_profile.attack_strength * away_profile.defense_weakness
        )
        full_mu_a = (
            base_mu_away
            if base_mu_away is not None
            else league_meta.avg_away_goals * away_profile.attack_strength * home_profile.defense_weakness
        )

        full_corners_h = 0.5 * (home_profile.corners_for_avg + away_profile.corners_against_avg) * 1.06
        full_corners_a = 0.5 * (away_profile.corners_for_avg + home_profile.corners_against_avg) * 0.94

        override_set = set(unavailable_override_ids) if unavailable_override_ids is not None else None

        if not include_absences:
            return {
                "full_strength": {
                    "lambda_home": round(full_lambda_h, 2),
                    "mu_away": round(full_mu_a, 2),
                    "corners_home": round(full_corners_h, 2),
                    "corners_away": round(full_corners_a, 2),
                },
                "adjusted": {
                    "lambda_home": round(full_lambda_h, 2),
                    "mu_away": round(full_mu_a, 2),
                    "corners_home": round(full_corners_h, 2),
                    "corners_away": round(full_corners_a, 2),
                },
                "deltas": {
                    "xg_home_delta": 0.0,
                    "xg_away_delta": 0.0,
                    "corners_home_delta": 0.0,
                    "corners_away_delta": 0.0,
                },
                "home_absences": [],
                "away_absences": [],
                "unavailable_ids": [],
            }

        home_absent = self._resolve_absent_players(home_profile.squad, override_set)
        away_absent = self._resolve_absent_players(away_profile.squad, override_set)

        # Sum WAR impacts with tactical replacement floor (max 42% offensive loss, max +45% defensive concession)
        home_off_loss = min(full_lambda_h * 0.42, sum(p.offensive_war_xg * w for p, w in home_absent))
        home_def_leak = min(full_mu_a * 0.45, sum(p.defensive_war_xga * w for p, w in home_absent))
        home_corn_loss = min(full_corners_h * 0.30, sum(p.corners_war * w for p, w in home_absent))

        away_off_loss = min(full_mu_a * 0.42, sum(p.offensive_war_xg * w for p, w in away_absent))
        away_def_leak = min(full_lambda_h * 0.45, sum(p.defensive_war_xga * w for p, w in away_absent))
        away_corn_loss = min(full_corners_a * 0.30, sum(p.corners_war * w for p, w in away_absent))

        # Adjusted expected goals: own attack loss + opponent defensive leak!
        adj_lambda_h = max(0.30, full_lambda_h - home_off_loss + away_def_leak)
        adj_mu_a = max(0.25, full_mu_a - away_off_loss + home_def_leak)

        adj_corners_h = max(2.2, full_corners_h - home_corn_loss + (away_def_leak * 0.8))
        adj_corners_a = max(1.8, full_corners_a - away_corn_loss + (home_def_leak * 0.8))

        unavailable_ids = [p.id for p, _ in home_absent] + [p.id for p, _ in away_absent]

        def _format_absence(p: PlayerProfile, w: float) -> Dict[str, Any]:
            status_label = p.status if override_set is None else "BAJA SIMULADA" if p.status == "AVAILABLE" else p.status
            return {
                "id": p.id,
                "name": p.name,
                "position": p.position,
                "status": status_label,
                "reason": p.absence_reason or ("Excluido en simulación" if override_set is not None else "No disponible"),
                "weight": round(w, 2),
                "xg_attack_impact": round(-p.offensive_war_xg * w, 2),
                "xga_defense_impact": round(p.defensive_war_xga * w, 2),
            }

        return {
            "full_strength": {
                "lambda_home": round(full_lambda_h, 2),
                "mu_away": round(full_mu_a, 2),
                "corners_home": round(full_corners_h, 2),
                "corners_away": round(full_corners_a, 2),
            },
            "adjusted": {
                "lambda_home": round(adj_lambda_h, 2),
                "mu_away": round(adj_mu_a, 2),
                "corners_home": round(adj_corners_h, 2),
                "corners_away": round(adj_corners_a, 2),
            },
            "deltas": {
                "xg_home_delta": round(adj_lambda_h - full_lambda_h, 2),
                "xg_away_delta": round(adj_mu_a - full_mu_a, 2),
                "corners_home_delta": round(adj_corners_h - full_corners_h, 2),
                "corners_away_delta": round(adj_corners_a - full_corners_a, 2),
            },
            "home_absences": [_format_absence(p, w) for p, w in home_absent],
            "away_absences": [_format_absence(p, w) for p, w in away_absent],
            "unavailable_ids": unavailable_ids,
        }
