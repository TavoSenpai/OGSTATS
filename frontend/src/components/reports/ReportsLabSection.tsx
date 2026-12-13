import { useMemo, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { cn } from "@/lib/utils";
import type { PicksReportResponse } from "@/types/api";

export interface ReportsLabSectionProps {
  matches: PicksReportResponse["matches"];
}

interface GradedItem {
  date: string;
  league: string;
  category: string;
  won: boolean;
  prob: number;
  odd: number;
}

interface LabTooltipProps {
  active?: boolean;
  payload?: Array<{ payload?: { date?: string; fijo?: number; kelly?: number } }>;
  label?: string | number;
}

function LabBankrollTooltip({ active, payload, label }: LabTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  const row = payload[0]?.payload ?? {};
  const fijo = Number(row.fijo ?? 0);
  const kelly = Number(row.kelly ?? 0);

  return (
    <div className="rounded-xl border border-tooltip-border bg-tooltip-bg px-3.5 py-2.5 text-xs text-tooltip-fg shadow-xl backdrop-blur-md">
      <p className="mb-1.5 font-mono text-xs font-semibold text-tooltip-fg tabular-nums">
        {String(label ?? "")}
      </p>
      <div className="space-y-1 font-mono text-xs tabular-nums">
        <div className="flex items-center justify-between gap-4">
          <span className="inline-flex items-center gap-1.5 font-sans text-tooltip-muted">
            <span className="size-2 rounded-full bg-signal-neutral" />
            Fijo 1u:
          </span>
          <span className="font-semibold text-tooltip-fg">
            {fijo.toFixed(2)}u
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="inline-flex items-center gap-1.5 font-sans text-tooltip-muted">
            <span className="size-2 rounded-full bg-signal-positive" />
            Kelly:
          </span>
          <span className="font-semibold text-signal-positive">
            {kelly.toFixed(2)}u
          </span>
        </div>
      </div>
    </div>
  );
}

export function ReportsLabSection({ matches }: ReportsLabSectionProps) {
  const [initialBankroll, setInitialBankroll] = useState<number>(100);
  const [kellyFraction, setKellyFraction] = useState<number>(0.25);

  const gradedPicks = useMemo<GradedItem[]>(() => {
    const items: GradedItem[] = [];
    for (const m of matches) {
      for (const pk of m.picks) {
        if (pk.status !== "won" && pk.status !== "lost") continue;
        const pctNum = Number.parseFloat(
          String(pk.probability_pct || "").replace("%", "")
        );
        const prob = Number.isFinite(pctNum)
          ? Math.max(0.05, Math.min(0.94, pctNum / 100))
          : 0.55;
        const rawOdd = pk.fair_odd && pk.fair_odd > 1.01 ? pk.fair_odd : 1 / prob;
        const realisticOdd = Math.max(1.18, rawOdd * 0.96);
        items.push({
          date: m.date.slice(0, 10),
          league: m.league,
          category: pk.category,
          won: pk.status === "won",
          prob,
          odd: realisticOdd,
        });
      }
    }
    items.sort((a, b) => a.date.localeCompare(b.date));
    return items;
  }, [matches]);

  const matrix = useMemo(() => {
    const leagues = new Map<string, number>();
    const categories = new Map<string, number>();
    const cells = new Map<
      string,
      { won: number; n: number; netUnits: number }
    >();

    for (const item of gradedPicks) {
      leagues.set(item.league, (leagues.get(item.league) ?? 0) + 1);
      categories.set(item.category, (categories.get(item.category) ?? 0) + 1);
      const key = `${item.league}::${item.category}`;
      const prev = cells.get(key) ?? { won: 0, n: 0, netUnits: 0 };
      prev.n += 1;
      if (item.won) {
        prev.won += 1;
        prev.netUnits += item.odd - 1.0;
      } else {
        prev.netUnits -= 1.0;
      }
      cells.set(key, prev);
    }

    const sortedLeagues = Array.from(leagues.entries())
      .sort((a, b) => b[1] - a[1])
      .map(([k]) => k);
    const sortedCats = Array.from(categories.entries())
      .sort((a, b) => b[1] - a[1])
      .map(([k]) => k);

    return { sortedLeagues, sortedCats, cells };
  }, [gradedPicks]);

  const simulation = useMemo(() => {
    const start =
      Number.isFinite(initialBankroll) && initialBankroll > 0
        ? initialBankroll
        : 100;
    const kFrac =
      Number.isFinite(kellyFraction) && kellyFraction > 0
        ? kellyFraction
        : 0.25;

    let bankFixed = start;
    let bankKelly = start;
    let peakFixed = start;
    let peakKelly = start;
    let maxDdFixed = 0;
    let maxDdKelly = 0;

    const curve: Array<{
      step: number;
      date: string;
      fijo: number;
      kelly: number;
    }> = [{ step: 0, date: "Inicio", fijo: Number(start.toFixed(2)), kelly: Number(start.toFixed(2)) }];

    gradedPicks.forEach((item, idx) => {
      const stakeFixed = 1.0;
      bankFixed += item.won ? stakeFixed * (item.odd - 1.0) : -stakeFixed;
      peakFixed = Math.max(peakFixed, bankFixed);
      if (peakFixed > 0) {
        maxDdFixed = Math.max(maxDdFixed, ((peakFixed - bankFixed) / peakFixed) * 100);
      }

      const b = item.odd - 1.0;
      const fStar = Math.max(0, (b * item.prob - (1.0 - item.prob)) / Math.max(0.05, b));
      const stakeKelly = Math.min(bankKelly * 0.05, bankKelly * kFrac * fStar);
      bankKelly += item.won ? stakeKelly * b : -stakeKelly;
      peakKelly = Math.max(peakKelly, bankKelly);
      if (peakKelly > 0) {
        maxDdKelly = Math.max(maxDdKelly, ((peakKelly - bankKelly) / peakKelly) * 100);
      }

      curve.push({
        step: idx + 1,
        date: item.date,
        fijo: Number(bankFixed.toFixed(2)),
        kelly: Number(bankKelly.toFixed(2)),
      });
    });

    const roiFixed = start > 0 ? ((bankFixed - start) / start) * 100 : 0;
    const roiKelly = start > 0 ? ((bankKelly - start) / start) * 100 : 0;

    return {
      start,
      bankFixed,
      bankKelly,
      roiFixed,
      roiKelly,
      maxDdFixed,
      maxDdKelly,
      curve,
    };
  }, [gradedPicks, initialBankroll, kellyFraction]);

  if (gradedPicks.length === 0) {
    return (
      <section className="rounded-xl border border-border bg-card p-6 text-center text-xs text-muted-foreground">
        No hay suficientes picks liquidados en este filtro para ejecutar el
        Laboratorio.
      </section>
    );
  }

  return (
    <div className="space-y-5">
      <section className="rounded-xl border border-border bg-card p-4 sm:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-heading text-sm font-bold text-foreground">
              Matriz de Rentabilidad (Liga × Mercado)
            </h2>
            <p className="text-xs text-muted-foreground">
              Acierto % · ROI % (muestra) sobre picks liquidados
            </p>
          </div>
          <span className="font-mono text-xs text-muted-foreground tabular-nums">
            {gradedPicks.length} picks
          </span>
        </div>

        <div
          role="region"
          aria-label="Matriz de rentabilidad Liga por Mercado"
          tabIndex={0}
          className="overflow-x-auto rounded-lg border border-border"
        >
          <table className="w-full text-left text-xs">
            <thead className="bg-muted/50 text-xs text-muted-foreground">
              <tr>
                <th scope="col" className="sticky left-0 z-10 bg-muted px-3 py-2.5 font-medium">
                  Liga
                </th>
                {matrix.sortedCats.map((cat) => (
                  <th key={cat} scope="col" className="px-3 py-2.5 text-center font-medium whitespace-nowrap">
                    {cat}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border/60 font-mono text-xs tabular-nums">
              {matrix.sortedLeagues.map((lg) => (
                <tr key={lg}>
                  <th scope="row" className="sticky left-0 z-10 bg-card px-3 py-2.5 font-sans font-semibold text-foreground whitespace-nowrap">
                    {lg}
                  </th>
                  {matrix.sortedCats.map((cat) => {
                    const cell = matrix.cells.get(`${lg}::${cat}`);
                    if (!cell || cell.n === 0) {
                      return (
                        <td
                          key={`${lg}-${cat}`}
                          className="px-3 py-2.5 text-center text-muted-foreground"
                        >
                          --
                        </td>
                      );
                    }
                    const hitPct = Math.round((cell.won / cell.n) * 100);
                    const roiPct = Math.round((cell.netUnits / cell.n) * 100);
                    const tone =
                      cell.n >= 3 && roiPct > 0
                        ? "bg-signal-positive-soft text-signal-positive"
                        : cell.n >= 3 && roiPct < 0
                          ? "bg-signal-live-soft text-signal-live"
                          : "bg-muted/30 text-muted-foreground";
                    return (
                      <td
                        key={`${lg}-${cat}`}
                        className={cn("px-3 py-2.5 text-center whitespace-nowrap", tone)}
                      >
                        {hitPct}% · {roiPct >= 0 ? "+" : ""}
                        {roiPct}% ({cell.n})
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="space-y-4 rounded-xl border border-border bg-card p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-heading text-sm font-bold text-foreground">
              Simulador de Banca: Stake Fijo 1u vs. Kelly Fraccional
            </h2>
            <p className="text-xs text-muted-foreground">
              Tope Kelly de 5% por pick sobre banca actual
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <label className="flex items-center gap-1.5">
              <span className="text-muted-foreground">Banca (u):</span>
              <input
                type="number"
                min={10}
                max={10000}
                step={10}
                value={initialBankroll}
                onChange={(e) =>
                  setInitialBankroll(Math.max(10, Number(e.target.value) || 100))
                }
                className="min-h-11 w-24 rounded-lg border border-input bg-background px-2.5 font-mono text-base tabular-nums text-foreground md:min-h-9 md:w-20 md:text-xs"
              />
            </label>
            <label className="flex items-center gap-1.5">
              <span className="text-muted-foreground">Kelly:</span>
              <select
                value={kellyFraction}
                onChange={(e) => setKellyFraction(Number(e.target.value))}
                className="min-h-11 rounded-lg border border-input bg-background px-2.5 font-mono text-base tabular-nums text-foreground md:min-h-9 md:text-xs"
              >
                <option value={0.125}>1/8 (0.125)</option>
                <option value={0.25}>1/4 (0.25)</option>
                <option value={0.5}>1/2 (0.50)</option>
              </select>
            </label>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 font-mono text-xs tabular-nums">
          <div className="rounded-lg border border-border/70 bg-surface-callout p-3">
            <p className="font-sans text-xs font-medium text-muted-foreground">
              Stake Fijo 1u
            </p>
            <p className="mt-1 text-lg font-bold text-foreground">
              {simulation.bankFixed.toFixed(2)}u
            </p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              ROI {simulation.roiFixed >= 0 ? "+" : ""}
              {simulation.roiFixed.toFixed(1)}% · Max DD{" "}
              {simulation.maxDdFixed.toFixed(1)}%
            </p>
          </div>
          <div className="rounded-lg border border-primary/35 bg-primary/[0.08] p-3">
            <p className="font-sans text-xs font-medium text-primary">
              Kelly ({kellyFraction}x)
            </p>
            <p className="mt-1 text-lg font-bold text-foreground">
              {simulation.bankKelly.toFixed(2)}u
            </p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              ROI {simulation.roiKelly >= 0 ? "+" : ""}
              {simulation.roiKelly.toFixed(1)}% · Max DD{" "}
              {simulation.maxDdKelly.toFixed(1)}%
            </p>
          </div>
        </div>

        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={simulation.curve}
              margin={{ top: 8, right: 8, left: -12, bottom: 0 }}
            >
              <CartesianGrid
                vertical={false}
                stroke="var(--chart-grid)"
              />
              <XAxis
                dataKey="date"
                axisLine={false}
                tickLine={false}
                tickFormatter={(v: string) =>
                  v.length >= 10 && v[4] === "-" ? v.slice(5, 10) : v
                }
                tick={{
                  fontSize: 12,
                  fill: "var(--chart-axis)",
                  fontFamily: "var(--font-mono)",
                }}
              />
              <YAxis
                domain={["auto", "auto"]}
                axisLine={false}
                tickLine={false}
                tick={{
                  fontSize: 12,
                  fill: "var(--chart-axis)",
                  fontFamily: "var(--font-mono)",
                }}
              />
              <Tooltip
                cursor={{ stroke: "var(--chart-axis)", strokeWidth: 1, strokeOpacity: 0.4 }}
                content={<LabBankrollTooltip />}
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
              />
              <Line
                type="monotone"
                dataKey="fijo"
                name="Fijo 1u"
                stroke="var(--chart-5)"
                strokeWidth={2}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="kelly"
                name="Kelly"
                stroke="var(--signal-positive)"
                strokeWidth={2}
                dot={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  );
}
