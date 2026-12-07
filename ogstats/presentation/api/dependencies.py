"""Shared singleton dependencies for FastAPI routers."""

from ogstats.infrastructure.repositories.knowledge_base import StatisticalKnowledgeRepository
from ogstats.infrastructure.repositories.picks_ledger import PicksLedger
from ogstats.infrastructure.providers.open_sports_gateway import OpenSportsGateway
from ogstats.services.match_analysis_service import MatchAnalysisService
from ogstats.services.nba_service import NBAService
from ogstats.services.overview_service import OverviewService
from ogstats.services.picks_settlement_service import PicksSettlementService

knowledge_repo = StatisticalKnowledgeRepository()
picks_ledger = PicksLedger()
sports_gateway = OpenSportsGateway(knowledge_repo=knowledge_repo)
analysis_service = MatchAnalysisService(gateway=sports_gateway, repo=knowledge_repo, ledger=picks_ledger)
nba_service = NBAService(ledger=picks_ledger)
overview_service = OverviewService(analysis_service=analysis_service, nba_service=nba_service)
settlement_service = PicksSettlementService(picks_ledger)
