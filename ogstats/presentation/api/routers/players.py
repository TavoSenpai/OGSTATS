"""Player goalscorer, shots on target (xSOT), and booking props leaderboard router."""

from datetime import date
from typing import Optional
from fastapi import APIRouter, Query
from ogstats.presentation.api.dependencies import analysis_service

router = APIRouter(prefix="/api/players", tags=["Jugadores (Goles y Tiros a Puerta)"])


@router.get("/leaders")
async def get_league_player_prop_leaders(
    league_code: str = Query("PL", description="Código de liga"),
    include_absences: bool = Query(True, description="Considerar bajas actuales y redistribución de penaltis/tiros"),
    from_date: Optional[date] = Query(None, description="Fecha mínima YYYY-MM-DD (por defecto fecha actual)"),
    to_date: Optional[date] = Query(None, description="Fecha máxima YYYY-MM-DD"),
    tz: Optional[str] = Query(None, description="Zona horaria IANA del usuario"),
):
    league_data = await analysis_service.get_league_predictions(
        league_code=league_code.upper(),
        include_absences=include_absences,
        from_date=from_date,
        to_date=to_date,
        tz=tz,
    )
    all_players = []
    for m in league_data["matches"]:
        match_label = f"{m['short_names']['home']} vs {m['short_names']['away']}"
        for p in m["player_props"]["home_players"] + m["player_props"]["away_players"]:
            enriched = {**p, "matchup": match_label, "match_id": m["id"]}
            all_players.append(enriched)

    goalscorers = sorted(all_players, key=lambda x: x["goalscoring"]["anytime_prob"], reverse=True)[:18]
    shots_on_target = sorted(all_players, key=lambda x: x["shooting"]["expected_sot"], reverse=True)[:18]
    card_candidates = sorted(all_players, key=lambda x: x["discipline"]["card_prob"], reverse=True)[:12]

    return {
        "competition": league_data["competition"],
        "from_date": league_data["from_date"],
        "include_absences": include_absences,
        "goalscorers": goalscorers,
        "shots_on_target": shots_on_target,
        "card_candidates": card_candidates,
    }
