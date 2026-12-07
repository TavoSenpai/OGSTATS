import { useState } from "react";
import {
  Activity,
  ChevronRight,
  Clock,
  Radio,
  Scale,
  TrendingUp,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { RecentMatchesAccordion } from "@/components/shared/RecentMatchesAccordion";
import { ResponsiveSheet } from "@/components/shared/ResponsiveSheet";
import {
  formatAmericanOdd,
  formatDecimalOdd,
  formatMatchup,
  formatProbability,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { NbaGame, NbaPick } from "@/types/api";

export interface NbaGameCardProps {
  game: NbaGame;
}

const PROFILE_LABELS: Record<NbaPick["pick_profile"], string> = {
  anchor: "Ancla",
  balanced: "Equilibrado",
  plus_money: "Plus Money",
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
      ? "border-teal-600/30 bg-teal-600/10 text-teal-700 dark:text-teal-300"
      : profile === "plus_money"
        ? "border-amber-600/30 bg-amber-600/10 text-amber-700 dark:text-amber-300"
        : "border-sky-600/30 bg-sky-600/10 text-sky-700 dark:text-sky-300";

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold",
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

  const homeWinWidth = toPercentWidth(game.analysis.win_probability.home);
  const awayWinWidth = toPercentWidth(game.analysis.win_probability.away);
  const topPicks = game.analysis.picks.slice(0, 2);

  return (
    <>
      <article
        className={cn(
          "flex flex-col gap-3 rounded-xl border bg-card p-4 shadow-2xs transition-colors hover:border-teal-600/40",
          isLive ? "border-rose-500/50" : "border-border"
        )}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
          <div className="flex items-center gap-1.5">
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
            ) : (
              <span className="inline-flex items-center gap-1 text-muted-foreground tabular-nums">
                <Clock className="size-3" />
                {game.local_date}
              </span>
            )}
          </div>
          {game.venue ? (
            <span className="truncate text-muted-foreground">{game.venue}</span>
          ) : null}
        </div>

        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2">
          <div className="min-w-0 space-y-0.5">
            <p className="truncate font-heading text-sm font-bold text-foreground">
              {homeName}
            </p>
            <p className="text-[11px] text-muted-foreground tabular-nums">
              {game.home.record || "--"} · ORtg {game.ratings.home_off.toFixed(1)}
            </p>
          </div>

          <div className="flex flex-col items-center justify-center rounded-lg bg-muted/60 px-2.5 py-1.5 text-center tabular-nums">
            {game.live ? (
              <span
                className={cn(
                  "text-base font-extrabold",
                  isLive
                    ? "text-rose-600 dark:text-rose-400"
                    : "text-foreground"
                )}
              >
                {game.live.home_score} - {game.live.away_score}
              </span>
            ) : (
              <span className="text-xs font-bold text-muted-foreground">vs</span>
            )}
            <span className="text-[10px] text-muted-foreground">
              Proy {game.analysis.projected_score.home.toFixed(0)} -{" "}
              {game.analysis.projected_score.away.toFixed(0)}
            </span>
          </div>

          <div className="min-w-0 space-y-0.5 text-right">
            <p className="truncate font-heading text-sm font-bold text-foreground">
              {awayName}
            </p>
            <p className="text-[11px] text-muted-foreground tabular-nums">
              ORtg {game.ratings.away_off.toFixed(1)} · {game.away.record || "--"}
            </p>
          </div>
        </div>

        <div className="space-y-1.5">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-foreground">
              {homeShort}{" "}
              <strong className="text-teal-600 tabular-nums dark:text-teal-400">
                {game.analysis.win_probability.home_pct}
              </strong>
            </span>
            <span className="font-medium text-foreground">
              <strong className="text-sky-600 tabular-nums dark:text-sky-400">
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
              className="h-full bg-teal-600 transition-[width] duration-300 dark:bg-teal-500"
              style={{ width: `${homeWinWidth}%` }}
            />
            <div
              className="h-full bg-sky-600 transition-[width] duration-300 dark:bg-sky-500"
              style={{ width: `${awayWinWidth}%` }}
            />
          </div>
          <div className="flex items-center justify-between text-[11px] text-muted-foreground tabular-nums">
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

        <div className="grid grid-cols-3 gap-1.5 rounded-lg bg-muted/40 p-2 text-center text-[11px] tabular-nums">
          <div>
            <p className="text-[10px] text-muted-foreground">
              Spread {homeShort}
            </p>
            <p className="font-semibold text-foreground">
              {formatSignedLine(game.analysis.spread.home_line)} (
              {game.analysis.spread.home_cover_pct})
            </p>
          </div>
          <div>
            <p className="text-[10px] text-muted-foreground">
              Total O/U {game.analysis.total.line.toFixed(1)}
            </p>
            <p className="font-semibold text-foreground">
              O {game.analysis.total.over_pct}
            </p>
          </div>
          <div>
            <p className="text-[10px] text-muted-foreground">Proy. Total</p>
            <p className="font-semibold text-foreground">
              {game.analysis.projected_score.total.toFixed(1)} pts
            </p>
          </div>
        </div>

        {topPicks.length > 0 ? (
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
                    {pick.market} · {pick.confidence_label}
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
          <span className="text-[11px] text-muted-foreground tabular-nums">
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
        title={matchupTitle}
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
                      <p className="font-bold text-teal-700 dark:text-teal-400">
                        {pick.probability_pct}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {formatDecimalOdd(pick.fair_odd)} (
                        {formatAmericanOdd(pick.american_odd, pick.fair_odd)})
                      </p>
                    </div>
                  </div>

                  {pick.trend_dots && pick.trend_dots.length > 0 ? (
                    <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
                      <div className="flex items-center gap-1" aria-hidden="true">
                        {pick.trend_dots.map((dot, idx) => (
                          <span
                            key={idx}
                            className={cn(
                              "size-2 rounded-full",
                              dot > 0 ? "bg-emerald-500" : "bg-rose-500/70"
                            )}
                          />
                        ))}
                      </div>
                      {pick.trend_label ? <span>{pick.trend_label}</span> : null}
                    </div>
                  ) : null}

                  {pick.recent_matches.length > 0 ? (
                    <RecentMatchesAccordion matches={pick.recent_matches} />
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
                <Scale className="size-3.5 text-teal-600" />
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
                <TrendingUp className="size-3.5 text-sky-600" />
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
                  Rating Ofensivo:{" "}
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
                  Rating Ofensivo:{" "}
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
                  <Activity className="size-3.5 text-teal-600" />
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
