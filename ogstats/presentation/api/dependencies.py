"""Shared singleton dependencies for FastAPI routers."""

from ogstats.engines.conviction_model import ConvictionModel
from ogstats.infrastructure.repositories.knowledge_base import StatisticalKnowledgeRepository
from ogstats.infrastructure.repositories.picks_ledger import PicksLedger
from ogstats.infrastructure.providers.open_sports_gateway import OpenSportsGateway
from ogstats.services.ai_context_service import AIContextService
from ogstats.services.ai_explainer_service import AIExplainerService
from ogstats.services.ai_pick_selector_service import AIPickSelectorService
from ogstats.services.match_analysis_service import MatchAnalysisService
from ogstats.services.nba_service import NBAService
from ogstats.services.overview_service import OverviewService
from ogstats.services.parlay_assistant_service import ParlayAssistantService
from ogstats.services.picks_settlement_service import PicksSettlementService

knowledge_repo = StatisticalKnowledgeRepository()
picks_ledger = PicksLedger()
sports_gateway = OpenSportsGateway(knowledge_repo=knowledge_repo)
ai_explainer_service = AIExplainerService(cache=sports_gateway._disk_cache)
ai_context_service = AIContextService(cache=sports_gateway._disk_cache)
conviction_model = ConvictionModel()
analysis_service = MatchAnalysisService(
    gateway=sports_gateway,
    repo=knowledge_repo,
    ledger=picks_ledger,
    ai_context_service=ai_context_service,
)
nba_service = NBAService(ledger=picks_ledger)
overview_service = OverviewService(
    analysis_service=analysis_service,
    nba_service=nba_service,
    ai_explainer_service=ai_explainer_service,
    conviction_model=conviction_model,
)
parlay_assistant_service = ParlayAssistantService(overview_service=overview_service, cache=sports_gateway._disk_cache)
ai_pick_selector_service = AIPickSelectorService(
    overview_service=overview_service,
    ledger=picks_ledger,
    cache=sports_gateway._disk_cache,
)
settlement_service = PicksSettlementService(picks_ledger, cache=sports_gateway._disk_cache)
