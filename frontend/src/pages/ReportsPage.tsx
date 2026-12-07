import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  Award,
  BarChart3,
  CheckCircle2,
  Clock,
  Flame,
  RefreshCw,
  TrendingUp,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { HorizontalChipBar } from "@/components/shared/HorizontalChipBar";
import type { ChipItem } from "@/components/shared/HorizontalChipBar";
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import { getLeagues, getPicksReport } from "@/lib/apiClient";
import {
  formatDecimalOdd,
  formatMatchup,
  formatProbability,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { ReportAggregateRow } from "@/types/api";

type SportOption = "all" | "football" | "nba";
type DaysOption = "7" | "30" | "90" | "3650";

const SPORT_CHIPS: ChipItem[] = [
  { id: "all", label: "Todos" },
  { id: "football", label: "Fútbol" },
  { id: "nba", label: "NBA" },
];

const DAYS_CHIPS: ChipItem[] = [
  { id: "7", label: "7 días" },
  { id: "30", label: "30 días" },
  { id: "90", label: "90 días" },
  { id: "3650", label: "Histórico" },
];

function toPctNumber(val: number | null | undefined): number {
  if (val == null || !Number.isFinite(val)) return 0;
  const pct = val <= 1 && val >= 0 ? val * 100 : val;
  return Number(pct.toFixed(1));
}

function AggregateSection({ rows }: { rows: ReportAggregateRow[] }) {
  const chartData = useMemo(
    () =>
      rows.map((row) => ({
        name: row.key,
        acierto: toPctNumber(row.hit_rate),
        esperado: toPctNumber(row.avg_probability),
        won: row.won,
        lost: row.lost,
        pending: row.pending,
      })),
    [rows]
  );

  if (rows.length === 0) {
    return (
      <p className="py-6 text-center text-xs text-muted-foreground">
        Sin datos agregados para este segmento.
      </p>
    );
  }

  return (
    <div className="space-y-4">
      <div className="h-56 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={chartData}
            margin={{ top: 8, right: 8, left: -16, bottom: 0 }}
          >
            <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
            <XAxis
              dataKey="name"
              tick={{ fontSize: 11 }}
              interval={0}
              angle={chartData.length > 5 ? -20 : 0}
              textAnchor={chartData.length > 5 ? "end" : "middle"}
              height={chartData.length > 5 ? 48 : 28}
            />
            <YAxis
              domain={[0, 100]}
              tick={{ fontSize: 11 }}
              tickFormatter={(v: number) => `${v}%`}
            />
            <Tooltip
              formatter={(value: unknown, name: unknown) => [
                `${Number(value ?? 0).toFixed(1)}%`,
                name === "acierto" ? "Acierto real" : "Prob. esperada",
              ]}
            />
            <Legend
              wrapperStyle={{ fontSize: "11px" }}
              formatter={(value: string) =>
                value === "acierto" ? "Acierto real %" : "Prob. esperada %"
              }
            />
            <Bar dataKey="acierto" fill="#0d9488" radius={[4, 4, 0, 0]} />
            <Bar dataKey="esperado" fill="#94a3b8" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="overflow-x-auto rounded-lg border border-border">
        <table className="w-full text-left text-xs">
          <thead className="bg-muted/50 text-[11px] text-muted-foreground">
            <tr>
              <th className="px-3 py-2 font-medium">Segmento</th>
              <th className="px-3 py-2 text-right font-medium">G / P</th>
              <th className="px-3 py-2 text-right font-medium">Acierto</th>
              <th className="px-3 py-2 text-right font-medium">Prob. Esp.</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/60 tabular-nums">
            {rows.map((row) => (
              <tr key={row.key}>
                <td className="px-3 py-2 font-medium text-foreground">
                  {row.key}
                </td>
                <td className="px-3 py-2 text-right text-muted-foreground">
                  {row.won}G · {row.lost}P
                  {row.pending > 0 ? ` · ${row.pending}p` : ""}
                </td>
                <td className="px-3 py-2 text-right font-semibold text-teal-700 dark:text-teal-400">
                  {formatProbability(row.hit_rate)}
                </td>
                <td className="px-3 py-2 text-right text-muted-foreground">
                  {formatProbability(row.avg_probability)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ReportsPage() {
  const [sport, setSport] = useState<SportOption>("all");
  const [days, setDays] = useState<DaysOption>("30");
  const [league, setLeague] = useState<string>("");

  const leaguesQuery = useQuery({
    queryKey: ["leagues"],
    queryFn: ({ signal }) => getLeagues(signal),
    staleTime: 10 * 60_000,
  });

  const reportQuery = useQuery({
    queryKey: ["reports", "picks", sport, days, league || null],
    queryFn: ({ signal }) =>
      getPicksReport(
        {
          sport: sport === "all" ? undefined : sport,
          league: sport === "nba" ? undefined : league || undefined,
          days: Number(days),
          auto_settle: true,
        },
        signal
      ),
  });

  const handleSportChange = (next: string) => {
    const casted = next as SportOption;
    setSport(casted);
    if (casted === "nba") {
      setLeague("");
    }
  };

  if (reportQuery.isPending) {
    return (
      <div className="space-y-5">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <SkeletonCard lines={1} showHeader={false} showBar={false} />
          <SkeletonCard lines={1} showHeader={false} showBar={false} />
          <SkeletonCard lines={1} showHeader={false} showBar={false} />
          <SkeletonCard lines={1} showHeader={false} showBar={false} />
        </div>
        <SkeletonCard lines={5} />
        <SkeletonCard lines={4} />
      </div>
    );
  }

  if (reportQuery.isError) {
    return (
      <section className="flex flex-col items-center justify-center gap-3 rounded-xl border border-destructive/30 bg-destructive/5 p-6 text-center">
        <AlertCircle className="size-8 text-destructive" />
        <div className="space-y-1">
          <h1 className="font-heading text-base font-semibold text-foreground">
            No se pudo cargar el reporte de picks
          </h1>
          <p className="text-xs text-muted-foreground">
            {reportQuery.error instanceof Error
              ? reportQuery.error.message
              : "Error de conexión con el servidor."}
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void reportQuery.refetch()}
        >
          <RefreshCw className="size-3.5" />
          Reintentar
        </Button>
      </section>
    );
  }

  const data = reportQuery.data;
  const { summary } = data;
  const netUnitsPositive = summary.net_units >= 0;

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <h1 className="font-heading text-xl font-bold tracking-tight text-foreground">
            Reportes y Auditoría
          </h1>
          <p className="text-xs text-muted-foreground">
            Rendimiento histórico, calibración del modelo y liquidación
            automática de picks
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          disabled={reportQuery.isFetching}
          onClick={() => void reportQuery.refetch()}
        >
          <RefreshCw
            className={cn(
              "size-3.5",
              reportQuery.isFetching && "animate-spin"
            )}
          />
          Actualizar
        </Button>
      </section>

      <section aria-label="Filtros del reporte" className="space-y-2.5">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <HorizontalChipBar
            items={SPORT_CHIPS}
            selectedId={sport}
            onSelect={handleSportChange}
            ariaLabel="Filtrar por deporte"
          />
          <HorizontalChipBar
            items={DAYS_CHIPS}
            selectedId={days}
            onSelect={(id) => setDays(id as DaysOption)}
            ariaLabel="Filtrar por periodo"
          />
        </div>

        {sport !== "nba" && leaguesQuery.data && leaguesQuery.data.length > 0 ? (
          <div className="flex items-center gap-2">
            <label
              htmlFor="report-league-select"
              className="text-xs font-medium text-muted-foreground"
            >
              Liga:
            </label>
            <select
              id="report-league-select"
              value={league}
              onChange={(e) => setLeague(e.target.value)}
              className="h-8 rounded-lg border border-border bg-card px-2.5 text-xs font-medium text-foreground outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="">Todas las ligas</option>
              {leaguesQuery.data.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>
        ) : null}
      </section>

      {data.settlement &&
      (data.settlement.checked > 0 || data.settlement.provider_blocked) ? (
        <section
          aria-label="Estado de liquidación"
          className={cn(
            "flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-xs",
            data.settlement.provider_blocked
              ? "border-amber-500/40 bg-amber-500/10 text-amber-800 dark:text-amber-200"
              : "border-border bg-muted/40 text-muted-foreground"
          )}
        >
          <span className="inline-flex items-center gap-1.5 font-medium">
            {data.settlement.provider_blocked ? (
              <AlertTriangle className="size-4 shrink-0" />
            ) : (
              <CheckCircle2 className="size-4 shrink-0 text-teal-600" />
            )}
            {data.settlement.provider_blocked
              ? "El proveedor limitó temporalmente la liquidación automática."
              : `Auto-liquidación: ${data.settlement.checked} revisados (${data.settlement.won}G · ${data.settlement.lost}P · ${data.settlement.still_pending} pend.)`}
          </span>
        </section>
      ) : null}

      <section
        aria-label="Resumen de métricas"
        className="grid grid-cols-2 gap-3 lg:grid-cols-4"
      >
        <div className="rounded-xl border border-border bg-card p-4">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Award className="size-3.5 text-teal-600" />
            <span>Acierto (Hit Rate)</span>
          </div>
          <p className="mt-1 text-2xl font-bold tabular-nums text-foreground">
            {formatProbability(summary.hit_rate)}
          </p>
          <p className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
            {summary.won}G · {summary.lost}P ({summary.graded} cerrados)
          </p>
        </div>

        <div className="rounded-xl border border-border bg-card p-4">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <TrendingUp className="size-3.5 text-emerald-500" />
            <span>ROI / Unidades</span>
          </div>
          <p
            className={cn(
              "mt-1 text-2xl font-bold tabular-nums",
              netUnitsPositive
                ? "text-emerald-600 dark:text-emerald-400"
                : "text-rose-600 dark:text-rose-400"
            )}
          >
            {summary.roi_pct != null
              ? `${summary.roi_pct >= 0 ? "+" : ""}${summary.roi_pct.toFixed(1)}%`
              : "--"}
          </p>
          <p className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
            {netUnitsPositive ? "+" : ""}
            {summary.net_units.toFixed(2)} u netas
          </p>
        </div>

        <div className="rounded-xl border border-border bg-card p-4">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Flame className="size-3.5 text-amber-500" />
            <span>Racha</span>
          </div>
          <p className="mt-1 text-2xl font-bold tabular-nums text-foreground">
            {summary.streak || "--"}
          </p>
          <p className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
            {summary.matches} partidos auditados
          </p>
        </div>

        <div className="rounded-xl border border-border bg-card p-4">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <BarChart3 className="size-3.5 text-sky-600" />
            <span>Prob. Media</span>
          </div>
          <p className="mt-1 text-2xl font-bold tabular-nums text-foreground">
            {formatProbability(summary.avg_predicted_probability)}
          </p>
          <p className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
            {summary.pending} pendientes · {summary.void} nulos
          </p>
        </div>
      </section>

      <section className="rounded-xl border border-border bg-card p-4">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="font-heading text-sm font-bold text-foreground">
            Tendencia Diaria (Ganados vs Perdidos)
          </h2>
          <span className="text-[11px] text-muted-foreground tabular-nums">
            {data.trend.length} jornadas
          </span>
        </div>

        {data.trend.length > 0 ? (
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.trend}
                margin={{ top: 8, right: 8, left: -18, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend
                  wrapperStyle={{ fontSize: "11px" }}
                  formatter={(value: string) =>
                    value === "won" ? "Ganados" : "Perdidos"
                  }
                />
                <Bar
                  dataKey="won"
                  stackId="a"
                  fill="#10b981"
                  radius={[0, 0, 0, 0]}
                />
                <Bar
                  dataKey="lost"
                  stackId="a"
                  fill="#f43f5e"
                  radius={[4, 4, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="py-8 text-center text-xs text-muted-foreground">
            No hay suficientes jornadas liquidadas para graficar la tendencia.
          </p>
        )}
      </section>

      <section className="rounded-xl border border-border bg-card p-4">
        <h2 className="mb-3 font-heading text-sm font-bold text-foreground">
          Calibración y Desglose
        </h2>
        <Tabs defaultValue="category" className="w-full">
          <TabsList className="grid w-full grid-cols-4">
            <TabsTrigger value="category">Categoría</TabsTrigger>
            <TabsTrigger value="league">Liga</TabsTrigger>
            <TabsTrigger value="confidence">Confianza</TabsTrigger>
            <TabsTrigger value="sport">Deporte</TabsTrigger>
          </TabsList>

          <TabsContent value="category" className="mt-3">
            <AggregateSection rows={data.by_category} />
          </TabsContent>
          <TabsContent value="league" className="mt-3">
            <AggregateSection rows={data.by_league} />
          </TabsContent>
          <TabsContent value="confidence" className="mt-3">
            <AggregateSection rows={data.by_confidence} />
          </TabsContent>
          <TabsContent value="sport" className="mt-3">
            <AggregateSection rows={data.by_sport} />
          </TabsContent>
        </Tabs>
      </section>

      <section className="rounded-xl border border-border bg-card p-4">
        <Tabs defaultValue="matches" className="w-full">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-heading text-sm font-bold text-foreground">
              Detalle de Auditoría
            </h2>
            <TabsList>
              <TabsTrigger value="matches">
                Partidos ({data.matches.length})
              </TabsTrigger>
              <TabsTrigger value="won">
                Ganados ({data.won_picks.length})
              </TabsTrigger>
            </TabsList>
          </div>

          <TabsContent value="matches" className="space-y-3">
            {data.matches.length > 0 ? (
              data.matches.slice(0, 25).map((m) => (
                <article
                  key={`${m.sport}-${m.match_id}-${m.date}`}
                  className="space-y-2 rounded-lg border border-border/80 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate font-semibold text-foreground">
                        {formatMatchup(m.home, m.away)}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {m.league} · {m.date}
                      </p>
                    </div>
                    <Badge variant="secondary" className="tabular-nums">
                      {m.won}G · {m.lost}P
                      {m.pending > 0 ? ` · ${m.pending}p` : ""}
                    </Badge>
                  </div>

                  <ul className="divide-y divide-border/60 rounded-md bg-muted/30 px-2.5">
                    {m.picks.map((pick, idx) => (
                      <li
                        key={`${m.match_id}-${pick.selection}-${idx}`}
                        className="flex items-center justify-between gap-2 py-1.5"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-medium text-foreground">
                            {pick.selection}
                          </p>
                          <p className="truncate text-[11px] text-muted-foreground">
                            {pick.market}
                            {pick.result_note ? ` · ${pick.result_note}` : ""}
                          </p>
                        </div>
                        <div className="flex shrink-0 items-center gap-1.5 tabular-nums">
                          <span className="text-[11px] text-muted-foreground">
                            {pick.probability_pct}
                          </span>
                          {pick.status === "won" ? (
                            <CheckCircle2 className="size-4 text-emerald-500" />
                          ) : pick.status === "lost" ? (
                            <XCircle className="size-4 text-rose-500" />
                          ) : (
                            <Clock className="size-4 text-muted-foreground" />
                          )}
                        </div>
                      </li>
                    ))}
                  </ul>
                </article>
              ))
            ) : (
              <p className="py-6 text-center text-xs text-muted-foreground">
                Sin partidos registrados en este periodo.
              </p>
            )}
          </TabsContent>

          <TabsContent value="won" className="space-y-2">
            {data.won_picks.length > 0 ? (
              <ul className="divide-y divide-border/70 rounded-lg border border-border/70">
                {data.won_picks.map((pick, idx) => (
                  <li
                    key={`${pick.match_id}-${pick.selection}-${idx}`}
                    className="flex items-center justify-between gap-2 px-3 py-2.5 text-xs"
                  >
                    <div className="min-w-0">
                      <p className="truncate font-semibold text-foreground">
                        {pick.selection}
                      </p>
                      <p className="truncate text-[11px] text-muted-foreground">
                        {formatMatchup(pick.home, pick.away)} · {pick.league} ·{" "}
                        {pick.date}
                      </p>
                      {pick.result_note ? (
                        <p className="truncate text-[11px] text-emerald-700 dark:text-emerald-400">
                          {pick.result_note}
                        </p>
                      ) : null}
                    </div>
                    <div className="shrink-0 text-right tabular-nums">
                      <p className="font-bold text-emerald-600 dark:text-emerald-400">
                        {pick.probability_pct}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {formatDecimalOdd(pick.fair_odd)}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="py-6 text-center text-xs text-muted-foreground">
                Aún no hay picks ganados en este periodo.
              </p>
            )}
          </TabsContent>
        </Tabs>
      </section>
    </div>
  );
}

export default ReportsPage;
