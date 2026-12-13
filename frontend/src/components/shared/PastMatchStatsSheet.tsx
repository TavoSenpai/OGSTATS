import { useQuery } from "@tanstack/react-query";
import { AlertCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { ResponsiveSheet } from "@/components/shared/ResponsiveSheet";
import { SkeletonCard } from "@/components/shared/SkeletonCard";
import { getPastMatchStats } from "@/lib/apiClient";
import { formatMatchup } from "@/lib/formatters";
import type { PastMatchStatSplit } from "@/types/api";

export interface PastMatchStatsSheetProps {
  matchId: string | null;
  leagueCode?: string;
  fallbackTitle?: string;
  fallbackDate?: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function StatCompareRow({
  label,
  stat,
  suffix = "",
}: {
  label: string;
  stat: PastMatchStatSplit | null | undefined;
  suffix?: string;
}) {
  if (!stat) return null;
  const total = stat.home + stat.away;
  const homePct = total > 0 ? Math.round((stat.home / total) * 100) : 50;

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="font-mono font-semibold text-foreground tabular-nums">
          {stat.home}
          {suffix}
        </span>
        <span className="text-[11px] text-muted-foreground">{label}</span>
        <span className="font-mono font-semibold text-foreground tabular-nums">
          {stat.away}
          {suffix}
        </span>
      </div>
      <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-muted">
        <div
          className="bg-prob-home"
          style={{ width: `${homePct}%` }}
        />
        <div
          className="bg-prob-away"
          style={{ width: `${100 - homePct}%` }}
        />
      </div>
    </div>
  );
}

export function PastMatchStatsSheet({
  matchId,
  leagueCode,
  fallbackTitle,
  fallbackDate,
  open,
  onOpenChange,
}: PastMatchStatsSheetProps) {
  const statsQuery = useQuery({
    queryKey: ["match-stats", matchId, leagueCode ?? ""],
    queryFn: ({ signal }) => getPastMatchStats(matchId!, leagueCode, signal),
    enabled: open && Boolean(matchId),
    staleTime: 30 * 60_000,
  });

  const data = statsQuery.data;
  const title = data
    ? formatMatchup(data.home_team, data.away_team)
    : fallbackTitle || "Estadísticas del partido";
  const description = data
    ? [data.competition, data.date || fallbackDate].filter(Boolean).join(" · ")
    : fallbackDate || "Resumen estadístico";

  return (
    <ResponsiveSheet
      open={open}
      onOpenChange={onOpenChange}
      title={title}
      description={description}
    >
      {statsQuery.isPending ? (
        <SkeletonCard lines={4} showBar />
      ) : statsQuery.isError || !data || !data.available ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-border/70 bg-muted/25 p-5 text-center text-xs text-muted-foreground">
          <AlertCircle className="size-5 text-muted-foreground" />
          <p>Estadísticas detalladas no disponibles para este partido.</p>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex items-center justify-between gap-3 rounded-xl border border-border bg-muted/35 px-4 py-3">
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-semibold text-foreground">
                {data.home_team}
              </p>
            </div>
            <div className="flex shrink-0 flex-col items-center gap-1 font-mono tabular-nums">
              <span className="text-xl font-extrabold text-foreground">
                {data.final_score ?? "--"}
              </span>
              {data.half_time_score ? (
                <Badge variant="outline" className="text-[10px]">
                  1T {data.half_time_score}
                </Badge>
              ) : null}
            </div>
            <div className="min-w-0 flex-1 text-right">
              <p className="truncate text-xs font-semibold text-foreground">
                {data.away_team}
              </p>
            </div>
          </div>

          <div className="space-y-3 rounded-xl border border-border/70 bg-card p-3.5">
            <StatCompareRow label="Posesión" stat={data.possession} suffix="%" />
            <StatCompareRow label="Tiros totales" stat={data.shots} />
            <StatCompareRow label="Tiros a puerta" stat={data.sot} />
            <StatCompareRow label="Córners" stat={data.corners} />
            <StatCompareRow label="Tarjetas amarillas" stat={data.yellow_cards} />
            <StatCompareRow label="Tarjetas rojas" stat={data.red_cards} />
          </div>
        </div>
      )}
    </ResponsiveSheet>
  );
}
