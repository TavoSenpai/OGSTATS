import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  Clock,
  Flag,
  Flame,
  Radio,
  ShieldAlert,
  Target,
  Users,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ProbabilityBar1X2 } from "@/components/shared/ProbabilityBar1X2";
import { RecentMatchesAccordion } from "@/components/shared/RecentMatchesAccordion";
import { ResponsiveSheet } from "@/components/shared/ResponsiveSheet";
import {
  formatAmericanOdd,
  formatDecimalOdd,
  formatMatchup,
  formatProbability,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { MatchReport, PlayerPropProjection } from "@/types/api";

export interface MatchCardProps {
  match: MatchReport;
}

function FormPills({ form }: { form: string | null }) {
  if (!form) return null;
  const tokens = form
    .replace(/[^WDLGEP]/gi, "")
    .slice(-5)
    .split("");
  if (tokens.length === 0) return null;

  return (
    <div className="flex items-center gap-0.5" aria-label={`Forma: ${form}`}>
      {tokens.map((char, idx) => {
        const upper = char.toUpperCase();
        const color =
          upper === "W" || upper === "G"
            ? "bg-emerald-500/20 text-emerald-700 dark:text-emerald-300"
            : upper === "D" || upper === "E"
              ? "bg-slate-400/20 text-slate-700 dark:text-slate-300"
              : "bg-rose-500/20 text-rose-700 dark:text-rose-300";
        return (
          <span
            key={idx}
            className={cn(
              "inline-flex size-4 items-center justify-center rounded text-[10px] font-bold",
              color
            )}
          >
            {upper}
          </span>
        );
      })}
    </div>
  );
}

function PlayerPropRow({
  player,
  mode,
}: {
  player: PlayerPropProjection;
  mode: "goals" | "sot" | "cards";
}) {
  const mainStat =
    mode === "goals"
      ? player.goalscoring.anytime_pct
      : mode === "sot"
        ? player.shooting.sot_1plus_pct
        : player.discipline.card_pct;

  const subStat =
    mode === "goals"
      ? `xG ${player.goalscoring.xg.toFixed(2)} · 1er gol ${player.goalscoring.first_scorer_pct}`
      : mode === "sot"
        ? `Tiros ${player.shooting.expected_shots.toFixed(1)} · SOT ${player.shooting.expected_sot.toFixed(1)}`
        : `${player.expected_minutes}' esp.`;

  return (
    <li className="flex items-center justify-between gap-2 py-2 text-xs">
      <div className="min-w-0">
        <p className="truncate font-medium text-foreground">
          {player.name}{" "}
          <span className="text-[11px] font-normal text-muted-foreground">
            ({player.short_team} · {player.position})
          </span>
        </p>
        <p className="truncate text-[11px] text-muted-foreground">{subStat}</p>
      </div>
      <span className="shrink-0 font-bold text-teal-700 tabular-nums dark:text-teal-400">
        {mainStat}
      </span>
    </li>
  );
}

export function MatchCard({ match }: MatchCardProps) {
  const [sheetOpen, setSheetOpen] = useState(false);

  const isLive = match.status_state === "in" && match.live_progression !== null;
  const isFinished = match.status_state === "post";
  const matchupTitle = formatMatchup(match.home_team, match.away_team);
  const topPicks = match.recommended_picks.slice(0, 2);

  return (
    <>
      <article
        className={cn(
          "flex flex-col gap-3 rounded-xl border bg-card p-4 shadow-2xs transition-colors hover:border-teal-600/40",
          isLive ? "border-rose-500/50" : "border-border"
        )}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
          <div className="flex flex-wrap items-center gap-1.5">
            {isLive && match.live_progression ? (
              <Badge variant="destructive" className="gap-1 text-[11px]">
                <Radio className="size-3 animate-pulse" />
                {match.live_progression.display_clock} ·{" "}
                {match.live_progression.phase_label}
              </Badge>
            ) : isFinished ? (
              <Badge variant="secondary" className="text-[11px]">
                Finalizado
              </Badge>
            ) : (
              <span className="inline-flex items-center gap-1 text-muted-foreground tabular-nums">
                <Clock className="size-3" />
                {match.local_date}
              </span>
            )}

            {match.is_high_stakes ? (
              <Badge
                variant="outline"
                className="gap-1 border-amber-500/40 text-[10px] text-amber-700 dark:text-amber-300"
              >
                <Flame className="size-3" />
                Alta tensión
              </Badge>
            ) : null}
          </div>

          <span className="truncate text-muted-foreground">{match.stage}</span>
        </div>

        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2">
          <div className="min-w-0 space-y-1">
            <p className="truncate font-heading text-sm font-bold text-foreground">
              {match.home_team}
            </p>
            <div className="flex flex-wrap items-center gap-1.5">
              <FormPills form={match.team_forms.home} />
              <span className="text-[10px] text-muted-foreground tabular-nums">
                ELO {Math.round(match.elo_ratings.home)}
              </span>
            </div>
          </div>

          <div className="flex flex-col items-center justify-center rounded-lg bg-muted/60 px-2.5 py-1.5 text-center tabular-nums">
            {isLive && match.live_progression ? (
              <span className="text-base font-extrabold text-rose-600 dark:text-rose-400">
                {match.live_progression.score.display}
              </span>
            ) : isFinished && match.final_score ? (
              <span className="text-base font-extrabold text-foreground">
                {match.final_score.display}
              </span>
            ) : (
              <span className="text-xs font-bold text-muted-foreground">vs</span>
            )}
            <span className="text-[10px] text-muted-foreground">
              xG {match.prediction.expected_goals.home.toFixed(2)} -{" "}
              {match.prediction.expected_goals.away.toFixed(2)}
            </span>
          </div>

          <div className="min-w-0 space-y-1 text-right">
            <p className="truncate font-heading text-sm font-bold text-foreground">
              {match.away_team}
            </p>
            <div className="flex flex-wrap items-center justify-end gap-1.5">
              <span className="text-[10px] text-muted-foreground tabular-nums">
                ELO {Math.round(match.elo_ratings.away)}
              </span>
              <FormPills form={match.team_forms.away} />
            </div>
          </div>
        </div>

        <ProbabilityBar1X2
          probabilities={match.prediction.probabilities_1x2}
          homeLabel={match.short_names.home}
          awayLabel={match.short_names.away}
        />

        <div className="grid grid-cols-4 gap-1.5 rounded-lg bg-muted/40 p-2 text-center text-[11px] tabular-nums">
          <div>
            <p className="text-[10px] text-muted-foreground">O2.5</p>
            <p className="font-semibold text-foreground">
              {match.prediction.goals_markets.over_2_5_pct}
            </p>
          </div>
          <div>
            <p className="text-[10px] text-muted-foreground">BTTS</p>
            <p className="font-semibold text-foreground">
              {match.prediction.goals_markets.btts_yes_pct}
            </p>
          </div>
          <div>
            <p className="text-[10px] text-muted-foreground">Córners</p>
            <p className="font-semibold text-foreground">
              {match.corners.expected.total.toFixed(1)}
            </p>
          </div>
          <div>
            <p className="text-[10px] text-muted-foreground">Tarjetas</p>
            <p className="font-semibold text-foreground">
              {match.cards.expected_cards.total_cards.toFixed(1)}
            </p>
          </div>
        </div>

        {isFinished && match.picks_summary ? (
          <div className="flex items-center justify-between rounded-lg border border-border/70 bg-muted/30 px-3 py-2 text-xs">
            <span className="font-medium text-foreground">
              Picks liquidados
            </span>
            <span className="font-semibold tabular-nums text-emerald-600 dark:text-emerald-400">
              {match.picks_summary.won}G · {match.picks_summary.lost}P
              {match.picks_summary.pending > 0
                ? ` · ${match.picks_summary.pending} pend.`
                : ""}
            </span>
          </div>
        ) : topPicks.length > 0 ? (
          <div className="space-y-1.5">
            {topPicks.map((pick) => (
              <div
                key={pick.id}
                className="flex items-center justify-between gap-2 rounded-lg border border-border/70 bg-muted/30 px-3 py-2 text-xs"
              >
                <div className="min-w-0">
                  <p className="truncate font-semibold text-foreground">
                    {pick.selection}
                  </p>
                  <p className="truncate text-[11px] text-muted-foreground">
                    {pick.market_label} · {pick.confidence_label}
                  </p>
                </div>
                <div className="shrink-0 text-right tabular-nums">
                  <p className="font-bold text-teal-700 dark:text-teal-400">
                    {pick.probability_pct}
                  </p>
                  <p className="text-[10px] text-muted-foreground">
                    {formatDecimalOdd(pick.fair_odd)} (
                    {formatAmericanOdd(pick.american_odd, pick.fair_odd)})
                  </p>
                </div>
              </div>
            ))}
          </div>
        ) : null}

        <div className="mt-auto flex items-center justify-between gap-2 pt-1">
          <span className="truncate text-[11px] text-muted-foreground">
            {match.venue ? match.venue : match.league_name}
          </span>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setSheetOpen(true)}
            className="shrink-0"
          >
            Análisis
            <ChevronRight className="size-3.5" />
          </Button>
        </div>
      </article>

      <ResponsiveSheet
        open={sheetOpen}
        onOpenChange={setSheetOpen}
        title={matchupTitle}
        description={`${match.league_name} · ${match.local_date}${match.venue ? ` · ${match.venue}` : ""}`}
        className="sm:max-w-2xl"
      >
        <Tabs defaultValue="picks" className="w-full">
          <TabsList className="grid w-full grid-cols-4">
            <TabsTrigger value="picks">Picks</TabsTrigger>
            <TabsTrigger value="markets">Mercados</TabsTrigger>
            <TabsTrigger value="players">Jugadores</TabsTrigger>
            <TabsTrigger value="context">H2H / Bajas</TabsTrigger>
          </TabsList>

          <TabsContent value="picks" className="mt-3 space-y-3">
            {isFinished && match.settled_picks && match.settled_picks.length > 0 ? (
              <div className="space-y-2">
                {match.settled_picks.map((sp) => (
                  <div
                    key={sp.id}
                    className="flex items-start justify-between gap-3 rounded-lg border border-border p-3 text-xs"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <p className="font-semibold text-foreground">
                        {sp.selection}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {sp.market_label} · {sp.confidence_label}
                      </p>
                      {sp.result_note ? (
                        <p className="text-[11px] text-muted-foreground">
                          {sp.result_note}
                        </p>
                      ) : null}
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      <span className="font-semibold tabular-nums">
                        {sp.probability_pct}
                      </span>
                      {sp.status === "won" ? (
                        <CheckCircle2 className="size-4 text-emerald-500" />
                      ) : sp.status === "lost" ? (
                        <XCircle className="size-4 text-rose-500" />
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            ) : match.recommended_picks.length > 0 ? (
              <div className="space-y-3">
                {match.recommended_picks.map((pick) => (
                  <div
                    key={pick.id}
                    className="space-y-2 rounded-lg border border-border p-3 text-xs"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="font-bold text-foreground">
                          {pick.selection}
                        </p>
                        <p className="text-[11px] text-muted-foreground">
                          {pick.market_label} · {pick.confidence_label}
                        </p>
                      </div>
                      <div className="text-right tabular-nums">
                        <p className="font-bold text-teal-700 dark:text-teal-400">
                          {pick.probability_pct}
                        </p>
                        <p className="text-[11px] text-muted-foreground">
                          {formatDecimalOdd(pick.fair_odd)} (
                          {formatAmericanOdd(pick.american_odd, pick.fair_odd)})
                        </p>
                      </div>
                    </div>

                    {pick.rationale ? (
                      <p className="leading-relaxed text-muted-foreground">
                        {pick.rationale}
                      </p>
                    ) : null}

                    {pick.evidence_tags.length > 0 ? (
                      <div className="flex flex-wrap gap-1">
                        {pick.evidence_tags.map((tag, idx) => (
                          <span
                            key={`${tag}-${idx}`}
                            className="rounded bg-muted px-2 py-0.5 text-[10px] text-muted-foreground"
                          >
                            {tag}
                          </span>
                        ))}
                      </div>
                    ) : null}

                    {pick.recent_matches && pick.recent_matches.length > 0 ? (
                      <RecentMatchesAccordion matches={pick.recent_matches} />
                    ) : null}
                  </div>
                ))}
              </div>
            ) : (
              <p className="py-6 text-center text-xs text-muted-foreground">
                Sin picks recomendados para este partido.
              </p>
            )}
          </TabsContent>

          <TabsContent value="markets" className="mt-3 space-y-4 text-xs">
            <div className="space-y-2">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <Target className="size-3.5 text-teal-600" />
                Goles y Marcadores Exactos
              </h4>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <div className="rounded-lg bg-muted/40 p-2 text-center">
                  <p className="text-[10px] text-muted-foreground">Over 1.5</p>
                  <p className="font-semibold tabular-nums">
                    {match.prediction.goals_markets.over_1_5_pct}
                  </p>
                </div>
                <div className="rounded-lg bg-muted/40 p-2 text-center">
                  <p className="text-[10px] text-muted-foreground">Over 2.5</p>
                  <p className="font-semibold tabular-nums">
                    {match.prediction.goals_markets.over_2_5_pct}
                  </p>
                </div>
                <div className="rounded-lg bg-muted/40 p-2 text-center">
                  <p className="text-[10px] text-muted-foreground">Over 3.5</p>
                  <p className="font-semibold tabular-nums">
                    {match.prediction.goals_markets.over_3_5_pct}
                  </p>
                </div>
                <div className="rounded-lg bg-muted/40 p-2 text-center">
                  <p className="text-[10px] text-muted-foreground">BTTS Sí</p>
                  <p className="font-semibold tabular-nums">
                    {match.prediction.goals_markets.btts_yes_pct}
                  </p>
                </div>
              </div>
              {match.prediction.top_exact_scores.length > 0 ? (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {match.prediction.top_exact_scores.slice(0, 5).map((s) => (
                    <span
                      key={s.score}
                      className="rounded-md border border-border bg-card px-2 py-1 text-[11px] font-medium tabular-nums"
                    >
                      {s.score}:{" "}
                      <strong className="text-teal-700 dark:text-teal-400">
                        {s.percentage}
                      </strong>
                    </span>
                  ))}
                </div>
              ) : null}
            </div>

            <div className="space-y-2">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <Flag className="size-3.5 text-sky-600" />
                Córners (Esperados: {match.corners.expected.home.toFixed(1)} -{" "}
                {match.corners.expected.away.toFixed(1)})
              </h4>
              <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3">
                {match.corners.total_lines.slice(0, 6).map((line) => (
                  <div
                    key={line.line}
                    className="flex items-center justify-between rounded-lg border border-border/70 px-2.5 py-1.5 tabular-nums"
                  >
                    <span className="text-muted-foreground">O/U {line.line}</span>
                    <span className="font-semibold text-foreground">
                      {line.over_pct} / {line.under_pct}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <ShieldAlert className="size-3.5 text-amber-500" />
                Tarjetas · Árbitro: {match.cards.referee.name} (
                {match.cards.referee.strictness})
              </h4>
              <p className="text-[11px] text-muted-foreground">
                Esperadas: {match.cards.expected_cards.total_cards.toFixed(1)} ·
                Prob. roja: {match.cards.expected_cards.red_card_prob_pct} ·
                Ambos 2+: {match.cards.team_markets.both_teams_2plus_pct}
              </p>
              <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3">
                {match.cards.card_lines.slice(0, 6).map((line) => (
                  <div
                    key={line.line}
                    className="flex items-center justify-between rounded-lg border border-border/70 px-2.5 py-1.5 tabular-nums"
                  >
                    <span className="text-muted-foreground">O/U {line.line}</span>
                    <span className="font-semibold text-foreground">
                      {line.over_pct} / {line.under_pct}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </TabsContent>

          <TabsContent value="players" className="mt-3 space-y-4 text-xs">
            <div className="space-y-1">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <Activity className="size-3.5 text-teal-600" />
                Goleadores probables
              </h4>
              <ul className="divide-y divide-border/60 rounded-lg border border-border/70 px-3">
                {match.player_props.top_goalscorers.slice(0, 5).map((p) => (
                  <PlayerPropRow key={p.id} player={p} mode="goals" />
                ))}
              </ul>
            </div>

            <div className="space-y-1">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <Target className="size-3.5 text-sky-600" />
                Tiros a puerta (1+ SOT)
              </h4>
              <ul className="divide-y divide-border/60 rounded-lg border border-border/70 px-3">
                {match.player_props.top_shots_on_target.slice(0, 5).map((p) => (
                  <PlayerPropRow key={p.id} player={p} mode="sot" />
                ))}
              </ul>
            </div>

            <div className="space-y-1">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <AlertTriangle className="size-3.5 text-amber-500" />
                Candidatos a tarjeta
              </h4>
              <ul className="divide-y divide-border/60 rounded-lg border border-border/70 px-3">
                {match.player_props.top_card_candidates.slice(0, 4).map((p) => (
                  <PlayerPropRow key={p.id} player={p} mode="cards" />
                ))}
              </ul>
            </div>
          </TabsContent>

          <TabsContent value="context" className="mt-3 space-y-4 text-xs">
            <div className="space-y-2 rounded-lg border border-border p-3">
              <h4 className="font-semibold text-foreground">
                Historial H2H ({match.h2h.matches_count} partidos)
              </h4>
              {match.h2h.has_history ? (
                <>
                  <p className="text-muted-foreground">
                    {match.h2h.summary_short}
                  </p>
                  <p className="text-[11px] text-muted-foreground">
                    {match.h2h.insight}
                  </p>
                  <div className="grid grid-cols-3 gap-2 pt-1 text-center tabular-nums">
                    <div className="rounded bg-muted/50 p-1.5">
                      <p className="text-[10px] text-muted-foreground">
                        Prom. Goles
                      </p>
                      <p className="font-semibold">
                        {match.h2h.avg_total_goals.toFixed(2)}
                      </p>
                    </div>
                    <div className="rounded bg-muted/50 p-1.5">
                      <p className="text-[10px] text-muted-foreground">O2.5</p>
                      <p className="font-semibold">
                        {formatProbability(match.h2h.over_2_5_rate)}
                      </p>
                    </div>
                    <div className="rounded bg-muted/50 p-1.5">
                      <p className="text-[10px] text-muted-foreground">BTTS</p>
                      <p className="font-semibold">
                        {formatProbability(match.h2h.btts_rate)}
                      </p>
                    </div>
                  </div>
                </>
              ) : (
                <p className="text-muted-foreground">
                  Sin historial directo reciente registrado.
                </p>
              )}
            </div>

            <div className="space-y-2 rounded-lg border border-border p-3">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <Users className="size-3.5 text-rose-500" />
                Impacto de Bajas (WAR)
              </h4>
              <p className="text-[11px] text-muted-foreground tabular-nums">
                Ajuste xG: {match.short_names.home}{" "}
                {match.absences_impact.xg_deltas.xg_home_delta >= 0 ? "+" : ""}
                {match.absences_impact.xg_deltas.xg_home_delta.toFixed(2)} ·{" "}
                {match.short_names.away}{" "}
                {match.absences_impact.xg_deltas.xg_away_delta >= 0 ? "+" : ""}
                {match.absences_impact.xg_deltas.xg_away_delta.toFixed(2)}
              </p>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <p className="mb-1 font-medium text-foreground">
                    {match.short_names.home} (
                    {match.absences_impact.home_absences.length})
                  </p>
                  {match.absences_impact.home_absences.length > 0 ? (
                    <ul className="space-y-1">
                      {match.absences_impact.home_absences.map((ab) => (
                        <li
                          key={ab.id}
                          className="rounded bg-muted/40 px-2 py-1 text-[11px]"
                        >
                          <span className="font-medium">{ab.name}</span> (
                          {ab.position}) · {ab.status}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[11px] text-muted-foreground">
                      Plantilla completa
                    </p>
                  )}
                </div>

                <div>
                  <p className="mb-1 font-medium text-foreground">
                    {match.short_names.away} (
                    {match.absences_impact.away_absences.length})
                  </p>
                  {match.absences_impact.away_absences.length > 0 ? (
                    <ul className="space-y-1">
                      {match.absences_impact.away_absences.map((ab) => (
                        <li
                          key={ab.id}
                          className="rounded bg-muted/40 px-2 py-1 text-[11px]"
                        >
                          <span className="font-medium">{ab.name}</span> (
                          {ab.position}) · {ab.status}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[11px] text-muted-foreground">
                      Plantilla completa
                    </p>
                  )}
                </div>
              </div>
            </div>
          </TabsContent>
        </Tabs>
      </ResponsiveSheet>
    </>
  );
}
