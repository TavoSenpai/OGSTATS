import { useState } from "react";
import type { FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  AlertCircle,
  Play,
  RotateCcw,
  Sliders,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ProbabilityBar1X2 } from "@/components/shared/ProbabilityBar1X2";
import { simulateMatch } from "@/lib/apiClient";
import { formatProbability, normalizeMatchup } from "@/lib/formatters";
import type {
  Probabilities1X2,
  SimulateCustomRequest,
  SimulateCustomResponse,
} from "@/types/api";

const DEFAULT_FORM: SimulateCustomRequest = {
  home_team: "Local FC",
  away_team: "Visita United",
  lambda_home: 1.65,
  mu_away: 1.2,
  corners_home: 5.6,
  corners_away: 4.5,
  cards_home: 2.0,
  cards_away: 2.2,
  simulations: 10000,
};

const PRESETS: Array<{ label: string; values: SimulateCustomRequest }> = [
  {
    label: "Partido parejo",
    values: {
      home_team: "Equipo A",
      away_team: "Equipo B",
      lambda_home: 1.35,
      mu_away: 1.25,
      corners_home: 5.2,
      corners_away: 4.8,
      cards_home: 2.1,
      cards_away: 2.2,
      simulations: 10000,
    },
  },
  {
    label: "Favorito local",
    values: {
      home_team: "Favorito Local",
      away_team: "Underdog Visita",
      lambda_home: 2.25,
      mu_away: 0.75,
      corners_home: 7.0,
      corners_away: 3.4,
      cards_home: 1.6,
      cards_away: 2.6,
      simulations: 10000,
    },
  },
  {
    label: "Alta anotación",
    values: {
      home_team: "Ataque Total",
      away_team: "Ofensiva FC",
      lambda_home: 2.1,
      mu_away: 1.85,
      corners_home: 6.4,
      corners_away: 5.8,
      cards_home: 2.3,
      cards_away: 2.4,
      simulations: 10000,
    },
  },
];

function safeFairOdd(prob: number): number | null {
  if (!Number.isFinite(prob) || prob <= 0.001) return null;
  const p = prob > 1 ? prob / 100 : prob;
  return Number((1 / p).toFixed(2));
}

function toProbabilities1X2(result: SimulateCustomResponse): Probabilities1X2 {
  const emp = result.empirical_probabilities;
  return {
    home_win: emp.home_win,
    home_win_pct: emp.home_win_pct,
    draw: emp.draw,
    draw_pct: emp.draw_pct,
    away_win: emp.away_win,
    away_win_pct: emp.away_win_pct,
    fair_odds: {
      "1": safeFairOdd(emp.home_win),
      X: safeFairOdd(emp.draw),
      "2": safeFairOdd(emp.away_win),
    },
  };
}

export function SimulatorPage() {
  const [form, setForm] = useState<SimulateCustomRequest>(DEFAULT_FORM);

  const simulationMutation = useMutation({
    mutationFn: (payload: SimulateCustomRequest) => simulateMatch(payload),
  });

  const handleSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    simulationMutation.mutate({
      ...form,
      home_team: form.home_team.trim() || "Local",
      away_team: form.away_team.trim() || "Visita",
    });
  };

  const updateNumber = (
    key: keyof SimulateCustomRequest,
    raw: string,
    min: number,
    max: number
  ) => {
    const parsed = Number(raw);
    if (!Number.isFinite(parsed)) return;
    const clamped = Math.max(min, Math.min(max, parsed));
    setForm((prev) => ({ ...prev, [key]: clamped }));
  };

  const result = simulationMutation.data;

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <h1 className="font-heading text-xl font-bold tracking-tight text-foreground">
            Simulador Monte Carlo
          </h1>
          <p className="text-xs text-muted-foreground">
            Simula hasta 100,000 escenarios ajustando goles proyectados, córners
            y tarjetas esperadas
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {PRESETS.map((preset) => (
            <Button
              key={preset.label}
              type="button"
              variant="outline"
              size="xs"
              onClick={() => setForm(preset.values)}
            >
              <Sparkles className="size-3" />
              {preset.label}
            </Button>
          ))}
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <form
          onSubmit={handleSubmit}
          className="space-y-4 rounded-xl border border-border bg-card p-4 sm:p-5"
        >
          <div className="flex items-center gap-2 text-sm font-bold text-foreground">
            <Sliders className="size-4 text-primary" />
            <span>Parámetros de entrada</span>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="space-y-1.5 text-xs">
              <span className="font-medium text-muted-foreground">
                Equipo Local
              </span>
              <input
                type="text"
                required
                value={form.home_team}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, home_team: e.target.value }))
                }
                className="min-h-11 w-full rounded-lg border border-input bg-background px-3 text-base text-foreground outline-none focus:ring-2 focus:ring-ring md:min-h-9 md:text-xs"
              />
            </label>
            <label className="space-y-1.5 text-xs">
              <span className="font-medium text-muted-foreground">
                Equipo Visita
              </span>
              <input
                type="text"
                required
                value={form.away_team}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, away_team: e.target.value }))
                }
                className="min-h-11 w-full rounded-lg border border-input bg-background px-3 text-base text-foreground outline-none focus:ring-2 focus:ring-ring md:min-h-9 md:text-xs"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="space-y-1.5 text-xs">
              <span className="font-medium text-muted-foreground">
                Goles proy. Local (λ: 0.06–8.0)
              </span>
              <input
                type="number"
                step="0.05"
                min="0.06"
                max="8.0"
                required
                value={form.lambda_home}
                onChange={(e) =>
                  updateNumber("lambda_home", e.target.value, 0.06, 8.0)
                }
                className="min-h-11 w-full rounded-lg border border-input bg-background px-3 font-mono text-base tabular-nums text-foreground outline-none focus:ring-2 focus:ring-ring md:min-h-9 md:text-xs"
              />
            </label>
            <label className="space-y-1.5 text-xs">
              <span className="font-medium text-muted-foreground">
                Goles proy. Visita (μ: 0.06–8.0)
              </span>
              <input
                type="number"
                step="0.05"
                min="0.06"
                max="8.0"
                required
                value={form.mu_away}
                onChange={(e) =>
                  updateNumber("mu_away", e.target.value, 0.06, 8.0)
                }
                className="min-h-11 w-full rounded-lg border border-input bg-background px-3 font-mono text-base tabular-nums text-foreground outline-none focus:ring-2 focus:ring-ring md:min-h-9 md:text-xs"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="space-y-1.5 text-xs">
              <span className="font-medium text-muted-foreground">
                Córners Local (0.6–16)
              </span>
              <input
                type="number"
                step="0.1"
                min="0.6"
                max="16.0"
                value={form.corners_home ?? 5.6}
                onChange={(e) =>
                  updateNumber("corners_home", e.target.value, 0.6, 16.0)
                }
                className="min-h-11 w-full rounded-lg border border-input bg-background px-3 font-mono text-base tabular-nums text-foreground outline-none focus:ring-2 focus:ring-ring md:min-h-9 md:text-xs"
              />
            </label>
            <label className="space-y-1.5 text-xs">
              <span className="font-medium text-muted-foreground">
                Córners Visita (0.6–16)
              </span>
              <input
                type="number"
                step="0.1"
                min="0.6"
                max="16.0"
                value={form.corners_away ?? 4.5}
                onChange={(e) =>
                  updateNumber("corners_away", e.target.value, 0.6, 16.0)
                }
                className="min-h-11 w-full rounded-lg border border-input bg-background px-3 font-mono text-base tabular-nums text-foreground outline-none focus:ring-2 focus:ring-ring md:min-h-9 md:text-xs"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="space-y-1.5 text-xs">
              <span className="font-medium text-muted-foreground">
                Tarjetas Local (0.2–8.0)
              </span>
              <input
                type="number"
                step="0.1"
                min="0.2"
                max="8.0"
                value={form.cards_home ?? 2.0}
                onChange={(e) =>
                  updateNumber("cards_home", e.target.value, 0.2, 8.0)
                }
                className="min-h-11 w-full rounded-lg border border-input bg-background px-3 font-mono text-base tabular-nums text-foreground outline-none focus:ring-2 focus:ring-ring md:min-h-9 md:text-xs"
              />
            </label>
            <label className="space-y-1.5 text-xs">
              <span className="font-medium text-muted-foreground">
                Tarjetas Visita (0.2–8.0)
              </span>
              <input
                type="number"
                step="0.1"
                min="0.2"
                max="8.0"
                value={form.cards_away ?? 2.2}
                onChange={(e) =>
                  updateNumber("cards_away", e.target.value, 0.2, 8.0)
                }
                className="min-h-11 w-full rounded-lg border border-input bg-background px-3 font-mono text-base tabular-nums text-foreground outline-none focus:ring-2 focus:ring-ring md:min-h-9 md:text-xs"
              />
            </label>
          </div>

          <label className="block space-y-1.5 text-xs">
            <span className="font-medium text-muted-foreground">
              Iteraciones Monte Carlo (100–100,000)
            </span>
            <input
              type="number"
              step="1000"
              min="100"
              max="100000"
              value={form.simulations ?? 10000}
              onChange={(e) =>
                updateNumber("simulations", e.target.value, 100, 100000)
              }
              className="min-h-11 w-full rounded-lg border border-input bg-background px-3 font-mono text-base tabular-nums text-foreground outline-none focus:ring-2 focus:ring-ring md:min-h-9 md:text-xs"
            />
          </label>

          <div className="flex items-center gap-2 pt-1">
            <Button
              type="submit"
              disabled={simulationMutation.isPending}
              className="flex-1"
            >
              <Play className="size-3.5" />
              {simulationMutation.isPending
                ? "Simulando..."
                : "Ejecutar simulación"}
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setForm(DEFAULT_FORM);
                simulationMutation.reset();
              }}
            >
              <RotateCcw className="size-3.5" />
              Reset
            </Button>
          </div>
        </form>

        <section className="flex flex-col gap-4 rounded-xl border border-border bg-card p-4 sm:p-5">
          {simulationMutation.isError ? (
            <div className="flex flex-1 flex-col items-center justify-center gap-2 text-center">
              <AlertCircle className="size-7 text-destructive" />
              <p className="text-sm font-semibold text-foreground">
                Error en la simulación
              </p>
              <p className="text-xs text-muted-foreground">
                {simulationMutation.error instanceof Error
                  ? simulationMutation.error.message
                  : "Verifica los parámetros ingresados."}
              </p>
            </div>
          ) : result ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-heading text-base font-bold text-foreground">
                  {normalizeMatchup(result.match)}
                </h2>
                <Badge variant="secondary" className="tabular-nums">
                  {result.simulations_run.toLocaleString("es-MX")} corridas
                </Badge>
              </div>

              <ProbabilityBar1X2
                probabilities={toProbabilities1X2(result)}
                homeLabel={form.home_team}
                awayLabel={form.away_team}
              />

              <div className="grid grid-cols-2 gap-2.5 text-xs tabular-nums">
                <div className="rounded-lg bg-muted/40 p-3">
                  <p className="text-[11px] text-muted-foreground">
                    Goles promedio simulados
                  </p>
                  <p className="mt-1 text-base font-bold text-foreground">
                    {result.average_goals_simulated.home.toFixed(2)} -{" "}
                    {result.average_goals_simulated.away.toFixed(2)}
                  </p>
                </div>
                <div className="rounded-lg bg-muted/40 p-3">
                  <p className="text-[11px] text-muted-foreground">
                    Puntos proyectados
                  </p>
                  <p className="mt-1 text-base font-bold text-foreground">
                    {result.expected_points_xPTS.home.toFixed(2)} vs{" "}
                    {result.expected_points_xPTS.away.toFixed(2)}
                  </p>
                </div>
              </div>

              <div className="space-y-2">
                <h3 className="text-xs font-semibold text-foreground">
                  Mercados secundarios simulados
                </h3>
                <div className="grid grid-cols-2 gap-2.5 font-mono text-xs tabular-nums sm:grid-cols-3">
                  <div className="rounded-lg border border-border/70 bg-surface-callout p-2.5">
                    <p className="font-sans text-xs text-muted-foreground">
                      Over 2.5 goles
                    </p>
                    <p className="mt-0.5 text-sm font-bold text-primary">
                      {result.simulated_secondary_markets.over_2_5_goals_pct}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border/70 bg-surface-callout p-2.5">
                    <p className="font-sans text-xs text-muted-foreground">
                      Ambos Marcan: Sí
                    </p>
                    <p className="mt-0.5 text-sm font-bold text-primary">
                      {result.simulated_secondary_markets.btts_yes_pct}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border/70 bg-surface-callout p-2.5">
                    <p className="font-sans text-xs text-muted-foreground">
                      Córners O9.5 (Prom.{" "}
                      {result.simulated_secondary_markets.avg_total_corners.toFixed(
                        1
                      )}
                      )
                    </p>
                    <p className="mt-0.5 text-sm font-bold text-foreground">
                      {result.simulated_secondary_markets.corners_over_9_5_pct}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border/70 bg-surface-callout p-2.5">
                    <p className="font-sans text-xs text-muted-foreground">
                      Tarjetas O4.5 (Prom.{" "}
                      {result.simulated_secondary_markets.avg_total_cards.toFixed(
                        1
                      )}
                      )
                    </p>
                    <p className="mt-0.5 text-sm font-bold text-foreground">
                      {result.simulated_secondary_markets.cards_over_4_5_pct}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border/70 bg-surface-callout p-2.5">
                    <p className="font-sans text-xs text-muted-foreground">
                      Local -1.5 AH
                    </p>
                    <p className="mt-0.5 text-sm font-bold text-foreground">
                      {formatProbability(
                        result.handicap_spread_coverage.home_minus_1_5
                      )}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border/70 bg-surface-callout p-2.5">
                    <p className="font-sans text-xs text-muted-foreground">
                      Local +0.5 AH (1X)
                    </p>
                    <p className="mt-0.5 text-sm font-bold text-foreground">
                      {formatProbability(
                        result.handicap_spread_coverage.home_plus_0_5
                      )}
                    </p>
                  </div>
                </div>
              </div>
            </>
          ) : (
            <div className="flex flex-1 flex-col items-center justify-center gap-2 py-10 text-center">
              <Sliders className="size-8 text-muted-foreground" />
              <p className="text-sm font-semibold text-foreground">
                Listo para simular
              </p>
              <p className="max-w-xs text-xs text-muted-foreground">
                Ajusta los valores esperados o elige un escenario predefinido y
                pulsa &ldquo;Ejecutar simulación&rdquo;.
              </p>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

export default SimulatorPage;
