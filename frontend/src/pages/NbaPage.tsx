import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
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
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import { getNbaGames } from "@/lib/apiClient";
import { cn } from "@/lib/utils";

type StateFilter = "all" | "in" | "pre" | "post";

function getStateOrder(state: string): number {
  if (state === "in") return 0;
  if (state === "pre") return 1;
  return 2;
}

export function NbaPage() {
  const [fromDate, setFromDate] = useState<string>("");
  const [includeFinishedToday, setIncludeFinishedToday] =
    useState<boolean>(false);
  const [stateFilter, setStateFilter] = useState<StateFilter>("all");

  const nbaQuery = useQuery({
    queryKey: ["nba", "games", fromDate || null, includeFinishedToday],
    queryFn: ({ signal }) =>
      getNbaGames(
        {
          from_date: fromDate || undefined,
          include_finished_today: includeFinishedToday,
        },
        signal
      ),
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
    <div className="space-y-5">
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
              ? `${nbaQuery.data.total_games} juegos · Promedio liga: ${nbaQuery.data.league_avg_points.toFixed(1)} pts · Fecha: ${nbaQuery.data.from_date}`
              : "Proyecciones Moneyline, Spread, Totales y Primera Mitad (1H)"}
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          disabled={nbaQuery.isFetching}
          onClick={() => void nbaQuery.refetch()}
        >
          <RefreshCw
            className={cn("size-3.5", nbaQuery.isFetching && "animate-spin")}
          />
          Actualizar
        </Button>
      </section>

      <section aria-label="Filtros de jornada NBA" className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex min-h-8 items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 text-xs text-muted-foreground">
            <Calendar className="size-3.5 shrink-0" />
            <span className="sr-only">Fecha</span>
            <input
              type="date"
              value={fromDate}
              onChange={(e) => setFromDate(e.target.value)}
              className="bg-transparent text-xs font-medium text-foreground outline-none"
            />
          </label>

          {fromDate ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setFromDate("")}
              className="text-xs"
            >
              Hoy
            </Button>
          ) : null}

          <button
            type="button"
            aria-pressed={includeFinishedToday}
            onClick={() => setIncludeFinishedToday((prev) => !prev)}
            className={cn(
              "inline-flex min-h-8 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium transition-colors",
              includeFinishedToday
                ? "border-teal-600/40 bg-teal-600/10 text-teal-700 dark:text-teal-300"
                : "border-border bg-card text-muted-foreground hover:text-foreground"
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
        <section className="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-border p-8 text-center">
          <Flame className="size-7 text-muted-foreground" />
          <div className="space-y-1">
            <h2 className="font-heading text-sm font-semibold text-foreground">
              No hay juegos NBA para este filtro
            </h2>
            <p className="text-xs text-muted-foreground">
              Prueba seleccionando otra fecha o activando partidos finalizados.
            </p>
          </div>
        </section>
      ) : (
        <section
          aria-label="Lista de juegos NBA"
          className="grid gap-4 md:grid-cols-2"
        >
          {filteredGames.map((game) => (
            <NbaGameCard key={game.id} game={game} />
          ))}
        </section>
      )}
    </div>
  );
}

export default NbaPage;
