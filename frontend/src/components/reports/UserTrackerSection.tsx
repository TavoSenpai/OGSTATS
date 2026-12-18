import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock, Layers, LogIn, RefreshCw, ShieldCheck, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { TermHelpBadge } from "@/components/ui/TermHelpBadge";
import { useAuth } from "@/hooks/useAuth";
import {
  ApiError,
  deleteUserTrackerBet,
  deleteUserTrackerParlay,
  getUserTracker,
} from "@/lib/apiClient";
import { formatDecimalOdd, formatMatchup } from "@/lib/formatters";
import { cn } from "@/lib/utils";

export function UserTrackerSection() {
  const queryClient = useQueryClient();
  const { isAuthenticated, isLoading: authLoading, openAuthModal, handleAuthError } = useAuth();
  const trackerQuery = useQuery({
    queryKey: ["user-tracker"],
    queryFn: ({ signal }) => getUserTracker(signal),
    enabled: isAuthenticated,
    retry: false,
  });

  const deleteMut = useMutation({
    mutationFn: (betId: number) => deleteUserTrackerBet(betId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["user-tracker"] });
    },
    onError: (err) => {
      handleAuthError(err);
    },
  });

  const deleteParlayMut = useMutation({
    mutationFn: (groupId: string) => deleteUserTrackerParlay(groupId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["user-tracker"] });
    },
    onError: (err) => {
      handleAuthError(err);
    },
  });

  if (authLoading) {
    return (
      <div className="rounded-xl border border-border bg-card p-6 text-center text-xs text-muted-foreground">
        Verificando sesión...
      </div>
    );
  }

  if (!isAuthenticated || (trackerQuery.error instanceof ApiError && trackerQuery.error.status === 401)) {
    return (
      <section
        aria-label="Iniciar sesión para Mi Tracker"
        className="flex flex-col items-center justify-center gap-3 rounded-xl border border-primary/25 bg-card p-6 text-center"
      >
        <div className="flex size-11 items-center justify-center rounded-xl border border-primary/30 bg-primary/10 text-primary">
          <ShieldCheck className="size-5" />
        </div>
        <div className="max-w-md space-y-1">
          <h3 className="font-heading text-sm font-bold text-foreground">
            Inicia sesión con Google para usar tu Tracker personal
          </h3>
          <p className="text-xs leading-relaxed text-muted-foreground">
            Guarda tus jugadas con unidades personalizadas, consúltalas desde
            cualquier dispositivo y deja que se califiquen automáticamente.
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          onClick={() => openAuthModal()}
          className="min-h-10 bg-primary text-primary-foreground hover:bg-primary/90"
        >
          <LogIn className="mr-1.5 size-4" />
          Continuar con Google
        </Button>
      </section>
    );
  }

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

  const { summary, bets, parlays = [] } = data;
  const singleBets = bets.filter((b) => !b.parlay_group_id);

  return (
    <section aria-label="Mi Bet Tracker" className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl border border-border bg-card p-3.5">
          <p className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
            <span>Balance personal</span>
            <TermHelpBadge term="rendimiento" />
          </p>
          <p
            className={cn(
              "mt-1 font-mono text-xl font-bold tabular-nums",
              (summary.roi_pct ?? 0) >= 0
                ? "text-signal-positive"
                : "text-signal-negative"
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
          <p className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
            <span>Mejora de cuota (CLV)</span>
            <TermHelpBadge term="clv" />
          </p>
          <p className="mt-1 font-mono text-xl font-bold text-foreground tabular-nums">
            {summary.avg_clv_pct != null
              ? `${summary.avg_clv_pct >= 0 ? "+" : ""}${summary.avg_clv_pct.toFixed(2)}%`
              : "--"}
          </p>
        </div>
      </div>

      {parlays.length > 0 ? (
        <div className="space-y-3 rounded-xl border border-primary/25 bg-background p-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="flex items-center gap-1.5 font-heading text-sm font-bold text-foreground">
              <Layers className="size-4 text-primary" />
              Parlays guardados ({parlays.length})
            </h3>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {parlays.map((p) => (
              <div
                key={p.parlay_group_id}
                className="space-y-2.5 rounded-xl border border-border/80 bg-card/80 p-3.5 text-xs"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-foreground">
                      {p.title}
                    </p>
                    <p className="font-mono text-[11px] text-muted-foreground tabular-nums">
                      Cuota {p.combined_odd.toFixed(2)}x · {p.stake_units}u
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    {p.status === "pending" ? (
                      <Badge
                        variant="outline"
                        className="gap-1 text-[10px] text-muted-foreground"
                      >
                        <Clock className="size-3" />
                        Pendiente
                      </Badge>
                    ) : p.status === "won" ? (
                      <Badge
                        variant="outline"
                        className="border-signal-positive-border bg-signal-positive-soft font-mono text-[10px] font-semibold text-signal-positive tabular-nums"
                      >
                        Acierto +{Number(p.profit_units ?? 0).toFixed(2)}u
                      </Badge>
                    ) : p.status === "lost" ? (
                      <Badge
                        variant="outline"
                        className="border-signal-negative-border bg-signal-negative-soft font-mono text-[10px] font-semibold text-signal-negative tabular-nums"
                      >
                        Errado {Number(p.profit_units ?? 0).toFixed(2)}u
                      </Badge>
                    ) : (
                      <Badge
                        variant="secondary"
                        className="font-mono text-[10px] tabular-nums"
                      >
                        Nulo
                      </Badge>
                    )}
                    <Button
                      size="sm"
                      variant="ghost"
                      className="h-7 w-7 p-0 text-muted-foreground hover:text-destructive"
                      disabled={deleteParlayMut.isPending}
                      onClick={() => deleteParlayMut.mutate(p.parlay_group_id)}
                      aria-label="Eliminar parlay"
                    >
                      <Trash2 className="size-3.5" />
                    </Button>
                  </div>
                </div>
                <ul className="divide-y divide-border/50 rounded-lg bg-[#0E141E]/80 px-2.5">
                  {p.legs.map((leg) => (
                    <li
                      key={leg.id}
                      className="flex items-center justify-between gap-2 py-1.5 text-[11px]"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-foreground">
                          {leg.selection}
                        </p>
                        <p className="truncate text-[10px] text-muted-foreground">
                          {formatMatchup(leg.home_team, leg.away_team)}
                          {leg.result_note ? ` · ${leg.result_note}` : ""}
                        </p>
                      </div>
                      <span
                        className={cn(
                          "shrink-0 font-mono text-[10px] font-semibold",
                          leg.status === "won"
                            ? "text-signal-positive"
                            : leg.status === "lost"
                              ? "text-signal-negative"
                              : "text-muted-foreground"
                        )}
                      >
                        {leg.status === "won"
                          ? "Acierto"
                          : leg.status === "lost"
                            ? "Errado"
                            : leg.status === "void"
                              ? "Nulo"
                              : "Pendiente"}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      <div className="rounded-xl border border-border bg-card p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-heading text-sm font-bold text-foreground">
            Apuestas individuales ({singleBets.length})
          </h3>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-[11px] text-muted-foreground"
            disabled={trackerQuery.isFetching}
            onClick={() => void trackerQuery.refetch()}
          >
            <RefreshCw
              className={cn(
                "mr-1 size-3",
                trackerQuery.isFetching && "animate-spin"
              )}
            />
            Actualizar
          </Button>
        </div>
        {singleBets.length === 0 ? (
          <p className="py-6 text-center text-xs text-muted-foreground">
            Aún no has registrado apuestas individuales. Abre cualquier pick y
            pulsa &ldquo;Guardar en Tracker&rdquo;.
          </p>
        ) : (
          <ul className="divide-y divide-border/70">
            {singleBets.map((b) => (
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
                    {b.result_note ? ` · ${b.result_note}` : ""}
                  </p>
                </div>

                <div className="flex shrink-0 items-center gap-1.5">
                  {b.status === "pending" ? (
                    <Badge
                      variant="outline"
                      className="gap-1 text-[10px] text-muted-foreground"
                    >
                      <Clock className="size-3" />
                      Pendiente
                    </Badge>
                  ) : b.status === "won" ? (
                    <Badge
                      variant="outline"
                      className="border-signal-positive-border bg-signal-positive-soft font-mono text-[10px] font-semibold text-signal-positive tabular-nums"
                    >
                      Acierto +{Number(b.profit_units ?? 0).toFixed(2)}u
                    </Badge>
                  ) : b.status === "lost" ? (
                    <Badge
                      variant="outline"
                      className="border-signal-negative-border bg-signal-negative-soft font-mono text-[10px] font-semibold text-signal-negative tabular-nums"
                    >
                      Errado {Number(b.profit_units ?? 0).toFixed(2)}u
                    </Badge>
                  ) : (
                    <Badge
                      variant="secondary"
                      className="font-mono text-[10px] tabular-nums"
                    >
                      Nulo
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
