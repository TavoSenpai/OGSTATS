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

function AgendaStatus({ summary }: { summary?: OverviewLeagueSummary }) {
  if (!summary) {
    return <span className="font-mono text-xs text-muted-foreground">--</span>;
  }
  if (summary.live_count > 0) {
    return (
      <Badge variant="destructive" className="text-[11px] tabular-nums">
        {summary.live_count} en vivo
      </Badge>
    );
  }
  if (summary.today_count > 0) {
    return (
      <Badge variant="secondary" className="text-[11px] tabular-nums">
        {summary.today_count} hoy
      </Badge>
    );
  }
  if (summary.next_date) {
    return (
      <span className="font-mono text-xs text-muted-foreground tabular-nums">
        {summary.next_date}
      </span>
    );
  }
  return <span className="font-mono text-xs text-muted-foreground">--</span>;
}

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

        <div
          role="group"
          aria-label="Ordenar competiciones por métrica"
          className="flex flex-wrap items-center gap-1.5"
        >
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
              aria-pressed={sortBy === opt.key}
              onClick={() => setSortBy(opt.key)}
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

      {/* Mobile-First Stacked Cards (< 768px) */}
      <section
        aria-label="Competiciones y promedios"
        className="grid gap-3 md:hidden"
      >
        {sortedLeagues.map((league) => {
          const summary = summaryMap.get(league.code);
          return (
            <article
              key={league.code}
              className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4 shadow-2xs"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <Trophy className="size-4 shrink-0 text-primary" />
                  <div className="min-w-0">
                    <h2 className="truncate font-heading text-sm font-bold text-foreground">
                      {league.name}
                    </h2>
                    <p className="truncate text-xs text-muted-foreground">
                      {league.code} · {league.region} · {league.tier_type}
                    </p>
                  </div>
                </div>
                <AgendaStatus summary={summary} />
              </div>

              <div className="grid grid-cols-3 gap-2 rounded-lg bg-surface-callout p-2.5 text-center font-mono text-xs tabular-nums">
                <div>
                  <p className="font-sans text-[11px] text-muted-foreground">
                    Goles/P
                  </p>
                  <p
                    className={cn(
                      "mt-0.5 text-sm font-bold",
                      sortBy === "avg_goals" ? "text-primary" : "text-foreground"
                    )}
                  >
                    {league.avg_goals.toFixed(2)}
                  </p>
                </div>
                <div>
                  <p className="font-sans text-[11px] text-muted-foreground">
                    Córners/P
                  </p>
                  <p
                    className={cn(
                      "mt-0.5 text-sm font-bold",
                      sortBy === "avg_corners"
                        ? "text-primary"
                        : "text-foreground"
                    )}
                  >
                    {league.avg_corners.toFixed(2)}
                  </p>
                </div>
                <div>
                  <p className="font-sans text-[11px] text-muted-foreground">
                    Tarjetas/P
                  </p>
                  <p
                    className={cn(
                      "mt-0.5 text-sm font-bold",
                      sortBy === "avg_cards" ? "text-primary" : "text-foreground"
                    )}
                  >
                    {league.avg_cards.toFixed(2)}
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <Link
                  to={`/football?league=${encodeURIComponent(league.code)}`}
                  className="inline-flex min-h-11 items-center justify-center gap-1.5 rounded-lg border border-border bg-background px-3 text-xs font-medium text-foreground transition-colors hover:bg-muted"
                >
                  <Activity className="size-3.5" />
                  Partidos
                </Link>
                <Link
                  to={`/players?league=${encodeURIComponent(league.code)}`}
                  className="inline-flex min-h-11 items-center justify-center gap-1.5 rounded-lg border border-border bg-background px-3 text-xs font-medium text-foreground transition-colors hover:bg-muted"
                >
                  <Users className="size-3.5" />
                  Props
                  <ChevronRight className="size-3.5" />
                </Link>
              </div>
            </article>
          );
        })}
      </section>

      {/* Desktop Data Table (>= 768px) */}
      <section
        role="region"
        aria-label="Tabla comparativa de competiciones"
        tabIndex={0}
        className="hidden overflow-x-auto rounded-xl border border-border bg-card md:block"
      >
        <table className="w-full text-left text-xs">
          <thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground">
            <tr>
              <th scope="col" className="px-4 py-3 font-semibold">
                Competición
              </th>
              <th scope="col" className="px-3 py-3 text-right font-semibold">
                Goles/P
              </th>
              <th scope="col" className="px-3 py-3 text-right font-semibold">
                Córners/P
              </th>
              <th scope="col" className="px-3 py-3 text-right font-semibold">
                Tarjetas/P
              </th>
              <th scope="col" className="px-3 py-3 text-right font-semibold">
                Agenda
              </th>
              <th scope="col" className="px-4 py-3 text-right font-semibold">
                Accesos
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/60 font-mono tabular-nums">
            {sortedLeagues.map((league) => {
              const summary = summaryMap.get(league.code);
              return (
                <tr key={league.code} className="hover:bg-muted/25">
                  <th scope="row" className="px-4 py-3 font-sans font-normal">
                    <div className="flex items-center gap-2.5">
                      <Trophy className="size-4 shrink-0 text-primary" />
                      <div>
                        <p className="font-semibold text-foreground">
                          {league.name}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {league.code} · {league.region} · {league.tier_type}
                        </p>
                      </div>
                    </div>
                  </th>
                  <td
                    className={cn(
                      "px-3 py-3 text-right font-semibold",
                      sortBy === "avg_goals" ? "text-primary" : "text-foreground"
                    )}
                  >
                    {league.avg_goals.toFixed(2)}
                  </td>
                  <td
                    className={cn(
                      "px-3 py-3 text-right font-semibold",
                      sortBy === "avg_corners"
                        ? "text-primary"
                        : "text-foreground"
                    )}
                  >
                    {league.avg_corners.toFixed(2)}
                  </td>
                  <td
                    className={cn(
                      "px-3 py-3 text-right font-semibold",
                      sortBy === "avg_cards" ? "text-primary" : "text-foreground"
                    )}
                  >
                    {league.avg_cards.toFixed(2)}
                  </td>
                  <td className="px-3 py-3 text-right font-sans">
                    <AgendaStatus summary={summary} />
                  </td>
                  <td className="px-4 py-3 text-right font-sans">
                    <div className="inline-flex items-center gap-1.5">
                      <Link
                        to={`/football?league=${encodeURIComponent(league.code)}`}
                        className="inline-flex min-h-8 items-center gap-1 rounded-md border border-border px-2.5 py-1 text-xs font-medium text-foreground transition-colors hover:bg-muted"
                      >
                        <Activity className="size-3.5" />
                        Partidos
                      </Link>
                      <Link
                        to={`/players?league=${encodeURIComponent(league.code)}`}
                        className="inline-flex min-h-8 items-center gap-1 rounded-md border border-border px-2.5 py-1 text-xs font-medium text-foreground transition-colors hover:bg-muted"
                      >
                        <Users className="size-3.5" />
                        Props
                        <ChevronRight className="size-3.5" />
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
            <Cpu className="size-4 text-primary" />
            <span className="font-medium text-foreground">
              {healthQuery.data.app} v{healthQuery.data.version}
            </span>
            <span>· {healthQuery.data.provider}</span>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {healthQuery.data.engines.map((engine) => (
              <Badge key={engine} variant="outline" className="text-[11px]">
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
