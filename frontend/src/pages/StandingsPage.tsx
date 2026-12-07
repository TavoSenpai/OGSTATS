import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertCircle,
  ArrowUpDown,
  ChevronRight,
  Cpu,
  RefreshCw,
  Trophy,
  Users,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { HorizontalChipBar } from "@/components/shared/HorizontalChipBar";
import type { ChipItem } from "@/components/shared/HorizontalChipBar";
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import { getHealth, getLeagues, getWelcomeOverview } from "@/lib/apiClient";
import { cn } from "@/lib/utils";
import type { OverviewLeagueSummary } from "@/types/api";

type SortKey = "avg_goals" | "avg_corners" | "avg_cards";

export function StandingsPage() {
  const [regionFilter, setRegionFilter] = useState<string>("all");
  const [sortBy, setSortBy] = useState<SortKey>("avg_goals");

  const leaguesQuery = useQuery({
    queryKey: ["leagues"],
    queryFn: ({ signal }) => getLeagues(signal),
    staleTime: 10 * 60_000,
  });

  const overviewQuery = useQuery({
    queryKey: ["overview", "welcome"],
    queryFn: ({ signal }) => getWelcomeOverview({ refresh: false }, signal),
  });

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => getHealth(signal),
    staleTime: 5 * 60_000,
  });

  const summaryMap = useMemo(() => {
    const map = new Map<string, OverviewLeagueSummary>();
    for (const item of overviewQuery.data?.leagues ?? []) {
      map.set(item.code, item);
    }
    return map;
  }, [overviewQuery.data?.leagues]);

  const regionChips: ChipItem[] = useMemo(() => {
    const regions = new Set<string>();
    for (const item of leaguesQuery.data ?? []) {
      regions.add(item.region);
    }
    return [
      { id: "all", label: "Todas", badge: leaguesQuery.data?.length ?? 0 },
      ...Array.from(regions).map((region) => ({ id: region, label: region })),
    ];
  }, [leaguesQuery.data]);

  const sortedLeagues = useMemo(() => {
    const base = leaguesQuery.data ?? [];
    const filtered =
      regionFilter === "all"
        ? base
        : base.filter((l) => l.region === regionFilter);
    return [...filtered].sort((a, b) => b[sortBy] - a[sortBy]);
  }, [leaguesQuery.data, regionFilter, sortBy]);

  if (leaguesQuery.isPending) {
    return (
      <div className="space-y-4">
        <SkeletonCard lines={4} />
        <SkeletonCard lines={4} />
      </div>
    );
  }

  if (leaguesQuery.isError) {
    return (
      <section className="flex flex-col items-center justify-center gap-3 rounded-xl border border-destructive/30 bg-destructive/5 p-6 text-center">
        <AlertCircle className="size-8 text-destructive" />
        <p className="text-xs text-muted-foreground">
          {leaguesQuery.error instanceof Error
            ? leaguesQuery.error.message
            : "No se pudieron cargar las ligas."}
        </p>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void leaguesQuery.refetch()}
        >
          <RefreshCw className="size-3.5" />
          Reintentar
        </Button>
      </section>
    );
  }

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <h1 className="font-heading text-xl font-bold tracking-tight text-foreground">
            Tablas y Promedios de Ligas
          </h1>
          <p className="text-xs text-muted-foreground">
            Referencia estadística de goles, córners y tarjetas por competición
          </p>
        </div>

        <div className="flex items-center gap-1.5">
          {(
            [
              { key: "avg_goals", label: "Goles" },
              { key: "avg_corners", label: "Córners" },
              { key: "avg_cards", label: "Tarjetas" },
            ] as const
          ).map((opt) => (
            <Button
              key={opt.key}
              variant={sortBy === opt.key ? "default" : "outline"}
              size="xs"
              onClick={() => setSortBy(opt.key)}
              className={cn(
                sortBy === opt.key && "bg-teal-700 text-white hover:bg-teal-800"
              )}
            >
              <ArrowUpDown className="size-3" />
              {opt.label}
            </Button>
          ))}
        </div>
      </section>

      <HorizontalChipBar
        items={regionChips}
        selectedId={regionFilter}
        onSelect={setRegionFilter}
        ariaLabel="Filtrar ligas por región"
      />

      <section className="overflow-x-auto rounded-xl border border-border bg-card">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-border bg-muted/40 text-[11px] text-muted-foreground">
            <tr>
              <th className="px-3.5 py-2.5 font-semibold">Competición</th>
              <th className="px-3 py-2.5 text-right font-semibold">Goles/P</th>
              <th className="px-3 py-2.5 text-right font-semibold">Córners/P</th>
              <th className="px-3 py-2.5 text-right font-semibold">Tarjetas/P</th>
              <th className="px-3 py-2.5 text-right font-semibold">Agenda</th>
              <th className="px-3.5 py-2.5 text-right font-semibold">Accesos</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/60 tabular-nums">
            {sortedLeagues.map((league) => {
              const summary = summaryMap.get(league.code);
              return (
                <tr key={league.code} className="hover:bg-muted/25">
                  <td className="px-3.5 py-3">
                    <div className="flex items-center gap-2">
                      <Trophy className="size-3.5 shrink-0 text-teal-600" />
                      <div>
                        <p className="font-semibold text-foreground">
                          {league.name}
                        </p>
                        <p className="text-[11px] text-muted-foreground">
                          {league.code} · {league.region} · {league.tier_type}
                        </p>
                      </div>
                    </div>
                  </td>
                  <td
                    className={cn(
                      "px-3 py-3 text-right font-semibold",
                      sortBy === "avg_goals" &&
                        "text-teal-700 dark:text-teal-400"
                    )}
                  >
                    {league.avg_goals.toFixed(2)}
                  </td>
                  <td
                    className={cn(
                      "px-3 py-3 text-right font-semibold",
                      sortBy === "avg_corners" &&
                        "text-teal-700 dark:text-teal-400"
                    )}
                  >
                    {league.avg_corners.toFixed(2)}
                  </td>
                  <td
                    className={cn(
                      "px-3 py-3 text-right font-semibold",
                      sortBy === "avg_cards" &&
                        "text-teal-700 dark:text-teal-400"
                    )}
                  >
                    {league.avg_cards.toFixed(2)}
                  </td>
                  <td className="px-3 py-3 text-right">
                    {summary ? (
                      summary.live_count > 0 ? (
                        <Badge variant="destructive" className="text-[10px]">
                          {summary.live_count} en vivo
                        </Badge>
                      ) : summary.today_count > 0 ? (
                        <Badge variant="secondary" className="text-[10px]">
                          {summary.today_count} hoy
                        </Badge>
                      ) : summary.next_date ? (
                        <span className="text-[11px] text-muted-foreground">
                          {summary.next_date}
                        </span>
                      ) : (
                        <span className="text-[11px] text-muted-foreground">
                          --
                        </span>
                      )
                    ) : (
                      <span className="text-[11px] text-muted-foreground">
                        --
                      </span>
                    )}
                  </td>
                  <td className="px-3.5 py-3 text-right">
                    <div className="inline-flex items-center gap-1.5">
                      <Link
                        to={`/football?league=${encodeURIComponent(league.code)}`}
                        className="inline-flex items-center gap-0.5 rounded-md border border-border px-2 py-1 text-[11px] font-medium text-foreground transition-colors hover:bg-muted"
                      >
                        <Activity className="size-3" />
                        Partidos
                      </Link>
                      <Link
                        to={`/players?league=${encodeURIComponent(league.code)}`}
                        className="inline-flex items-center gap-0.5 rounded-md border border-border px-2 py-1 text-[11px] font-medium text-foreground transition-colors hover:bg-muted"
                      >
                        <Users className="size-3" />
                        Props
                        <ChevronRight className="size-3" />
                      </Link>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      {healthQuery.data ? (
        <section className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-muted/30 px-4 py-3 text-xs text-muted-foreground">
          <div className="flex items-center gap-2">
            <Cpu className="size-4 text-teal-600" />
            <span className="font-medium text-foreground">
              {healthQuery.data.app} v{healthQuery.data.version}
            </span>
            <span>· {healthQuery.data.provider}</span>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {healthQuery.data.engines.map((engine) => (
              <Badge key={engine} variant="outline" className="text-[10px]">
                {engine}
              </Badge>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}

export default StandingsPage;
