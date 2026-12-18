import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  Calendar,
  Crosshair,
  RefreshCw,
  Search,
  ShieldCheck,
  Target,
  Users,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { HorizontalChipBar } from "@/components/shared/HorizontalChipBar";
import type { ChipItem } from "@/components/shared/HorizontalChipBar";
import { ResponsiveSheet } from "@/components/shared/ResponsiveSheet";
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import { getLeagues, getPlayerLeaders } from "@/lib/apiClient";
import {
  formatAmericanOdd,
  formatDecimalOdd,
  normalizeMatchup,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { PlayerLeaderItem } from "@/types/api";

const FALLBACK_LEAGUE_CHIPS: ChipItem[] = [
  { id: "PL", label: "Premier League" },
  { id: "CL", label: "Champions" },
  { id: "PD", label: "LaLiga" },
  { id: "SA", label: "Serie A" },
  { id: "BL1", label: "Bundesliga" },
  { id: "MX", label: "Liga MX" },
];

type LeaderMode = "goals" | "sot" | "cards";

function LeaderList({
  items,
  mode,
  onSelect,
}: {
  items: PlayerLeaderItem[];
  mode: LeaderMode;
  onSelect: (player: PlayerLeaderItem) => void;
}) {
  if (items.length === 0) {
    return (
      <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border p-8 text-center">
        <Users className="size-6 text-muted-foreground" />
        <p className="text-sm font-medium text-foreground">
          Sin jugadores disponibles para este criterio
        </p>
      </div>
    );
  }

  return (
    <div className="grid gap-3 md:grid-cols-2">
      {items.map((player, idx) => {
        const primaryPct =
          mode === "goals"
            ? player.goalscoring.anytime_pct
            : mode === "sot"
              ? player.shooting.sot_1plus_pct
              : player.discipline.card_pct;

        const primaryOdd =
          mode === "goals"
            ? player.goalscoring.anytime_fair_odd
            : mode === "sot"
              ? player.shooting.sot_1plus_fair_odd
              : null;

        const subtitle =
          mode === "goals"
            ? `Goles esp. ${player.goalscoring.xg.toFixed(2)} · 1er gol ${player.goalscoring.first_scorer_pct}`
            : mode === "sot"
              ? `Tiros ${player.shooting.expected_shots.toFixed(1)} · A puerta ${player.shooting.expected_sot.toFixed(1)} · 2+ a puerta ${player.shooting.sot_2plus_pct}`
              : `Minutos esp.: ${player.expected_minutes}'`;

        return (
          <button
            key={`${player.match_id}-${player.id}-${mode}`}
            type="button"
            onClick={() => onSelect(player)}
            className="flex min-h-11 items-center justify-between gap-3 rounded-xl border border-border bg-card p-4 text-left transition-colors hover:border-primary/45 hover:bg-muted/30"
          >
            <div className="flex min-w-0 items-start gap-2.5">
              <span className="mt-0.5 inline-flex size-6 shrink-0 items-center justify-center rounded-full bg-muted font-mono text-xs font-bold text-muted-foreground tabular-nums">
                {idx + 1}
              </span>
              <div className="min-w-0 space-y-0.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="truncate font-heading text-sm font-bold text-foreground">
                    {player.name}
                  </span>
                  <Badge variant="secondary" className="text-[11px]">
                    {player.short_team} · {player.position}
                  </Badge>
                  {player.is_active_penalty_taker ? (
                    <Badge
                      variant="outline"
                      className="border-signal-warning-border bg-signal-warning-soft text-[11px] text-signal-warning"
                    >
                      Penales
                    </Badge>
                  ) : null}
                </div>
                <p className="truncate text-xs font-medium text-muted-foreground">
                  {normalizeMatchup(player.matchup)}
                </p>
                <p className="truncate font-mono text-xs text-muted-foreground tabular-nums">
                  {subtitle}
                </p>
              </div>
            </div>

            <div className="shrink-0 text-right font-mono tabular-nums">
              <p className="text-base font-bold text-primary">
                {primaryPct}
              </p>
              {primaryOdd != null ? (
                <p className="text-xs text-muted-foreground">
                  {formatDecimalOdd(primaryOdd)} (
                  {formatAmericanOdd(null, primaryOdd)})
                </p>
              ) : null}
            </div>
          </button>
        );
      })}
    </div>
  );
}

export function PlayersPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const leagueCode = searchParams.get("league") || "PL";

  const [fromDate, setFromDate] = useState<string>("");
  const [includeAbsences, setIncludeAbsences] = useState<boolean>(true);
  const [search, setSearch] = useState<string>("");
  const [selectedPlayer, setSelectedPlayer] = useState<PlayerLeaderItem | null>(
    null
  );

  const leaguesQuery = useQuery({
    queryKey: ["leagues"],
    queryFn: ({ signal }) => getLeagues(signal),
    staleTime: 10 * 60_000,
  });

  const leadersQuery = useQuery({
    queryKey: [
      "players",
      "leaders",
      leagueCode,
      fromDate || null,
      includeAbsences,
    ],
    queryFn: ({ signal }) =>
      getPlayerLeaders(
        {
          league_code: leagueCode,
          include_absences: includeAbsences,
          from_date: fromDate || undefined,
        },
        signal
      ),
  });

  const leagueChips: ChipItem[] = useMemo(() => {
    if (!leaguesQuery.data || leaguesQuery.data.length === 0) {
      return FALLBACK_LEAGUE_CHIPS;
    }
    return leaguesQuery.data.map((l) => ({ id: l.code, label: l.name }));
  }, [leaguesQuery.data]);

  const handleSelectLeague = (code: string) => {
    const next = new URLSearchParams(searchParams);
    next.set("league", code);
    setSearchParams(next, { replace: true });
  };

  const filterPlayers = (list: PlayerLeaderItem[]) => {
    const term = search.trim().toLowerCase();
    if (!term) return list;
    return list.filter(
      (p) =>
        p.name.toLowerCase().includes(term) ||
        p.team.toLowerCase().includes(term) ||
        p.short_team.toLowerCase().includes(term)
    );
  };

  const goalscorers = useMemo(
    () => filterPlayers(leadersQuery.data?.goalscorers ?? []),
    [leadersQuery.data?.goalscorers, search]
  );
  const shotsOnTarget = useMemo(
    () => filterPlayers(leadersQuery.data?.shots_on_target ?? []),
    [leadersQuery.data?.shots_on_target, search]
  );
  const cardCandidates = useMemo(
    () => filterPlayers(leadersQuery.data?.card_candidates ?? []),
    [leadersQuery.data?.card_candidates, search]
  );

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <h1 className="font-heading text-xl font-bold tracking-tight text-foreground">
            Líderes de Jugadores
          </h1>
          <p className="text-xs text-muted-foreground">
            {leadersQuery.data
              ? `${leadersQuery.data.competition.name} · Fecha: ${leadersQuery.data.from_date}`
              : "Top goleadores, tiros a puerta y candidatos a tarjeta"}
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          disabled={leadersQuery.isFetching}
          onClick={() => void leadersQuery.refetch()}
        >
          <RefreshCw
            className={cn(
              "size-3.5",
              leadersQuery.isFetching && "animate-spin"
            )}
          />
          Actualizar
        </Button>
      </section>

      <section aria-label="Filtros de jugadores" className="space-y-3">
        <HorizontalChipBar
          items={leagueChips}
          selectedId={leagueCode}
          onSelect={handleSelectLeague}
          ariaLabel="Seleccionar liga"
        />

        <div className="flex flex-wrap items-center gap-2">
          <label className="relative flex min-h-11 min-w-48 flex-1 items-center rounded-lg border border-border bg-card px-3 sm:max-w-xs md:min-h-9">
            <Search className="mr-2 size-3.5 shrink-0 text-muted-foreground" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Buscar jugador o equipo..."
              className="w-full bg-transparent text-base text-foreground placeholder:text-muted-foreground outline-none md:text-xs"
            />
          </label>

          <label className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-border bg-card px-3 text-xs text-muted-foreground md:min-h-9">
            <Calendar className="size-3.5 shrink-0" />
            <span className="sr-only">Fecha</span>
            <input
              type="date"
              value={fromDate}
              onChange={(e) => setFromDate(e.target.value)}
              className="bg-transparent font-mono text-base font-medium text-foreground outline-none md:text-xs"
            />
          </label>

          <button
            type="button"
            aria-pressed={includeAbsences}
            onClick={() => setIncludeAbsences((prev) => !prev)}
            className={cn(
              "inline-flex min-h-11 items-center gap-1.5 rounded-lg border px-3 text-xs font-medium transition-colors md:min-h-9",
              includeAbsences
                ? "border-foreground/30 bg-foreground/10 text-foreground"
                : "border-border bg-card text-muted-foreground hover:text-foreground"
            )}
          >
            <ShieldCheck className="size-3.5" />
            <span>Bajas</span>
          </button>
        </div>
      </section>

      {leadersQuery.isPending ? (
        <div className="grid gap-3 md:grid-cols-2">
          <SkeletonCard lines={2} showBar={false} />
          <SkeletonCard lines={2} showBar={false} />
          <SkeletonCard lines={2} showBar={false} />
          <SkeletonCard lines={2} showBar={false} />
        </div>
      ) : leadersQuery.isError ? (
        <section className="flex flex-col items-center justify-center gap-3 rounded-xl border border-destructive/30 bg-destructive/5 p-6 text-center">
          <AlertCircle className="size-8 text-destructive" />
          <p className="text-xs text-muted-foreground">
            {leadersQuery.error instanceof Error
              ? leadersQuery.error.message
              : "No se pudieron cargar los líderes de jugadores."}
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void leadersQuery.refetch()}
          >
            <RefreshCw className="size-3.5" />
            Reintentar
          </Button>
        </section>
      ) : (
        <Tabs defaultValue="goals" className="w-full">
          <TabsList className="grid w-full grid-cols-3">
            <TabsTrigger value="goals" className="gap-1">
              <Target className="size-3.5" />
              Goleadores ({goalscorers.length})
            </TabsTrigger>
            <TabsTrigger value="sot" className="gap-1">
              <Crosshair className="size-3.5" />
              Tiros ({shotsOnTarget.length})
            </TabsTrigger>
            <TabsTrigger value="cards" className="gap-1">
              <AlertTriangle className="size-3.5" />
              Tarjetas ({cardCandidates.length})
            </TabsTrigger>
          </TabsList>

          <TabsContent value="goals" className="mt-3">
            <LeaderList
              items={goalscorers}
              mode="goals"
              onSelect={setSelectedPlayer}
            />
          </TabsContent>
          <TabsContent value="sot" className="mt-3">
            <LeaderList
              items={shotsOnTarget}
              mode="sot"
              onSelect={setSelectedPlayer}
            />
          </TabsContent>
          <TabsContent value="cards" className="mt-3">
            <LeaderList
              items={cardCandidates}
              mode="cards"
              onSelect={setSelectedPlayer}
            />
          </TabsContent>
        </Tabs>
      )}

      <ResponsiveSheet
        open={selectedPlayer !== null}
        onOpenChange={(open) => {
          if (!open) setSelectedPlayer(null);
        }}
        title={selectedPlayer?.name ?? "Jugador"}
        description={
          selectedPlayer
            ? `${selectedPlayer.team} (${selectedPlayer.position}) · ${normalizeMatchup(selectedPlayer.matchup)}`
            : undefined
        }
      >
        {selectedPlayer ? (
          <div className="space-y-4 text-xs tabular-nums">
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-lg bg-muted/40 p-2.5">
                <p className="text-[10px] text-muted-foreground">Minutos esp.</p>
                <p className="font-bold text-foreground">
                  {selectedPlayer.expected_minutes}&apos;
                </p>
              </div>
              <div className="rounded-lg bg-muted/40 p-2.5">
                <p className="text-[10px] text-muted-foreground">
                  Cobrador de penales
                </p>
                <p className="font-bold text-foreground">
                  {selectedPlayer.is_active_penalty_taker ? "Sí" : "No"}
                </p>
              </div>
            </div>

            <div className="space-y-1.5 rounded-lg border border-border p-3">
              <h3 className="font-semibold text-foreground">Goleo</h3>
              <div className="grid grid-cols-2 gap-2">
                <p className="text-muted-foreground">
                  Goles esp.:{" "}
                  <strong className="text-foreground">
                    {selectedPlayer.goalscoring.xg.toFixed(2)}
                  </strong>
                </p>
                <p className="text-muted-foreground">
                  Gol cualquier momento:{" "}
                  <strong className="font-mono text-primary">
                    {selectedPlayer.goalscoring.anytime_pct}
                  </strong>
                </p>
                <p className="text-muted-foreground">
                  1er goleador:{" "}
                  <strong className="text-foreground">
                    {selectedPlayer.goalscoring.first_scorer_pct}
                  </strong>
                </p>
                <p className="text-muted-foreground">
                  Doblete (2+):{" "}
                  <strong className="text-foreground">
                    {selectedPlayer.goalscoring.brace_2plus_pct}
                  </strong>
                </p>
              </div>
            </div>

            <div className="space-y-1.5 rounded-lg border border-border p-3">
              <h3 className="font-semibold text-foreground">Disparos</h3>
              <div className="grid grid-cols-2 gap-2">
                <p className="text-muted-foreground">
                  Tiros esp.:{" "}
                  <strong className="text-foreground">
                    {selectedPlayer.shooting.expected_shots.toFixed(2)}
                  </strong>
                </p>
                <p className="text-muted-foreground">
                  A puerta esp.:{" "}
                  <strong className="text-foreground">
                    {selectedPlayer.shooting.expected_sot.toFixed(2)}
                  </strong>
                </p>
                <p className="text-muted-foreground">
                  1+ a puerta:{" "}
                  <strong className="font-mono text-primary">
                    {selectedPlayer.shooting.sot_1plus_pct}
                  </strong>
                </p>
                <p className="text-muted-foreground">
                  2+ a puerta:{" "}
                  <strong className="text-foreground">
                    {selectedPlayer.shooting.sot_2plus_pct}
                  </strong>
                </p>
                <p className="text-muted-foreground">
                  3+ tiros:{" "}
                  <strong className="text-foreground">
                    {selectedPlayer.shooting.shots_3plus_pct}
                  </strong>
                </p>
              </div>
            </div>

            <div className="flex items-center justify-between rounded-lg border border-border p-3">
              <span className="font-semibold text-foreground">
                Probabilidad de tarjeta
              </span>
              <span className="font-mono font-bold text-signal-warning">
                {selectedPlayer.discipline.card_pct}
              </span>
            </div>
          </div>
        ) : null}
      </ResponsiveSheet>
    </div>
  );
}

export default PlayersPage;
