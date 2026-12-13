import { useMemo, useState } from "react";
import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertCircle,
  BarChart3,
  Calendar,
  ChevronRight,
  Flag,
  Flame,
  Layers,
  Radio,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EntityLogo } from "@/components/ui/EntityLogo";
import { HorizontalChipBar } from "@/components/shared/HorizontalChipBar";
import type { ChipItem } from "@/components/shared/HorizontalChipBar";
import {
  FadeDown,
  StaggerCard,
  StaggerGrid,
} from "@/components/shared/MotionPrimitives";
import { RecentMatchesAccordion } from "@/components/shared/RecentMatchesAccordion";
import { PickDetailSheet } from "@/components/home/PickDetailSheet";
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import {
  getLeagues,
  getMatchPredictions,
  getWelcomeOverview,
} from "@/lib/apiClient";
import {
  formatAmericanOdd,
  formatDecimalOdd,
  formatMatchup,
  getLiveCornersCardsSummary,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type {
  CuratedPick,
  LeagueItem,
  MatchReport,
  OverviewLeagueSummary,
  RecommendedParlay,
} from "@/types/api";

type HomeTab = "today" | "tomorrow" | "parlays";
type SportFilter = "all" | "football" | "nba";
type RoleFilter = "all" | "anchor" | "sweet_spot" | "value_upside";

const ROLE_LABELS: Record<string, string> = {
  anchor: "Seguro",
  sweet_spot: "Equilibrado",
  value_upside: "Mejor pago",
};

function getRoleBadgeStyle(role: string | null): string {
  switch (role) {
    case "anchor":
      return "border-primary/35 bg-primary/12 text-primary";
    case "sweet_spot":
      return "border-signal-info-border bg-signal-info-soft text-signal-info";
    case "value_upside":
      return "border-signal-warning-border bg-signal-warning-soft text-signal-warning";
    default:
      return "border-border bg-muted text-muted-foreground";
  }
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
                dot > 0 ? "bg-signal-positive" : "bg-signal-live/75"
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
}: {
  pick: CuratedPick;
  liveProgression?: NonNullable<MatchReport["live_progression"]> | null;
  onSelect: (pick: CuratedPick) => void;
}) {
  const matchup = formatMatchup(pick.home_team, pick.away_team);
  const roleLabel = pick.pick_role
    ? ROLE_LABELS[pick.pick_role] ?? pick.pick_role
    : null;
  const isLive = pick.status_state === "in";
  const expMarkets = pick.expected_markets;
  const hasCornersExp = expMarkets?.corners_total != null;
  const hasCardsExp = expMarkets?.cards_total != null;
  const liveMarketKind = isCornersOrCardsCategory(pick.category);

  return (
    <motion.article
      role="button"
      tabIndex={0}
      aria-label={`Ver detalle de ${matchup}: ${pick.selection}`}
      whileHover={{ y: -2 }}
      whileTap={{ scale: 0.98 }}
      transition={{ duration: 0.16, ease: "easeOut" }}
      onClick={() => onSelect(pick)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect(pick);
        }
      }}
      className="flex cursor-pointer flex-col gap-3.5 rounded-xl border border-border bg-card p-4 sm:p-5 shadow-2xs transition-colors hover:border-foreground/20 hover:bg-foreground/[0.02] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/50"
    >
      {isLive && liveProgression && liveMarketKind !== null
        ? (() => {
            const live = getLiveCornersCardsSummary(liveProgression);
            return (
              <div className="flex items-center">
                {liveMarketKind === "corners" ? (
                  <span className="inline-flex items-center gap-1.5 rounded-md border border-signal-info-border bg-signal-info-soft px-2.5 py-1 font-mono text-xs font-medium text-signal-info tabular-nums">
                    <Flag className="size-3 shrink-0" />
                    En vivo: {live.cornersActual} ({live.cornersHome}-
                    {live.cornersAway}) · Proy. {live.cornersProy.toFixed(1)}
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 rounded-md border border-signal-warning-border bg-signal-warning-soft px-2.5 py-1 font-mono text-xs font-medium text-signal-warning tabular-nums">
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

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge variant="secondary" className="gap-1 text-[11px]">
            <EntityLogo
              src={pick.league_logo}
              name={pick.sport === "nba" ? "NBA" : pick.league_name}
              kind="league"
              size={16}
            />
            <span>{pick.sport === "nba" ? "NBA" : pick.league_name}</span>
          </Badge>
          {isLive ? (
            <Badge
              variant="destructive"
              className="gap-1 text-[11px] font-semibold"
            >
              <Radio className="size-3 animate-pulse" />
              EN VIVO
            </Badge>
          ) : null}
          {roleLabel ? (
            <span
              className={cn(
                "inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium",
                getRoleBadgeStyle(pick.pick_role)
              )}
            >
              {roleLabel}
            </span>
          ) : null}
        </div>
      </div>

      <div className="space-y-1">
        <div className="flex min-w-0 items-center gap-1.5">
          <EntityLogo src={pick.home_logo} name={pick.home_team} size={16} />
          <h3 className="min-w-0 flex-1 truncate font-heading text-sm font-semibold leading-snug text-foreground">
            {matchup}
          </h3>
          <EntityLogo src={pick.away_logo} name={pick.away_team} size={16} />
        </div>
        <p className="text-xs text-muted-foreground">
          {pick.market_label} · {pick.confidence_label}
        </p>
      </div>

      <div className="flex items-center justify-between gap-3 rounded-lg border border-border/70 bg-surface-callout px-3.5 py-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-bold text-foreground">
            {pick.selection}
          </p>
          {pick.context_tag ? (
            <p className="truncate text-xs text-muted-foreground">
              {pick.context_tag}
            </p>
          ) : null}
        </div>
        <div className="w-28 shrink-0 text-right font-mono tabular-nums">
          <p className="text-lg font-bold text-primary">
            {pick.probability_pct}
          </p>
          <p className="text-xs text-muted-foreground">
            {formatDecimalOdd(pick.fair_odd)} ({formatAmericanOdd(null, pick.fair_odd)})
          </p>
          {pick.edge_pct != null ? (
            <p
              className={cn(
                "text-xs font-semibold",
                pick.edge_pct > 0
                  ? "text-signal-positive"
                  : "text-muted-foreground"
              )}
            >
              {pick.edge_pct > 0
                ? `+${pick.edge_pct.toFixed(1)}% ventaja`
                : `${pick.edge_pct.toFixed(1)}% ventaja`}
            </p>
          ) : null}
        </div>
      </div>

      {pick.value_alternative ? (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-signal-warning-border bg-signal-warning-soft px-3 py-2 text-xs">
          <div className="min-w-0">
            <span className="font-semibold text-signal-warning">
              Mejor pago:{" "}
            </span>
            <span className="truncate font-medium text-foreground">
              {pick.value_alternative.selection}
            </span>
          </div>
          <span className="shrink-0 font-mono font-semibold text-signal-warning tabular-nums">
            {pick.value_alternative.probability_pct} ·{" "}
            {formatDecimalOdd(pick.value_alternative.fair_odd)} (
            {formatAmericanOdd(
              pick.value_alternative.american_odd,
              pick.value_alternative.fair_odd
            )}
            )
          </span>
        </div>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <TrendDots dots={pick.trend_dots} label={pick.trend_label} />
        {pick.edge_pct != null ? (
          <span
            className={cn(
              "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold tabular-nums",
              pick.edge_pct > 0
                ? "border border-signal-positive-border bg-signal-positive-soft text-signal-positive"
                : "bg-muted text-muted-foreground"
            )}
          >
            <TrendingUp className="size-3" />
            Ventaja {pick.edge_pct > 0 ? `+${pick.edge_pct.toFixed(1)}%` : `${pick.edge_pct.toFixed(1)}%`}
          </span>
        ) : null}
      </div>

      {pick.rationale ? (
        <p className="text-xs leading-relaxed text-muted-foreground">
          {pick.rationale}
        </p>
      ) : null}

      {hasCornersExp || hasCardsExp || pick.evidence_tags.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {hasCornersExp ? (
            <span className="rounded-md border border-signal-info-border bg-signal-info-soft px-2 py-0.5 font-mono text-xs font-medium text-signal-info tabular-nums">
              Córners esp. {expMarkets!.corners_total!.toFixed(1)}
            </span>
          ) : null}
          {hasCardsExp ? (
            <span className="rounded-md border border-signal-warning-border bg-signal-warning-soft px-2 py-0.5 font-mono text-xs font-medium text-signal-warning tabular-nums">
              Tarjetas esp. {expMarkets!.cards_total!.toFixed(1)}
            </span>
          ) : null}
          {pick.evidence_tags.slice(0, 4).map((tag, idx) => (
            <span
              key={`${tag}-${idx}`}
              className="rounded-md bg-muted px-2 py-0.5 text-xs text-muted-foreground"
            >
              {tag}
            </span>
          ))}
        </div>
      ) : null}

      {(pick.recent_matches.length > 0 ||
        (pick.home_recent_matches && pick.home_recent_matches.length > 0) ||
        (pick.away_recent_matches && pick.away_recent_matches.length > 0)) ? (
        <div
          onClick={(e) => e.stopPropagation()}
          onKeyDown={(e) => e.stopPropagation()}
        >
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
        </div>
      ) : null}

      <div className="mt-auto flex items-center justify-between border-t border-border/50 pt-2 text-[11px] font-medium text-muted-foreground">
        <span>Comparativa Local vs. Visita</span>
        <ChevronRight className="size-3.5" />
      </div>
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
        <div className="shrink-0 text-right tabular-nums">
          <p className="text-base font-bold text-primary">
            {formatDecimalOdd(parlay.estimated_odd)}
          </p>
          <p className="text-[11px] text-muted-foreground">
            {formatAmericanOdd(null, parlay.estimated_odd)} ·{" "}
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
  const [selectedPick, setSelectedPick] = useState<CuratedPick | null>(null);
  const [isRefreshing, setIsRefreshing] = useState(false);

  const overviewQuery = useQuery({
    queryKey: ["overview", "welcome"],
    queryFn: ({ signal }) => getWelcomeOverview({ refresh: false }, signal),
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

  const roleItems: ChipItem[] = [
    { id: "all", label: "Todo perfil" },
    { id: "anchor", label: "Seguro" },
    { id: "sweet_spot", label: "Equilibrado" },
    { id: "value_upside", label: "Mejor pago" },
  ];

  const sourcePicks = useMemo(() => {
    if (!overviewQuery.data) return [];
    return activeTab === "tomorrow"
      ? overviewQuery.data.tomorrow_picks
      : overviewQuery.data.top_picks;
  }, [overviewQuery.data, activeTab]);

  const categoryItems: ChipItem[] = useMemo(() => {
    const categories = Array.from(
      new Set(sourcePicks.map((p) => p.category).filter(Boolean))
    );
    return [
      { id: "all", label: "Todos los mercados" },
      ...categories.map((cat) => ({ id: cat, label: cat })),
    ];
  }, [sourcePicks]);

  const activePicks = useMemo(() => {
    return sourcePicks.filter((pick) => {
      if (sportFilter !== "all" && pick.sport !== sportFilter) return false;
      if (roleFilter !== "all" && pick.pick_role !== roleFilter) return false;
      if (categoryFilter !== "all" && pick.category !== categoryFilter) {
        return false;
      }
      return true;
    });
  }, [sourcePicks, sportFilter, roleFilter, categoryFilter]);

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

      <StaggerGrid
        className="grid grid-cols-3 gap-2.5 sm:gap-4"
      >
        <StaggerCard index={0}>
          <div className="rounded-xl border border-border bg-card p-3 sm:p-4">
            <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
              <Activity className="size-3.5 text-primary" />
              <span>Ligas hoy</span>
            </div>
            <p className="mt-1 font-mono text-xl font-bold tabular-nums text-foreground sm:text-2xl">
              {data.stats.leagues_playing_today}
            </p>
          </div>
        </StaggerCard>

        <StaggerCard index={1}>
          <div className="rounded-xl border border-border bg-card p-3 sm:p-4">
            <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
              <Radio
                className={cn(
                  "size-3.5",
                  data.stats.live_now > 0
                    ? "text-signal-live animate-pulse"
                    : "text-muted-foreground"
                )}
              />
              <span>En vivo</span>
            </div>
            <p className="mt-1 font-mono text-xl font-bold tabular-nums text-foreground sm:text-2xl">
              {data.stats.live_now}
            </p>
          </div>
        </StaggerCard>

        <StaggerCard index={2}>
          <div className="rounded-xl border border-border bg-card p-3 sm:p-4">
            <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
              <BarChart3 className="size-3.5 text-primary" />
              <span>Picks top</span>
            </div>
            <p className="mt-1 font-mono text-xl font-bold tabular-nums text-foreground sm:text-2xl">
              {data.stats.curated_picks_count}
            </p>
          </div>
        </StaggerCard>
      </StaggerGrid>

      <section aria-label="Picks y parlays curados" className="space-y-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <HorizontalChipBar
            items={tabItems}
            selectedId={activeTab}
            onSelect={(id) => {
              setActiveTab(id as HomeTab);
              setCategoryFilter("all");
            }}
            ariaLabel="Secciones de picks"
          />

          {activeTab !== "parlays" ? (
            <HorizontalChipBar
              items={sportItems}
              selectedId={sportFilter}
              onSelect={(id) => setSportFilter(id as SportFilter)}
              ariaLabel="Filtrar por deporte"
            />
          ) : null}
        </div>

        {activeTab !== "parlays" ? (
          <div className="flex flex-col gap-2">
            <HorizontalChipBar
              items={roleItems}
              selectedId={roleFilter}
              onSelect={(id) => setRoleFilter(id as RoleFilter)}
              ariaLabel="Filtrar por perfil de pick"
            />
            {categoryItems.length > 2 ? (
              <HorizontalChipBar
                items={categoryItems}
                selectedId={categoryFilter}
                onSelect={setCategoryFilter}
                ariaLabel="Filtrar por mercado"
              />
            ) : null}
          </div>
        ) : null}

        {activeTab === "parlays" ? (
          data.recommended_parlays.length > 0 ? (
            <div
              key="parlays-grid"
              className="grid gap-4 md:grid-cols-2 lg:grid-cols-3"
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
                Sin parlays recomendados por ahora
              </p>
              <p className="text-xs text-muted-foreground">
                Aparecerán cuando existan suficientes selecciones con alta
                confluencia.
              </p>
            </div>
          )
        ) : activePicks.length > 0 ? (
          <div
            key={`${activeTab}-${sportFilter}-${roleFilter}-${categoryFilter}`}
            className="grid gap-4 md:grid-cols-2"
          >
            {activePicks.map((pick, idx) => (
              <StaggerCard
                key={`${pick.sport}-${pick.match_id}-${pick.selection}-${idx}`}
                index={idx}
              >
                <CuratedPickCard
                  pick={pick}
                  liveProgression={liveProgressionMap.get(pick.match_id) ?? null}
                  onSelect={setSelectedPick}
                />
              </StaggerCard>
            ))}
          </div>
        ) : (
          <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border p-8 text-center">
            <Flame className="size-6 text-muted-foreground" />
            <p className="text-sm font-medium text-foreground">
              No hay picks disponibles para este filtro
            </p>
            <p className="text-xs text-muted-foreground">
              Prueba cambiando de deporte o revisando la jornada de mañana (
              {data.tomorrow}).
            </p>
          </div>
        )}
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
        pick={selectedPick}
        open={selectedPick !== null}
        onOpenChange={(open) => {
          if (!open) setSelectedPick(null);
        }}
      />
    </div>
  );
}

export default HomePage;
