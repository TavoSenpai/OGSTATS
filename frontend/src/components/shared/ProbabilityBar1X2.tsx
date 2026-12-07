import { formatDecimalOdd } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { Probabilities1X2 } from "@/types/api";

export interface ProbabilityBar1X2Props {
  probabilities: Probabilities1X2;
  homeLabel?: string;
  awayLabel?: string;
  showFairOdds?: boolean;
  className?: string;
}

function toPercentWidth(value: number): number {
  if (!Number.isFinite(value) || value <= 0) {
    return 0;
  }
  const pct = value <= 1 ? value * 100 : value;
  return Math.max(0, Math.min(100, pct));
}

export function ProbabilityBar1X2({
  probabilities,
  homeLabel = "Local",
  awayLabel = "Visita",
  showFairOdds = true,
  className,
}: ProbabilityBar1X2Props) {
  const homeWidth = toPercentWidth(probabilities.home_win);
  const drawWidth = toPercentWidth(probabilities.draw);
  const awayWidth = toPercentWidth(probabilities.away_win);

  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex items-center justify-between gap-2 text-xs">
        <div className="min-w-0 truncate font-medium text-foreground">
          <span>{homeLabel}</span>{" "}
          <span className="font-semibold text-teal-600 tabular-nums dark:text-teal-400">
            {probabilities.home_win_pct}
          </span>
        </div>
        <div className="shrink-0 text-center text-muted-foreground">
          <span>Empate</span>{" "}
          <span className="font-semibold text-foreground tabular-nums">
            {probabilities.draw_pct}
          </span>
        </div>
        <div className="min-w-0 truncate text-right font-medium text-foreground">
          <span className="font-semibold text-sky-600 tabular-nums dark:text-sky-400">
            {probabilities.away_win_pct}
          </span>{" "}
          <span>{awayLabel}</span>
        </div>
      </div>

      <div
        className="flex h-2.5 w-full overflow-hidden rounded-full bg-muted"
        role="img"
        aria-label={`Probabilidades 1X2: ${homeLabel} ${probabilities.home_win_pct}, Empate ${probabilities.draw_pct}, ${awayLabel} ${probabilities.away_win_pct}`}
      >
        <div
          className="h-full bg-teal-600 transition-[width] duration-300 dark:bg-teal-500"
          style={{ width: `${homeWidth}%` }}
        />
        <div
          className="h-full bg-slate-400 transition-[width] duration-300 dark:bg-slate-500"
          style={{ width: `${drawWidth}%` }}
        />
        <div
          className="h-full bg-sky-600 transition-[width] duration-300 dark:bg-sky-500"
          style={{ width: `${awayWidth}%` }}
        />
      </div>

      {showFairOdds ? (
        <div className="flex items-center justify-between text-[11px] text-muted-foreground tabular-nums">
          <span>1: {formatDecimalOdd(probabilities.fair_odds["1"])}</span>
          <span>X: {formatDecimalOdd(probabilities.fair_odds.X)}</span>
          <span>2: {formatDecimalOdd(probabilities.fair_odds["2"])}</span>
        </div>
      ) : null}
    </div>
  );
}
