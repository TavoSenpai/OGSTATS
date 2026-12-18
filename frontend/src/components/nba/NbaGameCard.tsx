import { useState } from "react";
import {
  Activity,
  ChevronRight,
  Radio,
  Scale,
  TrendingUp,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EntityLogo } from "@/components/ui/EntityLogo";
import { TermHelpBadge } from "@/components/ui/TermHelpBadge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { RecentMatchesAccordion } from "@/components/shared/RecentMatchesAccordion";
import { ResponsiveSheet } from "@/components/shared/ResponsiveSheet";
import { TrackerSaveControl } from "@/components/shared/TrackerSaveControl";
import {
  formatAmericanOdd,
  formatDecimalOdd,
  formatLocalTime,
  formatMatchup,
  formatProbability,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { NbaGame, NbaPick } from "@/types/api";

export interface NbaGameCardProps {
  game: NbaGame;
}

const PROFILE_LABELS: Record<NbaPick["pick_profile"], string> = {
  anchor: "Seguro",
  balanced: "Equilibrado",
  plus_money: "Mejor pago",
};

function formatSignedLine(value: number): string {
  if (!Number.isFinite(value)) return "--";
  return value > 0 ? `+${value.toFixed(1)}` : value.toFixed(1);
}

function toPercentWidth(value: number): number {
  if (!Number.isFinite(value) || value <= 0) return 0;
  const pct = value <= 1 ? value * 100 : value;
  return Math.max(0, Math.min(100, pct));
}

function PickProfileBadge({ profile }: { profile: NbaPick["pick_profile"] }) {
  const style =
    profile === "anchor"
      ? "border-primary/35 bg-primary/12 text-primary"
      : profile === "plus_money"
        ? "border-signal-warning-border bg-signal-warning-soft text-signal-warning"
        : "border-signal-info-border bg-signal-info-soft text-signal-info";

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold",
        style
      )}
    >
      {PROFILE_LABELS[profile]}
    </span>
  );
}

export function NbaGameCard({ game }: NbaGameCardProps) {
  const [sheetOpen, setSheetOpen] = useState(false);

  const homeName = game.home.name ?? game.home.short ?? "Local";
  const awayName = game.away.name ?? game.away.short ?? "Visita";
  const homeShort = game.home.short ?? homeName;
  const awayShort = game.away.short ?? awayName;
  const matchupTitle = formatMatchup(homeName, awayName);

  const isLive = game.state === "in" && game.live !== null;
  const isFinished = game.state === "post";
  const localTime =
    (game.local_time && game.local_time.trim()) || formatLocalTime(game.date);

  const homeWinWidth = toPercentWidth(game.analysis.win_probability.home);
  const awayWinWidth = toPercentWidth(game.analysis.win_probability.away);
  const topPicks = game.analysis.picks.slice(0, 2);

  return (
    <>
      <article
        className={cn(
          "flex flex-col gap-3.5 rounded-xl border bg-card p-4 sm:p-5 shadow-2xs",
          isLive ? "border-signal-live-border" : "border-border"
        )}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-1.5">
            {game.league_logo ? (
              <EntityLogo
                src={game.league_logo}
                name="NBA"
                kind="league"
                size={16}
              />
            ) : null}
            {isLive && game.live ? (
              <Badge variant="destructive" className="gap-1 text-[11px]">
                <Radio className="size-3 animate-pulse" />
                {game.live.detail ||
                  `Q${game.live.period} ${game.live.display_clock}`}
              </Badge>
            ) : isFinished ? (
              <Badge variant="secondary" className="text-[11px]">
                Finalizado
              </Badge>
            ) : null}
          </div>
          {game.venue ? (
            <span className="truncate text-muted-foreground">{game.venue}</span>
          ) : null}
        </div>

        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2.5">
          <div className="min-w-0 space-y-0.5">
            <div className="flex min-w-0 items-center gap-1.5">
              <EntityLogo src={game.home_logo} name={homeName} size={20} />
              <p className="truncate font-heading text-sm font-bold text-foreground">
                {homeName}
              </p>
            </div>
            <p className="font-mono text-xs text-muted-foreground tabular-nums">
              {game.home.record || "--"} · Ataque {game.ratings.home_off.toFixed(1)}
            </p>
          </div>

          <div className="flex flex-col items-center justify-center rounded-lg bg-surface-callout px-3 py-1.5 text-center tabular-nums">
            {game.live ? (
              <span
                className={cn(
                  "font-mono text-base font-extrabold",
                  isLive
                    ? "text-signal-live"
                    : "text-foreground"
                )}
              >
                {game.live.home_score} - {game.live.away_score}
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
              Proy {game.analysis.projected_score.home.toFixed(0)} -{" "}
              {game.analysis.projected_score.away.toFixed(0)}
            </span>
          </div>

          <div className="min-w-0 space-y-0.5 text-right">
            <div className="flex min-w-0 items-center justify-end gap-1.5">
              <p className="truncate font-heading text-sm font-bold text-foreground">
                {awayName}
              </p>
              <EntityLogo src={game.away_logo} name={awayName} size={20} />
            </div>
            <p className="font-mono text-xs text-muted-foreground tabular-nums">
              Ataque {game.ratings.away_off.toFixed(1)} · {game.away.record || "--"}
            </p>
          </div>
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-foreground">
              {homeShort}{" "}
              <strong className="font-mono text-prob-home tabular-nums">
                {game.analysis.win_probability.home_pct}
              </strong>
            </span>
            <span className="font-medium text-foreground">
              <strong className="font-mono text-prob-away tabular-nums">
                {game.analysis.win_probability.away_pct}
              </strong>{" "}
              {awayShort}
            </span>
          </div>
          <div
            className="flex h-2.5 w-full overflow-hidden rounded-full bg-muted"
            role="img"
            aria-label={`Probabilidad de victoria: ${homeShort} ${game.analysis.win_probability.home_pct}, ${awayShort} ${game.analysis.win_probability.away_pct}`}
          >
            <div
              className="h-full bg-prob-home"
              style={{ width: `${homeWinWidth}%` }}
            />
            <div
              className="h-full bg-prob-away"
              style={{ width: `${awayWinWidth}%` }}
            />
          </div>
          <div className="flex items-center justify-between font-mono text-xs text-muted-foreground tabular-nums">
            <span>
              ML {formatDecimalOdd(game.analysis.win_probability.home_odd)} (
              {formatAmericanOdd(null, game.analysis.win_probability.home_odd)})
            </span>
            <span>
              ML {formatDecimalOdd(game.analysis.win_probability.away_odd)} (
              {formatAmericanOdd(null, game.analysis.win_probability.away_odd)})
            </span>
          </div>
        </div>

        <div className="grid grid-cols-3 gap-1.5 rounded-lg bg-surface-callout p-2.5 text-center text-xs tabular-nums">
          <div>
            <p className="text-[11px] text-muted-foreground">
              Spread {homeShort}
            </p>
            <p className="font-mono font-semibold text-foreground">
              {formatSignedLine(game.analysis.spread.home_line)} (
              {game.analysis.spread.home_cover_pct})
            </p>
          </div>
          <div>
            <p className="text-[11px] text-muted-foreground">
              Total O/U {game.analysis.total.line.toFixed(1)}
            </p>
            <p className="font-mono font-semibold text-foreground">
              O {game.analysis.total.over_pct}
            </p>
          </div>
          <div>
            <p className="text-[11px] text-muted-foreground">Proy. Total</p>
            <p className="font-mono font-semibold text-foreground">
              {game.analysis.projected_score.total.toFixed(1)} pts
            </p>
          </div>
        </div>

        {topPicks.length > 0 ? (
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
                    {pick.market} · {pick.confidence_label}
                  </p>
                </div>
                <div className="w-28 shrink-0 text-right font-mono tabular-nums">
                  <p className="font-bold text-primary">{pick.probability_pct}</p>
                  <p className="text-xs text-muted-foreground">
                    {formatDecimalOdd(pick.fair_odd)} (
                    {formatAmericanOdd(pick.american_odd, pick.fair_odd)})
                  </p>
                </div>
              </div>
            ))}
          </div>
        ) : null}

        <div className="mt-auto flex items-center justify-between gap-2 pt-1">
          <span className="font-mono text-xs text-muted-foreground tabular-nums">
            Margen esp.: {formatSignedLine(game.analysis.expected_margin)}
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
            <EntityLogo src={game.home_logo} name={homeName} size={20} />
            <span className="truncate">{homeName}</span>
            <span className="text-xs font-normal text-muted-foreground">vs</span>
            <span className="truncate">{awayName}</span>
            <EntityLogo src={game.away_logo} name={awayName} size={20} />
          </span>
        }
        description={`${game.local_date}${game.venue ? ` · ${game.venue}` : ""}`}
        className="sm:max-w-2xl"
      >
        <Tabs defaultValue="picks" className="w-full">
          <TabsList className="grid w-full grid-cols-3">
            <TabsTrigger value="picks">Picks</TabsTrigger>
            <TabsTrigger value="markets">Mercados y 1H</TabsTrigger>
            <TabsTrigger value="ratings">Ratings</TabsTrigger>
          </TabsList>

          <TabsContent value="picks" className="mt-3 space-y-3">
            {game.analysis.picks.length > 0 ? (
              game.analysis.picks.map((pick) => (
                <div
                  key={pick.id}
                  className="space-y-2 rounded-lg border border-border p-3 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <PickProfileBadge profile={pick.pick_profile} />
                        {pick.is_official ? (
                          <Badge variant="secondary" className="text-[10px]">
                            Oficial
                          </Badge>
                        ) : null}
                      </div>
                      <p className="font-bold text-foreground">
                        {pick.selection}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {pick.market} · {pick.confidence_label}
                      </p>
                    </div>
                    <div className="shrink-0 text-right tabular-nums">
                      <p className="font-bold text-primary">
                        {pick.probability_pct}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {formatDecimalOdd(pick.fair_odd)} (
                        {formatAmericanOdd(pick.american_odd, pick.fair_odd)})
                      </p>
                    </div>
                  </div>

                  <TrackerSaveControl
                    sport="nba"
                    league="NBA"
                    matchId={game.id}
                    homeTeam={homeName}
                    awayTeam={awayName}
                    matchDate={game.date}
                    category={pick.market}
                    market={pick.market}
                    selection={pick.selection}
                    userOdd={Number(pick.fair_odd ?? 1.8)}
                    pickKey={pick.id}
                    compact
                  />

                  {pick.trend_dots && pick.trend_dots.length > 0 ? (
                    <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
                      <div className="flex items-center gap-1" aria-hidden="true">
                        {pick.trend_dots.map((dot, idx) => (
                          <span
                            key={idx}
                            className={cn(
                              "size-2 rounded-full",
                              dot > 0 ? "bg-signal-positive" : "bg-signal-negative/75"
                            )}
                          />
                        ))}
                      </div>
                      {pick.trend_label ? <span>{pick.trend_label}</span> : null}
                    </div>
                  ) : null}

                  {(pick.recent_matches.length > 0 ||
                    (pick.home_recent_matches &&
                      pick.home_recent_matches.length > 0) ||
                    (pick.away_recent_matches &&
                      pick.away_recent_matches.length > 0)) ? (
                    <RecentMatchesAccordion
                      matches={pick.recent_matches}
                      homeMatches={
                        pick.home_recent_matches ??
                        pick.team_comparison?.home.matches
                      }
                      awayMatches={
                        pick.away_recent_matches ??
                        pick.team_comparison?.away.matches
                      }
                      homeLabel={pick.team_comparison?.home.team ?? homeShort}
                      awayLabel={pick.team_comparison?.away.team ?? awayShort}
                      homeCondition={pick.team_comparison?.home.condition_label}
                      awayCondition={pick.team_comparison?.away.condition_label}
                      leagueCode="NBA"
                    />
                  ) : null}
                </div>
              ))
            ) : (
              <p className="py-6 text-center text-xs text-muted-foreground">
                Sin picks recomendados para este juego.
              </p>
            )}
          </TabsContent>

          <TabsContent value="markets" className="mt-3 space-y-4 text-xs">
            <div className="space-y-2 rounded-lg border border-border p-3">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <Scale className="size-3.5 text-primary" />
                Juego Completo
              </h4>
              <div className="grid grid-cols-2 gap-2 tabular-nums">
                <div className="rounded-lg bg-muted/40 p-2.5">
                  <p className="text-[11px] text-muted-foreground">
                    Spread ({homeShort}{" "}
                    {formatSignedLine(game.analysis.spread.home_line)})
                  </p>
                  <p className="mt-0.5 font-semibold text-foreground">
                    {homeShort}: {game.analysis.spread.home_cover_pct} ·{" "}
                    {awayShort}: {game.analysis.spread.away_cover_pct}
                  </p>
                </div>
                <div className="rounded-lg bg-muted/40 p-2.5">
                  <p className="text-[11px] text-muted-foreground">
                    Total (Línea {game.analysis.total.line.toFixed(1)})
                  </p>
                  <p className="mt-0.5 font-semibold text-foreground">
                    Over {game.analysis.total.over_pct} · Under{" "}
                    {game.analysis.total.under_pct}
                  </p>
                </div>
              </div>
            </div>

            <div className="space-y-2 rounded-lg border border-border p-3">
              <h4 className="flex items-center gap-1.5 font-semibold text-foreground">
                <TrendingUp className="size-3.5 text-signal-info" />
                Primera Mitad (1H)
              </h4>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 tabular-nums">
                <div className="rounded-lg bg-muted/40 p-2.5">
                  <p className="text-[10px] text-muted-foreground">
                    ML 1H ({homeShort} / {awayShort})
                  </p>
                  <p className="font-semibold text-foreground">
                    {formatProbability(
                      game.analysis.first_half.win_probability.home
                    )}{" "}
                    /{" "}
                    {formatProbability(
                      game.analysis.first_half.win_probability.away
                    )}
                  </p>
                </div>
                <div className="rounded-lg bg-muted/40 p-2.5">
                  <p className="text-[10px] text-muted-foreground">
                    Spread 1H ({formatSignedLine(game.analysis.first_half.spread.home_line)})
                  </p>
                  <p className="font-semibold text-foreground">
                    Cover:{" "}
                    {formatProbability(
                      game.analysis.first_half.spread.home_cover
                    )}
                  </p>
                </div>
                <div className="rounded-lg bg-muted/40 p-2.5">
                  <p className="text-[10px] text-muted-foreground">
                    Total 1H (O/U {game.analysis.first_half.total.line.toFixed(1)})
                  </p>
                  <p className="font-semibold text-foreground">
                    O {formatProbability(game.analysis.first_half.total.over)} · U{" "}
                    {formatProbability(game.analysis.first_half.total.under)}
                  </p>
                </div>
              </div>
            </div>
          </TabsContent>

          <TabsContent value="ratings" className="mt-3 space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-3 tabular-nums">
              <div className="space-y-1.5 rounded-lg border border-border p-3">
                <p className="font-semibold text-foreground">{homeName}</p>
                <p className="text-muted-foreground">
                  Récord: <strong className="text-foreground">{game.home.record || "--"}</strong>
                </p>
                <p className="text-muted-foreground">
                  <span className="inline-flex items-center gap-1">
                    <span>Ataque</span>
                    <TermHelpBadge term="ataque_nba" />
                  </span>
                  :{" "}
                  <strong className="text-foreground">
                    {game.ratings.home_off.toFixed(1)}
                  </strong>
                </p>
                <p className="text-muted-foreground">
                  Rating Defensivo:{" "}
                  <strong className="text-foreground">
                    {game.ratings.home_def.toFixed(1)}
                  </strong>
                </p>
              </div>

              <div className="space-y-1.5 rounded-lg border border-border p-3">
                <p className="font-semibold text-foreground">{awayName}</p>
                <p className="text-muted-foreground">
                  Récord: <strong className="text-foreground">{game.away.record || "--"}</strong>
                </p>
                <p className="text-muted-foreground">
                  <span className="inline-flex items-center gap-1">
                    <span>Ataque</span>
                    <TermHelpBadge term="ataque_nba" />
                  </span>
                  :{" "}
                  <strong className="text-foreground">
                    {game.ratings.away_off.toFixed(1)}
                  </strong>
                </p>
                <p className="text-muted-foreground">
                  Rating Defensivo:{" "}
                  <strong className="text-foreground">
                    {game.ratings.away_def.toFixed(1)}
                  </strong>
                </p>
              </div>
            </div>

            {game.live ? (
              <div className="flex items-center justify-between rounded-lg border border-border/70 bg-muted/40 px-3 py-2 tabular-nums">
                <span className="inline-flex items-center gap-1.5 font-medium text-foreground">
                  <Activity className="size-3.5 text-primary" />
                  Estado en juego
                </span>
                <span className="text-muted-foreground">
                  {game.live.detail} · {game.live.elapsed_minutes.toFixed(1)} min
                </span>
              </div>
            ) : null}
          </TabsContent>
        </Tabs>
      </ResponsiveSheet>
    </>
  );
}
