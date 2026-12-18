import { useMemo, useState } from "react";
import { keepPreviousData, useQueries, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  Calendar,
  CheckSquare,
  Radio,
  RefreshCw,
  ShieldCheck,
  SlidersHorizontal,
  Square,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EntityLogo } from "@/components/ui/EntityLogo";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { MatchCard } from "@/components/football/MatchCard";
import { HorizontalChipBar } from "@/components/shared/HorizontalChipBar";
import type { ChipItem } from "@/components/shared/HorizontalChipBar";
import {
  HeaderReveal,
  StaggerCard,
} from "@/components/shared/MotionPrimitives";
import { ResponsiveSheet } from "@/components/shared/ResponsiveSheet";
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import {
  getLeagues,
  getMatchPredictions,
  getTodayIsoInUserTz,
} from "@/lib/apiClient";
import { addDaysIso } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { MatchReport } from "@/types/api";

const FALLBACK_LEAGUES: Array<{ code: string; name: string }> = [
  { code: "PL", name: "Premier League" },
  { code: "CL", name: "UEFA Champions League" },
  { code: "PD", name: "LaLiga" },
  { code: "SA", name: "Serie A" },
  { code: "BL1", name: "Bundesliga" },
  { code: "FL1", name: "Ligue 1" },
  { code: "EL", name: "UEFA Europa League" },
  { code: "ECL", name: "UEFA Conference League" },
  { code: "DED", name: "Eredivisie" },
  { code: "PPL", name: "Primeira Liga" },
  { code: "MX", name: "Liga MX" },
];

function getStatusOrder(state: string): number {
  if (state === "in") return 0;
  if (state === "pre") return 1;
  return 2;
}

export function FootballPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const leagueCode = searchParams.get("league") || "ALL";
  const isAllLeagues = leagueCode === "ALL";

  const todayIso = useMemo(() => getTodayIsoInUserTz(), []);
  const tomorrowIso = useMemo(() => addDaysIso(todayIso, 1), [todayIso]);
  const [selectedDate, setSelectedDate] = useState<string>(todayIso);
  const [isUpcomingMode, setIsUpcomingMode] = useState<boolean>(false);
  const [includeAbsences, setIncludeAbsences] = useState<boolean>(true);
  const [includeFinishedToday, setIncludeFinishedToday] =
    useState<boolean>(false);
  const [filtersOpen, setFiltersOpen] = useState(false);

  const dateModeValue = isUpcomingMode
    ? "upcoming"
    : selectedDate === todayIso
      ? "today"
      : selectedDate === tomorrowIso
        ? "tomorrow"
        : "custom";

  const dateModeChips: ChipItem[] = [
    { id: "today", label: "Hoy" },
    { id: "tomorrow", label: "Mañana" },
    { id: "upcoming", label: "Próximos" },
  ];

  const handleSelectDateMode = (mode: string) => {
    if (mode === "upcoming") {
      setIsUpcomingMode(true);
    } else if (mode === "tomorrow") {
      setSelectedDate(tomorrowIso);
      setIsUpcomingMode(false);
    } else {
      setSelectedDate(todayIso);
      setIsUpcomingMode(false);
    }
  };

  const fromDate = isUpcomingMode ? undefined : selectedDate || todayIso;
  const toDate = isUpcomingMode ? undefined : selectedDate || todayIso;

  const leaguesQuery = useQuery({
    queryKey: ["leagues"],
    queryFn: ({ signal }) => getLeagues(signal),
    staleTime: 10 * 60_000,
  });

  const leagueOptions = useMemo(() => {
    if (!leaguesQuery.data || leaguesQuery.data.length === 0) {
      return FALLBACK_LEAGUES;
    }
    return leaguesQuery.data.map((league) => ({
      code: league.code,
      name: league.name,
    }));
  }, [leaguesQuery.data]);

  const singleQuery = useQuery({
    queryKey: [
      "matches",
      "predictions",
      leagueCode,
      fromDate ?? null,
      toDate ?? null,
      includeAbsences,
      includeFinishedToday,
    ],
    queryFn: ({ signal }) =>
      getMatchPredictions(
        {
          league_code: leagueCode,
          include_absences: includeAbsences,
          from_date: fromDate,
          to_date: toDate,
          include_finished_today: includeFinishedToday,
        },
        signal
      ),
    enabled: !isAllLeagues,
    placeholderData: keepPreviousData,
    refetchInterval: (query) =>
      (query.state.data?.live_matches_count ?? 0) > 0 ? 45_000 : false,
  });

  const allQueries = useQueries({
    queries: isAllLeagues
      ? leagueOptions.map((league) => ({
          queryKey: [
            "matches",
            "predictions",
            league.code,
            fromDate ?? null,
            toDate ?? null,
            includeAbsences,
            includeFinishedToday,
          ],
          queryFn: ({ signal }: { signal: AbortSignal }) =>
            getMatchPredictions(
              {
                league_code: league.code,
                include_absences: includeAbsences,
                from_date: fromDate,
                to_date: toDate,
                include_finished_today: includeFinishedToday,
              },
              signal
            ),
          placeholderData: keepPreviousData,
          refetchInterval: (query: {
            state: { data?: { live_matches_count?: number } };
          }) =>
            (query.state.data?.live_matches_count ?? 0) > 0 ? 45_000 : false,
        }))
      : [],
  });

  const aggregated = useMemo(() => {
    if (!isAllLeagues) {
      const matches = [...(singleQuery.data?.matches ?? [])].sort(
        (a, b) =>
          getStatusOrder(a.status_state) - getStatusOrder(b.status_state) ||
          a.date.localeCompare(b.date)
      );
      return {
        matches,
        liveCount: singleQuery.data?.live_matches_count ?? 0,
        nextAvailableDate: singleQuery.data?.next_available_date ?? null,
        isDemoData: singleQuery.data?.is_demo_data ?? false,
        title: singleQuery.data?.competition.name ?? "Predicciones Fútbol",
        fromLabel: singleQuery.data?.from_date ?? fromDate ?? todayIso,
        toLabel: singleQuery.data?.to_date ?? toDate ?? null,
        isPending: singleQuery.isPending,
        isFetching: singleQuery.isFetching,
        isError: singleQuery.isError,
        error: singleQuery.error,
      };
    }

    const dedup = new Map<number, MatchReport>();
    let liveCount = 0;
    let isDemoData = false;
    let earliestNext: string | null = null;
    let firstSuccessFrom: string | null = null;
    let firstSuccessTo: string | null = null;

    for (const q of allQueries) {
      if (!q.data) continue;
      if (firstSuccessFrom === null) firstSuccessFrom = q.data.from_date;
      if (firstSuccessTo === null) firstSuccessTo = q.data.to_date;
      liveCount += q.data.live_matches_count ?? 0;
      if (q.data.is_demo_data) isDemoData = true;
      if (q.data.next_available_date) {
        if (
          earliestNext === null ||
          q.data.next_available_date < earliestNext
        ) {
          earliestNext = q.data.next_available_date;
        }
      }
      for (const m of q.data.matches) {
        if (!dedup.has(m.id)) {
          dedup.set(m.id, m);
        }
      }
    }

    const matches = Array.from(dedup.values()).sort(
      (a, b) =>
        getStatusOrder(a.status_state) - getStatusOrder(b.status_state) ||
        a.date.localeCompare(b.date)
    );

    const anyData = allQueries.some((q) => q.data !== undefined);
    const isPending = allQueries.length > 0 && !anyData && allQueries.every((q) => q.isPending);
    const isFetching = allQueries.some((q) => q.isFetching);
    const isError = allQueries.length > 0 && allQueries.every((q) => q.isError);
    const firstError = allQueries.find((q) => q.error)?.error ?? null;

    return {
      matches,
      liveCount,
      nextAvailableDate: earliestNext,
      isDemoData,
      title: "Todas las ligas",
      fromLabel: firstSuccessFrom ?? fromDate ?? todayIso,
      toLabel: isUpcomingMode ? null : (firstSuccessTo ?? toDate ?? null),
      isPending,
      isFetching,
      isError,
      error: firstError,
    };
  }, [
    isAllLeagues,
    singleQuery.data,
    singleQuery.isPending,
    singleQuery.isFetching,
    singleQuery.isError,
    singleQuery.error,
    allQueries,
    fromDate,
    toDate,
    todayIso,
    isUpcomingMode,
  ]);

  const handleSelectLeague = (code: string) => {
    const next = new URLSearchParams(searchParams);
    if (code === "ALL") {
      next.delete("league");
    } else {
      next.set("league", code);
    }
    setSearchParams(next, { replace: true });
  };

  const groupedByLeague = useMemo(() => {
    const groups = new Map<
      string,
      {
        leagueCode: string;
        leagueName: string;
        leagueLogo?: string | null;
        matches: MatchReport[];
        hasLive: boolean;
      }
    >();
    for (const m of aggregated.matches) {
      const existing = groups.get(m.league_code);
      if (existing) {
        existing.matches.push(m);
        if (m.status_state === "in") existing.hasLive = true;
        if (!existing.leagueLogo && m.league_logo) existing.leagueLogo = m.league_logo;
      } else {
        groups.set(m.league_code, {
          leagueCode: m.league_code,
          leagueName: m.league_name,
          leagueLogo: m.league_logo,
          matches: [m],
          hasLive: m.status_state === "in",
        });
      }
    }
    return Array.from(groups.values()).sort(
      (a, b) => Number(b.hasLive) - Number(a.hasLive)
    );
  }, [aggregated.matches]);

  const activeFilterCount =
    (leagueCode !== "ALL" ? 1 : 0) +
    (!isUpcomingMode && selectedDate !== todayIso ? 1 : 0) +
    (!includeAbsences ? 1 : 0) +
    (includeFinishedToday ? 1 : 0);

  const handleRefresh = () => {
    if (isAllLeagues) {
      void Promise.all(allQueries.map((q) => q.refetch()));
    } else {
      void singleQuery.refetch();
    }
  };

  return (
    <div className="space-y-6">
      <HeaderReveal>
        <section className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-heading text-xl font-bold tracking-tight text-foreground">
                {aggregated.title}
              </h1>
              {aggregated.liveCount > 0 ? (
                <Badge variant="destructive" className="gap-1 rounded-lg text-[11px]">
                  <Radio className="size-3 animate-pulse motion-reduce:animate-none" />
                  {aggregated.liveCount} en vivo
                </Badge>
              ) : null}
              {aggregated.isDemoData ? (
                <Badge
                  variant="outline"
                  className="border-signal-warning-border bg-signal-warning-soft text-[11px] text-signal-warning"
                >
                  Datos demo
                </Badge>
              ) : null}
            </div>
            <p className="text-xs text-muted-foreground">
              {!aggregated.isPending
                ? `${aggregated.matches.length} partidos · ${
                    aggregated.toLabel
                      ? aggregated.toLabel
                      : `Desde ${aggregated.fromLabel}`
                  }`
                : "Partidos y probabilidades"}
            </p>
          </div>

          <Button
            variant="outline"
            size="sm"
            disabled={aggregated.isFetching}
            onClick={handleRefresh}
            className="min-h-11 px-3.5 sm:min-h-9"
          >
            <RefreshCw
              className={cn("size-3.5", aggregated.isFetching && "animate-spin")}
            />
            Actualizar
          </Button>
        </section>
      </HeaderReveal>

      <section aria-label="Filtros de competición y fecha" className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <HorizontalChipBar
              items={dateModeChips}
              selectedId={dateModeValue}
              onSelect={handleSelectDateMode}
              ariaLabel="Modo de fecha"
            />
            <span className="inline-flex min-h-9 items-center rounded-lg border border-border bg-card px-2.5 py-1 font-mono text-[11px] font-medium text-muted-foreground tabular-nums">
              {isUpcomingMode ? "Agenda abierta" : "Día exacto"}
            </span>
          </div>

          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setFiltersOpen(true)}
            className="min-h-11 gap-1.5 rounded-lg px-3 text-xs md:min-h-9"
          >
            <SlidersHorizontal className="size-3.5" />
            <span>Filtros</span>
            {activeFilterCount > 0 ? (
              <span className="rounded-md bg-foreground/15 px-1.5 py-0.5 font-mono text-[11px] leading-none font-semibold text-foreground tabular-nums">
                {activeFilterCount}
              </span>
            ) : null}
          </Button>
        </div>

        <ResponsiveSheet
          open={filtersOpen}
          onOpenChange={setFiltersOpen}
          title="Filtros de fútbol"
          description="Selecciona liga, fecha exacta, impacto de bajas o partidos finalizados."
          className="sm:max-w-md"
        >
          <div className="space-y-4">
            <div className="space-y-1.5">
              <label
                id="football-league-label"
                htmlFor="football-league-select"
                className="text-xs font-medium text-muted-foreground"
              >
                Liga
              </label>
              <Select
                value={leagueCode}
                onValueChange={(val) => {
                  if (val) handleSelectLeague(val);
                }}
              >
                <SelectTrigger
                  id="football-league-select"
                  aria-labelledby="football-league-label"
                  className="w-full"
                >
                  <SelectValue>
                    {leagueCode === "ALL"
                      ? "Todas las ligas"
                      : (leagueOptions.find((l) => l.code === leagueCode)?.name ??
                        leagueCode)}
                  </SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="ALL">Todas las ligas</SelectItem>
                  {leagueOptions.map((item) => (
                    <SelectItem key={item.code} value={item.code}>
                      {item.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <span className="text-xs font-medium text-muted-foreground">
                Fecha exacta
              </span>
              <label className="flex min-h-11 w-full cursor-pointer items-center gap-2 rounded-lg border border-border bg-card px-3 text-xs text-muted-foreground transition-colors hover:border-foreground/20 hover:bg-secondary/60">
                <Calendar className="size-3.5 shrink-0" />
                <input
                  type="date"
                  value={isUpcomingMode ? "" : selectedDate}
                  onChange={(e) => {
                    const nextDate = e.target.value;
                    if (nextDate) {
                      setSelectedDate(nextDate);
                      setIsUpcomingMode(false);
                    }
                  }}
                  className="w-full cursor-pointer bg-transparent font-mono text-sm font-medium text-foreground outline-none"
                />
              </label>
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                aria-pressed={includeAbsences}
                onClick={() => setIncludeAbsences((prev) => !prev)}
                className={cn(
                  "inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-lg border px-3 text-xs font-medium transition-colors select-none active:scale-[0.985]",
                  includeAbsences
                    ? "border-foreground/30 bg-foreground/10 text-foreground"
                    : "border-border bg-card text-muted-foreground hover:border-foreground/20 hover:bg-secondary/60 hover:text-foreground"
                )}
              >
                <ShieldCheck className="size-3.5" />
                <span>Bajas</span>
              </button>

              <button
                type="button"
                aria-pressed={includeFinishedToday}
                onClick={() => setIncludeFinishedToday((prev) => !prev)}
                className={cn(
                  "inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-lg border px-3 text-xs font-medium transition-colors select-none active:scale-[0.985]",
                  includeFinishedToday
                    ? "border-foreground/30 bg-foreground/10 text-foreground"
                    : "border-border bg-card text-muted-foreground hover:border-foreground/20 hover:bg-secondary/60 hover:text-foreground"
                )}
              >
                {includeFinishedToday ? (
                  <CheckSquare className="size-3.5" />
                ) : (
                  <Square className="size-3.5" />
                )}
                <span>Finalizados hoy</span>
              </button>
            </div>

            <div className="flex items-center justify-between gap-2 pt-2">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => {
                  handleSelectLeague("ALL");
                  setSelectedDate(todayIso);
                  setIsUpcomingMode(false);
                  setIncludeAbsences(true);
                  setIncludeFinishedToday(false);
                }}
              >
                Restablecer
              </Button>
              <Button
                type="button"
                size="sm"
                onClick={() => setFiltersOpen(false)}
              >
                Aplicar
              </Button>
            </div>
          </div>
        </ResponsiveSheet>
      </section>

      {aggregated.isPending ? (
        <div className="grid gap-4 md:grid-cols-2">
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
        </div>
      ) : aggregated.isError ? (
        <section className="flex flex-col items-center justify-center gap-3 rounded-xl border border-destructive/30 bg-destructive/5 p-6 text-center">
          <AlertCircle className="size-8 text-destructive" />
          <div className="space-y-1">
            <h2 className="font-heading text-base font-semibold text-foreground">
              Error al cargar predicciones
            </h2>
            <p className="text-xs text-muted-foreground">
              {aggregated.error instanceof Error
                ? aggregated.error.message
                : "No se pudo conectar con el servidor."}
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={handleRefresh}>
            <RefreshCw className="size-3.5" />
            Reintentar
          </Button>
        </section>
      ) : aggregated.matches.length === 0 ? (
        <HeaderReveal>
          <section className="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-border p-8 text-center">
          <Calendar className="size-7 text-muted-foreground" />
          <div className="space-y-1">
            <h2 className="font-heading text-sm font-semibold text-foreground">
              {aggregated.toLabel
                ? `No hay partidos programados para ${aggregated.toLabel}`
                : "No hay partidos próximos programados"}
            </h2>
            <p className="text-xs text-muted-foreground">
              {aggregated.nextAvailableDate
                ? `Próxima jornada disponible: ${aggregated.nextAvailableDate}`
                : "Prueba seleccionando otra fecha, consultando Próximos o activando partidos finalizados de hoy."}
            </p>
          </div>
          {aggregated.nextAvailableDate ? (
            <Button
              size="sm"
              onClick={() => {
                setSelectedDate(aggregated.nextAvailableDate ?? todayIso);
                setIsUpcomingMode(false);
              }}
            >
              Ir a {aggregated.nextAvailableDate}
            </Button>
          ) : !isUpcomingMode ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsUpcomingMode(true)}
            >
              Ver próximos partidos
            </Button>
          ) : null}
          </section>
        </HeaderReveal>
      ) : isAllLeagues ? (
        <section
          key={`${leagueCode}-${fromDate ?? "open"}-${includeAbsences}-${includeFinishedToday}`}
          aria-label="Lista de partidos por liga"
          className="space-y-6"
        >
          {groupedByLeague.map((group) => (
            <div key={group.leagueCode} className="space-y-3">
              <div className="sticky top-0 z-10 flex items-center justify-between gap-2 rounded-lg border border-border/80 bg-background/95 px-3 py-2 backdrop-blur-sm md:top-14">
                <div className="flex min-w-0 items-center gap-2">
                  <EntityLogo
                    src={group.leagueLogo}
                    name={group.leagueName}
                    kind="league"
                    size={16}
                  />
                  <h2 className="truncate font-heading text-xs font-bold uppercase tracking-wide text-foreground">
                    {group.leagueName}
                  </h2>
                </div>
                <span className="shrink-0 font-mono text-[11px] text-muted-foreground tabular-nums">
                  {group.matches.length} {group.matches.length === 1 ? "partido" : "partidos"}
                </span>
              </div>
              <div className="grid gap-4 md:grid-cols-2">
                {group.matches.map((match, idx) => (
                  <StaggerCard key={match.id} index={idx}>
                    <MatchCard match={match} showLeagueBadge={false} />
                  </StaggerCard>
                ))}
              </div>
            </div>
          ))}
        </section>
      ) : (
        <section
          key={`${leagueCode}-${fromDate ?? "open"}-${includeAbsences}-${includeFinishedToday}`}
          aria-label="Lista de partidos"
          className="grid gap-4 md:grid-cols-2"
        >
          {aggregated.matches.map((match, idx) => (
            <StaggerCard key={match.id} index={idx}>
              <MatchCard match={match} showLeagueBadge={false} />
            </StaggerCard>
          ))}
        </section>
      )}
    </div>
  );
}

export default FootballPage;
