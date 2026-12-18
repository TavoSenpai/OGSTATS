import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookmarkPlus, CheckCircle2, LogIn, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/hooks/useAuth";
import {
  addUserTrackerBet,
  deleteUserTrackerBet,
  getUserTracker,
} from "@/lib/apiClient";
import type { UserTrackerResponse } from "@/types/api";

import { cn } from "@/lib/utils";
const STAKE_OPTIONS = [0.5, 1, 2] as const;

export interface TrackerSaveControlProps {
  sport: string;
  league: string;
  matchId: number;
  homeTeam: string;
  awayTeam: string;
  matchDate: string;
  category: string;
  market: string;
  selection: string;
  userOdd: number;
  pickKey?: string | null;
  spec?: Record<string, unknown> | null;
  compact?: boolean;
  className?: string;
}

export function TrackerSaveControl({
  sport,
  league,
  matchId,
  homeTeam,
  awayTeam,
  matchDate,
  category,
  market,
  selection,
  userOdd,
  pickKey,
  spec,
  compact = false,
  className,
}: TrackerSaveControlProps) {
  const [stakeUnits, setStakeUnits] = useState<number>(1);
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { isAuthenticated, openAuthModal, handleAuthError } = useAuth();

  const trackerQuery = useQuery({
    queryKey: ["user-tracker"],
    queryFn: ({ signal }) => getUserTracker(signal),
    staleTime: 30_000,
    enabled: isAuthenticated,
    retry: false,
  });

  const normalizedSel = selection.trim().toLowerCase();
  const savedBet = isAuthenticated
    ? trackerQuery.data?.bets.find(
        (b) =>
          !b.parlay_group_id &&
          b.sport === sport &&
          b.match_id === matchId &&
          b.selection.trim().toLowerCase() === normalizedSel
      ) ?? null
    : null;

  const saveMut = useMutation({
    mutationFn: addUserTrackerBet,
    onMutate: async (vars) => {
      await queryClient.cancelQueries({ queryKey: ["user-tracker"] });
      const prev = queryClient.getQueryData<UserTrackerResponse>(["user-tracker"]);
      if (prev) {
        const tempId = -Date.now();
        queryClient.setQueryData<UserTrackerResponse>(["user-tracker"], {
          ...prev,
          bets: [
            {
              id: tempId,
              sport: vars.sport,
              league: vars.league,
              match_id: vars.match_id,
              home_team: vars.home_team,
              away_team: vars.away_team,
              match_date: vars.match_date,
              category: vars.category,
              market: vars.market,
              selection: vars.selection,
              pick_key: vars.pick_key ?? null,
              user_odd: vars.user_odd,
              stake_units: vars.stake_units ?? 1,
              status: "pending",
              created_at: new Date().toISOString(),
            },
            ...prev.bets,
          ],
        });
      }
      return { prev };
    },
    onSuccess: (_data, vars) => {
      toast({
        title: "Pick guardado en Mi Tracker",
        description: `${vars.selection} · ${vars.stake_units}u`,
        variant: "success",
      });
    },
    onError: (err, _vars, ctx) => {
      if (ctx?.prev) {
        queryClient.setQueryData(["user-tracker"], ctx.prev);
      }
      if (!handleAuthError(err)) {
        toast({
          title: "No se pudo guardar el pick",
          description:
            err instanceof Error
              ? err.message
              : "Revisa tu conexión e intenta de nuevo.",
          variant: "error",
        });
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["user-tracker"] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: (betId: number) => deleteUserTrackerBet(betId),
    onMutate: async (betId) => {
      await queryClient.cancelQueries({ queryKey: ["user-tracker"] });
      const prev = queryClient.getQueryData<UserTrackerResponse>(["user-tracker"]);
      if (prev) {
        queryClient.setQueryData<UserTrackerResponse>(["user-tracker"], {
          ...prev,
          bets: prev.bets.filter((b) => b.id !== betId),
        });
      }
      return { prev };
    },
    onSuccess: () => {
      toast({
        title: "Pick eliminado",
        description: selection,
        variant: "info",
      });
    },
    onError: (err, _vars, ctx) => {
      if (ctx?.prev) {
        queryClient.setQueryData(["user-tracker"], ctx.prev);
      }
      if (!handleAuthError(err)) {
        toast({
          title: "No se pudo quitar el pick",
          description:
            err instanceof Error
              ? err.message
              : "Revisa tu conexión e intenta de nuevo.",
          variant: "error",
        });
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["user-tracker"] });
    },
  });

  if (!isAuthenticated) {
    return (
      <Button
        type="button"
        size="sm"
        variant="outline"
        className={cn(
          "min-h-10 border-primary/35 bg-primary/10 text-[11px] text-primary hover:bg-primary/20 md:min-h-8",
          compact ? "px-2.5" : "px-3",
          className
        )}
        onClick={(e) => {
          e.stopPropagation();
          openAuthModal();
        }}
      >
        <LogIn className="mr-1 size-3.5" />
        {compact ? "Acceder para guardar" : "Inicia sesión con Google para guardar en tu Tracker"}
      </Button>
    );
  }

  if (savedBet) {
    return (
      <div
        className={cn(
          "inline-flex flex-wrap items-center gap-1.5",
          className
        )}
        onClick={(e) => e.stopPropagation()}
      >
        <span className="inline-flex min-h-10 items-center gap-1 rounded-md border border-signal-positive-border bg-signal-positive-soft px-2.5 font-mono text-[11px] font-semibold text-signal-positive tabular-nums md:min-h-8">
          <CheckCircle2 className="size-3.5 shrink-0" />
          Guardado · {savedBet.stake_units}u
        </span>
        <Button
          type="button"
          size="sm"
          variant="ghost"
          className="min-h-10 px-2.5 text-[11px] text-muted-foreground hover:text-signal-negative md:min-h-8"
          disabled={deleteMut.isPending}
          onClick={(e) => {
            e.stopPropagation();
            deleteMut.mutate(savedBet.id);
          }}
        >
          <X className="mr-0.5 size-3" />
          {deleteMut.isPending ? "Quitando..." : "Quitar"}
        </Button>
      </div>
    );
  }

  return (
    <div
      className={cn(
        "flex flex-wrap items-center gap-1.5",
        className
      )}
      onClick={(e) => e.stopPropagation()}
    >
      <div
        role="group"
        aria-label="Unidades"
        className="inline-flex items-center rounded-md border border-border/80 bg-background/70 p-0.5"
      >
        {STAKE_OPTIONS.map((unit) => {
          const active = stakeUnits === unit;
          return (
            <button
              key={unit}
              type="button"
              aria-pressed={active}
              onClick={(e) => {
                e.stopPropagation();
                setStakeUnits(unit);
              }}
              className={cn(
                "rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold tabular-nums transition-colors",
                active
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              {unit}u
            </button>
          );
        })}
      </div>

      <Button
        type="button"
        size="sm"
        variant="outline"
        className={cn("min-h-10 text-[11px] md:min-h-8", compact ? "px-2.5" : "px-3")}
        disabled={saveMut.isPending}
        onClick={(e) => {
          e.stopPropagation();
          saveMut.mutate({
            sport,
            league,
            match_id: matchId,
            home_team: homeTeam,
            away_team: awayTeam,
            match_date: matchDate,
            category,
            market,
            selection,
            user_odd: Number(userOdd > 1 ? userOdd : 1.8),
            stake_units: stakeUnits,
            pick_key: pickKey ?? undefined,
            spec: spec ?? undefined,
          });
        }}
      >
        <BookmarkPlus className="mr-1 size-3.5" />
        {saveMut.isPending ? "Guardando..." : "Guardar en Tracker"}
      </Button>

      {(saveMut.isError || deleteMut.isError) && (
        <span className="text-[10px] text-signal-negative">
          No se pudo actualizar el Tracker.
        </span>
      )}
    </div>
  );
}
