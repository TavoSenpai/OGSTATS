import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  MinusCircle,
  XCircle,
} from "lucide-react";
import { PastMatchStatsSheet } from "@/components/shared/PastMatchStatsSheet";
import { normalizeMatchup } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { RecentMatchItem } from "@/types/api";

export interface RecentMatchesAccordionProps {
  matches: RecentMatchItem[];
  homeMatches?: RecentMatchItem[];
  awayMatches?: RecentMatchItem[];
  homeLabel?: string;
  awayLabel?: string;
  homeCondition?: string;
  awayCondition?: string;
  leagueCode?: string;
  title?: string;
  defaultOpen?: boolean;
  className?: string;
}

function formatShortMatchup(matchup: string, teamLabel?: string): string {
  const norm = normalizeMatchup(matchup);
  if (teamLabel) {
    const prefix = `${teamLabel} vs `;
    if (norm.toLowerCase().startsWith(prefix.toLowerCase())) {
      return `vs ${norm.slice(prefix.length)}`;
    }
  }
  return norm;
}

function formatShortDate(dateStr: string): string {
  return dateStr.length >= 10 ? dateStr.slice(5, 10) : dateStr;
}

function MatchRow({
  item,
  compact = false,
  teamLabel,
  onOpenStats,
}: {
  item: RecentMatchItem;
  compact?: boolean;
  teamLabel?: string;
  onOpenStats: (item: RecentMatchItem) => void;
}) {
  const statLabel = item.stat_label?.trim() || "";
  const showFinalContext =
    !compact &&
    Boolean(item.score) &&
    item.hit !== null &&
    (!statLabel || !statLabel.includes(item.score));
  const clickable = Boolean(item.event_id);

  const primaryLabel =
    item.hit === null ? statLabel || "Sin dato" : statLabel || item.score;

  const content = compact ? (
    <>
      <div className="min-w-0 flex-1">
        <p className="truncate text-[11px] font-medium text-foreground">
          {formatShortMatchup(item.matchup, teamLabel)}
        </p>
        <p className="truncate font-mono text-[10px] text-muted-foreground tabular-nums">
          {formatShortDate(item.date)}
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-1 text-right">
        <span
          className={cn(
            "max-w-[74px] truncate font-mono text-[10px] font-semibold tabular-nums",
            item.hit === null ? "text-muted-foreground" : "text-foreground"
          )}
        >
          {primaryLabel}
        </span>
        {item.hit === true ? (
          <CheckCircle2
            aria-label="Acierto"
            className="size-3.5 shrink-0 text-signal-positive"
          />
        ) : item.hit === false ? (
          <XCircle
            aria-label="Fallo"
            className="size-3.5 shrink-0 text-signal-negative"
          />
        ) : (
          <MinusCircle
            aria-label="Sin dato"
            className="size-3.5 shrink-0 text-muted-foreground"
          />
        )}
      </div>
    </>
  ) : (
    <>
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium text-foreground">
          {normalizeMatchup(item.matchup)}
        </p>
        <p className="truncate text-[11px] text-muted-foreground tabular-nums">
          {item.date}
          {item.competition ? ` · ${item.competition}` : ""}
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-2 text-right">
        <div>
          <p
            className={cn(
              "font-mono font-semibold tabular-nums",
              item.hit === null ? "text-muted-foreground" : "text-foreground"
            )}
          >
            {primaryLabel}
          </p>
          {showFinalContext ? (
            <p className="text-[11px] text-muted-foreground tabular-nums">
              Final {item.score}
            </p>
          ) : !statLabel && item.result ? (
            <p className="text-[11px] text-muted-foreground">{item.result}</p>
          ) : null}
        </div>
        {item.hit === true ? (
          <CheckCircle2
            aria-label="Acierto"
            className="size-4 shrink-0 text-signal-positive"
          />
        ) : item.hit === false ? (
          <XCircle
            aria-label="Fallo"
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
      <li>
        <button
          type="button"
          onClick={() => onOpenStats(item)}
          className={cn(
            "flex min-h-11 w-full cursor-pointer items-center justify-between text-left transition-colors hover:bg-muted/60 active:scale-[0.985]",
            compact ? "gap-1.5 px-2 py-1.5" : "gap-2 px-3 py-2"
          )}
        >
          {content}
        </button>
      </li>
    );
  }

  return (
    <li
      className={cn(
        "flex min-h-11 items-center justify-between",
        compact ? "gap-1.5 px-2 py-1.5" : "gap-2 px-3 py-2"
      )}
    >
      {content}
    </li>
  );
}

function DualTeamColumn({
  label,
  condition,
  items,
  hits,
  total,
  onOpenStats,
}: {
  label: string;
  condition?: string;
  items: RecentMatchItem[];
  hits: number;
  total: number;
  onOpenStats: (item: RecentMatchItem) => void;
}) {
  return (
    <section className="min-w-0 overflow-hidden rounded-lg border border-border/60 bg-card/40">
      <div className="flex items-start justify-between gap-1 border-b border-border/60 bg-muted/40 px-2 py-1.5">
        <div className="min-w-0 flex-1">
          <p className="truncate text-[11px] font-semibold text-foreground">
            {label}
          </p>
          {condition ? (
            <p className="truncate text-[10px] font-medium text-primary">
              {condition}
            </p>
          ) : null}
        </div>
        <span className="shrink-0 rounded bg-background/80 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-muted-foreground tabular-nums">
          {hits}/{total}
        </span>
      </div>
      {items.length > 0 ? (
        <ul className="divide-y divide-border/60">
          {items.slice(0, 5).map((item, idx) => (
            <MatchRow
              key={`${label}-${item.date}-${item.matchup}-${idx}`}
              item={item}
              compact
              teamLabel={label}
              onOpenStats={onOpenStats}
            />
          ))}
        </ul>
      ) : (
        <p className="px-2 py-3 text-center text-[11px] text-muted-foreground">
          Sin datos
        </p>
      )}
    </section>
  );
}

export function RecentMatchesAccordion({
  matches,
  homeMatches,
  awayMatches,
  homeLabel,
  awayLabel,
  homeCondition,
  awayCondition,
  leagueCode,
  title,
  defaultOpen = false,
  className,
}: RecentMatchesAccordionProps) {
  const [open, setOpen] = useState(defaultOpen);
  const [selectedMatch, setSelectedMatch] = useState<RecentMatchItem | null>(
    null
  );

  const hasDual =
    (homeMatches && homeMatches.length > 0) ||
    (awayMatches && awayMatches.length > 0);

  if (!hasDual && matches.length === 0) {
    return null;
  }

  const allItems = hasDual
    ? [...(homeMatches ?? []), ...(awayMatches ?? [])]
    : matches;
  const hitsCount = allItems.filter((m) => m.hit === true).length;
  const totalCount =
    allItems.filter((m) => m.hit !== null).length || allItems.length;

  const hList = homeMatches ?? [];
  const aList = awayMatches ?? [];
  const hHits = hList.filter((m) => m.hit === true).length;
  const hTot = hList.filter((m) => m.hit !== null).length || hList.length;
  const aHits = aList.filter((m) => m.hit === true).length;
  const aTot = aList.filter((m) => m.hit !== null).length || aList.length;

  const resolvedTitle =
    title ??
    (hasDual
      ? "Historial Local vs. Visita"
      : `Últimos ${matches.length} partidos`);

  return (
    <>
      <div
        className={cn(
          "rounded-lg border border-border/80 bg-muted/30 text-xs",
          className
        )}
      >
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((prev) => !prev)}
          className="flex min-h-11 w-full cursor-pointer items-center justify-between gap-2 px-3 py-2 text-left font-medium text-foreground transition-colors hover:bg-muted/60 sm:min-h-9"
        >
          <div className="flex items-center gap-2">
            <span>{resolvedTitle}</span>
            <span className="rounded-full bg-muted px-2 py-0.5 font-mono text-[11px] font-semibold text-muted-foreground tabular-nums">
              {hitsCount}/{totalCount}
            </span>
          </div>
          <ChevronDown
            className={cn(
              "size-4 shrink-0 text-muted-foreground transition-transform duration-150",
              open && "rotate-180"
            )}
          />
        </button>

        <AnimatePresence initial={false}>
          {open ? (
            <motion.div
              key="accordion-body"
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
              className="overflow-hidden"
            >
              {hasDual ? (
                <div className="grid grid-cols-2 gap-2.5 border-t border-border/60 p-2 sm:gap-3 sm:p-2.5">
                  <DualTeamColumn
                    label={homeLabel || "Local"}
                    condition={homeCondition}
                    items={hList}
                    hits={hHits}
                    total={hTot}
                    onOpenStats={setSelectedMatch}
                  />
                  <DualTeamColumn
                    label={awayLabel || "Visita"}
                    condition={awayCondition}
                    items={aList}
                    hits={aHits}
                    total={aTot}
                    onOpenStats={setSelectedMatch}
                  />
                </div>
              ) : (
                <ul className="divide-y divide-border/60 border-t border-border/60">
                  {matches.map((item, idx) => (
                    <MatchRow
                      key={`${item.date}-${item.matchup}-${idx}`}
                      item={item}
                      onOpenStats={setSelectedMatch}
                    />
                  ))}
                </ul>
              )}
            </motion.div>
          ) : null}
        </AnimatePresence>
      </div>

      <PastMatchStatsSheet
        matchId={selectedMatch?.event_id ?? null}
        leagueCode={leagueCode}
        fallbackTitle={
          selectedMatch ? normalizeMatchup(selectedMatch.matchup) : undefined
        }
        fallbackDate={selectedMatch?.date}
        open={selectedMatch !== null}
        onOpenChange={(isOpen) => {
          if (!isOpen) setSelectedMatch(null);
        }}
      />
    </>
  );
}
