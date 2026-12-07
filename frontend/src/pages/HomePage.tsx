import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertCircle,
  Calendar,
  ChevronRight,
  Flame,
  Layers,
  Radio,
  RefreshCw,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { HorizontalChipBar } from "@/components/shared/HorizontalChipBar";
import type { ChipItem } from "@/components/shared/HorizontalChipBar";
import { RecentMatchesAccordion } from "@/components/shared/RecentMatchesAccordion";
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import { getLeagues, getWelcomeOverview } from "@/lib/apiClient";
import {
  formatAmericanOdd,
  formatDecimalOdd,
  formatMatchup,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type {
  CuratedPick,
  LeagueItem,
  OverviewLeagueSummary,
  RecommendedParlay,
} from "@/types/api";

type HomeTab = "today" | "tomorrow" | "parlays";
type SportFilter = "all" | "football" | "nba";

const ROLE_LABELS: Record<string, string> = {
  anchor: "Ancla",
  sweet_spot: "Sweet Spot",
  value_upside: "Valor",
};

function getRoleBadgeStyle(role: string | null): string {
  switch (role) {
    case "anchor":
      return "border-teal-600/30 bg-teal-600/10 text-teal-700 dark:text-teal-300";
    case "sweet_spot":
      return "border-sky-600/30 bg-sky-600/10 text-sky-700 dark:text-sky-300";
    case "value_upside":
      return "border-amber-600/30 bg-amber-600/10 text-amber-700 dark:text-amber-300";
    default:
      return "border-border bg-muted text-muted-foreground";
  }
}

function getProfileBadgeStyle(profile: string): string {
  const normalized = profile.toLowerCase();
  if (normalized.includes("conserv")) {
    return "border-emerald-600/30 bg-emerald-600/10 text-emerald-700 dark:text-emerald-300";
  }
  if (normalized.includes("valor")) {
    return "border-amber-600/30 bg-amber-600/10 text-amber-700 dark:text-amber-300";
  }
  return "border-teal-600/30 bg-teal-600/10 text-teal-700 dark:text-teal-300";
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
                dot > 0 ? "bg-emerald-500" : "bg-rose-500/70"
              )}
            />
          ))}
        </div>
      ) : null}
      {label ? <span className="truncate">{label}</span> : null}
    </div>
  );
}

function CuratedPickCard({ pick }: { pick: CuratedPick }) {
  const matchup = formatMatchup(pick.home_team, pick.away_team);
  const roleLabel = pick.pick_role
    ? ROLE_LABELS[pick.pick_role] ?? pick.pick_role
    : null;
  const isLive = pick.status_state === "in";

  return (
    <article className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4 shadow-2xs transition-colors hover:border-teal-600/40">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge variant="secondary" className="text-[11px]">
            {pick.sport === "nba" ? "NBA" : pick.league_name}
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
        <span className="text-[11px] font-medium text-muted-foreground tabular-nums">
          {pick.local_date}
        </span>
      </div>

      <div className="space-y-1">
        <h3 className="font-heading text-sm font-semibold leading-snug text-foreground">
          {matchup}
        </h3>
        <p className="text-xs text-muted-foreground">
          {pick.market_label} · {pick.confidence_label}
        </p>
      </div>

      <div className="flex items-center justify-between gap-3 rounded-lg border border-border/70 bg-muted/40 px-3 py-2.5">
        <div className="min-w-0">
          <p className="truncate text-sm font-bold text-foreground">
            {pick.selection}
          </p>
          {pick.context_tag ? (
            <p className="truncate text-[11px] text-muted-foreground">
              {pick.context_tag}
            </p>
          ) : null}
        </div>
        <div className="shrink-0 text-right tabular-nums">
          <p className="text-base font-bold text-teal-700 dark:text-teal-400">
            {pick.probability_pct}
          </p>
          <p className="text-[11px] text-muted-foreground">
            {formatDecimalOdd(pick.fair_odd)} (
            {formatAmericanOdd(null, pick.fair_odd)})
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <TrendDots dots={pick.trend_dots} label={pick.trend_label} />
        {pick.edge_pct != null ? (
          <span
            className={cn(
              "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums",
              pick.edge_pct > 0
                ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                : "bg-muted text-muted-foreground"
            )}
          >
            <TrendingUp className="size-3" />
            Edge {pick.edge_pct > 0 ? `+${pick.edge_pct.toFixed(1)}%` : `${pick.edge_pct.toFixed(1)}%`}
          </span>
        ) : null}
      </div>

      {pick.rationale ? (
        <p className="text-xs leading-relaxed text-muted-foreground">
          {pick.rationale}
        </p>
      ) : null}

      {pick.evidence_tags.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {pick.evidence_tags.slice(0, 4).map((tag, idx) => (
            <span
              key={`${tag}-${idx}`}
              className="rounded-md bg-muted px-2 py-0.5 text-[11px] text-muted-foreground"
            >
              {tag}
            </span>
          ))}
        </div>
      ) : null}

      {pick.recent_matches.length > 0 ? (
        <RecentMatchesAccordion matches={pick.recent_matches} />
      ) : null}
    </article>
  );
}

function ParlayCard({ parlay }: { parlay: RecommendedParlay }) {
  return (
    <article className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4 shadow-2xs">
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
          <p className="text-base font-bold text-teal-700 dark:text-teal-400">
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

      <div className="flex items-center justify-between text-[11px] text-muted-foreground">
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
    <Link
      to={to}
      className={cn(
        "group flex flex-col justify-between gap-2 rounded-xl border bg-card p-3 transition-colors hover:border-teal-600/50 hover:bg-muted/30",
        hasLive ? "border-rose-500/40" : "border-border"
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-xs font-bold text-foreground">
            {summary.name}
          </p>
          <p className="truncate text-[11px] text-muted-foreground">
            {summary.region}
          </p>
        </div>
        <ChevronRight className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
      </div>

      <div className="flex flex-wrap items-center gap-1.5 text-[11px] tabular-nums">
        {hasLive ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 px-2 py-0.5 font-semibold text-rose-600 dark:text-rose-400">
            <span className="size-1.5 rounded-full bg-rose-500 animate-pulse" />
            {summary.live_count} vivo
          </span>
        ) : null}
        {hasToday ? (
          <span className="rounded-full bg-teal-600/10 px-2 py-0.5 font-semibold text-teal-700 dark:text-teal-300">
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
          <span className="ml-auto text-[10px] text-muted-foreground">
            {meta.avg_goals.toFixed(1)} G/P
          </span>
        ) : null}
      </div>
    </Link>
  );
}

export function HomePage() {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<HomeTab>("today");
  const [sportFilter, setSportFilter] = useState<SportFilter>("all");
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

  const activePicks = useMemo(() => {
    if (!overviewQuery.data) return [];
    const source =
      activeTab === "tomorrow"
        ? overviewQuery.data.tomorrow_picks
        : overviewQuery.data.top_picks;
    if (sportFilter === "all") return source;
    return source.filter((pick) => pick.sport === sportFilter);
  }, [overviewQuery.data, activeTab, sportFilter]);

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
            Zona horaria: {data.timezone} · Picks curados y agenda activa
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          disabled={isRefreshing}
          onClick={() => void handleForceRefresh()}
        >
          <RefreshCw
            className={cn("size-3.5", isRefreshing && "animate-spin")}
          />
          {isRefreshing ? "Actualizando..." : "Actualizar"}
        </Button>
      </section>

      <section
        aria-label="Indicadores del día"
        className="grid grid-cols-3 gap-2.5 sm:gap-4"
      >
        <div className="rounded-xl border border-border bg-card p-3 sm:p-4">
          <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
            <Activity className="size-3.5 text-teal-600 dark:text-teal-400" />
            <span>Ligas hoy</span>
          </div>
          <p className="mt-1 text-xl font-bold tabular-nums text-foreground sm:text-2xl">
            {data.stats.leagues_playing_today}
          </p>
        </div>

        <div className="rounded-xl border border-border bg-card p-3 sm:p-4">
          <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
            <Radio
              className={cn(
                "size-3.5",
                data.stats.live_now > 0
                  ? "text-rose-500 animate-pulse"
                  : "text-muted-foreground"
              )}
            />
            <span>En vivo</span>
          </div>
          <p className="mt-1 text-xl font-bold tabular-nums text-foreground sm:text-2xl">
            {data.stats.live_now}
          </p>
        </div>

        <div className="rounded-xl border border-border bg-card p-3 sm:p-4">
          <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
            <Sparkles className="size-3.5 text-amber-500" />
            <span>Picks top</span>
          </div>
          <p className="mt-1 text-xl font-bold tabular-nums text-foreground sm:text-2xl">
            {data.stats.curated_picks_count}
          </p>
        </div>
      </section>

      <section aria-label="Picks y parlays curados" className="space-y-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <HorizontalChipBar
            items={tabItems}
            selectedId={activeTab}
            onSelect={(id) => setActiveTab(id as HomeTab)}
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

        {activeTab === "parlays" ? (
          data.recommended_parlays.length > 0 ? (
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {data.recommended_parlays.map((parlay) => (
                <ParlayCard key={parlay.id} parlay={parlay} />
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
          <div className="grid gap-4 md:grid-cols-2">
            {activePicks.map((pick, idx) => (
              <CuratedPickCard
                key={`${pick.sport}-${pick.match_id}-${pick.selection}-${idx}`}
                pick={pick}
              />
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
          {sortedLeagues.map((summary) => (
            <LeagueSummaryTile
              key={`${summary.sport}-${summary.code}`}
              summary={summary}
              meta={leagueMetaMap.get(summary.code)}
            />
          ))}
        </div>
      </section>
    </div>
  );
}

export default HomePage;
