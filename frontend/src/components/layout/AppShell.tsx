import { useState } from "react";
import type { ReactNode } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Flame,
  Home,
  Menu,
  Moon,
  Sliders,
  Sun,
  Trophy,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { ResponsiveSheet } from "@/components/shared/ResponsiveSheet";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { useTheme } from "@/hooks/useTheme";
import { cn } from "@/lib/utils";

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  end?: boolean;
}

const PRIMARY_NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Inicio", icon: Home, end: true },
  { to: "/football", label: "Fútbol", icon: Activity },
  { to: "/nba", label: "NBA", icon: Flame },
  { to: "/reports", label: "Reportes", icon: BarChart3 },
];

const MORE_NAV_ITEMS: NavItem[] = [
  { to: "/players", label: "Jugadores", icon: Users },
  { to: "/simulator", label: "Simulador", icon: Sliders },
  { to: "/standings", label: "Tablas", icon: Trophy },
];

const ALL_NAV_ITEMS: NavItem[] = [...PRIMARY_NAV_ITEMS, ...MORE_NAV_ITEMS];

export interface AppShellProps {
  children?: ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  const [moreOpen, setMoreOpen] = useState(false);
  const [legalOpen, setLegalOpen] = useState(false);
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();

  const isMoreRouteActive = MORE_NAV_ITEMS.some((item) =>
    location.pathname.startsWith(item.to)
  );

  return (
    <div className="flex min-h-dvh w-full max-w-full flex-col overflow-x-hidden bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b border-border bg-background/90 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-3 px-4 md:h-16">
          <NavLink
            to="/"
            end
            className="flex min-h-11 items-center gap-2 font-heading text-base font-bold tracking-tight"
          >
            <span className="inline-flex size-7 items-center justify-center rounded-lg bg-teal-700 text-xs font-extrabold text-white">
              OG
            </span>
            <span>OGSTATS</span>
          </NavLink>

          <nav
            aria-label="Navegación principal"
            className="hidden items-center gap-1 md:flex"
          >
            {ALL_NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    cn(
                      "inline-flex min-h-11 items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors",
                      isActive
                        ? "bg-teal-700/10 text-teal-700 dark:bg-teal-500/15 dark:text-teal-400"
                        : "text-muted-foreground hover:bg-muted hover:text-foreground"
                    )
                  }
                >
                  <Icon className="size-4" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </nav>

          <button
            type="button"
            onClick={toggleTheme}
            aria-label={
              theme === "dark" ? "Activar tema claro" : "Activar tema oscuro"
            }
            className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            {theme === "dark" ? (
              <Sun className="size-5" />
            ) : (
              <Moon className="size-5" />
            )}
          </button>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pt-4 pb-6 md:py-6">
        {children ?? <Outlet />}
      </main>

      <footer
        role="contentinfo"
        className="mx-auto mt-6 w-full max-w-6xl border-t border-border/60 px-4 pt-4 pb-[calc(5.25rem+env(safe-area-inset-bottom))] text-[11px] leading-relaxed text-muted-foreground md:pb-6"
      >
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-2">
            <span className="mt-0.5 inline-flex shrink-0 items-center rounded border border-border bg-muted/60 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-foreground tabular-nums">
              +18
            </span>
            <p className="min-w-0">
              OGSTATS es una herramienta estadística e informativa basada en
              modelos cuantitativos. No es una casa de apuestas, no garantiza
              resultados y no constituye asesoramiento financiero. Uso exclusivo
              para mayores de 18 años. Juega con responsabilidad.
            </p>
          </div>

          <button
            type="button"
            onClick={() => setLegalOpen(true)}
            className="inline-flex min-h-11 shrink-0 items-center self-start font-medium text-foreground underline underline-offset-4 hover:text-teal-600 sm:self-center dark:hover:text-teal-400"
          >
            Aviso completo
          </button>
        </div>
      </footer>

      <nav
        aria-label="Barra de navegación inferior"
        className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-background/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-md md:hidden"
      >
        <div className="mx-auto grid h-16 max-w-lg grid-cols-5 items-center px-1">
          {PRIMARY_NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    "flex min-h-11 min-w-11 flex-col items-center justify-center gap-0.5 rounded-lg text-[11px] font-medium transition-colors",
                    isActive
                      ? "text-teal-700 dark:text-teal-400"
                      : "text-muted-foreground hover:text-foreground"
                  )
                }
              >
                <Icon className="size-5" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}

          <button
            type="button"
            onClick={() => setMoreOpen(true)}
            aria-expanded={moreOpen}
            aria-label="Más secciones"
            className={cn(
              "flex min-h-11 min-w-11 flex-col items-center justify-center gap-0.5 rounded-lg text-[11px] font-medium transition-colors",
              isMoreRouteActive
                ? "text-teal-700 dark:text-teal-400"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            <Menu className="size-5" />
            <span>Más</span>
          </button>
        </div>
      </nav>

      <Sheet open={moreOpen} onOpenChange={setMoreOpen}>
        <SheetContent
          side="bottom"
          className="rounded-t-2xl pb-[calc(1rem+env(safe-area-inset-bottom))]"
        >
          <div className="mx-auto mt-2.5 h-1.5 w-10 shrink-0 rounded-full bg-muted-foreground/30" />
          <SheetHeader className="pt-1">
            <SheetTitle>Más herramientas</SheetTitle>
            <SheetDescription>
              Accede a líderes de jugadores, simulador personalizado y tablas.
            </SheetDescription>
          </SheetHeader>
          <div className="grid gap-1.5 px-4 pb-2">
            {MORE_NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={() => setMoreOpen(false)}
                  className={({ isActive }) =>
                    cn(
                      "flex min-h-12 items-center gap-3 rounded-xl px-4 py-2.5 text-sm font-medium transition-colors",
                      isActive
                        ? "bg-teal-700/10 text-teal-700 dark:bg-teal-500/15 dark:text-teal-400"
                        : "text-foreground hover:bg-muted"
                    )
                  }
                >
                  <Icon className="size-5 shrink-0" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}

            <button
              type="button"
              onClick={toggleTheme}
              className="flex min-h-12 items-center justify-between gap-3 rounded-xl border border-border/70 px-4 py-2.5 text-sm font-medium text-foreground transition-colors hover:bg-muted"
            >
              <span className="flex items-center gap-3">
                {theme === "dark" ? (
                  <Sun className="size-5 shrink-0" />
                ) : (
                  <Moon className="size-5 shrink-0" />
                )}
                <span>Tema visual</span>
              </span>
              <span className="text-xs text-muted-foreground">
                {theme === "dark" ? "Oscuro" : "Claro"}
              </span>
            </button>
          </div>
        </SheetContent>
      </Sheet>

      <ResponsiveSheet
        open={legalOpen}
        onOpenChange={setLegalOpen}
        title="Aviso Legal y Uso Responsable (+18)"
        description="Alcance estadístico y descargo de responsabilidad de OGSTATS"
      >
        <div className="space-y-3 text-xs leading-relaxed text-muted-foreground">
          <p>
            <strong className="text-foreground">
              Naturaleza estrictamente informativa:
            </strong>{" "}
            OGSTATS calcula distribuciones de probabilidad mediante modelos
            matemáticos (Poisson-Dixon-Coles, Binomial Negativa, ratings ELO/WAR
            y simulaciones Monte Carlo). No opera apuestas, no procesa pagos ni
            intermedia con operadores de juego.
          </p>
          <p>
            <strong className="text-foreground">Sin garantía de acierto:</strong>{" "}
            Toda proyección deportiva está sujeta a varianza e incertidumbre.
            Los momios justos (<em>fair odds</em>) mostrados representan el
            inverso matemático de la probabilidad estimada sin margen comercial
            y no constituyen recomendación financiera.
          </p>
          <p>
            <strong className="text-foreground">Restricción +18:</strong> El
            contenido está dirigido exclusivamente a personas mayores de 18 años
            (o la mayoría de edad legal aplicable en su jurisdicción). Si
            decides participar en juegos de azar, hazlo con límites claros y
            responsabilidad.
          </p>
        </div>
      </ResponsiveSheet>
    </div>
  );
}
