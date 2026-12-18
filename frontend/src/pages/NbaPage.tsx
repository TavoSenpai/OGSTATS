import { useMemo, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  Calendar,
  CheckSquare,
  Flame,
  Radio,
  RefreshCw,
  Square,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { NbaGameCard } from "@/components/nba/NbaGameCard";
import { HorizontalChipBar } from "@/components/shared/HorizontalChipBar";
import type { ChipItem } from "@/components/shared/HorizontalChipBar";
import {
  HeaderReveal,
  StaggerCard,
} from "@/components/shared/MotionPrimitives";
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import { getNbaGames, getTodayIsoInUserTz } from "@/lib/apiClient";
import { addDaysIso } from "@/lib/formatters";
import { cn } from "@/lib/utils";

type StateFilter = "all" | "in" | "pre" | "post";

function getStateOrder(state: string): number {
  if (state === "in") return 0;
  if (state === "pre") return 1;
  return 2;
}

export function NbaPage() {
  const todayIso = useMemo(() => getTodayIsoInUserTz(), []);
  const tomorrowIso = useMemo(() => addDaysIso(todayIso, 1), [todayIso]);
  const [selectedDate, setSelectedDate] = useState<string>(todayIso);
  const [isUpcomingMode, setIsUpcomingMode] = useState<boolean>(false);
  const [includeFinishedToday, setIncludeFinishedToday] =
    useState<boolean>(false);
  const [stateFilter, setStateFilter] = useState<StateFilter>("all");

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
    setStateFilter("all");
  };

  const fromDate = isUpcomingMode ? undefined : selectedDate || todayIso;
  const toDate = isUpcomingMode ? undefined : selectedDate || todayIso;

  const nbaQuery = useQuery({
    queryKey: [
      "nba",
      "games",
      fromDate ?? null,
      toDate ?? null,
      includeFinishedToday,
    ],
    queryFn: ({ signal }) =>
      getNbaGames(
        {
          from_date: fromDate,
          to_date: toDate,
          include_finished_today: includeFinishedToday,
        },
        signal
      ),
    placeholderData: keepPreviousData,
  });

  const games = nbaQuery.data?.games ?? [];

  const filterChips: ChipItem[] = useMemo(() => {
    const liveCount = games.filter((g) => g.state === "in").length;
    const preCount = games.filter((g) => g.state === "pre").length;
    const postCount = games.filter((g) => g.state === "post").length;
    return [
      { id: "all", label: "Todos", badge: games.length },
      { id: "in", label: "En vivo", badge: liveCount },
      { id: "pre", label: "Próximos", badge: preCount },
      { id: "post", label: "Finalizados", badge: postCount },
    ];
  }, [games]);

  const filteredGames = useMemo(() => {
    const base =
      stateFilter === "all"
        ? games
        : games.filter((game) => game.state === stateFilter);
    return [...base].sort(
      (a, b) => getStateOrder(a.state) - getStateOrder(b.state)
    );
  }, [games, stateFilter]);

  return (
    <div className="space-y-6">
      <HeaderReveal>
        <section className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-heading text-xl font-bold tracking-tight text-foreground">
                NBA
              </h1>
              {nbaQuery.data?.live_games_count ? (
                <Badge variant="destructive" className="gap-1 text-[11px]">
                  <Radio className="size-3 animate-pulse" />
                  {nbaQuery.data.live_games_count} en vivo
                </Badge>
              ) : null}
            </div>
            <p className="text-xs text-muted-foreground">
              {nbaQuery.data
                ? `${nbaQuery.data.total_games} juegos · Media liga: ${nbaQuery.data.league_avg_points.toFixed(1)} pts · ${
                    nbaQuery.data.to_date
                      ? nbaQuery.data.to_date
                      : `Desde ${nbaQuery.data.from_date}`
                  }`
                : "Proyecciones Moneyline, Spread, Totales y 1H"}
            </p>
          </div>

          <Button
            variant="outline"
            size="sm"
            disabled={nbaQuery.isFetching}
            onClick={() => void nbaQuery.refetch()}
            className="min-h-11 px-3.5 sm:min-h-9"
          >
            <RefreshCw
              className={cn("size-3.5", nbaQuery.isFetching && "animate-spin")}
            />
            Actualizar
          </Button>
        </section>
      </HeaderReveal>

      <section aria-label="Filtros de jornada NBA" className="space-y-3">
        <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <HorizontalChipBar
              items={dateModeChips}
              selectedId={dateModeValue}
              onSelect={handleSelectDateMode}
              ariaLabel="Modo de fecha NBA"
            />
            <span className="inline-flex min-h-9 items-center rounded-lg border border-border bg-card px-2.5 py-1 font-mono text-[11px] font-medium text-muted-foreground tabular-nums">
              {isUpcomingMode ? "Agenda abierta" : "Día exacto"}
            </span>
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
                    setStateFilter("all");
                  }
                }}
                className="cursor-pointer bg-transparent font-mono text-base font-medium text-foreground outline-none sm:text-xs"
              />
            </label>

            <button
              type="button"
              aria-pressed={includeFinishedToday}
              onClick={() => setIncludeFinishedToday((prev) => !prev)}
              className={cn(
                "inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-lg border px-3 text-xs font-medium transition-colors select-none active:scale-[0.985] sm:min-h-9",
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
        </div>

        <HorizontalChipBar
          items={filterChips}
          selectedId={stateFilter}
          onSelect={(id) => setStateFilter(id as StateFilter)}
          ariaLabel="Filtrar juegos NBA por estado"
        />
      </section>

      {nbaQuery.isPending ? (
        <div className="grid gap-4 md:grid-cols-2">
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
        </div>
      ) : nbaQuery.isError ? (
        <section className="flex flex-col items-center justify-center gap-3 rounded-xl border border-destructive/30 bg-destructive/5 p-6 text-center">
          <AlertCircle className="size-8 text-destructive" />
          <div className="space-y-1">
            <h2 className="font-heading text-base font-semibold text-foreground">
              Error al cargar juegos NBA
            </h2>
            <p className="text-xs text-muted-foreground">
              {nbaQuery.error instanceof Error
                ? nbaQuery.error.message
                : "No se pudo conectar con el servidor."}
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void nbaQuery.refetch()}
          >
            <RefreshCw className="size-3.5" />
            Reintentar
          </Button>
        </section>
      ) : filteredGames.length === 0 ? (
        <HeaderReveal>
          <section className="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-border p-8 text-center">
          <Flame className="size-7 text-muted-foreground" />
          <div className="space-y-1">
            <h2 className="font-heading text-sm font-semibold text-foreground">
              {games.length === 0 && nbaQuery.data.to_date
                ? `No hay juegos NBA programados para ${nbaQuery.data.to_date}`
                : "No hay juegos NBA para este filtro"}
            </h2>
            <p className="text-xs text-muted-foreground">
              {games.length === 0
                ? "Prueba seleccionando otra fecha, consultando Próximos o activando partidos finalizados de hoy."
                : "Cambia el filtro de estado para ver todos los juegos de la fecha."}
            </p>
          </div>
          {games.length === 0 && !isUpcomingMode ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsUpcomingMode(true)}
            >
              Ver próximos juegos
            </Button>
          ) : null}
          </section>
        </HeaderReveal>
      ) : (
        <section
          key={`${fromDate ?? "open"}-${stateFilter}-${includeFinishedToday}`}
          aria-label="Lista de juegos NBA"
          className="grid gap-4 md:grid-cols-2"
        >
          {filteredGames.map((game, idx) => (
            <StaggerCard key={game.id} index={idx}>
              <NbaGameCard game={game} />
            </StaggerCard>
          ))}
        </section>
      )}
    </div>
  );
}

export default NbaPage;
