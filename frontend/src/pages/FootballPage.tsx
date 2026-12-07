import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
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
import { MatchCard } from "@/components/football/MatchCard";
import { HorizontalChipBar } from "@/components/shared/HorizontalChipBar";
import type { ChipItem } from "@/components/shared/HorizontalChipBar";
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import { getLeagues, getMatchPredictions } from "@/lib/apiClient";
import { cn } from "@/lib/utils";

const FALLBACK_LEAGUE_CHIPS: ChipItem[] = [
  { id: "PL", label: "Premier League" },
  { id: "CL", label: "Champions" },
  { id: "PD", label: "LaLiga" },
  { id: "SA", label: "Serie A" },
  { id: "BL1", label: "Bundesliga" },
  { id: "MX", label: "Liga MX" },
];

function getStatusOrder(state: string): number {
  if (state === "in") return 0;
  if (state === "pre") return 1;
  return 2;
}

export function FootballPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const leagueCode = searchParams.get("league") || "PL";

  const [fromDate, setFromDate] = useState<string>("");
  const [includeAbsences, setIncludeAbsences] = useState<boolean>(true);
  const [includeFinishedToday, setIncludeFinishedToday] =
    useState<boolean>(false);

  const leaguesQuery = useQuery({
    queryKey: ["leagues"],
    queryFn: ({ signal }) => getLeagues(signal),
    staleTime: 10 * 60_000,
  });

  const predictionsQuery = useQuery({
    queryKey: [
      "matches",
      "predictions",
      leagueCode,
      fromDate || null,
      includeAbsences,
      includeFinishedToday,
    ],
    queryFn: ({ signal }) =>
      getMatchPredictions(
        {
          league_code: leagueCode,
          include_absences: includeAbsences,
          from_date: fromDate || undefined,
          include_finished_today: includeFinishedToday,
        },
        signal
      ),
  });

  const leagueChips: ChipItem[] = useMemo(() => {
    if (!leaguesQuery.data || leaguesQuery.data.length === 0) {
      return FALLBACK_LEAGUE_CHIPS;
    }
    return leaguesQuery.data.map((league) => ({
      id: league.code,
      label: league.name,
    }));
  }, [leaguesQuery.data]);

  const sortedMatches = useMemo(() => {
    const matches = predictionsQuery.data?.matches ?? [];
    return [...matches].sort(
      (a, b) => getStatusOrder(a.status_state) - getStatusOrder(b.status_state)
    );
  }, [predictionsQuery.data?.matches]);

  const handleSelectLeague = (code: string) => {
    const next = new URLSearchParams(searchParams);
    next.set("league", code);
    setSearchParams(next, { replace: true });
    setFromDate("");
  };

  return (
    <div className="space-y-5">
      <section className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="font-heading text-xl font-bold tracking-tight text-foreground">
              {predictionsQuery.data?.competition.name ?? "Predicciones Fútbol"}
            </h1>
            {predictionsQuery.data?.live_matches_count ? (
              <Badge variant="destructive" className="gap-1 text-[11px]">
                <Radio className="size-3 animate-pulse" />
                {predictionsQuery.data.live_matches_count} en vivo
              </Badge>
            ) : null}
            {predictionsQuery.data?.is_demo_data ? (
              <Badge variant="outline" className="text-[11px] text-amber-600">
                Datos demo
              </Badge>
            ) : null}
          </div>
          <p className="text-xs text-muted-foreground">
            {predictionsQuery.data
              ? `${predictionsQuery.data.total_matches} partidos · Fecha: ${predictionsQuery.data.from_date} · Fuente: ${predictionsQuery.data.provider_source}`
              : "Modelos Poisson-Dixon-Coles, ELO, H2H, WAR y props de jugadores"}
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          disabled={predictionsQuery.isFetching}
          onClick={() => void predictionsQuery.refetch()}
        >
          <RefreshCw
            className={cn(
              "size-3.5",
              predictionsQuery.isFetching && "animate-spin"
            )}
          />
          Actualizar
        </Button>
      </section>

      <section aria-label="Filtros de competición y fecha" className="space-y-3">
        <HorizontalChipBar
          items={leagueChips}
          selectedId={leagueCode}
          onSelect={handleSelectLeague}
          ariaLabel="Seleccionar liga de fútbol"
        />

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
            aria-pressed={includeAbsences}
            onClick={() => setIncludeAbsences((prev) => !prev)}
            className={cn(
              "inline-flex min-h-8 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium transition-colors",
              includeAbsences
                ? "border-teal-600/40 bg-teal-600/10 text-teal-700 dark:text-teal-300"
                : "border-border bg-card text-muted-foreground hover:text-foreground"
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
      </section>

      {predictionsQuery.isPending ? (
        <div className="grid gap-4 md:grid-cols-2">
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
        </div>
      ) : predictionsQuery.isError ? (
        <section className="flex flex-col items-center justify-center gap-3 rounded-xl border border-destructive/30 bg-destructive/5 p-6 text-center">
          <AlertCircle className="size-8 text-destructive" />
          <div className="space-y-1">
            <h2 className="font-heading text-base font-semibold text-foreground">
              Error al cargar predicciones
            </h2>
            <p className="text-xs text-muted-foreground">
              {predictionsQuery.error instanceof Error
                ? predictionsQuery.error.message
                : "No se pudo conectar con el servidor."}
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void predictionsQuery.refetch()}
          >
            <RefreshCw className="size-3.5" />
            Reintentar
          </Button>
        </section>
      ) : sortedMatches.length === 0 ? (
        <section className="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-border p-8 text-center">
          <Calendar className="size-7 text-muted-foreground" />
          <div className="space-y-1">
            <h2 className="font-heading text-sm font-semibold text-foreground">
              No hay partidos programados para esta fecha
            </h2>
            <p className="text-xs text-muted-foreground">
              {predictionsQuery.data.next_available_date
                ? `Próxima jornada disponible: ${predictionsQuery.data.next_available_date}`
                : "Prueba seleccionando otra fecha o activando partidos finalizados."}
            </p>
          </div>
          {predictionsQuery.data.next_available_date ? (
            <Button
              size="sm"
              onClick={() =>
                setFromDate(predictionsQuery.data.next_available_date ?? "")
              }
            >
              Ir a {predictionsQuery.data.next_available_date}
            </Button>
          ) : null}
        </section>
      ) : (
        <section
          aria-label="Lista de partidos"
          className="grid gap-4 md:grid-cols-2"
        >
          {sortedMatches.map((match) => (
            <MatchCard key={match.id} match={match} />
          ))}
        </section>
      )}
    </div>
  );
}

export default FootballPage;
