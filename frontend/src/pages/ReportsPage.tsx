import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  AlertCircle,
  AlertTriangle,
  Award,
  BarChart3,
  CheckCircle2,
  Clock,
  RefreshCw,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { TermHelpBadge } from "@/components/ui/TermHelpBadge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { HorizontalChipBar } from "@/components/shared/HorizontalChipBar";
import type { ChipItem } from "@/components/shared/HorizontalChipBar";
import {
  HeaderReveal,
  StaggerCard,
  StaggerGrid,
} from "@/components/shared/MotionPrimitives";
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import { UserTrackerSection } from "@/components/reports/UserTrackerSection";
import { getLeagues, getPicksReport } from "@/lib/apiClient";
import {
  formatDecimalOdd,
  formatIsoDateTime,
  formatMatchup,
  formatProbability,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { ReportAggregateRow } from "@/types/api";

type SportOption = "all" | "football" | "nba";
type DaysOption = "7" | "30" | "90" | "3650";
type ReportView = "summary" | "tracker";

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

function formatShortChartDate(val: unknown): string {
  const s = String(val ?? "");
  return s.length >= 10 && s[4] === "-" ? s.slice(5, 10) : s;
}

interface TooltipPayloadEntry {
  dataKey?: string | number;
  value?: number | string;
  payload?: Record<string, unknown>;
}

interface RaycastTooltipProps {
  active?: boolean;
  payload?: TooltipPayloadEntry[];
  label?: string | number;
  mode: "trend" | "aggregate";
}

function RaycastChartTooltip({
  active,
  payload,
  label,
  mode,
}: RaycastTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  const row = payload[0]?.payload ?? {};

  if (mode === "trend") {
    const won = Number(row.won ?? 0);
    const lost = Number(row.lost ?? 0);
    const total = won + lost;
    const wonPct = total > 0 ? ((won / total) * 100).toFixed(1) : "0.0";
    const lostPct = total > 0 ? ((lost / total) * 100).toFixed(1) : "0.0";

    return (
      <div className="rounded-xl border border-tooltip-border bg-tooltip-bg px-3.5 py-2.5 text-xs text-tooltip-fg shadow-xl backdrop-blur-md">
        <p className="mb-1.5 font-mono text-xs font-semibold text-tooltip-fg tabular-nums">
          {String(label ?? "")}
        </p>
        <div className="space-y-1 font-mono text-xs tabular-nums">
          <div className="flex items-center justify-between gap-4">
            <span className="inline-flex items-center gap-1.5 font-sans text-tooltip-muted">
              <span className="size-2 rounded-full bg-signal-positive" />
              Aciertos:
            </span>
            <span className="font-semibold text-signal-positive">
              {won} ({wonPct}%)
            </span>
          </div>
          <div className="flex items-center justify-between gap-4">
            <span className="inline-flex items-center gap-1.5 font-sans text-tooltip-muted">
              <span className="size-2 rounded-full bg-signal-negative" />
              Errados:
            </span>
            <span className="font-semibold text-signal-negative">
              {lost} ({lostPct}%)
            </span>
          </div>
          <div className="flex items-center justify-between gap-4 border-t border-tooltip-border pt-1 text-tooltip-muted">
            <span className="font-sans">Total evaluados:</span>
            <span className="font-semibold text-tooltip-fg">{total} picks</span>
          </div>
        </div>
      </div>
    );
  }

  const acierto = Number(row.acierto ?? 0);
  const esperado = Number(row.esperado ?? 0);
  const won = Number(row.won ?? 0);
  const lost = Number(row.lost ?? 0);
  const total = won + lost;
  const wonPct = total > 0 ? ((won / total) * 100).toFixed(1) : "0.0";
  const lostPct = total > 0 ? ((lost / total) * 100).toFixed(1) : "0.0";

  return (
    <div className="rounded-xl border border-tooltip-border bg-tooltip-bg px-3.5 py-2.5 text-xs text-tooltip-fg shadow-xl backdrop-blur-md">
      <p className="mb-1.5 font-semibold text-tooltip-fg">
        {String(row.rawName ?? label ?? "")}
      </p>
      <div className="space-y-1 font-mono text-xs tabular-nums">
        <div className="flex items-center justify-between gap-4">
          <span className="inline-flex items-center gap-1.5 font-sans text-tooltip-muted">
            <span className="size-2 rounded-full bg-signal-positive" />
            Acierto real:
          </span>
          <span className="font-semibold text-signal-positive">
            {acierto.toFixed(1)}%
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="inline-flex items-center gap-1.5 font-sans text-tooltip-muted">
            <span className="size-2 rounded-full bg-signal-neutral" />
            Prob. esperada:
          </span>
          <span className="font-semibold text-tooltip-fg">
            {esperado.toFixed(1)}%
          </span>
        </div>
        <div className="flex items-center justify-between gap-4 border-t border-tooltip-border pt-1 text-tooltip-muted">
          <span className="font-sans">Balance:</span>
          <span>
            <span className="text-signal-positive">
              {won} ({wonPct}%)
            </span>{" "}
            ·{" "}
            <span className="text-signal-negative">
              {lost} ({lostPct}%)
            </span>{" "}
            · {total} picks
          </span>
        </div>
      </div>
    </div>
  );
}

function AggregateSection({ rows }: { rows: ReportAggregateRow[] }) {
  const prefersReducedMotion = useReducedMotion();
  const chartData = useMemo(
    () =>
      rows
        .map((row) => {
          const n = row.won + row.lost;
          const acierto = toPctNumber(row.hit_rate);
          const esperado = toPctNumber(row.avg_probability);
          return {
            name: row.key,
            rawName: row.key,
            n,
            gap: Number((acierto - esperado).toFixed(1)),
            acierto,
            esperado,
            won: row.won,
            lost: row.lost,
            pending: row.pending,
          };
        })
        .sort((a, b) => b.gap - a.gap),
    [rows]
  );

  if (rows.length === 0) {
    return (
      <p className="py-6 text-center text-xs text-muted-foreground">
        Sin datos agregados para este segmento.
      </p>
    );
  }

  const chartHeight = Math.max(220, chartData.length * 42 + 40);

  return (
    <div className="space-y-4">
      <div className="w-full" style={{ height: chartHeight }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            layout="vertical"
            data={chartData}
            margin={{ top: 8, right: 16, left: 8, bottom: 0 }}
          >
            <CartesianGrid
              horizontal={false}
              stroke="var(--chart-grid)"
            />
            <XAxis
              type="number"
              domain={[0, 100]}
              axisLine={false}
              tickLine={false}
              tick={{
                fontSize: 11,
                fill: "var(--chart-axis)",
                fontFamily: "var(--font-mono)",
              }}
              tickFormatter={(v: number) => `${v}%`}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={132}
              axisLine={false}
              tickLine={false}
              tick={{
                fontSize: 11,
                fill: "var(--chart-axis)",
                fontFamily: "var(--font-mono)",
              }}
            />
            <Tooltip
              cursor={{ fill: "var(--chart-grid)" }}
              content={<RaycastChartTooltip mode="aggregate" />}
            />
            <Legend
              verticalAlign="top"
              align="right"
              iconType="circle"
              iconSize={8}
              wrapperStyle={{
                fontSize: "12px",
                paddingBottom: "10px",
                color: "var(--chart-axis)",
              }}
              formatter={(value: string) =>
                value === "acierto" ? "Acierto real %" : "Prob. esperada %"
              }
            />
            <Bar
              dataKey="acierto"
              fill="var(--signal-positive)"
              radius={[0, 4, 4, 0]}
              barSize={12}
              isAnimationActive={!prefersReducedMotion}
              animationDuration={300}
            >
              {chartData.map((entry) => (
                <Cell
                  key={`acierto-${entry.rawName}`}
                  fill="var(--signal-positive)"
                  fillOpacity={entry.n < 20 ? 0.35 : 0.92}
                />
              ))}
            </Bar>
            <Bar
              dataKey="esperado"
              fill="var(--chart-axis)"
              radius={[0, 4, 4, 0]}
              barSize={12}
              isAnimationActive={!prefersReducedMotion}
              animationDuration={300}
            >
              {chartData.map((entry) => (
                <Cell
                  key={`esperado-${entry.rawName}`}
                  fill="var(--chart-axis)"
                  fillOpacity={entry.n < 20 ? 0.25 : 0.65}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div
        role="region"
        aria-label="Tabla de calibración por segmento"
        tabIndex={0}
        className="overflow-x-auto rounded-lg border border-border"
      >
        <table className="w-full text-left text-xs">
          <thead className="bg-muted/50 text-xs text-muted-foreground">
            <tr>
              <th scope="col" className="px-3 py-2.5 font-medium">Segmento</th>
              <th scope="col" className="px-3 py-2.5 text-right font-medium">G / P</th>
              <th scope="col" className="px-3 py-2.5 text-right font-medium">Acierto</th>
              <th scope="col" className="px-3 py-2.5 text-right font-medium">Prob. Esp.</th>
              <th scope="col" className="px-3 py-2.5 text-right font-medium">
                <span className="inline-flex items-center justify-end gap-1">
                  <span>Brier</span>
                  <TermHelpBadge term="brier" />
                </span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/60 font-mono tabular-nums">
            {rows.map((row) => {
              const hitVal = row.hit_rate;
              const expVal = row.avg_probability;
              const gap =
                hitVal != null && expVal != null
                  ? (hitVal <= 1 ? hitVal * 100 : hitVal) -
                    (expVal <= 1 ? expVal * 100 : expVal)
                  : null;
              const hitColor =
                gap == null
                  ? "text-muted-foreground"
                  : gap >= 0
                    ? "text-signal-positive"
                    : gap < -3
                      ? "text-signal-negative"
                      : "text-foreground";
              return (
                <tr key={row.key}>
                  <th scope="row" className="px-3 py-2.5 font-sans font-medium text-foreground">
                    {row.key}
                  </th>
                  <td className="px-3 py-2.5 text-right text-muted-foreground">
                    {row.won}G · {row.lost}P
                    {row.pending > 0 ? ` · ${row.pending}p` : ""}
                  </td>
                  <td className={cn("px-3 py-2.5 text-right font-semibold", hitColor)}>
                    {formatProbability(row.hit_rate)}
                  </td>
                  <td className="px-3 py-2.5 text-right text-muted-foreground">
                    {formatProbability(row.avg_probability)}
                  </td>
                  <td className="px-3 py-2.5 text-right text-muted-foreground">
                    {row.brier_score != null ? row.brier_score.toFixed(3) : "--"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ReportsPage() {
  const prefersReducedMotion = useReducedMotion();
  const [sport, setSport] = useState<SportOption>("all");
  const [days, setDays] = useState<DaysOption>("30");
  const [league, setLeague] = useState<string>("");
  const [includeShadow, setIncludeShadow] = useState<boolean>(false);
  const [viewMode, setViewMode] = useState<ReportView>("summary");

  const leaguesQuery = useQuery({
    queryKey: ["leagues"],
    queryFn: ({ signal }) => getLeagues(signal),
    staleTime: 10 * 60_000,
  });

  const reportQuery = useQuery({
    queryKey: ["reports", "picks", sport, days, league || null, includeShadow],
    queryFn: ({ signal }) =>
      getPicksReport(
        {
          sport: sport === "all" ? undefined : sport,
          league: sport === "nba" ? undefined : league || undefined,
          days: Number(days),
          auto_settle: true,
          include_shadow: includeShadow,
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
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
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
  const overconfPp =
    summary.avg_predicted_probability != null && summary.hit_rate != null
      ? Number((summary.avg_predicted_probability - summary.hit_rate).toFixed(1))
      : null;

  const trendChartData = data.trend.map((item) => {
    const tot = item.won + item.lost;
    return {
      ...item,
      hitRate: tot > 0 ? Number(((item.won / tot) * 100).toFixed(1)) : 0,
    };
  });

  const reliabilityData = [...data.by_confidence]
    .sort((a, b) => (a.avg_probability ?? 0) - (b.avg_probability ?? 0))
    .map((b) => ({
      bucket: b.key,
      esperado: toPctNumber(b.avg_probability),
      acierto: toPctNumber(b.hit_rate),
      n: b.won + b.lost,
    }));

  return (
    <div className="space-y-6">
      <HeaderReveal>
        <section className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <h1 className="font-heading text-xl font-bold tracking-tight text-foreground">
              Reportes y Auditoría
            </h1>
            <p className="text-xs text-muted-foreground">
              Historial de aciertos, calibración y liquidación automática de
              picks
            </p>
          </div>

          <Button
            variant="outline"
            size="sm"
            disabled={reportQuery.isFetching}
            onClick={() => void reportQuery.refetch()}
            className="min-h-11 px-3.5 sm:min-h-9"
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
      </HeaderReveal>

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
          <div className="flex flex-wrap items-center gap-2">
            <span
              id="report-league-label"
              className="text-xs font-medium text-muted-foreground"
            >
              Liga:
            </span>
            <div className="w-full max-w-[260px] sm:w-64">
              <Select
                value={league || "ALL"}
                onValueChange={(val) => {
                  if (val !== null) {
                    setLeague(val === "ALL" ? "" : val);
                  }
                }}
              >
                <SelectTrigger
                  id="report-league-select"
                  aria-labelledby="report-league-label"
                >
                  <SelectValue>
                    {!league
                      ? "Todas las ligas"
                      : (leaguesQuery.data.find((l) => l.code === league)
                          ?.name ?? league)}
                  </SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="ALL">Todas las ligas</SelectItem>
                  {leaguesQuery.data.map((item) => (
                    <SelectItem key={item.code} value={item.code}>
                      {item.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
        ) : null}
      </section>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <HorizontalChipBar
          items={[
            { id: "summary", label: "Resumen" },
            { id: "tracker", label: "Mi Tracker" },
          ]}
          selectedId={viewMode}
          onSelect={(id) => setViewMode(id as ReportView)}
          ariaLabel="Vista de reportes"
        />

        <HorizontalChipBar
          items={[
            { id: "published", label: "Publicados" },
            {
              id: "all",
              label: "Histórico completo",
              badge: summary.shadow_count ?? undefined,
            },
          ]}
          selectedId={includeShadow ? "all" : "published"}
          onSelect={(id) => setIncludeShadow(id === "all")}
          ariaLabel="Alcance de picks"
        />
      </div>

      {data.settlement &&
      (data.settlement.checked > 0 || data.settlement.provider_blocked) ? (
        <section
          aria-label="Estado de liquidación"
          className={cn(
            "flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-xs",
            data.settlement.provider_blocked
              ? "border-signal-warning-border bg-signal-warning-soft text-signal-warning"
              : "border-border bg-muted/40 text-muted-foreground"
          )}
        >
          <span className="inline-flex items-center gap-1.5 font-medium">
            {data.settlement.provider_blocked ? (
              <AlertTriangle className="size-4 shrink-0" />
            ) : (
              <CheckCircle2 className="size-4 shrink-0 text-primary" />
            )}
            {data.settlement.provider_blocked
              ? "El proveedor limitó temporalmente la liquidación automática."
              : `Auto-liquidación: ${data.settlement.checked} revisados (${data.settlement.won}G · ${data.settlement.lost}P · ${data.settlement.still_pending} pend.)`}
          </span>
        </section>
      ) : null}

      <StaggerGrid
        key={`kpis-${sport}-${days}-${league || "all"}`}
        className="grid grid-cols-1 gap-3 sm:grid-cols-2"
      >
        <StaggerCard index={0}>
          <div className="rounded-xl border border-border bg-card p-4">
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <Award className="size-3.5 text-primary" />
              <span>Acierto</span>
              <TermHelpBadge term="acierto" />
            </div>
            <p className="mt-1 font-mono text-2xl font-bold tabular-nums text-foreground">
              {formatProbability(summary.hit_rate)}
            </p>
            <p className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
              {summary.won}G · {summary.lost}P ({summary.graded} cerrados)
            </p>
          </div>
        </StaggerCard>

        <StaggerCard index={1}>
          <div className="rounded-xl border border-border bg-card p-4">
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <BarChart3 className="size-3.5 text-signal-info" />
              <span>Calibración</span>
            </div>
            <p
              className={cn(
                "mt-1 font-heading text-xl font-bold",
                overconfPp == null
                  ? "text-foreground"
                  : Math.abs(overconfPp) <= 3
                    ? "text-signal-positive"
                    : overconfPp > 3
                      ? "text-signal-warning"
                      : "text-foreground"
              )}
            >
              {overconfPp == null
                ? "--"
                : Math.abs(overconfPp) <= 3
                  ? "Equilibrada"
                  : overconfPp > 3
                    ? "Optimista"
                    : "Conservadora"}
            </p>
            <p className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
              Prob. media{" "}
              <span className="font-mono font-semibold text-foreground">
                {formatProbability(summary.avg_predicted_probability)}
              </span>
            </p>
          </div>
        </StaggerCard>
      </StaggerGrid>

      {data.segment_health && data.segment_health.length > 0 ? (
        <section
          aria-label="Salud estadística por segmento"
          className="rounded-xl border border-border bg-card p-4"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-heading text-sm font-bold text-foreground">
                Salud estadística por segmento (últimos 100)
              </h2>
              <p className="inline-flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
                <span>Control automático de calidad</span>
                {summary.shadow_count != null ? (
                  <span>· {summary.shadow_count} picks en Modo Sombra</span>
                ) : null}
              </p>
            </div>
          </div>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {data.segment_health.map((seg) => (
              <div
                key={`${seg.sport}-${seg.category}`}
                className="flex items-center justify-between gap-2 rounded-lg border border-border/70 bg-muted/25 px-3 py-2 text-xs"
              >
                <div className="min-w-0">
                  <p className="truncate font-semibold text-foreground">
                    {seg.sport === "nba" ? "NBA" : "Fútbol"} · {seg.category}
                  </p>
                  <p className="font-mono text-[11px] text-muted-foreground tabular-nums">
                    {seg.hit_rate.toFixed(1)}% acierto
                  </p>
                </div>
                <Badge
                  variant="outline"
                  className={cn(
                    "shrink-0 gap-1.5 rounded-lg text-[10px]",
                    seg.status === "PROMOTE_READY"
                      ? "border-signal-positive-border bg-signal-positive-soft text-signal-positive"
                      : seg.status === "INSUFFICIENT_SAMPLE"
                        ? "border-signal-warning-border bg-signal-warning-soft text-signal-warning"
                        : seg.status === "KILLED_SHADOW"
                          ? "border-border bg-muted text-muted-foreground"
                          : "border-border bg-card text-foreground"
                  )}
                >
                  {seg.status === "ACTIVE" ? (
                    <span className="size-1.5 rounded-full bg-signal-positive" />
                  ) : null}
                  {seg.status === "KILLED_SHADOW"
                    ? "Sombra"
                    : seg.status === "PROMOTE_READY"
                      ? "Óptimo"
                      : seg.status === "INSUFFICIENT_SAMPLE"
                        ? "Muestra insuficiente"
                        : "Activo"}
                </Badge>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={viewMode}
          initial={{ opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.16, ease: "easeOut" }}
          className="space-y-6"
        >
          {viewMode === "tracker" ? (
            <UserTrackerSection />
          ) : (
            <>
      <section className="rounded-xl border border-border bg-card p-4 sm:p-5">
        <div className="mb-4 flex items-center justify-between gap-2">
          <h2 className="font-heading text-sm font-bold text-foreground">
            Tendencia Diaria (Ganados vs Perdidos)
          </h2>
          <span className="font-mono text-xs text-muted-foreground tabular-nums">
            {data.trend.length} jornadas
          </span>
        </div>

        {trendChartData.length > 0 ? (
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart
                data={trendChartData}
                margin={{ top: 8, right: 8, left: -16, bottom: 0 }}
              >
                <CartesianGrid
                  vertical={false}
                  stroke="var(--chart-grid)"
                />
                <XAxis
                  dataKey="date"
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={formatShortChartDate}
                  tick={{
                    fontSize: 12,
                    fill: "var(--chart-axis)",
                    fontFamily: "var(--font-mono)",
                  }}
                />
                <YAxis
                  yAxisId="count"
                  allowDecimals={false}
                  axisLine={false}
                  tickLine={false}
                  tick={{
                    fontSize: 12,
                    fill: "var(--chart-axis)",
                    fontFamily: "var(--font-mono)",
                  }}
                />
                <YAxis
                  yAxisId="rate"
                  orientation="right"
                  domain={[0, 100]}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v: number) => `${v}%`}
                  tick={{
                    fontSize: 11,
                    fill: "var(--chart-axis)",
                    fontFamily: "var(--font-mono)",
                  }}
                />
                <ReferenceLine
                  yAxisId="rate"
                  y={50}
                  stroke="var(--chart-axis)"
                  strokeDasharray="4 4"
                  strokeOpacity={0.5}
                />
                <Tooltip
                  cursor={{ fill: "var(--chart-grid)" }}
                  content={<RaycastChartTooltip mode="trend" />}
                />
                <Legend
                  verticalAlign="top"
                  align="right"
                  iconType="circle"
                  iconSize={8}
                  wrapperStyle={{
                    fontSize: "12px",
                    paddingBottom: "10px",
                    color: "var(--chart-axis)",
                  }}
                  formatter={(value: string) =>
                    value === "won"
                      ? "Ganados"
                      : value === "lost"
                        ? "Perdidos"
                        : "Acierto %"
                  }
                />
                <Bar
                  yAxisId="count"
                  dataKey="won"
                  stackId="a"
                  fill="var(--signal-positive)"
                  fillOpacity={0.92}
                  stroke="var(--card)"
                  strokeWidth={1.5}
                  radius={[0, 0, 0, 0]}
                  isAnimationActive={!prefersReducedMotion}
                  animationDuration={300}
                />
                <Bar
                  yAxisId="count"
                  dataKey="lost"
                  stackId="a"
                  fill="var(--signal-negative)"
                  fillOpacity={0.92}
                  stroke="var(--card)"
                  strokeWidth={1.5}
                  radius={[4, 4, 0, 0]}
                  isAnimationActive={!prefersReducedMotion}
                  animationDuration={300}
                />
                <Line
                  yAxisId="rate"
                  type="monotone"
                  dataKey="hitRate"
                  stroke="var(--signal-info)"
                  strokeWidth={2}
                  dot={{ r: 3, fill: "var(--signal-info)" }}
                  activeDot={{ r: 4 }}
                  isAnimationActive={!prefersReducedMotion}
                  animationDuration={300}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="py-8 text-center text-xs text-muted-foreground">
            No hay suficientes jornadas liquidadas para graficar la tendencia.
          </p>
        )}
      </section>

      {reliabilityData.length > 0 ? (
        <section className="rounded-xl border border-border bg-card p-4 sm:p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-heading text-sm font-bold text-foreground">
                Diagrama de Fiabilidad (Calibración)
              </h2>
              <p className="text-xs text-muted-foreground">
                Diagonal perfecta (esperado) vs. acierto real por rango de probabilidad
              </p>
            </div>
          </div>
          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={reliabilityData}
                margin={{ top: 8, right: 12, left: -14, bottom: 0 }}
              >
                <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
                <XAxis
                  dataKey="bucket"
                  axisLine={false}
                  tickLine={false}
                  tick={{
                    fontSize: 11,
                    fill: "var(--chart-axis)",
                    fontFamily: "var(--font-mono)",
                  }}
                />
                <YAxis
                  domain={[40, 100]}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v: number) => `${v}%`}
                  tick={{
                    fontSize: 11,
                    fill: "var(--chart-axis)",
                    fontFamily: "var(--font-mono)",
                  }}
                />
                <Tooltip
                  cursor={{ stroke: "var(--chart-grid)" }}
                  content={<RaycastChartTooltip mode="aggregate" />}
                />
                <Legend
                  verticalAlign="top"
                  align="right"
                  iconType="circle"
                  iconSize={8}
                  wrapperStyle={{
                    fontSize: "12px",
                    paddingBottom: "8px",
                    color: "var(--chart-axis)",
                  }}
                  formatter={(value: string) =>
                    value === "esperado" ? "Diagonal perfecta" : "Acierto real"
                  }
                />
                <Line
                  type="linear"
                  dataKey="esperado"
                  stroke="var(--chart-axis)"
                  strokeDasharray="5 5"
                  strokeWidth={1.5}
                  dot={{ r: 3, fill: "var(--chart-axis)" }}
                  isAnimationActive={!prefersReducedMotion}
                  animationDuration={300}
                />
                <Line
                  type="monotone"
                  dataKey="acierto"
                  stroke="var(--signal-positive)"
                  strokeWidth={2.5}
                  dot={{ r: 4, fill: "var(--signal-positive)" }}
                  isAnimationActive={!prefersReducedMotion}
                  animationDuration={300}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      ) : null}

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
                        {m.league} ·{" "}
                        <span className="font-mono tabular-nums">
                          {formatIsoDateTime(m.date)}
                        </span>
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
                            <CheckCircle2 className="size-4 text-signal-positive" />
                          ) : pick.status === "lost" ? (
                            <XCircle className="size-4 text-signal-live" />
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
                        <span className="font-mono tabular-nums">
                          {formatIsoDateTime(pick.date)}
                        </span>
                      </p>
                      {pick.result_note ? (
                        <p className="truncate text-xs text-signal-positive">
                          {pick.result_note}
                        </p>
                      ) : null}
                    </div>
                    <div className="shrink-0 text-right font-mono tabular-nums">
                      <p className="font-bold text-signal-positive">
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
            </>
          )}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

export default ReportsPage;
