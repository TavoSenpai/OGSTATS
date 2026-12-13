import { useState } from "react";
import type { ReactNode } from "react";
import { NavLink, useLocation, useOutlet } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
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
import { OgstatsMark } from "@/components/ui/OgstatsMark";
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

const ROUTE_VARIANTS = {
  enter: { opacity: 0, y: 4 },
  center: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: -2 },
};

const ROUTE_TRANSITION = {
  duration: 0.16,
  ease: [0.22, 1, 0.36, 1] as const,
};

const INDICATOR_TRANSITION = {
  type: "spring" as const,
  stiffness: 420,
  damping: 34,
};

export interface AppShellProps {
  children?: ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  const [moreOpen, setMoreOpen] = useState(false);
  const [legalOpen, setLegalOpen] = useState(false);
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const outlet = useOutlet();

  const isMoreRouteActive = MORE_NAV_ITEMS.some((item) =>
    location.pathname.startsWith(item.to)
  );

  return (
    <div className="flex min-h-dvh w-full max-w-full flex-col overflow-x-hidden bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b border-border bg-background">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-3 px-4">
          <NavLink
            to="/"
            end
            className="flex min-h-11 items-center gap-2 font-heading text-sm font-semibold tracking-tight text-foreground"
          >
            <OgstatsMark />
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
                      "relative z-0 inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors active:scale-[0.985]",
                      isActive
                        ? "text-foreground"
                        : "text-muted-foreground hover:bg-secondary/60 hover:text-foreground"
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive ? (
                        <motion.span
                          layoutId="active-nav-pill"
                          transition={INDICATOR_TRANSITION}
                          className="absolute inset-0 -z-10 rounded-md border border-border bg-secondary"
                        />
                      ) : null}
                      <Icon className="size-3.5" />
                      <span>{item.label}</span>
                    </>
                  )}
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
            className="inline-flex min-h-11 min-w-11 cursor-pointer items-center justify-center rounded-lg text-muted-foreground transition-colors active:scale-[0.985] hover:bg-muted hover:text-foreground"
          >
            {theme === "dark" ? (
              <Sun className="size-5" />
            ) : (
              <Moon className="size-5" />
            )}
          </button>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 overflow-x-hidden px-4 pt-5 pb-8 md:px-6 md:py-7">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={location.pathname}
            variants={ROUTE_VARIANTS}
            initial="enter"
            animate="center"
            exit="exit"
            transition={ROUTE_TRANSITION}
          >
            {children ?? outlet}
          </motion.div>
        </AnimatePresence>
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
            className="inline-flex min-h-11 shrink-0 cursor-pointer items-center self-start font-medium text-foreground underline underline-offset-4 active:scale-[0.985] hover:text-primary sm:self-center"
          >
            Aviso completo
          </button>
        </div>
      </footer>

      <nav
        aria-label="Barra de navegación inferior"
        className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-background pb-[env(safe-area-inset-bottom)] md:hidden"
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
                    "relative flex min-h-11 min-w-11 flex-col items-center justify-center gap-0.5 rounded-md text-[11px] font-medium transition-colors active:scale-[0.985]",
                    isActive
                      ? "text-primary"
                      : "text-muted-foreground hover:text-foreground"
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    {isActive ? (
                      <motion.span
                        layoutId="active-tab-dot"
                        transition={INDICATOR_TRANSITION}
                        className="absolute top-1 h-0.5 w-6 rounded-full bg-primary"
                      />
                    ) : null}
                    <Icon className="size-5" />
                    <span>{item.label}</span>
                  </>
                )}
              </NavLink>
            );
          })}

          <button
            type="button"
            onClick={() => setMoreOpen(true)}
            aria-expanded={moreOpen}
            aria-label="Más secciones"
            className={cn(
              "relative flex min-h-11 min-w-11 cursor-pointer flex-col items-center justify-center gap-0.5 rounded-md text-[11px] font-medium transition-colors active:scale-[0.985]",
              isMoreRouteActive
                ? "text-primary"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            {isMoreRouteActive ? (
              <motion.span
                layoutId="active-tab-dot"
                transition={INDICATOR_TRANSITION}
                className="absolute top-1 h-0.5 w-6 rounded-full bg-primary"
              />
            ) : null}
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
                      "flex min-h-12 items-center gap-3 rounded-lg border px-4 py-2.5 text-sm font-medium transition-colors",
                      isActive
                        ? "border-primary/40 bg-primary/10 text-primary"
                        : "border-transparent text-foreground hover:bg-secondary"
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
