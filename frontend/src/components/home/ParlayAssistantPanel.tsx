import { useMemo, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BookmarkPlus,
  CheckCircle2,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Trash2,
  Wand2,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { TermHelpBadge } from "@/components/ui/TermHelpBadge";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/hooks/useAuth";
import {
  addUserTrackerParlay,
  buildCustomParlay,
} from "@/lib/apiClient";
import { formatDecimalOdd, formatMatchup } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type {
  CustomParlayBuildResponse,
  ParlayLeg,
} from "@/types/api";

const QUICK_PROMPTS = [
  "3 picks seguros de hoy",
  "Solo fútbol, sin córners ni tarjetas",
  "Combinada Fútbol + NBA",
  "2 selecciones de goles",
  "Combinada de mayor riesgo",
] as const;

const STAKE_OPTIONS = [0.5, 1, 2] as const;

export function ParlayAssistantPanel() {
  const [query, setQuery] = useState("");
  const [stakeUnits, setStakeUnits] = useState<number>(1);
  const [built, setBuilt] = useState<CustomParlayBuildResponse | null>(null);
  const [editableLegs, setEditableLegs] = useState<ParlayLeg[]>([]);
  const [alternatives, setAlternatives] = useState<ParlayLeg[]>([]);
  const [savedFeedback, setSavedFeedback] = useState<string | null>(null);

  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { isAuthenticated, openAuthModal, handleAuthError } = useAuth();

  const buildMut = useMutation({
    mutationFn: buildCustomParlay,
    onSuccess: (res) => {
      setBuilt(res);
      setEditableLegs(res.legs);
      setAlternatives(res.alternatives);
      setSavedFeedback(null);
    },
  });

  const saveParlayMut = useMutation({
    mutationFn: addUserTrackerParlay,
    onSuccess: (_data, vars) => {
      setSavedFeedback("Parlay guardado en Mi Tracker");
      void queryClient.invalidateQueries({ queryKey: ["user-tracker"] });
      toast({
        title: "Parlay guardado en Mi Tracker",
        description: `${vars.legs.length} selecciones · ${vars.stake_units}u`,
        variant: "success",
      });
    },
    onError: (err) => {
      if (!handleAuthError(err)) {
        toast({
          title: "No se pudo guardar el parlay",
          description:
            err instanceof Error
              ? err.message
              : "Revisa tu conexión e intenta de nuevo.",
          variant: "error",
        });
      }
    },
  });

  const stats = useMemo(() => {
    if (editableLegs.length === 0) {
      return { probPct: "0.0%", fairOdd: 0, estOdd: 0 };
    }
    const prob = editableLegs.reduce(
      (acc, l) => acc * Number(l.probability || 0),
      1
    );
    const fair = editableLegs.reduce(
      (acc, l) => acc * Number(l.fair_odd || 1),
      1
    );
    const est = fair * Math.pow(0.96, editableLegs.length);
    return {
      probPct: `${(prob * 100).toFixed(1)}%`,
      fairOdd: Number(fair.toFixed(2)),
      estOdd: Number(est.toFixed(2)),
    };
  }, [editableLegs]);

  const handleBuild = (
    customQuery?: string,
    relax = false,
    patchOverride?: Record<string, unknown>
  ) => {
    const q = customQuery !== undefined ? customQuery : query;
    if (customQuery !== undefined) {
      setQuery(customQuery);
    }
    if (relax) {
      buildMut.mutate({
        sport: "all",
        leagues: [],
        include_markets: [],
        exclude_markets: [],
        include_teams: [],
        exclude_teams: [],
      });
      return;
    }
    if (patchOverride && built) {
      buildMut.mutate({
        ...built.applied_filters,
        ...patchOverride,
        current_legs: editableLegs,
        previous_filters: built.applied_filters,
      } as Parameters<typeof buildCustomParlay>[0]);
      return;
    }
    buildMut.mutate({
      query: q.trim() || undefined,
      current_legs: built && editableLegs.length > 0 ? editableLegs : undefined,
      previous_filters: built ? built.applied_filters : undefined,
    });
  };

  const handleResetConsultation = () => {
    setQuery("");
    setBuilt(null);
    setEditableLegs([]);
    setAlternatives([]);
    setSavedFeedback(null);
    buildMut.reset();
  };

  const filterChips = useMemo(() => {
    if (!built) return [];
    const af = built.applied_filters;
    const chips: Array<{ key: string; label: string; patch: Record<string, unknown> }> = [];
    if (af.sport && af.sport !== "all") {
      chips.push({
        key: "sport",
        label: af.sport === "nba" ? "Solo NBA" : "Solo Fútbol",
        patch: { sport: "all" },
      });
    }
    if (af.day === "tomorrow") {
      chips.push({
        key: "day",
        label: "Mañana",
        patch: { day: "today" },
      });
    }
    if (af.leagues?.length) {
      chips.push({
        key: "leagues",
        label: `Ligas: ${af.leagues.join(", ")}`,
        patch: { leagues: [] },
      });
    }
    if (af.include_teams?.length) {
      chips.push({
        key: "include_teams",
        label: `Equipos: ${af.include_teams.join(", ")}`,
        patch: { include_teams: [] },
      });
    }
    if (af.exclude_teams?.length) {
      chips.push({
        key: "exclude_teams",
        label: `Sin: ${af.exclude_teams.join(", ")}`,
        patch: { exclude_teams: [] },
      });
    }
    if (af.include_markets?.length) {
      chips.push({
        key: "include_markets",
        label: `Mercados: ${af.include_markets.join(", ")}`,
        patch: { include_markets: [] },
      });
    }
    if (af.exclude_markets?.length) {
      chips.push({
        key: "exclude_markets",
        label: `Sin: ${af.exclude_markets.join(", ")}`,
        patch: { exclude_markets: [] },
      });
    }
    if (af.min_total_odd != null) {
      chips.push({
        key: "min_total_odd",
        label: `Cuota ≥ ${af.min_total_odd}`,
        patch: { min_total_odd: null },
      });
    }
    if (af.max_total_odd != null) {
      chips.push({
        key: "max_total_odd",
        label: `Cuota ≤ ${af.max_total_odd}`,
        patch: { max_total_odd: null },
      });
    }
    if (af.direction) {
      chips.push({
        key: "direction",
        label: `Dirección: ${af.direction}`,
        patch: { direction: null },
      });
    }
    if (af.min_trend_hits != null) {
      chips.push({
        key: "min_trend_hits",
        label: `Racha ≥ ${af.min_trend_hits}/5`,
        patch: { min_trend_hits: null },
      });
    }
    if (af.avoid_high_absences) {
      chips.push({
        key: "avoid_high_absences",
        label: "Sin bajas altas",
        patch: { avoid_high_absences: false },
      });
    }
    if (af.min_conviction) {
      chips.push({
        key: "min_conviction",
        label: af.min_conviction,
        patch: { min_conviction: null },
      });
    }
    return chips;
  }, [built]);

  const handleReplaceLeg = (index: number) => {
    const oldLeg = editableLegs[index];
    if (!oldLeg) return;
    const usedIds = new Set(editableLegs.map((l) => l.match_id));
    const replacement = alternatives.find(
      (a) => !usedIds.has(a.match_id) && a.match_id !== oldLeg.match_id
    );
    if (!replacement) {
      toast({
        title: "Sin partidos alternativos",
        description: "No hay otro encuentro distinto disponible para reemplazar.",
        variant: "warning",
      });
      return;
    }
    setEditableLegs((prev) => {
      const otherIds = new Set(
        prev.filter((_, i) => i !== index).map((l) => l.match_id)
      );
      if (otherIds.has(replacement.match_id)) return prev;
      return prev.map((l, i) => (i === index ? replacement : l));
    });
    setAlternatives((prev) => {
      const filtered = prev.filter(
        (a) =>
          a.match_id !== replacement.match_id && a.match_id !== oldLeg.match_id
      );
      return [...filtered, oldLeg];
    });
    setSavedFeedback(null);
    toast({
      title: "Selección reemplazada",
      description: `${replacement.selection} · ${formatDecimalOdd(replacement.fair_odd)}`,
      variant: "info",
    });
  };

  const handleRemoveLeg = (index: number) => {
    const removed = editableLegs[index];
    setEditableLegs((prev) => prev.filter((_, i) => i !== index));
    if (removed) {
      setAlternatives((prev) => [
        removed,
        ...prev.filter((a) => a.match_id !== removed.match_id),
      ]);
    }
    setSavedFeedback(null);
  };

  const handleSaveParlay = () => {
    if (editableLegs.length < 2) return;
    const matchIds = new Set(editableLegs.map((l) => l.match_id));
    if (matchIds.size !== editableLegs.length) {
      toast({
        title: "Partidos duplicados",
        description: "Una combinada no puede repetir el mismo partido.",
        variant: "error",
      });
      return;
    }
    if (!isAuthenticated) {
      openAuthModal(
        "Inicia sesión con Google para guardar este parlay en tu Tracker."
      );
      return;
    }
    saveParlayMut.mutate({
      title:
        built?.title ||
        `Parlay personalizado · ${editableLegs.length} selecciones`,
      stake_units: stakeUnits,
      legs: editableLegs.map((l) => ({
        sport: l.sport,
        league: l.league_code,
        match_id: l.match_id,
        home_team: l.home_team,
        away_team: l.away_team,
        match_date: l.match_date || new Date().toISOString(),
        category: l.category,
        market: l.market_label,
        selection: l.selection,
        user_odd: Number(l.fair_odd > 1.01 ? l.fair_odd : 1.5),
        pick_key: l.pick_key ?? undefined,
        spec: l.spec ?? undefined,
      })),
    });
  };

  return (
    <section
      aria-label="Asistente interactivo de parlays"
      className="space-y-4 rounded-xl border border-primary/25 bg-card p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="inline-flex size-7 items-center justify-center rounded-lg border border-primary/30 bg-background text-primary">
              <Wand2 className="size-4" />
            </span>
            <h2 className="font-heading text-sm font-bold text-foreground">
              Asistente de Parlays
            </h2>
          </div>
          <p className="text-xs text-muted-foreground">
            Arma combinadas personalizadas únicamente con picks vigentes y sin
            repetir partido.
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {QUICK_PROMPTS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            disabled={buildMut.isPending}
            onClick={() => handleBuild(prompt)}
            className="min-h-10 cursor-pointer rounded-full border border-border/80 bg-background/70 px-3 py-1.5 text-[11px] font-medium text-foreground transition-colors hover:border-primary/50 hover:text-primary md:min-h-8"
          >
            <Sparkles className="mr-1 inline size-3 text-primary" />
            {prompt}
          </button>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleBuild();
        }}
        className="flex flex-col gap-2.5 sm:flex-row sm:items-center"
      >
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          maxLength={240}
          placeholder="Ej. Dame 4 picks arriesgados de fútbol sin córners para mañana..."
          aria-label="Describe qué parlay quieres armar"
          className="h-11 flex-1 rounded-lg border border-border bg-background px-3 text-xs text-foreground placeholder:text-muted-foreground focus:border-primary focus:outline-none md:h-10"
        />

        <Button
          type="submit"
          size="sm"
          disabled={buildMut.isPending}
          className="h-11 shrink-0 bg-primary px-4 text-xs font-semibold text-primary-foreground hover:bg-primary/90 md:h-10"
        >
          {buildMut.isPending ? "Armando..." : "Armar parlay"}
        </Button>
      </form>

      {buildMut.isError ? (
        <p className="rounded-lg border border-signal-negative-border bg-signal-negative-soft px-3 py-2 text-xs text-signal-negative">
          {buildMut.error instanceof Error
            ? buildMut.error.message
            : "No se pudo armar el parlay."}
        </p>
      ) : null}

      {built ? (
        <div className="space-y-3 rounded-xl border border-border/80 bg-background/60 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-xs font-bold text-foreground">
                Parlay {built.profile} · {editableLegs.length} selecciones
              </p>
              <p className="text-[11px] text-muted-foreground">
                {built.explanation}
              </p>
            </div>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={handleResetConsultation}
                className="inline-flex min-h-10 cursor-pointer items-center gap-1 rounded-md border border-border/70 bg-card px-2.5 py-1 text-[11px] font-medium text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground md:min-h-8"
              >
                <RotateCcw className="size-3" />
                Nueva consulta
              </button>
              <div className="text-right font-mono tabular-nums">
                <p className="text-base font-extrabold text-primary">
                  {stats.estOdd > 0 ? `${stats.estOdd.toFixed(2)}x` : "--"}
                </p>
                <p className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
                  <span>
                    Prob. {stats.probPct} · Justa {formatDecimalOdd(stats.fairOdd)}
                  </span>
                  <TermHelpBadge term="cuota_justa" />
                </p>
              </div>
            </div>
          </div>

          {filterChips.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
                Filtros:
              </span>
              {filterChips.map((chip) => (
                <button
                  key={chip.key}
                  type="button"
                  disabled={buildMut.isPending}
                  onClick={() => handleBuild(undefined, false, chip.patch)}
                  className="inline-flex min-h-9 cursor-pointer items-center gap-1 rounded-full border border-primary/35 bg-primary/10 px-2.5 py-1 text-[11px] font-medium text-primary transition-colors hover:bg-primary/20 md:min-h-7"
                  title={`Quitar filtro: ${chip.label}`}
                >
                  <span>{chip.label}</span>
                  <X className="size-3" />
                </button>
              ))}
            </div>
          ) : null}

          {built.shortfall_reason || editableLegs.length < 2 ? (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-signal-warning-border bg-signal-warning-soft px-3 py-2 text-xs text-signal-warning">
              <div className="flex min-w-0 flex-1 items-start gap-1.5">
                <AlertTriangle className="mt-0.5 size-4 shrink-0" />
                <div className="space-y-0.5">
                  <p>
                    {built.shortfall_reason ||
                      "Necesitas al menos 2 selecciones para guardar el parlay."}
                  </p>
                  {built.bottleneck_filter ? (
                    <p className="text-[11px] opacity-90">
                      Filtro cuello de botella: <strong>{built.bottleneck_filter}</strong>
                    </p>
                  ) : null}
                </div>
              </div>
              <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                {built.suggested_relaxation && built.bottleneck_filter ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-7 border-signal-warning-border text-[11px] text-signal-warning"
                    onClick={() =>
                      handleBuild(undefined, false, built.suggested_relaxation ?? undefined)
                    }
                  >
                    Quitar "{built.bottleneck_filter}"
                  </Button>
                ) : null}
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 border-signal-warning-border text-[11px] text-signal-warning"
                  onClick={() => handleBuild("", true)}
                >
                  Relajar todos
                </Button>
              </div>
            </div>
          ) : null}

          {editableLegs.length > 0 ? (
            <ul className="divide-y divide-border/60 rounded-lg border border-border/60 bg-card px-3">
              {editableLegs.map((leg, idx) => (
                <li
                  key={`${leg.sport}-${leg.match_id}-${leg.selection}`}
                  className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs"
                >
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="secondary" className="text-[10px]">
                        {leg.league_name}
                      </Badge>
                      <span className="truncate text-[11px] text-muted-foreground">
                        {formatMatchup(leg.home_team, leg.away_team)}
                      </span>
                    </div>
                    <p className="font-semibold text-foreground">
                      {leg.selection}{" "}
                      <span className="font-normal text-muted-foreground">
                        · {leg.market_label}
                      </span>
                    </p>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    <div className="text-right font-mono tabular-nums">
                      <p className="font-bold text-foreground">
                        {leg.probability_pct}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {formatDecimalOdd(leg.fair_odd)}
                      </p>
                    </div>
                    {leg.fair_odd < 1.45 && leg.value_alternative ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-7 border-signal-warning-border bg-signal-warning-soft px-2 text-[11px] text-signal-warning hover:bg-signal-warning-soft/80"
                        onClick={() => {
                          const alt = leg.value_alternative;
                          if (!alt) return;
                          const promoted: ParlayLeg = {
                            ...leg,
                            match_id: leg.match_id,
                            match_date: leg.match_date,
                            category: alt.category ?? leg.category,
                            market_label: alt.market_label,
                            selection: alt.selection,
                            probability: alt.probability,
                            probability_pct: alt.probability_pct,
                            fair_odd: alt.fair_odd,
                            pick_key: alt.pick_key ?? leg.pick_key,
                            spec: alt.spec ?? leg.spec,
                            risk_tier: alt.fair_odd >= 1.95 ? "alto" : "equilibrado",
                            value_alternative: null,
                          };
                          setEditableLegs((prev) =>
                            prev.map((item, i) => (i === idx ? promoted : item))
                          );
                          setSavedFeedback(null);
                          toast({
                            title: "Cuota actualizada",
                            description: `${alt.selection} · ${formatDecimalOdd(alt.fair_odd)}`,
                            variant: "info",
                          });
                        }}
                      >
                        Subir cuota
                      </Button>
                    ) : null}
                    {alternatives.some(
                      (a) => !editableLegs.some((e) => e.match_id === a.match_id)
                    ) ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        className="h-7 px-2 text-[11px] text-muted-foreground hover:text-[#38BDF8]"
                        onClick={() => handleReplaceLeg(idx)}
                        title="Reemplazar por otro partido"
                      >
                        <RefreshCw className="mr-1 size-3" />
                        Reemplazar
                      </Button>
                    ) : null}
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      className="h-7 w-7 p-0 text-muted-foreground hover:text-signal-negative"
                      onClick={() => handleRemoveLeg(idx)}
                      aria-label="Quitar selección"
                    >
                      <Trash2 className="size-3.5" />
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          ) : null}

          {editableLegs.length >= 2 ? (
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <div className="flex items-center gap-2">
                <div
                  role="group"
                  aria-label="Unidades del parlay"
                  className="inline-flex items-center rounded-md border border-border bg-card p-0.5"
                >
                  {STAKE_OPTIONS.map((u) => (
                    <button
                      key={u}
                      type="button"
                      aria-pressed={stakeUnits === u}
                      onClick={() => setStakeUnits(u)}
                      className={cn(
                        "min-h-9 rounded px-2.5 py-1 font-mono text-[11px] font-semibold tabular-nums transition-colors md:min-h-7",
                        stakeUnits === u
                          ? "bg-primary text-primary-foreground"
                          : "text-muted-foreground hover:text-foreground"
                      )}
                    >
                      {u}u
                    </button>
                  ))}
                </div>

                {savedFeedback ? (
                  <span className="inline-flex items-center gap-1 text-xs font-medium text-signal-positive">
                    <CheckCircle2 className="size-3.5" />
                    {savedFeedback}
                  </span>
                ) : null}
              </div>

              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={saveParlayMut.isPending}
                onClick={handleSaveParlay}
                className="min-h-10 border-primary/40 bg-primary/10 text-xs font-semibold text-primary hover:bg-primary/20 md:min-h-9"
              >
                <BookmarkPlus className="mr-1.5 size-3.5" />
                {saveParlayMut.isPending
                  ? "Guardando..."
                  : "Guardar parlay en mi Tracker"}
              </Button>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
