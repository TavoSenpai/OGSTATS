import { useMemo, useState } from "react";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  Calendar,
  ChevronDown,
  ChevronRight,
  Flag,
  Flame,
  Layers,
  Radio,
  RefreshCw,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EntityLogo } from "@/components/ui/EntityLogo";
import { TermHelpBadge } from "@/components/ui/TermHelpBadge";
import { HorizontalChipBar } from "@/components/shared/HorizontalChipBar";
import type { ChipItem } from "@/components/shared/HorizontalChipBar";
import {
  FadeDown,
  StaggerCard,
} from "@/components/shared/MotionPrimitives";
import { RecentMatchesAccordion } from "@/components/shared/RecentMatchesAccordion";
import { ResponsiveSheet } from "@/components/shared/ResponsiveSheet";
import { ParlayAssistantPanel } from "@/components/home/ParlayAssistantPanel";
import { PickDetailSheet } from "@/components/home/PickDetailSheet";
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import { TrackerSaveControl } from "@/components/shared/TrackerSaveControl";
import {
  aiSelectPicks,
  getLeagues,
  getMatchPredictions,
  getPicksReport,
  getWelcomeOverview,
} from "@/lib/apiClient";
import {
  filterRedundantEvidenceTags,
  formatDecimalOdd,
  formatMatchup,
  formatProbability,
  formatStatCopy,
  getLiveCornersCardsSummary,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type {
  AIPickSelectResponse,
  CuratedPick,
  LeagueItem,
  MatchReport,
  OverviewLeagueSummary,
  RecommendedParlay,
} from "@/types/api";

type HomeTab = "today" | "tomorrow" | "parlays";
type SportFilter = "all" | "football" | "nba";
type RoleFilter = "all" | "anchor" | "sweet_spot" | "alto";

const ROLE_LABELS: Record<string, string> = {
  anchor: "Seguro",
  sweet_spot: "Equilibrado",
  value_upside: "Mayor riesgo",
};

interface DisplayPickEntry {
  cardPick: CuratedPick;
  sheetPick: CuratedPick;
  initialLineId?: string | null;
  derivedFrom?: string | null;
}

function isHighRiskPick(pick: CuratedPick): boolean {
  return (
    pick.risk_tier === "alto" ||
    pick.pick_role === "value_upside" ||
    (pick.fair_odd ?? 0) >= 1.95
  );
}

function buildHighRiskEntries(picks: CuratedPick[]): DisplayPickEntry[] {
  const direct = picks
    .filter(isHighRiskPick)
    .map<DisplayPickEntry>((p) => ({
      cardPick: p,
      sheetPick: p,
      initialLineId: null,
      derivedFrom: null,
    }));
  if (direct.length > 0) return direct;

  const derived: DisplayPickEntry[] = [];
  const seenKeys = new Set<string>();
  for (const p of picks) {
    const va = p.value_alternative;
    if (va && (va.fair_odd ?? 0) >= 1.75) {
      const k = `${p.sport}-${p.match_id}-${va.pick_key ?? va.selection}`;
      if (!seenKeys.has(k)) {
        seenKeys.add(k);
        const projected: CuratedPick = {
          ...p,
          category: va.category ?? p.category,
          market_label: va.market_label || p.market_label,
          selection: va.selection,
          probability: va.probability,
          probability_pct: va.probability_pct,
          fair_odd: va.fair_odd,
          pick_key: va.pick_key ?? p.pick_key,
          spec: va.spec ?? p.spec,
          rationale: va.rationale || p.rationale,
          risk_tier: "alto",
          pick_role: "value_upside",
          confidence_label: "Mayor riesgo",
          value_alternative: null,
          line_ladder:
            va.category && va.category !== p.category ? null : p.line_ladder,
        };
        derived.push({
          cardPick: projected,
          sheetPick: projected,
          initialLineId: null,
          derivedFrom: p.selection,
        });
        continue;
      }
    }

    const ladderOpts = (p.line_ladder ?? [])
      .filter((opt) => (opt.fair_odd ?? 0) >= 1.9)
      .sort((a, b) => (b.probability ?? 0) - (a.probability ?? 0));
    if (ladderOpts.length > 0) {
      const topOpt = ladderOpts[0];
      const k = `${p.sport}-${p.match_id}-${topOpt.id}`;
      if (!seenKeys.has(k)) {
        seenKeys.add(k);
        const projectedCard: CuratedPick = {
          ...p,
          selection: topOpt.label,
          probability: topOpt.probability,
          probability_pct: topOpt.probability_pct,
          fair_odd: topOpt.fair_odd,
          market_odd: topOpt.market_odd ?? p.market_odd,
          ev_pct: topOpt.ev_pct ?? p.ev_pct,
          pick_key: topOpt.id,
          risk_tier: "alto",
          pick_role: "value_upside",
          confidence_label: "Mayor riesgo",
        };
        derived.push({
          cardPick: projectedCard,
          sheetPick: p,
          initialLineId: topOpt.id,
          derivedFrom: p.selection,
        });
      }
    }
  }
  return derived;
}

function getRoleBadgeStyle(_role: string | null): string {
  return "border-border bg-secondary/70 text-muted-foreground";
}

function getConfidenceBars(label: string): number {
  const norm = label.toLowerCase();
  if (norm.includes("máxima") || norm.includes("maxima")) return 5;
  if (norm.includes("media-alta")) return 3;
  if (norm.includes("alta")) return 4;
  return 2;
}

function getProfileBadgeStyle(profile: string): string {
  const normalized = profile.toLowerCase();
  if (normalized.includes("conserv")) {
    return "border-signal-positive-border bg-signal-positive-soft text-signal-positive";
  }
  if (normalized.includes("valor")) {
    return "border-signal-warning-border bg-signal-warning-soft text-signal-warning";
  }
  return "border-primary/35 bg-primary/12 text-primary";
}

function TrendDots({ dots, label }: { dots: number[]; label: string }) {
  if (dots.length === 0 && !label) {
    return null;
  }
  return (
    <div className="flex items-center gap-2 text-xs text-muted-foreground">
      {dots.length > 0 ? (
        <div className="flex items-center gap-1" aria-hidden="true">
          {dots.map((dot, idx) => (
            <span
              key={idx}
              className={cn(
                "size-2 rounded-full",
                dot > 0 ? "bg-signal-positive" : "bg-signal-negative/75"
              )}
            />
          ))}
        </div>
      ) : null}
      {label ? <span className="truncate">{label}</span> : null}
    </div>
  );
}

function isCornersOrCardsCategory(
  category: string
): "corners" | "cards" | null {
  const norm = category.toLowerCase();
  if (norm.includes("córner") || norm.includes("corner")) return "corners";
  if (norm.includes("tarjeta")) return "cards";
  return null;
}

function CuratedPickCard({
  pick,
  liveProgression,
  onSelect,
  derivedFrom,
}: {
  pick: CuratedPick;
  liveProgression?: NonNullable<MatchReport["live_progression"]> | null;
  onSelect: (pick: CuratedPick) => void;
  derivedFrom?: string | null;
}) {
  const [detailsOpen, setDetailsOpen] = useState(false);
  const matchup = formatMatchup(pick.home_team, pick.away_team);
  const roleLabel = pick.pick_role
    ? ROLE_LABELS[pick.pick_role] ?? pick.pick_role
    : null;
  const isLive = pick.status_state === "in";
  const expMarkets = pick.expected_markets;
  const hasGoalsExp = expMarkets?.goals_total != null;
  const hasCornersExp = expMarkets?.corners_total != null;
  const hasCardsExp = expMarkets?.cards_total != null;
  const liveMarketKind = isCornersOrCardsCategory(pick.category);
  const isHighProb = pick.probability >= 0.7;
  const bars = getConfidenceBars(pick.confidence_label);
  const hasHistory =
    pick.recent_matches.length > 0 ||
    (pick.home_recent_matches && pick.home_recent_matches.length > 0) ||
    (pick.away_recent_matches && pick.away_recent_matches.length > 0);
  const visibleTags = filterRedundantEvidenceTags(pick.evidence_tags, hasGoalsExp);
  const hasExpandableDetail =
    hasGoalsExp ||
    hasCornersExp ||
    hasCardsExp ||
    Boolean(pick.value_alternative) ||
    Boolean(pick.rationale) ||
    visibleTags.length > 0 ||
    hasHistory;

  return (
    <motion.article
      role="button"
      tabIndex={0}
      aria-label={`Ver detalle de ${matchup}: ${pick.selection}`}
      whileHover={{ y: -2 }}
      whileTap={{ scale: 0.985 }}
      transition={{ duration: 0.16, ease: "easeOut" }}
      onClick={() => onSelect(pick)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect(pick);
        }
      }}
      className="flex cursor-pointer flex-col gap-2.5 rounded-xl border border-border bg-card p-3.5 shadow-2xs transition-colors hover:border-foreground/20 hover:bg-foreground/[0.02] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {isLive && liveProgression && liveMarketKind !== null
        ? (() => {
            const live = getLiveCornersCardsSummary(liveProgression);
            return (
              <div className="flex items-center">
                {liveMarketKind === "corners" ? (
                  <span className="inline-flex items-center gap-1.5 rounded-lg border border-signal-info-border bg-signal-info-soft px-2.5 py-1 font-mono text-[11px] font-medium text-signal-info tabular-nums">
                    <Flag className="size-3 shrink-0" />
                    En vivo: {live.cornersActual} ({live.cornersHome}-
                    {live.cornersAway}) · Proy. {live.cornersProy.toFixed(1)}
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 rounded-lg border border-signal-warning-border bg-signal-warning-soft px-2.5 py-1 font-mono text-[11px] font-medium text-signal-warning tabular-nums">
                    <ShieldAlert className="size-3 shrink-0" />
                    En vivo: {live.cardsActual} ({live.cardsH}-{live.cardsA})
                    {" · "}Proy. {live.cardsProy.toFixed(1)}
                    {live.reds > 0 ? (
                      <span className="ml-1 text-signal-live">· {live.reds}R</span>
                    ) : null}
                  </span>
                )}
              </div>
            );
          })()
        : null}

      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <Badge variant="secondary" className="min-w-0 gap-1 rounded-lg text-[11px]">
            <EntityLogo
              src={pick.league_logo}
              name={pick.sport === "nba" ? "NBA" : pick.league_name}
              kind="league"
              size={16}
            />
            <span className="truncate">
              {pick.sport === "nba" ? "NBA" : pick.league_name}
            </span>
          </Badge>
          {isLive ? (
            <Badge
              variant="destructive"
              className="shrink-0 gap-1 rounded-lg text-[11px] font-semibold"
            >
              <Radio className="size-3 animate-pulse motion-reduce:animate-none" />
              EN VIVO
            </Badge>
          ) : null}
          {pick.conviction_tier && pick.conviction_tier !== "Estándar" ? (
            <Badge
              variant="outline"
              className={cn(
                "shrink-0 rounded-lg text-[10px] font-semibold",
                pick.conviction_tier === "Alta convicción"
                  ? "border-signal-positive-border bg-signal-positive-soft text-signal-positive"
                  : "border-signal-warning-border bg-signal-warning-soft text-signal-warning"
              )}
            >
              {pick.conviction_tier}
            </Badge>
          ) : null}
          {pick.risk_tier === "alto" ? (
            <Badge
              variant="outline"
              className="shrink-0 rounded-lg border-signal-warning-border bg-signal-warning-soft text-[10px] font-semibold text-signal-warning"
            >
              Mayor riesgo
            </Badge>
          ) : null}
        </div>
        {roleLabel &&
        !(pick.risk_tier === "alto" && roleLabel === "Mayor riesgo") ? (
          <span
            className={cn(
              "inline-flex shrink-0 items-center gap-1 rounded-lg border px-2 py-0.5 text-[11px] font-medium",
              getRoleBadgeStyle(pick.pick_role)
            )}
          >
            <Layers className="size-3 opacity-75" />
            {roleLabel}
          </span>
        ) : null}
      </div>

      {derivedFrom ? (
        <p className="text-[11px] font-medium text-signal-warning">
          Línea alternativa derivada de {derivedFrom}
        </p>
      ) : null}

      <h3
        aria-label={matchup}
        className="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 font-sans text-xs font-medium text-muted-foreground"
      >
        <span className="inline-flex min-w-0 max-w-[46%] items-center gap-1.5">
          <EntityLogo src={pick.home_logo} name={pick.home_team} size={16} />
          <span className="truncate">{pick.home_team}</span>
        </span>
        <span className="shrink-0 text-[11px] opacity-70">vs</span>
        <span className="inline-flex min-w-0 max-w-[46%] items-center gap-1.5">
          <EntityLogo src={pick.away_logo} name={pick.away_team} size={16} />
          <span className="truncate">{pick.away_team}</span>
        </span>
      </h3>

      <div className="flex items-center justify-between gap-3 rounded-lg border border-border/70 bg-surface-callout px-3 py-2.5">
        <div className="min-w-0 space-y-0.5">
          <p className="truncate text-sm font-bold text-foreground">
            {pick.selection}
          </p>
          <p className="truncate text-[11px] text-muted-foreground">
            {pick.market_label}
          </p>
        </div>
        <div className="shrink-0 text-right font-mono tabular-nums">
          <p
            className={cn(
              "text-lg leading-tight font-bold",
              isHighProb ? "text-signal-positive" : "text-foreground"
            )}
          >
            {pick.probability_pct}
          </p>
          <p className="inline-flex items-center justify-end gap-1 text-[11px] text-muted-foreground">
            <span>Cuota justa {formatDecimalOdd(pick.fair_odd)}</span>
            <TermHelpBadge term="cuota_justa" />
          </p>
          <div className="mt-0.5 flex items-center justify-end gap-1.5">
            <span className="inline-flex items-center gap-0.5" aria-hidden="true">
              {[1, 2, 3, 4, 5].map((i) => (
                <span
                  key={i}
                  className={cn(
                    "h-2 w-1 rounded-[1px]",
                    i <= bars
                      ? isHighProb
                        ? "bg-signal-positive"
                        : "bg-foreground/75"
                      : "bg-muted-foreground/25"
                  )}
                />
              ))}
            </span>
            <span className="font-sans text-[11px] text-muted-foreground">
              {pick.confidence_label}
            </span>
          </div>
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 text-xs">
        <div className="flex min-w-0 items-center gap-1.5">
          <TrendDots dots={pick.trend_dots} label={pick.trend_label} />
          {pick.edge_pct != null ? (
            <span
              className={cn(
                "shrink-0 font-mono text-xs font-semibold tabular-nums",
                pick.edge_pct > 0
                  ? "text-signal-positive"
                  : "text-muted-foreground"
              )}
            >
              · {pick.edge_pct > 0 ? `+${pick.edge_pct.toFixed(1)}%` : `${pick.edge_pct.toFixed(1)}%`}
            </span>
          ) : null}
        </div>
        <span className="inline-flex shrink-0 items-center gap-0.5 text-[11px] font-medium text-muted-foreground">
          Ficha
          <ChevronRight className="size-3" />
        </span>
      </div>

      {pick.fair_odd != null && pick.fair_odd < 1.45 && pick.value_alternative ? (
        <p className="text-[11px] font-medium text-signal-warning">
          Alternativa con mejor cuota disponible
        </p>
      ) : null}

      {hasExpandableDetail ? (
        <div
          className="border-t border-border/50 pt-1.5"
          onClick={(e) => e.stopPropagation()}
          onKeyDown={(e) => e.stopPropagation()}
        >
          <button
            type="button"
            aria-expanded={detailsOpen}
            onClick={() => setDetailsOpen((prev) => !prev)}
            className="inline-flex w-full cursor-pointer items-center justify-between rounded-lg py-1 text-[11px] font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span>{detailsOpen ? "Ocultar detalle" : "Más detalle"}</span>
            <ChevronDown
              className={cn(
                "size-3.5 transition-transform duration-150",
                detailsOpen && "rotate-180"
              )}
            />
          </button>

          <AnimatePresence initial={false}>
            {detailsOpen ? (
              <motion.div
                key="pick-card-details"
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: "auto", opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
                className="overflow-hidden"
              >
                <div className="mt-2 space-y-2.5">
              {pick.value_alternative ? (
                <div className="flex items-center justify-between gap-2 rounded-lg border border-signal-warning-border bg-signal-warning-soft px-3 py-2 text-xs">
                  <div className="min-w-0">
                    <span className="font-semibold text-signal-warning">
                      Alternativa (mayor cuota):{" "}
                    </span>
                    <span className="truncate font-medium text-foreground">
                      {pick.value_alternative.selection}
                    </span>
                  </div>
                  <span className="shrink-0 font-mono font-semibold text-signal-warning tabular-nums">
                    {pick.value_alternative.probability_pct} ·{" "}
                    {formatDecimalOdd(pick.value_alternative.fair_odd)}
                  </span>
                </div>
              ) : null}

              {pick.rationale ? (
                <p className="text-xs leading-relaxed text-muted-foreground">
                  {formatStatCopy(pick.rationale)}
                </p>
              ) : null}

              {hasGoalsExp || hasCornersExp || hasCardsExp || visibleTags.length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {hasGoalsExp ? (
                    <span className="rounded-lg border border-border bg-muted/60 px-2 py-0.5 font-mono text-[11px] font-medium text-foreground tabular-nums">
                      Goles esp. {expMarkets!.goals_total!.toFixed(2)}
                    </span>
                  ) : null}
                  {hasCornersExp ? (
                    <span className="rounded-lg border border-signal-info-border bg-signal-info-soft px-2 py-0.5 font-mono text-[11px] font-medium text-signal-info tabular-nums">
                      Córners esp. {expMarkets!.corners_total!.toFixed(1)}
                    </span>
                  ) : null}
                  {hasCardsExp ? (
                    <span className="rounded-lg border border-signal-warning-border bg-signal-warning-soft px-2 py-0.5 font-mono text-[11px] font-medium text-signal-warning tabular-nums">
                      Tarjetas esp. {expMarkets!.cards_total!.toFixed(1)}
                    </span>
                  ) : null}
                  {visibleTags.slice(0, 4).map((tag, idx) => (
                    <span
                      key={`${tag}-${idx}`}
                      className="rounded-lg bg-muted px-2 py-0.5 text-[11px] text-muted-foreground"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              ) : null}

              {hasHistory ? (
                <RecentMatchesAccordion
                  matches={pick.recent_matches}
                  homeMatches={
                    pick.home_recent_matches ?? pick.team_comparison?.home.matches
                  }
                  awayMatches={
                    pick.away_recent_matches ?? pick.team_comparison?.away.matches
                  }
                  homeLabel={pick.team_comparison?.home.team}
                  awayLabel={pick.team_comparison?.away.team}
                  homeCondition={pick.team_comparison?.home.condition_label}
                  awayCondition={pick.team_comparison?.away.condition_label}
                  leagueCode={pick.league_code}
                />
              ) : null}
                </div>
              </motion.div>
            ) : null}
          </AnimatePresence>
        </div>
      ) : null}
    </motion.article>
  );
}

function ParlayCard({ parlay }: { parlay: RecommendedParlay }) {
  return (
    <article className="flex flex-col gap-3.5 rounded-xl border border-border bg-card p-4 sm:p-5 shadow-2xs">
      <div className="flex items-start justify-between gap-2">
        <div className="space-y-1">
          <span
            className={cn(
              "inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold",
              getProfileBadgeStyle(parlay.profile)
            )}
          >
            {parlay.profile}
          </span>
          <h3 className="font-heading text-sm font-bold text-foreground">
            {parlay.title}
          </h3>
        </div>
        <div className="shrink-0 text-right font-mono tabular-nums">
          <p className="text-base font-bold text-foreground">
            {formatDecimalOdd(parlay.estimated_odd)}
          </p>
          <p className="text-[11px] text-muted-foreground">
            {parlay.combined_probability_pct}
          </p>
        </div>
      </div>

      {parlay.recommendation_copy ? (
        <p className="text-xs leading-relaxed text-muted-foreground">
          {parlay.recommendation_copy}
        </p>
      ) : null}

      <ul className="divide-y divide-border/70 rounded-lg border border-border/70 bg-muted/30">
        {parlay.legs.map((leg, idx) => (
          <li
            key={`${parlay.id}-${leg.match_id}-${idx}`}
            className="flex items-center justify-between gap-2 px-3 py-2 text-xs"
          >
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold text-foreground">
                {leg.selection}
              </p>
              <p className="truncate text-[11px] text-muted-foreground">
                {formatMatchup(leg.home_team, leg.away_team)} ·{" "}
                {leg.league_name}
              </p>
              <p className="truncate text-[11px] text-muted-foreground">
                {leg.market_label}
                {leg.trend_label ? ` · ${leg.trend_label}` : ""}
              </p>
            </div>
            <div className="shrink-0 text-right tabular-nums">
              <p className="font-semibold text-foreground">
                {leg.probability_pct}
              </p>
              <p className="text-[11px] text-muted-foreground">
                {formatDecimalOdd(leg.fair_odd)}
              </p>
            </div>
          </li>
        ))}
      </ul>

      <div className="flex items-center justify-between text-xs text-muted-foreground">
        <span>{parlay.legs_count} selecciones</span>
        <span>{parlay.confidence_label}</span>
      </div>
    </article>
  );
}

function LeagueSummaryTile({
  summary,
  meta,
}: {
  summary: OverviewLeagueSummary;
  meta?: LeagueItem;
}) {
  const to =
    summary.sport === "nba"
      ? "/nba"
      : `/football?league=${encodeURIComponent(summary.code)}`;
  const hasLive = summary.live_count > 0;
  const hasToday = summary.today_count > 0;

  return (
    <motion.div
      whileHover={{ y: -2 }}
      whileTap={{ scale: 0.98 }}
      transition={{ duration: 0.16, ease: "easeOut" }}
    >
      <Link
        to={to}
        className={cn(
          "group flex cursor-pointer flex-col justify-between gap-2.5 rounded-xl border bg-card p-3.5 transition-colors hover:border-foreground/20 hover:bg-foreground/[0.03]",
          hasLive ? "border-signal-live-border" : "border-border"
        )}
      >
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <EntityLogo
            src={summary.logo}
            name={summary.name}
            kind="league"
            size={16}
          />
          <div className="min-w-0">
            <p className="truncate text-xs font-bold text-foreground">
              {summary.name}
            </p>
            <p className="truncate text-xs text-muted-foreground">
              {summary.region}
            </p>
          </div>
        </div>
        <ChevronRight className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
      </div>

      <div className="flex flex-wrap items-center gap-1.5 text-xs tabular-nums">
        {hasLive ? (
          <span className="inline-flex items-center gap-1 rounded-full border border-signal-live-border bg-signal-live-soft px-2 py-0.5 font-semibold text-signal-live">
            <span className="size-1.5 rounded-full bg-signal-live animate-pulse" />
            {summary.live_count} vivo
          </span>
        ) : null}
        {hasToday ? (
          <span className="rounded-full bg-primary/12 px-2 py-0.5 font-semibold text-primary">
            {summary.today_count} hoy
          </span>
        ) : summary.next_date ? (
          <span className="rounded-full bg-muted px-2 py-0.5 text-muted-foreground">
            Próx: {summary.next_date}
          </span>
        ) : (
          <span className="rounded-full bg-muted px-2 py-0.5 text-muted-foreground">
            Sin agenda
          </span>
        )}
        {meta ? (
          <span className="ml-auto font-mono text-xs text-muted-foreground">
            {meta.avg_goals.toFixed(1)} G/P
          </span>
        ) : null}
      </div>
      </Link>
    </motion.div>
  );
}

export function HomePage() {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<HomeTab>("today");
  const [sportFilter, setSportFilter] = useState<SportFilter>("all");
  const [roleFilter, setRoleFilter] = useState<RoleFilter>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [selectedPickState, setSelectedPickState] = useState<{
    pick: CuratedPick;
    initialLineId: string | null;
  } | null>(null);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [draftRole, setDraftRole] = useState<RoleFilter>("all");
  const [draftCategory, setDraftCategory] = useState<string>("all");
  const [aiOpen, setAiOpen] = useState(false);
  const [aiQuery, setAiQuery] = useState("");
  const [aiResult, setAiResult] = useState<AIPickSelectResponse | null>(null);
  const [isRefreshing, setIsRefreshing] = useState(false);

  const aiSelectMut = useMutation({
    mutationFn: (body: Parameters<typeof aiSelectPicks>[0]) => aiSelectPicks(body),
    onSuccess: (res) => {
      setAiResult(res);
    },
  });

  const overviewQuery = useQuery({
    queryKey: ["overview", "welcome"],
    queryFn: ({ signal }) => getWelcomeOverview({ refresh: false }, signal),
  });

  const reportSummaryQuery = useQuery({
    queryKey: ["overview", "report-30d"],
    queryFn: ({ signal }) =>
      getPicksReport({ days: 30, auto_settle: false }, signal),
    staleTime: 5 * 60_000,
  });

  const leaguesQuery = useQuery({
    queryKey: ["leagues"],
    queryFn: ({ signal }) => getLeagues(signal),
    staleTime: 10 * 60_000,
  });

  const liveCornersCardsLeagues = useMemo(() => {
    const picks = overviewQuery.data?.top_picks ?? [];
    const set = new Set<string>();
    for (const pk of picks) {
      if (
        pk.sport === "football" &&
        pk.status_state === "in" &&
        isCornersOrCardsCategory(pk.category) !== null
      ) {
        set.add(pk.league_code);
      }
    }
    return Array.from(set);
  }, [overviewQuery.data?.top_picks]);

  const todayDate = overviewQuery.data?.today;
  const liveLeagueQueries = useQueries({
    queries:
      todayDate && liveCornersCardsLeagues.length > 0
        ? liveCornersCardsLeagues.map((code) => ({
            queryKey: ["home", "live-cc", code, todayDate],
            queryFn: ({ signal }: { signal: AbortSignal }) =>
              getMatchPredictions(
                { league_code: code, from_date: todayDate, to_date: todayDate },
                signal
              ),
            refetchInterval: 45_000,
            staleTime: 25_000,
          }))
        : [],
  });

  const liveProgressionMap = useMemo(() => {
    const map = new Map<number, NonNullable<MatchReport["live_progression"]>>();
    for (const q of liveLeagueQueries) {
      for (const m of q.data?.matches ?? []) {
        if (m.status_state === "in" && m.live_progression) {
          map.set(m.id, m.live_progression);
        }
      }
    }
    return map;
  }, [liveLeagueQueries]);

  const leagueMetaMap = useMemo(() => {
    const map = new Map<string, LeagueItem>();
    for (const item of leaguesQuery.data ?? []) {
      map.set(item.code, item);
    }
    return map;
  }, [leaguesQuery.data]);

  const sortedLeagues = useMemo(() => {
    if (!overviewQuery.data) return [];
    const all: OverviewLeagueSummary[] = [
      overviewQuery.data.nba,
      ...overviewQuery.data.leagues,
    ];
    return all.sort((a, b) => {
      if (b.live_count !== a.live_count) return b.live_count - a.live_count;
      if (b.today_count !== a.today_count) return b.today_count - a.today_count;
      return b.upcoming_count - a.upcoming_count;
    });
  }, [overviewQuery.data]);

  const handleForceRefresh = async () => {
    setIsRefreshing(true);
    try {
      const fresh = await getWelcomeOverview({ refresh: true });
      queryClient.setQueryData(["overview", "welcome"], fresh);
    } finally {
      setIsRefreshing(false);
    }
  };

  const tabItems: ChipItem[] = useMemo(() => {
    const data = overviewQuery.data;
    return [
      {
        id: "today",
        label: "Picks de hoy",
        badge: data?.top_picks.length ?? 0,
      },
      {
        id: "tomorrow",
        label: "Mañana",
        badge: data?.tomorrow_picks.length ?? 0,
      },
      {
        id: "parlays",
        label: "Parlays",
        badge: data?.recommended_parlays.length ?? 0,
      },
    ];
  }, [overviewQuery.data]);

  const sportItems: ChipItem[] = [
    { id: "all", label: "Todos" },
    { id: "football", label: "Fútbol" },
    { id: "nba", label: "NBA" },
  ];

  const sourcePicks = useMemo(() => {
    if (!overviewQuery.data) return [];
    return activeTab === "tomorrow"
      ? overviewQuery.data.tomorrow_picks
      : overviewQuery.data.top_picks;
  }, [overviewQuery.data, activeTab]);

  const roleItems: ChipItem[] = useMemo(() => {
    const anchorCount = sourcePicks.filter((p) => p.pick_role === "anchor").length;
    const balancedCount = sourcePicks.filter(
      (p) => p.pick_role === "sweet_spot" && !isHighRiskPick(p)
    ).length;
    const highRiskCount = buildHighRiskEntries(sourcePicks).length;
    return [
      { id: "all", label: "Todo perfil", badge: sourcePicks.length },
      { id: "anchor", label: "Seguro", badge: anchorCount },
      { id: "sweet_spot", label: "Equilibrado", badge: balancedCount },
      { id: "alto", label: "Mayor riesgo", badge: highRiskCount },
    ];
  }, [sourcePicks]);

  const categoryItems: ChipItem[] = useMemo(() => {
    const categories = Array.from(
      new Set(sourcePicks.map((p) => p.category).filter(Boolean))
    );
    return [
      { id: "all", label: "Todos los mercados" },
      ...categories.map((cat) => ({ id: cat, label: cat })),
    ];
  }, [sourcePicks]);

  const activePickEntries: DisplayPickEntry[] = useMemo(() => {
    const base = sourcePicks.filter((pick) => {
      if (sportFilter !== "all" && pick.sport !== sportFilter) return false;
      if (categoryFilter !== "all" && pick.category !== categoryFilter) {
        return false;
      }
      return true;
    });
    if (roleFilter === "alto") {
      const hr = buildHighRiskEntries(base);
      return hr;
    }
    const filtered = base.filter((pick) => {
      if (roleFilter === "all") return true;
      if (roleFilter === "sweet_spot") {
        return pick.pick_role === "sweet_spot" && !isHighRiskPick(pick);
      }
      return pick.pick_role === roleFilter;
    });
    return filtered.map((p) => ({
      cardPick: p,
      sheetPick: p,
      initialLineId: null,
      derivedFrom: null,
    }));
  }, [sourcePicks, sportFilter, roleFilter, categoryFilter]);

  const openFiltersSheet = () => {
    setDraftRole(roleFilter);
    setDraftCategory(categoryFilter);
    setFiltersOpen(true);
  };

  const resetAllFilters = () => {
    setSportFilter("all");
    setRoleFilter("all");
    setCategoryFilter("all");
    setDraftRole("all");
    setDraftCategory("all");
  };

  const handleTabChange = (nextTab: HomeTab) => {
    setActiveTab(nextTab);
    if (nextTab === "parlays") return;
    const nextSource =
      nextTab === "tomorrow"
        ? overviewQuery.data?.tomorrow_picks ?? []
        : overviewQuery.data?.top_picks ?? [];
    if (nextSource.length === 0) {
      setCategoryFilter("all");
      return;
    }
    if (
      categoryFilter !== "all" &&
      !nextSource.some((p) => p.category === categoryFilter)
    ) {
      setCategoryFilter("all");
    }
    if (roleFilter !== "all") {
      const hasRoleMatch =
        roleFilter === "alto"
          ? buildHighRiskEntries(nextSource).length > 0
          : roleFilter === "sweet_spot"
            ? nextSource.some((p) => p.pick_role === "sweet_spot" && !isHighRiskPick(p))
            : nextSource.some((p) => p.pick_role === roleFilter);
      if (!hasRoleMatch) {
        setRoleFilter("all");
      }
    }
  };

  if (overviewQuery.isPending) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-3 gap-3">
          <SkeletonCard lines={1} showHeader={false} showBar={false} />
          <SkeletonCard lines={1} showHeader={false} showBar={false} />
          <SkeletonCard lines={1} showHeader={false} showBar={false} />
        </div>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
        </div>
      </div>
    );
  }

  if (overviewQuery.isError) {
    return (
      <section className="flex flex-col items-center justify-center gap-3 rounded-xl border border-destructive/30 bg-destructive/5 p-6 text-center">
        <AlertCircle className="size-8 text-destructive" />
        <div className="space-y-1">
          <h1 className="font-heading text-base font-semibold text-foreground">
            No se pudo cargar el resumen diario
          </h1>
          <p className="text-xs text-muted-foreground">
            {overviewQuery.error instanceof Error
              ? overviewQuery.error.message
              : "Error de conexión con el servidor."}
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void overviewQuery.refetch()}
        >
          <RefreshCw className="size-3.5" />
          Reintentar
        </Button>
      </section>
    );
  }

  const data = overviewQuery.data;

  return (
    <div className="space-y-6">
      <FadeDown>
        <section className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <h1 className="font-heading text-xl font-bold tracking-tight text-foreground">
                Resumen Diario
              </h1>
              <Badge variant="outline" className="text-[11px] tabular-nums">
                <Calendar className="size-3" />
                {data.today}
              </Badge>
            </div>
            <p className="text-xs text-muted-foreground">
              Picks curados y agenda activa
            </p>
          </div>

          <Button
            variant="outline"
            size="sm"
            disabled={isRefreshing}
            onClick={() => void handleForceRefresh()}
            className="min-h-11 px-3.5 sm:min-h-9"
          >
            <RefreshCw
              className={cn("size-3.5", isRefreshing && "animate-spin")}
            />
            {isRefreshing ? "Actualizando..." : "Actualizar"}
          </Button>
        </section>
      </FadeDown>

      <section
        aria-label="Métricas de acierto 30 días"
        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-card px-3.5 py-2.5 text-xs"
      >
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono tabular-nums">
          <span className="inline-flex items-center gap-1 text-muted-foreground">
            <span className="font-sans">Acierto 30d</span>{" "}
            <strong className="text-foreground">
              {formatProbability(reportSummaryQuery.data?.summary.hit_rate)}
            </strong>
          </span>
        </div>

        <div className="flex items-center gap-1.5 font-mono text-xs tabular-nums">
          <span
            className={cn(
              "size-2 rounded-full",
              data.stats.live_now > 0
                ? "bg-signal-live animate-pulse motion-reduce:animate-none"
                : "bg-muted-foreground/40"
            )}
            aria-hidden="true"
          />
          <span className="font-sans text-muted-foreground">En vivo</span>
          <span className="font-semibold text-foreground">{data.stats.live_now}</span>
        </div>
      </section>

      <section aria-label="Picks y parlays curados" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <HorizontalChipBar
            items={tabItems}
            selectedId={activeTab}
            onSelect={(id) => handleTabChange(id as HomeTab)}
            ariaLabel="Secciones de picks"
          />

          {activeTab !== "parlays" ? (
            <div className="flex flex-wrap items-center gap-2">
              <HorizontalChipBar
                items={sportItems}
                selectedId={sportFilter}
                onSelect={(id) => setSportFilter(id as SportFilter)}
                ariaLabel="Filtrar por deporte"
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setAiOpen(true)}
                className="min-h-11 gap-1.5 rounded-lg border-[#38BDF8]/35 bg-[#38BDF8]/10 px-3 text-xs font-medium text-[#38BDF8] hover:bg-[#38BDF8]/20 md:min-h-9"
              >
                <Sparkles className="size-3.5" />
                <span>Seleccionar con IA</span>
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={openFiltersSheet}
                className="min-h-11 gap-1.5 rounded-lg px-3 text-xs md:min-h-9"
              >
                <SlidersHorizontal className="size-3.5" />
                <span>Filtros</span>
                {(roleFilter !== "all" ? 1 : 0) +
                  (categoryFilter !== "all" ? 1 : 0) >
                0 ? (
                  <span className="rounded-md bg-foreground/15 px-1.5 py-0.5 font-mono text-[11px] leading-none font-semibold text-foreground tabular-nums">
                    {(roleFilter !== "all" ? 1 : 0) +
                      (categoryFilter !== "all" ? 1 : 0)}
                  </span>
                ) : null}
              </Button>
            </div>
          ) : null}
        </div>

        <ResponsiveSheet
          open={aiOpen}
          onOpenChange={setAiOpen}
          title="Seleccionar con IA"
          description="Describe qué tipo de picks buscas. La IA elige únicamente selecciones reales del motor."
          className="border-[#17202F] bg-[#0E141E] text-foreground sm:max-w-xl"
        >
          <div className="space-y-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!aiQuery.trim()) return;
                aiSelectMut.mutate({
                  query: aiQuery.trim(),
                  sport: sportFilter,
                  max_picks: 4,
                });
              }}
              className="flex flex-col gap-2 sm:flex-row"
            >
              <input
                type="text"
                value={aiQuery}
                onChange={(e) => setAiQuery(e.target.value)}
                maxLength={240}
                placeholder="Ej. 3 picks seguros de goles sin bajas altas..."
                aria-label="Consulta para el selector IA"
                className="h-10 flex-1 rounded-lg border border-border bg-[#17202F] px-3 text-xs text-foreground placeholder:text-muted-foreground focus:border-[#38BDF8] focus:outline-none"
              />
              <Button
                type="submit"
                size="sm"
                disabled={aiSelectMut.isPending || !aiQuery.trim()}
                className="h-10 shrink-0 bg-[#38BDF8] px-4 text-xs font-semibold text-[#0E141E] hover:bg-[#38BDF8]/90"
              >
                <Sparkles className="mr-1.5 size-3.5" />
                {aiSelectMut.isPending ? "Analizando..." : "Buscar"}
              </Button>
            </form>

            {aiSelectMut.isError ? (
              <p className="rounded-lg border border-signal-negative-border bg-signal-negative-soft px-3 py-2 text-xs text-signal-negative">
                {aiSelectMut.error instanceof Error
                  ? aiSelectMut.error.message
                  : "No se pudo consultar el selector IA."}
              </p>
            ) : null}

            {aiResult ? (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-1.5">
                  {aiResult.applied_filters.map((f) => (
                    <Badge
                      key={f}
                      variant="outline"
                      className="rounded-full border-[#38BDF8]/30 bg-[#38BDF8]/10 text-[10px] text-[#38BDF8]"
                    >
                      {f}
                    </Badge>
                  ))}
                  <span className="ml-auto font-mono text-[10px] text-muted-foreground tabular-nums">
                    {aiResult.picks.length}/{aiResult.pool_size} picks reales
                  </span>
                </div>

                {aiResult.picks.length > 0 ? (
                  <div className="space-y-3">
                    {aiResult.picks.map((pk, idx) => (
                      <div
                        key={`ai-${pk.sport}-${pk.match_id}-${pk.pick_key ?? idx}`}
                        className="space-y-2 rounded-xl border border-border/80 bg-[#17202F]/50 p-2.5"
                      >
                        <CuratedPickCard
                          pick={pk}
                          liveProgression={liveProgressionMap.get(pk.match_id) ?? null}
                          onSelect={(picked) => {
                            setAiOpen(false);
                            setSelectedPickState({
                              pick: picked,
                              initialLineId: null,
                            });
                          }}
                        />
                        {pk.ai_reason ? (
                          <p className="px-1 text-[11px] leading-relaxed text-muted-foreground">
                            <Sparkles className="mr-1 inline size-3 text-[#38BDF8]" />
                            {pk.ai_reason}
                          </p>
                        ) : null}
                        <div className="flex justify-end px-1">
                          <TrackerSaveControl
                            sport={pk.sport}
                            league={pk.league_code}
                            matchId={pk.match_id}
                            homeTeam={pk.home_team}
                            awayTeam={pk.away_team}
                            matchDate={pk.date}
                            category={pk.category}
                            market={pk.market_label}
                            selection={pk.selection}
                            userOdd={Number(pk.market_odd ?? pk.fair_odd ?? 1.8)}
                            pickKey={pk.pick_key ?? undefined}
                            spec={pk.spec ?? undefined}
                            compact
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="rounded-xl border border-dashed border-border p-5 text-center text-xs text-muted-foreground">
                    No hay picks vigentes que coincidan con tu búsqueda.
                  </p>
                )}
              </div>
            ) : null}
          </div>
        </ResponsiveSheet>

        <ResponsiveSheet
          open={filtersOpen}
          onOpenChange={(nextOpen) => {
            if (nextOpen) {
              setDraftRole(roleFilter);
              setDraftCategory(categoryFilter);
            }
            setFiltersOpen(nextOpen);
          }}
          title="Filtros de picks"
          description="Filtra las recomendaciones por perfil de riesgo o mercado."
          className="sm:max-w-md"
        >
          <div className="space-y-4">
            <div className="space-y-1.5">
              <p className="text-xs font-medium text-muted-foreground">
                Perfil de pick
              </p>
              <HorizontalChipBar
                items={roleItems}
                selectedId={draftRole}
                onSelect={(id) => setDraftRole(id as RoleFilter)}
                ariaLabel="Filtrar por perfil de pick"
              />
            </div>

            {categoryItems.length > 2 ? (
              <div className="space-y-1.5">
                <p className="text-xs font-medium text-muted-foreground">
                  Mercado
                </p>
                <HorizontalChipBar
                  items={categoryItems}
                  selectedId={draftCategory}
                  onSelect={setDraftCategory}
                  ariaLabel="Filtrar por mercado"
                />
              </div>
            ) : null}

            <div className="flex items-center justify-between gap-2 pt-2">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={resetAllFilters}
              >
                Limpiar filtros
              </Button>
              <Button
                type="button"
                size="sm"
                onClick={() => {
                  setRoleFilter(draftRole);
                  setCategoryFilter(draftCategory);
                  setFiltersOpen(false);
                }}
              >
                Aplicar
              </Button>
            </div>
          </div>
        </ResponsiveSheet>

        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={activeTab}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.16, ease: "easeOut" }}
          >
            {activeTab === "parlays" ? (
              <div key="parlays-panel" className="space-y-5">
                <ParlayAssistantPanel />
                {data.recommended_parlays.length > 0 ? (
                  <div
                    key="parlays-grid"
                    className="grid items-start gap-4 md:grid-cols-2 lg:grid-cols-3"
                  >
                    {data.recommended_parlays.map((parlay, idx) => (
                      <StaggerCard key={parlay.id} index={idx}>
                        <ParlayCard parlay={parlay} />
                      </StaggerCard>
                    ))}
                  </div>
                ) : (
                  <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border p-8 text-center">
                    <Layers className="size-6 text-muted-foreground" />
                    <p className="text-sm font-medium text-foreground">
                      Sin parlays sugeridos por ahora
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Puedes usar el Asistente de Parlays arriba o esperar más
                      partidos con alta confluencia.
                    </p>
                  </div>
                )}
              </div>
            ) : activePickEntries.length > 0 ? (
              <div
                key={`${activeTab}-${sportFilter}-${roleFilter}-${categoryFilter}`}
                className="grid items-start gap-4 md:grid-cols-2"
              >
                {activePickEntries.map((entry, idx) => (
                  <StaggerCard
                    key={`${entry.cardPick.sport}-${entry.cardPick.match_id}-${entry.cardPick.selection}-${idx}`}
                    index={idx}
                  >
                    <CuratedPickCard
                      pick={entry.cardPick}
                      derivedFrom={entry.derivedFrom}
                      liveProgression={
                        liveProgressionMap.get(entry.cardPick.match_id) ?? null
                      }
                      onSelect={() =>
                        setSelectedPickState({
                          pick: entry.sheetPick,
                          initialLineId: entry.initialLineId ?? null,
                        })
                      }
                    />
                  </StaggerCard>
                ))}
              </div>
            ) : (
              <div className="flex flex-col items-center gap-2.5 rounded-xl border border-dashed border-border p-8 text-center">
                <Flame className="size-6 text-muted-foreground" />
                <div className="space-y-1">
                  <p className="text-sm font-medium text-foreground">
                    {roleFilter === "alto"
                      ? `No hay partidos ${activeTab === "tomorrow" ? "mañana" : "hoy"} con respaldo suficiente para cuotas de mayor riesgo (≥ 1.95)`
                      : "No hay picks disponibles para este filtro"}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {roleFilter === "alto"
                      ? "Ninguna alternativa supera los filtros mínimos de probabilidad y confluencia para este filtro."
                      : `Prueba limpiando los filtros o revisando la jornada de mañana (${data.tomorrow}).`}
                  </p>
                </div>
                <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
                  {roleFilter === "alto" && sourcePicks.length > 0 ? (
                    <Button
                      type="button"
                      size="sm"
                      onClick={resetAllFilters}
                    >
                      Ver picks disponibles ({sourcePicks.length})
                    </Button>
                  ) : (sportFilter !== "all" ||
                      roleFilter !== "all" ||
                      categoryFilter !== "all") ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={resetAllFilters}
                    >
                      Limpiar filtros
                    </Button>
                  ) : null}
                  {activeTab === "today" ? (
                    <Button
                      type="button"
                      variant={roleFilter === "alto" && sourcePicks.length > 0 ? "outline" : "default"}
                      size="sm"
                      onClick={() => handleTabChange("tomorrow")}
                    >
                      Ver picks de mañana
                    </Button>
                  ) : null}
                </div>
              </div>
            )}
          </motion.div>
        </AnimatePresence>
      </section>

      <section aria-label="Agenda de ligas" className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="font-heading text-base font-bold text-foreground">
            Agenda por Liga
          </h2>
          <span className="text-xs text-muted-foreground tabular-nums">
            {sortedLeagues.length} competiciones
          </span>
        </div>

        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4">
          {sortedLeagues.map((summary, idx) => (
            <StaggerCard
              key={`${summary.sport}-${summary.code}`}
              index={idx}
            >
              <LeagueSummaryTile
                summary={summary}
                meta={leagueMetaMap.get(summary.code)}
              />
            </StaggerCard>
          ))}
        </div>
      </section>

      <PickDetailSheet
        pick={selectedPickState?.pick ?? null}
        initialLineId={selectedPickState?.initialLineId ?? null}
        open={selectedPickState !== null}
        onOpenChange={(open) => {
          if (!open) setSelectedPickState(null);
        }}
      />
    </div>
  );
}

export default HomePage;
