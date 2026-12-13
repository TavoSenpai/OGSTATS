"""Domain entities representing clubs, players, absences, referees, and fixtures."""

from typing import Any, Dict, List, Optional, Literal
from pydantic import BaseModel, Field

PlayerStatus = Literal["AVAILABLE", "INJURED", "SUSPENDED", "DOUBTFUL"]
PlayerPosition = Literal["GK", "DEF", "MID", "FWD"]


class PlayerProfile(BaseModel):
    id: str
    name: str
    team: str
    position: PlayerPosition
    expected_minutes: int = Field(82, ge=0, le=95)
    npxg_per_90: float = Field(0.0, ge=0.0)
    shots_per_90: float = Field(0.0, ge=0.0)
    sot_per_90: float = Field(0.0, ge=0.0)
    cards_per_90: float = Field(0.15, ge=0.0)
    penalty_order: int = Field(99, ge=1)
    offensive_war_xg: float = Field(0.05, ge=0.0, description="Team xG loss when absent")
    defensive_war_xga: float = Field(0.03, ge=0.0, description="Opponent xG increase when absent")
    corners_war: float = Field(0.15, ge=0.0, description="Team corners loss when absent")
    status: PlayerStatus = "AVAILABLE"
    absence_reason: Optional[str] = None


class TeamTacticalProfile(BaseModel):
    name: str
    short_name: str
    league_code: str
    elo_rating: float = 1750.0
    attack_strength: float = 1.05
    defense_weakness: float = 0.98
    corners_for_avg: float = 5.50
    corners_against_avg: float = 4.50
    fouls_per_match: float = 11.5
    cards_for_avg: float = 2.05
    cards_drawn_avg: float = 2.05
    shots_conceded_factor: float = 1.00
    squad: List[PlayerProfile] = Field(default_factory=list)


class RefereeProfile(BaseModel):
    name: str
    nationality: str = "Europa"
    avg_yellow_cards: float = 4.20
    avg_red_cards: float = 0.18
    fouls_per_card: float = 5.4
    strictness_label: str = "Moderado"


class HistoricalH2HMatch(BaseModel):
    date: str
    competition: str = "Competición Oficial"
    home_team: str
    away_team: str
    home_goals: int = Field(..., ge=0)
    away_goals: int = Field(..., ge=0)
    neutral_site: bool = False


class LiveMatchEvent(BaseModel):
    minute_display: str
    minute: int = 0
    event_type: Literal["GOAL", "PENALTY_GOAL", "OWN_GOAL", "RED_CARD", "YELLOW_CARD"]
    team_side: Literal["HOME", "AWAY"]
    player_name: str


class LiveMatchState(BaseModel):
    is_live: bool = True
    minute: int = Field(0, ge=0, le=130)
    display_clock: str = "1'"
    period: int = 1
    phase_label: str = "1ª Parte"
    home_score: int = 0
    away_score: int = 0
    possession_home: float = 50.0
    possession_away: float = 50.0
    shots_home: int = 0
    shots_away: int = 0
    sot_home: int = 0
    sot_away: int = 0
    corners_home: int = 0
    corners_away: int = 0
    fouls_home: int = 0
    fouls_away: int = 0
    yellow_cards_home: int = 0
    yellow_cards_away: int = 0
    red_cards_home: int = 0
    red_cards_away: int = 0
    events: List[LiveMatchEvent] = Field(default_factory=list)


class MatchFixture(BaseModel):
    id: int
    league_code: str
    utc_date: str
    local_date: Optional[str] = None
    time_valid: bool = True
    stage: str = "Temporada Regular"
    status_state: str = "pre"
    venue: Optional[str] = None
    is_derby_or_high_stakes: bool = False
    referee: RefereeProfile
    referee_is_official: bool = False
    home_team: str
    away_team: str
    home_team_id: Optional[str] = None
    away_team_id: Optional[str] = None
    home_short: Optional[str] = None
    away_short: Optional[str] = None
    home_logo: Optional[str] = None
    away_logo: Optional[str] = None
    league_logo: Optional[str] = None
    home_record_summary: Optional[str] = None
    away_record_summary: Optional[str] = None
    home_form: Optional[str] = None
    away_form: Optional[str] = None
    market_odds: Optional[Dict[str, Any]] = None
    h2h_history: List[HistoricalH2HMatch] = Field(default_factory=list)
    home_recent_games: List[Dict[str, Any]] = Field(default_factory=list)
    away_recent_games: List[Dict[str, Any]] = Field(default_factory=list)
    live_state: Optional[LiveMatchState] = None
