import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Trash2, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  deleteUserTrackerBet,
  getUserTracker,
  settleUserTrackerBet,
} from "@/lib/apiClient";
import { formatDecimalOdd, formatMatchup } from "@/lib/formatters";
import { cn } from "@/lib/utils";

export function UserTrackerSection() {
  const queryClient = useQueryClient();
  const trackerQuery = useQuery({
    queryKey: ["user-tracker"],
    queryFn: ({ signal }) => getUserTracker(signal),
  });

  const settleMut = useMutation({
    mutationFn: ({
      betId,
      status,
    }: {
      betId: number;
      status: "won" | "lost" | "void";
    }) => settleUserTrackerBet(betId, { status }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["user-tracker"] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: (betId: number) => deleteUserTrackerBet(betId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["user-tracker"] });
    },
  });

  if (trackerQuery.isLoading) {
    return (
      <div className="rounded-xl border border-border bg-card p-6 text-center text-xs text-muted-foreground">
        Cargando tu Bet Tracker...
      </div>
    );
  }

  const data = trackerQuery.data;
  if (!data) {
    return (
      <div className="rounded-xl border border-border bg-card p-6 text-center text-xs text-muted-foreground">
        No se pudo cargar el Bet Tracker.
      </div>
    );
  }

  const { summary, bets } = data;

  return (
    <section aria-label="Mi Bet Tracker" className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl border border-border bg-card p-3.5">
          <p className="text-[11px] text-muted-foreground">ROI Personal</p>
          <p
            className={cn(
              "mt-1 font-mono text-xl font-bold tabular-nums",
              (summary.roi_pct ?? 0) >= 0
                ? "text-signal-positive"
                : "text-signal-live"
            )}
          >
            {summary.roi_pct != null
              ? `${summary.roi_pct >= 0 ? "+" : ""}${summary.roi_pct.toFixed(1)}%`
              : "--"}
          </p>
        </div>
        <div className="rounded-xl border border-border bg-card p-3.5">
          <p className="text-[11px] text-muted-foreground">Balance Neto</p>
          <p className="mt-1 font-mono text-xl font-bold text-foreground tabular-nums">
            {summary.net_units >= 0 ? "+" : ""}
            {summary.net_units.toFixed(2)}u
          </p>
        </div>
        <div className="rounded-xl border border-border bg-card p-3.5">
          <p className="text-[11px] text-muted-foreground">Acierto</p>
          <p className="mt-1 font-mono text-xl font-bold text-foreground tabular-nums">
            {summary.hit_rate != null ? `${summary.hit_rate.toFixed(1)}%` : "--"}
          </p>
          <p className="text-[10px] text-muted-foreground tabular-nums">
            {summary.won}G · {summary.lost}P · {summary.pending} pend.
          </p>
        </div>
        <div className="rounded-xl border border-border bg-card p-3.5">
          <p className="text-[11px] text-muted-foreground">CLV Medio</p>
          <p className="mt-1 font-mono text-xl font-bold text-foreground tabular-nums">
            {summary.avg_clv_pct != null
              ? `${summary.avg_clv_pct >= 0 ? "+" : ""}${summary.avg_clv_pct.toFixed(2)}%`
              : "--"}
          </p>
        </div>
      </div>

      <div className="rounded-xl border border-border bg-card p-4">
        <h3 className="mb-3 font-heading text-sm font-bold text-foreground">
          Apuestas registradas ({bets.length})
        </h3>
        {bets.length === 0 ? (
          <p className="py-6 text-center text-xs text-muted-foreground">
            Aún no has registrado apuestas. Abre cualquier pick en Inicio y
            pulsa &ldquo;Registrar en mi Tracker&rdquo;.
          </p>
        ) : (
          <ul className="divide-y divide-border/70">
            {bets.map((b) => (
              <li
                key={b.id}
                className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold text-foreground">
                    {b.selection}{" "}
                    <span className="font-mono text-primary">
                      @{formatDecimalOdd(b.user_odd)}
                    </span>{" "}
                    <span className="font-mono text-muted-foreground">
                      ({b.stake_units}u)
                    </span>
                  </p>
                  <p className="truncate text-[11px] text-muted-foreground">
                    {formatMatchup(b.home_team, b.away_team)} · {b.league} ·{" "}
                    {b.market}
                  </p>
                </div>

                <div className="flex shrink-0 items-center gap-1.5">
                  {b.status === "pending" ? (
                    <>
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 px-2 text-[11px]"
                        disabled={settleMut.isPending}
                        onClick={() =>
                          settleMut.mutate({ betId: b.id, status: "won" })
                        }
                      >
                        <CheckCircle2 className="mr-1 size-3 text-signal-positive" />
                        G
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 px-2 text-[11px]"
                        disabled={settleMut.isPending}
                        onClick={() =>
                          settleMut.mutate({ betId: b.id, status: "lost" })
                        }
                      >
                        <XCircle className="mr-1 size-3 text-signal-live" />P
                      </Button>
                    </>
                  ) : (
                    <Badge
                      variant={
                        b.status === "won"
                          ? "default"
                          : b.status === "lost"
                            ? "destructive"
                            : "secondary"
                      }
                      className="font-mono text-[10px] tabular-nums"
                    >
                      {b.status === "won"
                        ? `+${Number(b.profit_units ?? 0).toFixed(2)}u`
                        : b.status === "lost"
                          ? `${Number(b.profit_units ?? 0).toFixed(2)}u`
                          : "Void"}
                    </Badge>
                  )}
                  <Button
                    size="sm"
                    variant="ghost"
                    className="h-7 w-7 p-0 text-muted-foreground hover:text-destructive"
                    disabled={deleteMut.isPending}
                    onClick={() => deleteMut.mutate(b.id)}
                    aria-label="Eliminar apuesta"
                  >
                    <Trash2 className="size-3.5" />
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
