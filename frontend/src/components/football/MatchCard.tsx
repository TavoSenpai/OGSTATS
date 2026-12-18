import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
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
import { EntityLogo } from "@/components/ui/EntityLogo";
import { TermHelpBadge } from "@/components/ui/TermHelpBadge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ProbabilityBar1X2 } from "@/components/shared/ProbabilityBar1X2";
import { RecentMatchesAccordion } from "@/components/shared/RecentMatchesAccordion";
import { ResponsiveSheet } from "@/components/shared/ResponsiveSheet";
import { TrackerSaveControl } from "@/components/shared/TrackerSaveControl";
import {
  filterRedundantEvidenceTags,
  formatDecimalOdd,
  formatLocalTime,
  formatMatchup,
  formatProbability,
  formatStatCopy,
  getLiveCornersCardsSummary,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { MatchReport, PlayerPropProjection } from "@/types/api";

export interface MatchCardProps {
  match: MatchReport;
  showLeagueBadge?: boolean;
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
            ? "bg-signal-positive-soft text-signal-positive"
            : upper === "D" || upper === "E"
              ? "bg-signal-neutral-soft text-signal-neutral"
              : "bg-signal-live-soft text-signal-live";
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
      ? `Goles esp. ${player.goalscoring.xg.toFixed(2)} · 1er gol ${player.goalscoring.first_scorer_pct}`
      : mode === "sot"
        ? `Tiros ${player.shooting.expected_shots.toFixed(1)} · A puerta ${player.shooting.expected_sot.toFixed(1)}`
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
      <span className="shrink-0 font-mono font-bold text-primary tabular-nums">
        {mainStat}
      </span>
    </li>
  );
}

export function MatchCard({ match, showLeagueBadge = false }: MatchCardProps) {
  const [sheetOpen, setSheetOpen] = useState(false);

  const isLive = match.status_state === "in" && match.live_progression !== null;
  const isFinished = match.status_state === "post";
  const matchupTitle = formatMatchup(match.home_team, match.away_team);
  const localTime = match.time_valid
    ? (match.local_time && match.local_time.trim()) || formatLocalTime(match.date)
    : "";
  const topPicks = match.recommended_picks.slice(0, 2);
  const liveScore = isLive ? match.live_progression?.score : null;
  const o25AlreadyHit = Boolean(liveScore && liveScore.home + liveScore.away >= 3);
  const bttsAlreadyHit = Boolean(liveScore && liveScore.home > 0 && liveScore.away > 0);

  return (
    <>
      <article
        className={cn(
          "flex flex-col gap-3.5 rounded-xl border bg-card p-4 sm:p-5 shadow-2xs",
          isLive ? "border-signal-live-border" : "border-border"
        )}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            {showLeagueBadge ? (
              <Badge variant="secondary" className="gap-1 text-[11px]">
                <EntityLogo
                  src={match.league_logo}
                  name={match.league_name}
                  kind="league"
                  size={16}
                />
                <span className="truncate">{match.league_name}</span>
              </Badge>
            ) : null}
            {isLive && match.live_progression ? (
              <Badge variant="destructive" className="gap-1 rounded-lg text-[11px]">
                <Radio className="size-3 animate-pulse motion-reduce:animate-none" />
                {match.live_progression.display_clock} ·{" "}
                {match.live_progression.phase_label}
              </Badge>
            ) : isFinished ? (
              <Badge variant="secondary" className="text-[11px]">
                Finalizado
              </Badge>
            ) : null}

            {match.is_high_stakes ? (
              <Badge
                variant="outline"
                className="gap-1 border-signal-warning-border bg-signal-warning-soft text-[11px] text-signal-warning"
              >
                <Flame className="size-3" />
                Alta tensión
              </Badge>
            ) : null}
          </div>

          <span className="truncate text-muted-foreground">{match.stage}</span>
        </div>

        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2.5">
          <div className="min-w-0 space-y-1">
            <div className="flex min-w-0 items-center gap-1.5">
              <EntityLogo
                src={match.home_logo}
                name={match.home_team}
                size={20}
              />
              <p className="truncate font-heading text-sm font-bold text-foreground">
                {match.home_team}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <FormPills form={match.team_forms.home} />
              <span className="font-mono text-xs text-muted-foreground tabular-nums">
                Fuerza {Math.round(match.elo_ratings.home)}
              </span>
            </div>
          </div>

          <div className="flex flex-col items-center justify-center rounded-lg bg-surface-callout px-3 py-1.5 text-center tabular-nums">
            {isLive && match.live_progression ? (
              <span className="font-mono text-base font-extrabold text-signal-live">
                {match.live_progression.score.display}
              </span>
            ) : isFinished && match.final_score ? (
              <span className="font-mono text-base font-extrabold text-foreground">
                {match.final_score.display}
              </span>
            ) : (
              <div className="flex flex-col items-center">
                <span className="text-xs font-bold text-muted-foreground">
                  vs
                </span>
                {localTime ? (
                  <span className="font-mono text-xs font-semibold text-foreground tabular-nums">
                    {localTime}
                  </span>
                ) : null}
              </div>
            )}
            <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
              Goles esp. {match.prediction.expected_goals.home.toFixed(2)} -{" "}
              {match.prediction.expected_goals.away.toFixed(2)}
            </span>
          </div>

          <div className="min-w-0 space-y-1 text-right">
            <div className="flex min-w-0 items-center justify-end gap-1.5">
              <p className="truncate font-heading text-sm font-bold text-foreground">
                {match.away_team}
              </p>
              <EntityLogo
                src={match.away_logo}
                name={match.away_team}
                size={20}
              />
            </div>
            <div className="flex flex-wrap items-center justify-end gap-1.5">
              <span className="font-mono text-xs text-muted-foreground tabular-nums">
                Fuerza {Math.round(match.elo_ratings.away)}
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

        <div className="grid grid-cols-4 gap-1.5 rounded-lg bg-surface-callout p-2.5 text-center text-xs tabular-nums">
          <div>
            <p className="text-[11px] text-muted-foreground">O2.5</p>
            {o25AlreadyHit ? (
              <p className="font-mono font-semibold text-signal-positive">
                ✓ Cumplido
              </p>
            ) : (
              <p className="font-mono font-semibold text-foreground">
                {match.prediction.goals_markets.over_2_5_pct}
              </p>
            )}
          </div>
          <div>
            <p className="text-[11px] text-muted-foreground">Ambos</p>
            {bttsAlreadyHit ? (
              <p className="font-mono font-semibold text-signal-positive">
                ✓ Cumplido
              </p>
            ) : (
              <p className="font-mono font-semibold text-foreground">
                {match.prediction.goals_markets.btts_yes_pct}
              </p>
            )}
          </div>
          <div>
            <p className="text-[11px] text-muted-foreground">Córners</p>
            <p className="font-mono font-semibold text-foreground">
              {match.corners.expected.total.toFixed(1)}
            </p>
          </div>
          <div>
            <p className="text-[11px] text-muted-foreground">Tarjetas</p>
            <p className="font-mono font-semibold text-foreground">
              {match.cards.expected_cards.total_cards.toFixed(1)}
            </p>
          </div>
        </div>

        {isLive && match.live_progression
          ? (() => {
              const live = getLiveCornersCardsSummary(match.live_progression);
              return (
                <div className="flex flex-wrap items-center gap-1.5 font-mono text-xs tabular-nums">
                  <span className="inline-flex items-center gap-1 rounded-md border border-border/70 bg-surface-callout px-2 py-0.5 text-foreground">
                    <Flag className="size-3 shrink-0 text-signal-info" />
                    {live.cornersActual} ({live.cornersHome}-{live.cornersAway}) · Proy.{" "}
                    {live.cornersProy.toFixed(1)}
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-md border border-border/70 bg-surface-callout px-2 py-0.5 text-foreground">
                    <ShieldAlert className="size-3 shrink-0 text-signal-warning" />
                    {live.cardsActual} ({live.cardsH}-{live.cardsA}) · Proy.{" "}
                    {live.cardsProy.toFixed(1)}
                    {live.reds > 0 ? (
                      <span className="ml-1 inline-flex items-center gap-0.5 text-signal-live">
                        · {live.reds}R
                      </span>
                    ) : null}
                  </span>
                </div>
              );
            })()
          : null}

        {isFinished && match.picks_summary ? (
          <div className="flex items-center justify-between rounded-lg border border-border/70 bg-surface-callout px-3 py-2 text-xs">
            <span className="font-medium text-foreground">
              Picks liquidados
            </span>
            <span className="font-mono font-semibold tabular-nums text-signal-positive">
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
                className="flex items-center justify-between gap-2 rounded-lg border border-border/70 bg-surface-callout px-3 py-2.5 text-xs"
              >
                <div className="min-w-0">
                  <p className="truncate font-semibold text-foreground">
                    {pick.selection}
                  </p>
                  <p className="truncate text-xs text-muted-foreground">
                    {pick.market_label} · {pick.confidence_label}
                  </p>
                </div>
                <div className="shrink-0 text-right font-mono tabular-nums">
                  <p
                    className={cn(
                      "font-bold",
                      pick.probability >= 0.7
                        ? "text-signal-positive"
                        : "text-foreground"
                    )}
                  >
                    {pick.probability_pct}
                  </p>
                  <p className="text-[11px] text-muted-foreground">
                    Cuota justa {formatDecimalOdd(pick.fair_odd)}
                  </p>
                </div>
              </div>
            ))}
          </div>
        ) : null}

        <div className="mt-auto flex items-center justify-between gap-2 pt-1">
          <span className="truncate text-xs text-muted-foreground">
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
        title={
          <span
            aria-label={matchupTitle}
            className="inline-flex min-w-0 flex-wrap items-center gap-1.5"
          >
            <EntityLogo
              src={match.home_logo}
              name={match.home_team}
              size={20}
            />
            <span className="truncate">{match.home_team}</span>
            <span className="text-xs font-normal text-muted-foreground">vs</span>
            <span className="truncate">{match.away_team}</span>
            <EntityLogo
              src={match.away_logo}
              name={match.away_team}
              size={20}
            />
          </span>
        }
        description={`${match.league_name} · ${match.local_date}${match.venue ? ` · ${match.venue}` : ""}`}
        className="sm:max-w-2xl"
      >
        <Tabs defaultValue="picks" className="w-full">
          <TabsList className="grid w-full grid-cols-4">
            <TabsTrigger value="picks">Picks</TabsTrigger>
            <TabsTrigger value="markets">Mercados</TabsTrigger>
            <TabsTrigger value="players">Jugadores</TabsTrigger>
            <TabsTrigger value="context">Historial / Bajas</TabsTrigger>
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
                        <CheckCircle2 className="size-4 text-signal-positive" />
                      ) : sp.status === "lost" ? (
                        <XCircle className="size-4 text-signal-negative" />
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
                        <p className="flex flex-wrap items-center gap-1.5 font-bold text-foreground">
                          <span>{pick.selection}</span>
                          {pick.risk_tier === "alto" ? (
                            <Badge
                              variant="outline"
                              className="rounded-md border-signal-warning-border bg-signal-warning-soft text-[10px] font-semibold text-signal-warning"
                            >
                              Mayor riesgo
                            </Badge>
                          ) : null}
                        </p>
                        <p className="text-[11px] text-muted-foreground">
                          {pick.market_label} · {pick.confidence_label}
                        </p>
                      </div>
                      <div className="text-right font-mono tabular-nums">
                        <p
                          className={cn(
                            "font-bold",
                            pick.probability >= 0.7
                              ? "text-signal-positive"
                              : "text-foreground"
                          )}
                        >
                          {pick.probability_pct}
                        </p>
                        <p className="text-[11px] text-muted-foreground">
                          Cuota justa {formatDecimalOdd(pick.fair_odd)}
                        </p>
                      </div>
                    </div>

                    <TrackerSaveControl
                      sport="football"
                      league={match.league_code}
                      matchId={match.id}
                      homeTeam={match.home_team}
                      awayTeam={match.away_team}
                      matchDate={match.date}
                      category={pick.category}
                      market={pick.market_label}
                      selection={pick.selection}
                      userOdd={Number(pick.fair_odd ?? 1.8)}
                      pickKey={pick.id}
                      compact
                    />

                    {pick.rationale ? (
                      <p className="leading-relaxed text-muted-foreground">
                        {formatStatCopy(pick.rationale)}
                      </p>
                    ) : null}

                    {pick.ai_summary ? (
                      <p className="rounded-md border border-border/70 bg-muted/35 px-2.5 py-1.5 text-[11px] leading-relaxed text-foreground/90">
                        {formatStatCopy(pick.ai_summary)}
                      </p>
                    ) : null}

                    {pick.context_alert &&
                    (pick.context_alert.impacto_bajas !== "bajo" ||
                      pick.context_alert.riesgo_rotacion !== "bajo") ? (
                      <p className="flex items-start gap-1.5 rounded-md border border-signal-warning-border bg-signal-warning-soft px-2.5 py-1.5 text-[11px] text-signal-warning">
                        <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
                        <span>{pick.context_alert.nota_breve}</span>
                      </p>
                    ) : null}

                    {(() => {
                      const visibleTags = filterRedundantEvidenceTags(
                        pick.evidence_tags,
                        Boolean(match.prediction?.expected_goals)
                      );
                      return visibleTags.length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {visibleTags.map((tag, idx) => (
                            <span
                              key={`${tag}-${idx}`}
                              className="rounded bg-muted px-2 py-0.5 text-[10px] text-muted-foreground"
                            >
                              {tag}
                            </span>
                          ))}
                        </div>
                      ) : null;
                    })()}

                    {pick.value_alternative ? (
                      <div className="space-y-2 rounded-lg border border-signal-warning-border bg-signal-warning-soft px-2.5 py-2 text-[11px]">
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="font-semibold text-signal-warning">
                              Sugerencia alternativa
                            </p>
                            <p className="font-bold text-foreground">
                              {pick.value_alternative.selection}
                            </p>
                          </div>
                          <div className="shrink-0 text-right font-mono tabular-nums">
                            <p className="font-bold text-signal-warning">
                              {pick.value_alternative.probability_pct}
                            </p>
                            <p className="text-[10px] text-muted-foreground">
                              Cuota justa {formatDecimalOdd(pick.value_alternative.fair_odd)}
                            </p>
                          </div>
                        </div>
                        <TrackerSaveControl
                          sport="football"
                          league={match.league_code}
                          matchId={match.id}
                          homeTeam={match.home_team}
                          awayTeam={match.away_team}
                          matchDate={match.date}
                          category={pick.value_alternative.category ?? pick.category}
                          market={pick.value_alternative.market_label}
                          selection={pick.value_alternative.selection}
                          userOdd={Number(pick.value_alternative.fair_odd ?? 1.8)}
                          pickKey={pick.value_alternative.pick_key ?? undefined}
                          spec={pick.value_alternative.spec ?? undefined}
                          compact
                        />
                      </div>
                    ) : null}

                    {(pick.recent_matches?.length ||
                      pick.home_recent_matches?.length ||
                      pick.away_recent_matches?.length) ? (
                      <RecentMatchesAccordion
                        matches={pick.recent_matches ?? []}
                        homeMatches={
                          pick.home_recent_matches ??
                          pick.team_comparison?.home.matches
                        }
                        awayMatches={
                          pick.away_recent_matches ??
                          pick.team_comparison?.away.matches
                        }
                        homeLabel={
                          pick.team_comparison?.home.team ??
                          match.short_names.home
                        }
                        awayLabel={
                          pick.team_comparison?.away.team ??
                          match.short_names.away
                        }
                        homeCondition={
                          pick.team_comparison?.home.condition_label
                        }
                        awayCondition={
                          pick.team_comparison?.away.condition_label
                        }
                        leagueCode={match.league_code}
                      />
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
                <Target className="size-3.5 text-primary" />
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
                  <p className="text-[10px] text-muted-foreground">
                    Ambos Marcan: Sí
                  </p>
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
                      <strong className="text-primary">
                        {s.percentage}
                      </strong>
                    </span>
                  ))}
                </div>
              ) : null}
            </div>

            <div className="space-y-2">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <Flag className="size-3.5 text-signal-info" />
                Córners (Esperados: {match.corners.expected.home.toFixed(1)} -{" "}
                {match.corners.expected.away.toFixed(1)})
              </h4>
              {isLive && match.live_progression
                ? (() => {
                    const live = getLiveCornersCardsSummary(
                      match.live_progression
                    );
                    const pct = Math.min(
                      100,
                      (live.cornersActual / Math.max(live.cornersProy, 1)) * 100
                    );
                    return (
                      <div className="space-y-1.5 rounded-lg border border-border/70 bg-muted/35 p-2.5">
                        <div className="flex items-center justify-between gap-2 font-mono text-xs tabular-nums">
                          <span className="font-semibold text-foreground">
                            Actual {live.cornersActual} ({live.cornersHome}-
                            {live.cornersAway})
                          </span>
                          <span className="text-muted-foreground">
                            Proy. final {live.cornersProy.toFixed(1)}
                          </span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
                          <div
                            className="h-full rounded-full bg-signal-info"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })()
                : null}
              <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3">
                {match.corners.total_lines.slice(0, 6).map((line) => {
                  const live =
                    isLive && match.live_progression
                      ? getLiveCornersCardsSummary(match.live_progression)
                      : null;
                  const hitLive = live ? live.cornersActual > line.line : false;
                  const projLive =
                    !hitLive && live ? live.cornersProy > line.line : false;
                  return (
                    <div
                      key={line.line}
                      className={cn(
                        "flex items-center justify-between rounded-lg border px-2.5 py-1.5 tabular-nums",
                        hitLive
                          ? "border-signal-positive-border bg-signal-positive-soft text-signal-positive"
                          : projLive
                            ? "border-signal-info-border bg-signal-info-soft"
                            : "border-border/70"
                      )}
                    >
                      <span
                        className={cn(
                          hitLive ? "font-semibold" : "text-muted-foreground"
                        )}
                      >
                        O/U {line.line}
                      </span>
                      <span className="font-semibold text-foreground">
                        {line.over_pct} / {line.under_pct}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="space-y-2">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <ShieldAlert className="size-3.5 text-signal-warning" />
                Tarjetas · Árbitro: {match.cards.referee.name} (
                {match.cards.referee.strictness})
              </h4>
              <p className="text-xs text-muted-foreground">
                Esperadas: {match.cards.expected_cards.total_cards.toFixed(1)} ·
                Prob. roja: {match.cards.expected_cards.red_card_prob_pct} ·
                Ambos 2+: {match.cards.team_markets.both_teams_2plus_pct}
              </p>
              {isLive && match.live_progression
                ? (() => {
                    const live = getLiveCornersCardsSummary(
                      match.live_progression
                    );
                    const pct = Math.min(
                      100,
                      (live.cardsActual / Math.max(live.cardsProy, 1)) * 100
                    );
                    return (
                      <div className="space-y-1.5 rounded-lg border border-border/70 bg-muted/35 p-2.5">
                        <div className="flex items-center justify-between gap-2 font-mono text-xs tabular-nums">
                          <span className="font-semibold text-foreground">
                            Actual {live.cardsActual} ({live.cardsH}-
                            {live.cardsA})
                          </span>
                          <span className="text-muted-foreground">
                            Proy. final {live.cardsProy.toFixed(1)}
                          </span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
                          <div
                            className="h-full rounded-full bg-signal-warning"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })()
                : null}
              <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3">
                {match.cards.card_lines.slice(0, 6).map((line) => {
                  const live =
                    isLive && match.live_progression
                      ? getLiveCornersCardsSummary(match.live_progression)
                      : null;
                  const hitLive = live ? live.cardsActual > line.line : false;
                  const projLive =
                    !hitLive && live ? live.cardsProy > line.line : false;
                  return (
                    <div
                      key={line.line}
                      className={cn(
                        "flex items-center justify-between rounded-lg border px-2.5 py-1.5 tabular-nums",
                        hitLive
                          ? "border-signal-positive-border bg-signal-positive-soft text-signal-positive"
                          : projLive
                            ? "border-signal-warning-border bg-signal-warning-soft"
                            : "border-border/70"
                      )}
                    >
                      <span
                        className={cn(
                          hitLive ? "font-semibold" : "text-muted-foreground"
                        )}
                      >
                        O/U {line.line}
                      </span>
                      <span className="font-semibold text-foreground">
                        {line.over_pct} / {line.under_pct}
                      </span>
                    </div>
                  );
                })}
              </div>
              {isLive && match.live_progression
                ? (() => {
                    const cardEvents = (
                      match.live_progression.events ?? []
                    ).filter(
                      (ev) =>
                        ev.event_type === "YELLOW_CARD" ||
                        ev.event_type === "RED_CARD"
                    );
                    if (cardEvents.length === 0) return null;
                    return (
                      <ul className="space-y-1 rounded-lg border border-border/60 bg-muted/25 px-2.5 py-2 text-[11px]">
                        {cardEvents.map((ev, idx) => (
                          <li
                            key={`${ev.minute_display}-${ev.player_name}-${idx}`}
                            className="flex items-center gap-2"
                          >
                            <span className="w-8 shrink-0 font-mono text-muted-foreground tabular-nums">
                              {ev.minute_display}
                            </span>
                            <span
                              className={cn(
                                "size-2 shrink-0 rounded-full",
                                ev.event_type === "RED_CARD"
                                  ? "bg-signal-live"
                                  : "bg-signal-warning"
                              )}
                            />
                            <span className="min-w-0 truncate font-medium text-foreground">
                              {ev.player_name}
                            </span>
                            <span className="shrink-0 text-muted-foreground">
                              (
                              {ev.team_side === "HOME"
                                ? match.short_names.home
                                : match.short_names.away}
                              )
                            </span>
                          </li>
                        ))}
                      </ul>
                    );
                  })()
                : null}
            </div>
          </TabsContent>

          <TabsContent value="players" className="mt-3 space-y-4 text-xs">
            <div className="space-y-1">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <Activity className="size-3.5 text-primary" />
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
                <Target className="size-3.5 text-signal-info" />
                Tiros a puerta (1+ a puerta)
              </h4>
              <ul className="divide-y divide-border/60 rounded-lg border border-border/70 px-3">
                {match.player_props.top_shots_on_target.slice(0, 5).map((p) => (
                  <PlayerPropRow key={p.id} player={p} mode="sot" />
                ))}
              </ul>
            </div>

            <div className="space-y-1">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <AlertTriangle className="size-3.5 text-signal-warning" />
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
                Historial directo ({match.h2h.matches_count} partidos)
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
                      <p className="text-[10px] text-muted-foreground">
                        Ambos Marcan
                      </p>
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
                <Users className="size-3.5 text-signal-live" />
                <span>Impacto de bajas</span>
                <TermHelpBadge term="bajas" />
              </h4>
              <p className="text-[11px] text-muted-foreground tabular-nums">
                Ajuste goles esp.: {match.short_names.home}{" "}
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
