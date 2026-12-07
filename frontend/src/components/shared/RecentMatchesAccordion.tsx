import { useState } from "react";
import { CheckCircle2, ChevronDown, MinusCircle, XCircle } from "lucide-react";
import { normalizeMatchup } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { RecentMatchItem } from "@/types/api";

export interface RecentMatchesAccordionProps {
  matches: RecentMatchItem[];
  title?: string;
  defaultOpen?: boolean;
  className?: string;
}

export function RecentMatchesAccordion({
  matches,
  title,
  defaultOpen = false,
  className,
}: RecentMatchesAccordionProps) {
  const [open, setOpen] = useState(defaultOpen);

  if (matches.length === 0) {
    return null;
  }

  const hitsCount = matches.filter((m) => m.hit === true).length;
  const resolvedTitle = title ?? `Últimos ${matches.length} partidos`;

  return (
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
        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left font-medium text-foreground transition-colors hover:bg-muted/60"
      >
        <div className="flex items-center gap-2">
          <span>{resolvedTitle}</span>
          <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-semibold text-muted-foreground tabular-nums">
            {hitsCount}/{matches.length}
          </span>
        </div>
        <ChevronDown
          className={cn(
            "size-4 shrink-0 text-muted-foreground transition-transform duration-150",
            open && "rotate-180"
          )}
        />
      </button>

      {open ? (
        <ul className="divide-y divide-border/60 border-t border-border/60">
          {matches.map((item, idx) => (
            <li
              key={`${item.date}-${item.matchup}-${idx}`}
              className="flex items-center justify-between gap-2 px-3 py-2"
            >
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium text-foreground">
                  {normalizeMatchup(item.matchup)}
                </p>
                <p className="truncate text-[11px] text-muted-foreground">
                  {item.date} · {item.competition}
                  {item.stat_label ? ` · ${item.stat_label}` : ""}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-2 text-right">
                <div>
                  <p className="font-semibold tabular-nums text-foreground">
                    {item.score}
                  </p>
                  <p className="text-[11px] text-muted-foreground">
                    {item.result}
                  </p>
                </div>
                {item.hit === true ? (
                  <CheckCircle2
                    aria-label="Acierto"
                    className="size-4 text-emerald-500"
                  />
                ) : item.hit === false ? (
                  <XCircle
                    aria-label="Fallo"
                    className="size-4 text-rose-500"
                  />
                ) : (
                  <MinusCircle
                    aria-label="Sin resolver"
                    className="size-4 text-muted-foreground"
                  />
                )}
              </div>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
