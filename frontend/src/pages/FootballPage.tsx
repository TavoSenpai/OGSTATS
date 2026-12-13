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
  Square,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
                <Badge variant="destructive" className="gap-1 text-[11px]">
                  <Radio className="size-3 animate-pulse" />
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

      <section aria-label="Filtros de competición y fecha" className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <span
            id="football-league-label"
            className="text-xs font-medium text-muted-foreground"
          >
            Liga:
          </span>
          <div className="w-full max-w-[260px] sm:w-64">
            <Select
              value={leagueCode}
              onValueChange={(val) => {
                if (val) handleSelectLeague(val);
              }}
            >
              <SelectTrigger
                id="football-league-select"
                aria-labelledby="football-league-label"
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
        </div>

        <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <HorizontalChipBar
              items={dateModeChips}
              selectedId={dateModeValue}
              onSelect={handleSelectDateMode}
              ariaLabel="Modo de fecha"
            />
            <Badge
              variant="outline"
              className="min-h-7 font-mono text-[11px] tabular-nums"
            >
              {isUpcomingMode ? "Agenda abierta" : "Día exacto"}
            </Badge>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-card px-3 text-xs text-muted-foreground transition-colors hover:border-foreground/20 hover:bg-secondary/60 sm:min-h-9">
              <Calendar className="size-3.5 shrink-0" />
              <span className="sr-only">Fecha exacta</span>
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
                className="cursor-pointer bg-transparent font-mono text-base font-medium text-foreground outline-none sm:text-xs"
              />
            </label>

            <button
              type="button"
              aria-pressed={includeAbsences}
              onClick={() => setIncludeAbsences((prev) => !prev)}
              className={cn(
                "inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-lg border px-3 text-xs font-medium transition-colors select-none active:scale-[0.985] sm:min-h-9",
                includeAbsences
                  ? "border-primary/65 bg-primary/14 text-primary"
                  : "border-border bg-card text-muted-foreground hover:border-foreground/20 hover:bg-secondary/60 hover:text-foreground"
              )}
            >
              <ShieldCheck className="size-3.5" />
              <span>Bajas WAR</span>
            </button>

            <button
              type="button"
              aria-pressed={includeFinishedToday}
              onClick={() => setIncludeFinishedToday((prev) => !prev)}
              className={cn(
                "inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-lg border px-3 text-xs font-medium transition-colors select-none active:scale-[0.985] sm:min-h-9",
                includeFinishedToday
                  ? "border-primary/65 bg-primary/14 text-primary"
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
        </div>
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
      ) : (
        <section
          key={`${leagueCode}-${fromDate ?? "open"}-${includeAbsences}-${includeFinishedToday}`}
          aria-label="Lista de partidos"
          className="grid gap-4 md:grid-cols-2"
        >
          {aggregated.matches.map((match, idx) => (
            <StaggerCard key={match.id} index={idx}>
              <MatchCard match={match} showLeagueBadge={isAllLeagues} />
            </StaggerCard>
          ))}
        </section>
      )}
    </div>
  );
}

export default FootballPage;
