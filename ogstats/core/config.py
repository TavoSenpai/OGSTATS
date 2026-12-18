"""Application configuration and competition catalog with league-specific statistical priors and Open API slugs."""

import os
import socket
from datetime import datetime, date
from typing import Dict, List, Optional
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()


class LeagueMetadata(BaseModel):
    code: str
    name: str
    region: str
    tier_type: str  # "DOMESTIC" or "CONTINENTAL"
    espn_slug: str
    thesportsdb_id: Optional[str] = None
    api_football_id: Optional[int] = None
    avg_home_goals: float = 1.55
    avg_away_goals: float = 1.22
    avg_home_corners: float = 5.65
    avg_away_corners: float = 4.55
    avg_yellow_cards: float = 4.15
    avg_red_cards: float = 0.18
    home_elo_advantage: float = 65.0
    first_half_goal_share: float = 0.44


LEAGUE_CATALOG: Dict[str, LeagueMetadata] = {
    "PL": LeagueMetadata(
        code="PL",
        name="Premier League (Inglaterra)",
        region="Inglaterra",
        tier_type="DOMESTIC",
        espn_slug="eng.1",
        thesportsdb_id="4328",
        avg_home_goals=1.64,
        avg_away_goals=1.34,
        avg_home_corners=5.90,
        avg_away_corners=4.75,
        avg_yellow_cards=4.05,
        avg_red_cards=0.14,
        home_elo_advantage=62.0,
    ),
    "EL": LeagueMetadata(
        code="EL",
        name="UEFA Europa League",
        region="Europa",
        tier_type="CONTINENTAL",
        espn_slug="uefa.europa",
        thesportsdb_id="4395",
        avg_home_goals=1.62,
        avg_away_goals=1.26,
        avg_home_corners=5.60,
        avg_away_corners=4.45,
        avg_yellow_cards=4.40,
        avg_red_cards=0.21,
        home_elo_advantage=62.0,
    ),
    "CL": LeagueMetadata(
        code="CL",
        name="UEFA Champions League",
        region="Europa",
        tier_type="CONTINENTAL",
        espn_slug="uefa.champions",
        thesportsdb_id="4480",
        avg_home_goals=1.68,
        avg_away_goals=1.32,
        avg_home_corners=5.75,
        avg_away_corners=4.60,
        avg_yellow_cards=4.10,
        avg_red_cards=0.19,
        home_elo_advantage=58.0,
    ),
    "PD": LeagueMetadata(
        code="PD",
        name="La Liga EA Sports (España)",
        region="España",
        tier_type="DOMESTIC",
        espn_slug="esp.1",
        thesportsdb_id="4335",
        avg_home_goals=1.48,
        avg_away_goals=1.14,
        avg_home_corners=5.45,
        avg_away_corners=4.25,
        avg_yellow_cards=4.85,
        avg_red_cards=0.24,
        home_elo_advantage=68.0,
        first_half_goal_share=0.43,
    ),
    "SA": LeagueMetadata(
        code="SA",
        name="Serie A (Italia)",
        region="Italia",
        tier_type="DOMESTIC",
        espn_slug="ita.1",
        thesportsdb_id="4332",
        avg_home_goals=1.49,
        avg_away_goals=1.18,
        avg_home_corners=5.50,
        avg_away_corners=4.40,
        avg_yellow_cards=4.45,
        avg_red_cards=0.20,
        home_elo_advantage=64.0,
        first_half_goal_share=0.43,
    ),
    "BL1": LeagueMetadata(
        code="BL1",
        name="Bundesliga (Alemania)",
        region="Alemania",
        tier_type="DOMESTIC",
        espn_slug="ger.1",
        thesportsdb_id="4331",
        avg_home_goals=1.74,
        avg_away_goals=1.39,
        avg_home_corners=5.60,
        avg_away_corners=4.55,
        avg_yellow_cards=3.95,
        avg_red_cards=0.16,
        home_elo_advantage=60.0,
        first_half_goal_share=0.45,
    ),
    "FL1": LeagueMetadata(
        code="FL1",
        name="Ligue 1 (Francia)",
        region="Francia",
        tier_type="DOMESTIC",
        espn_slug="fra.1",
        thesportsdb_id="4334",
        avg_home_goals=1.54,
        avg_away_goals=1.23,
        avg_home_corners=5.35,
        avg_away_corners=4.30,
        avg_yellow_cards=3.85,
        avg_red_cards=0.22,
        home_elo_advantage=65.0,
        first_half_goal_share=0.43,
    ),
    "ECL": LeagueMetadata(
        code="ECL",
        name="UEFA Conference League",
        region="Europa",
        tier_type="CONTINENTAL",
        espn_slug="uefa.europa.conf",
        thesportsdb_id="4481",
        avg_home_goals=1.58,
        avg_away_goals=1.20,
        avg_home_corners=5.40,
        avg_away_corners=4.30,
        avg_yellow_cards=4.50,
        avg_red_cards=0.22,
        home_elo_advantage=65.0,
        first_half_goal_share=0.43,
    ),
    "DED": LeagueMetadata(
        code="DED",
        name="Eredivisie (Países Bajos)",
        region="Países Bajos",
        tier_type="DOMESTIC",
        espn_slug="ned.1",
        thesportsdb_id="4337",
        avg_home_goals=1.78,
        avg_away_goals=1.38,
        avg_home_corners=5.85,
        avg_away_corners=4.65,
        avg_yellow_cards=3.35,
        avg_red_cards=0.15,
        home_elo_advantage=63.0,
        first_half_goal_share=0.45,
    ),
    "PPL": LeagueMetadata(
        code="PPL",
        name="Primeira Liga (Portugal)",
        region="Portugal",
        tier_type="DOMESTIC",
        espn_slug="por.1",
        thesportsdb_id="4344",
        avg_home_goals=1.52,
        avg_away_goals=1.16,
        avg_home_corners=5.70,
        avg_away_corners=4.40,
        avg_yellow_cards=5.10,
        avg_red_cards=0.26,
        home_elo_advantage=67.0,
    ),
    "MX": LeagueMetadata(
        code="MX",
        name="Liga MX (México)",
        region="México",
        tier_type="DOMESTIC",
        espn_slug="mex.1",
        api_football_id=262,
        avg_home_goals=1.62,
        avg_away_goals=1.18,
        avg_home_corners=5.55,
        avg_away_corners=4.45,
        avg_yellow_cards=4.60,
        avg_red_cards=0.21,
        home_elo_advantage=72.0,
        first_half_goal_share=0.45,
    ),
}


def get_current_local_date() -> date:
    """Returns current local system date (e.g. 2026-11-26)."""
    return datetime.now().astimezone().date()


def get_lan_ipv4() -> str:
    """Detects the primary LAN IPv4 address (e.g. Wi-Fi) for mobile access."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    finally:
        sock.close()
    return "127.0.0.1"


_DEFAULT_DEV_ORIGINS = (
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000"
)


class Settings(BaseModel):
    APP_NAME: str = "OGSTATS Football Analytics & Quant Engine"
    VERSION: str = "2.1.0"
    ENV: str = os.getenv("ENV", "development").strip().lower()
    DEBUG: bool = os.getenv("DEBUG", "True").lower() in ("true", "1")
    FOOTBALL_DATA_API_KEY: str = os.getenv("FOOTBALL_DATA_API_KEY", "")
    API_FOOTBALL_KEY: str = os.getenv("API_FOOTBALL_KEY", "")
    THESPORTSDB_API_KEY: str = os.getenv("THESPORTSDB_API_KEY", "3")
    CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", "300"))
    ROSTER_CACHE_TTL_SECONDS: int = int(os.getenv("ROSTER_CACHE_TTL_SECONDS", "1800"))
    # PostgreSQL (Neon / Supabase). Accepts postgres:// or postgresql://. Empty => local SQLite ledger.
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    # Upstash Redis (rediss:// TLS supported). Empty => local SQLite + in-memory cache.
    REDIS_URL: str = os.getenv("REDIS_URL", "")
    # Set to "false" in production when the worker cron settles picks (GET /api/reports/picks then skips ESPN calls).
    AUTO_SETTLE_ON_READ: bool = os.getenv("AUTO_SETTLE_ON_READ", "true").lower() in ("true", "1")
    ALLOWED_ORIGINS: str = os.getenv("ALLOWED_ORIGINS", "")
    ADMIN_TOKEN: str = os.getenv("ADMIN_TOKEN", "")
    RATE_LIMIT_DEFAULT: str = os.getenv("RATE_LIMIT_DEFAULT", "60/minute")
    RATE_LIMIT_HEAVY: str = os.getenv("RATE_LIMIT_HEAVY", "20/minute")
    RATE_LIMIT_SIMULATE: str = os.getenv("RATE_LIMIT_SIMULATE", "10/minute")
    MAX_REQUEST_BODY_BYTES: int = int(os.getenv("MAX_REQUEST_BODY_BYTES", "65536"))
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "")
    AUTH_JWT_SECRET: str = os.getenv("AUTH_JWT_SECRET", "")
    AUTH_SESSION_DAYS: int = int(os.getenv("AUTH_SESSION_DAYS", "14"))
    AUTH_COOKIE_SAMESITE: str = os.getenv("AUTH_COOKIE_SAMESITE", "lax").strip().lower()
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    AI_FEATURES_ENABLED: bool = os.getenv("AI_FEATURES_ENABLED", "true").lower() in ("true", "1")
    AI_SUMMARY_TTL_SEC: int = int(os.getenv("AI_SUMMARY_TTL_SEC", "21600"))
    LOW_ODD_THRESHOLD: float = float(os.getenv("LOW_ODD_THRESHOLD", "1.45"))
    HIGH_RISK_MIN_ODD: float = float(os.getenv("HIGH_RISK_MIN_ODD", "1.95"))

    @property
    def is_production(self) -> bool:
        return (self.ENV or "").strip().lower() == "production"

    @property
    def allowed_origins_list(self) -> List[str]:
        raw_origins = (self.ALLOWED_ORIGINS or "").strip()
        if not raw_origins and not self.is_production:
            raw_origins = _DEFAULT_DEV_ORIGINS
        origins: List[str] = []
        for raw in raw_origins.split(","):
            cleaned = raw.strip().rstrip("/")
            if cleaned and cleaned != "*" and cleaned not in origins:
                origins.append(cleaned)
        return origins

    @property
    def LEAGUES(self) -> Dict[str, str]:
        return {code: meta.name for code, meta in LEAGUE_CATALOG.items()}


settings = Settings()
