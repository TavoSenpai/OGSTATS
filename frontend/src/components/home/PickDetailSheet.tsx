import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, ChevronRight, MinusCircle, Sparkles, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { EntityLogo } from "@/components/ui/EntityLogo";
import { TermHelpBadge } from "@/components/ui/TermHelpBadge";
import { PastMatchStatsSheet } from "@/components/shared/PastMatchStatsSheet";
import { ResponsiveSheet } from "@/components/shared/ResponsiveSheet";
import { TrackerSaveControl } from "@/components/shared/TrackerSaveControl";
import {
  formatDateWithTime,
  formatDecimalOdd,
  formatMatchup,
  formatStatCopy,
  normalizeMatchup,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { CuratedPick, RecentMatchItem, TeamComparisonSide } from "@/types/api";

export interface PickDetailSheetProps {
  pick: CuratedPick | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initialLineId?: string | null;
}

function TeamComparisonColumn({
  side,
  roleLabel,
  onSelectMatch,
}: {
  side: TeamComparisonSide;
  roleLabel: "Local" | "Visita";
  onSelectMatch: (item: RecentMatchItem) => void;
}) {
  return (
    <section className="flex flex-col gap-2 rounded-xl border border-border bg-muted/25 p-3">
      <div className="flex items-center justify-between gap-2 border-b border-border/60 pb-2">
        <div className="min-w-0">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
            {roleLabel}
          </p>
          <h4 className="truncate font-heading text-sm font-bold text-foreground">
            {side.team}
          </h4>
          {side.condition_label ? (
            <p className="truncate text-[11px] font-medium text-primary">
              {side.condition_label}
            </p>
          ) : null}
        </div>
        <span className="shrink-0 rounded-full bg-muted px-2 py-0.5 font-mono text-xs font-semibold text-foreground tabular-nums">
          {side.total > 0 ? `${side.hits}/${side.total}` : "Sin dato"}
        </span>
      </div>

      {side.matches.length > 0 ? (
        <ul className="divide-y divide-border/60">
          {side.matches.slice(0, 5).map((item, idx) => {
            const metricValue =
              item.stat_label && item.stat_label.trim().length > 0
                ? item.stat_label
                : item.hit === null
                  ? "Sin dato"
                  : item.score || "Sin dato";
            const clickable = Boolean(item.event_id);

            const rowInner = (
              <>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium text-foreground">
                    {normalizeMatchup(item.matchup)}
                  </p>
                  <p className="truncate text-[11px] text-muted-foreground tabular-nums">
                    {item.date}
                  </p>
                </div>

                <div className="flex shrink-0 items-center gap-2 text-right">
                  <div>
                    <p
                      className={cn(
                        "font-mono text-[11px] font-semibold tabular-nums",
                        item.hit === null
                          ? "text-muted-foreground"
                          : "text-foreground"
                      )}
                    >
                      {metricValue}
                    </p>
                    {item.hit !== null &&
                    item.score &&
                    !metricValue.includes(item.score) ? (
                      <p className="text-[10px] text-muted-foreground tabular-nums">
                        Final {item.score}
                      </p>
                    ) : null}
                  </div>
                  {item.hit === true ? (
                    <CheckCircle2
                      aria-label="Cumplió"
                      className="size-4 shrink-0 text-signal-positive"
                    />
                  ) : item.hit === false ? (
                    <XCircle
                      aria-label="No cumplió"
                      className="size-4 shrink-0 text-signal-negative"
                    />
                  ) : (
                    <MinusCircle
                      aria-label="Sin dato"
                      className="size-4 shrink-0 text-muted-foreground"
                    />
                  )}
                  {clickable ? (
                    <ChevronRight className="size-3.5 shrink-0 text-muted-foreground" />
                  ) : null}
                </div>
              </>
            );

            if (clickable) {
              return (
                <li key={`${side.team}-${item.date}-${item.matchup}-${idx}`}>
                  <button
                    type="button"
                    onClick={() => onSelectMatch(item)}
                    className="flex min-h-11 w-full cursor-pointer items-center justify-between gap-2 py-2 text-left text-xs transition-colors hover:bg-muted/50 active:scale-[0.985]"
                  >
                    {rowInner}
                  </button>
                </li>
              );
            }

            return (
              <li
                key={`${side.team}-${item.date}-${item.matchup}-${idx}`}
                className="flex min-h-11 items-center justify-between gap-2 py-2 text-xs first:pt-0 last:pb-0"
              >
                {rowInner}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="py-3 text-center text-xs text-muted-foreground">
          Sin historial reciente para esta métrica.
        </p>
      )}
    </section>
  );
}

export function PickDetailSheet({
  pick,
  open,
  onOpenChange,
  initialLineId = null,
}: PickDetailSheetProps) {
  const [selectedPastMatch, setSelectedPastMatch] =
    useState<RecentMatchItem | null>(null);
  const [activeLineId, setActiveLineId] = useState<string | null>(initialLineId);

  useEffect(() => {
    setActiveLineId(initialLineId ?? null);
    setSelectedPastMatch(null);
  }, [pick?.match_id, pick?.selection, initialLineId]);

  if (!pick) {
    return null;
  }

  const ladder = pick.line_ladder ?? [];
  const activeLine =
    ladder.find((l) => l.id === activeLineId) ??
    ladder.find((l) => l.is_selected) ??
    null;
  const displaySelection = activeLine ? activeLine.label : pick.selection;
  const displayProbPct = activeLine
    ? activeLine.probability_pct
    : pick.probability_pct;
  const displayFairOdd = activeLine ? activeLine.fair_odd : pick.fair_odd;
  const displayMarketOdd = activeLine
    ? activeLine.market_odd
    : pick.market_odd;
  const displayEvPct = activeLine ? activeLine.ev_pct : pick.ev_pct;

  const matchup = formatMatchup(pick.home_team, pick.away_team);
  const dateTimeLabel = formatDateWithTime(
    pick.local_date,
    pick.date,
    pick.time_valid ?? true,
    pick.local_time
  );
  const comparison = pick.team_comparison;
  const combinedHits = comparison
    ? comparison.home.hits + comparison.away.hits
    : 0;
  const combinedTotal = comparison
    ? comparison.home.total + comparison.away.total
    : 0;

  return (
    <ResponsiveSheet
      open={open}
      onOpenChange={onOpenChange}
      title={
        <span
          aria-label={matchup}
          className="inline-flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5"
        >
          <span className="inline-flex min-w-0 items-center gap-1.5">
            <EntityLogo src={pick.home_logo} name={pick.home_team} size={20} />
            <span className="truncate">{pick.home_team}</span>
          </span>
          <span className="text-xs font-normal text-muted-foreground">vs</span>
          <span className="inline-flex min-w-0 items-center gap-1.5">
            <EntityLogo src={pick.away_logo} name={pick.away_team} size={20} />
            <span className="truncate">{pick.away_team}</span>
          </span>
        </span>
      }
      description={`${pick.sport === "nba" ? "NBA" : pick.league_name} · ${dateTimeLabel}`}
      className="sm:max-w-2xl"
    >
      <div className="space-y-4">
        <div className="space-y-3 rounded-xl border border-border bg-muted/40 p-3.5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge variant="secondary" className="text-[11px]">
                  {pick.market_label}
                </Badge>
                <span className="text-[11px] font-medium text-muted-foreground">
                  {pick.confidence_label}
                </span>
                {pick.segment_health ? (
                  <span className="rounded-full border border-border/80 bg-background/70 px-2 py-0.5 font-mono text-[10px] text-muted-foreground tabular-nums">
                    {pick.category} · {pick.segment_health.hit_rate}% acierto
                  </span>
                ) : null}
                {pick.conviction_tier ? (
                  <Badge
                    variant="outline"
                    className={cn(
                      "rounded-full text-[10px] font-semibold",
                      pick.conviction_tier === "Alta convicción"
                        ? "border-signal-positive-border bg-signal-positive-soft text-signal-positive"
                        : pick.conviction_tier === "Cautela"
                          ? "border-signal-warning-border bg-signal-warning-soft text-signal-warning"
                          : "border-border bg-background/70 text-muted-foreground"
                    )}
                  >
                    {pick.conviction_tier}
                  </Badge>
                ) : null}
              </div>
              <p className="text-base font-bold text-foreground">
                {displaySelection}
              </p>
              {pick.rationale ? (
                <p className="text-xs leading-relaxed text-muted-foreground">
                  {formatStatCopy(pick.rationale)}
                </p>
              ) : null}
            </div>

            <div className="flex shrink-0 flex-col gap-0.5 font-mono tabular-nums sm:items-end sm:text-right">
              <p className="text-xl font-extrabold text-signal-positive">
                {displayProbPct}
              </p>
              <p className="inline-flex items-center gap-1 text-xs text-muted-foreground sm:justify-end">
                <span>Cuota justa {formatDecimalOdd(displayFairOdd)}</span>
                <TermHelpBadge term="cuota_justa" />
              </p>
              {displayMarketOdd != null ? (
                <p className="text-[11px] text-muted-foreground">
                  Casa {formatDecimalOdd(displayMarketOdd)}
                  {displayEvPct != null ? (
                    <span
                      className={cn(
                        "ml-1.5 font-semibold",
                        displayEvPct >= 0
                          ? "text-signal-positive"
                          : "text-signal-warning"
                      )}
                    >
                      Ventaja {displayEvPct >= 0 ? "+" : ""}
                      {displayEvPct.toFixed(1)}%
                    </span>
                  ) : null}
                </p>
              ) : null}
            </div>
          </div>

          {pick.ai_summary ? (
            <p className="flex items-start gap-2 rounded-lg border border-border/70 bg-background/60 px-3 py-2 text-xs leading-relaxed text-foreground/90">
              <Sparkles className="mt-0.5 size-3.5 shrink-0 text-primary" />
              <span>{formatStatCopy(pick.ai_summary)}</span>
            </p>
          ) : null}

          {pick.context_alert &&
          (pick.context_alert.impacto_bajas !== "bajo" ||
            pick.context_alert.riesgo_rotacion !== "bajo") ? (
            <p className="flex items-start gap-2 rounded-lg border border-signal-warning-border bg-signal-warning-soft px-3 py-1.5 text-[11px] text-signal-warning">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
              <span>{pick.context_alert.nota_breve}</span>
            </p>
          ) : null}

          <div className="flex flex-wrap items-center justify-end border-t border-border/60 pt-2.5">
            <TrackerSaveControl
              sport={pick.sport}
              league={pick.league_code}
              matchId={pick.match_id}
              homeTeam={pick.home_team}
              awayTeam={pick.away_team}
              matchDate={pick.date}
              category={pick.category}
              market={pick.market_label}
              selection={displaySelection}
              userOdd={Number(displayMarketOdd ?? displayFairOdd ?? 1.8)}
              pickKey={activeLine ? activeLine.id : (pick.pick_key ?? undefined)}
              spec={activeLine ? undefined : (pick.spec ?? undefined)}
            />
          </div>
        </div>

        {ladder.length > 1 ? (
          <div className="space-y-1.5 rounded-xl border border-border/80 bg-muted/20 p-3">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
              Explorador de líneas ({pick.category})
            </p>
            <div className="flex flex-wrap gap-1.5">
              {ladder.map((opt) => {
                const isActive = activeLine?.id === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setActiveLineId(opt.id)}
                    className={cn(
                      "rounded-lg border px-2.5 py-1 text-left font-mono text-[11px] transition-colors tabular-nums",
                      isActive
                        ? "border-primary bg-primary/15 font-semibold text-primary"
                        : "border-border bg-background/70 text-muted-foreground hover:border-primary/40 hover:text-foreground"
                    )}
                  >
                    <span>{opt.label}</span>
                    <span className="ml-1.5 opacity-80">
                      {opt.probability_pct}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}

        {pick.situational_splits && pick.situational_splits.length > 0 ? (
          <div className="grid grid-cols-3 gap-2">
            {pick.situational_splits.map((sp) => (
              <div
                key={sp.key}
                className="rounded-lg border border-border/70 bg-muted/20 px-2.5 py-2 text-center"
              >
                <p className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
                  {sp.label}
                </p>
                <p className="mt-0.5 font-mono text-xs font-bold text-foreground tabular-nums">
                  {sp.hits}/{sp.total}
                  {sp.rate_pct != null ? ` (${sp.rate_pct}%)` : ""}
                </p>
              </div>
            ))}
          </div>
        ) : null}

        {pick.value_alternative ? (
          <div className="space-y-2.5 rounded-xl border border-signal-warning-border bg-signal-warning-soft px-3.5 py-3 text-xs">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0 flex-1 space-y-0.5">
                <p className="font-semibold text-signal-warning">
                  {displayFairOdd != null && displayFairOdd < 1.45
                    ? "Sugerencia alternativa"
                    : "Alternativa mejor pagada"}
                </p>
                <p className="font-bold text-foreground">
                  {pick.value_alternative.selection}
                </p>
                {pick.value_alternative.rationale ? (
                  <p className="text-xs text-muted-foreground">
                    {formatStatCopy(pick.value_alternative.rationale)}
                  </p>
                ) : null}
              </div>
              <div className="shrink-0 text-right font-mono tabular-nums">
                <p className="font-bold text-signal-warning">
                  {pick.value_alternative.probability_pct}
                </p>
                <p className="text-xs text-muted-foreground">
                  Cuota justa {formatDecimalOdd(pick.value_alternative.fair_odd)}
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-end border-t border-signal-warning-border/40 pt-2">
              <TrackerSaveControl
                sport={pick.sport}
                league={pick.league_code}
                matchId={pick.match_id}
                homeTeam={pick.home_team}
                awayTeam={pick.away_team}
                matchDate={pick.date}
                category={pick.value_alternative.category ?? pick.category}
                market={pick.value_alternative.market_label}
                selection={pick.value_alternative.selection}
                userOdd={Number(pick.value_alternative.fair_odd ?? 1.8)}
                pickKey={pick.value_alternative.pick_key ?? undefined}
                spec={pick.value_alternative.spec ?? undefined}
                compact
              />
            </div>
          </div>
        ) : null}

        {comparison ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-primary/25 bg-primary/10 px-3 py-2 text-xs">
              <span className="font-medium text-foreground">
                {comparison.summary_text}
              </span>
              {combinedTotal > 0 ? (
                <span className="rounded-full bg-background/80 px-2 py-0.5 font-mono text-[11px] font-bold text-primary tabular-nums">
                  {combinedHits}/{combinedTotal} combinados
                </span>
              ) : null}
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <TeamComparisonColumn
                side={comparison.home}
                roleLabel="Local"
                onSelectMatch={setSelectedPastMatch}
              />
              <TeamComparisonColumn
                side={comparison.away}
                roleLabel="Visita"
                onSelectMatch={setSelectedPastMatch}
              />
            </div>
          </div>
        ) : (
          <div className="rounded-xl border border-border/70 bg-muted/20 p-4 text-center text-xs text-muted-foreground">
            Sin historial comparativo detallado disponible para este mercado.
          </div>
        )}
      </div>

      <PastMatchStatsSheet
        matchId={selectedPastMatch?.event_id ?? null}
        leagueCode={pick.league_code}
        fallbackTitle={
          selectedPastMatch ? normalizeMatchup(selectedPastMatch.matchup) : undefined
        }
        fallbackDate={selectedPastMatch?.date}
        open={selectedPastMatch !== null}
        onOpenChange={(isOpen) => {
          if (!isOpen) setSelectedPastMatch(null);
        }}
      />
    </ResponsiveSheet>
  );
}
