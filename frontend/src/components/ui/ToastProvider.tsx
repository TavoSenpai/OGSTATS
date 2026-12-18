import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";

export type ToastVariant = "info" | "success" | "warning" | "error";

export interface ToastInput {
  title: string;
  description?: string;
  variant?: ToastVariant;
  durationMs?: number;
}

interface ToastItem extends ToastInput {
  id: number;
  variant: ToastVariant;
}

interface ToastContextValue {
  toast: (input: ToastInput) => void;
  dismissToast: (id: number) => void;
}

const MAX_TOASTS = 3;
const DEFAULT_DURATION_MS = 3200;

const ToastContext = createContext<ToastContextValue | null>(null);

const VARIANT_STYLES: Record<
  ToastVariant,
  { border: string; accent: string; Icon: typeof Info }
> = {
  info: {
    border: "border-[#38BDF8]/35",
    accent: "text-[#38BDF8]",
    Icon: Info,
  },
  success: {
    border: "border-[#22C55E]/35",
    accent: "text-[#22C55E]",
    Icon: CheckCircle2,
  },
  warning: {
    border: "border-[#F59E0B]/35",
    accent: "text-[#F59E0B]",
    Icon: AlertTriangle,
  },
  error: {
    border: "border-[#FB7185]/40",
    accent: "text-[#FB7185]",
    Icon: XCircle,
  },
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const nextIdRef = useRef(1);
  const timersRef = useRef<Map<number, number>>(new Map());
  const prefersReducedMotion = useReducedMotion();

  const dismissToast = useCallback((id: number) => {
    const timer = timersRef.current.get(id);
    if (timer !== undefined) {
      window.clearTimeout(timer);
      timersRef.current.delete(id);
    }
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const toast = useCallback(
    ({ title, description, variant = "info", durationMs = DEFAULT_DURATION_MS }: ToastInput) => {
      const id = nextIdRef.current++;
      const entry: ToastItem = { id, title, description, variant, durationMs };

      setToasts((prev) => {
        const next = [...prev, entry];
        if (next.length > MAX_TOASTS) {
          const evicted = next.slice(0, next.length - MAX_TOASTS);
          for (const item of evicted) {
            const t = timersRef.current.get(item.id);
            if (t !== undefined) {
              window.clearTimeout(t);
              timersRef.current.delete(item.id);
            }
          }
          return next.slice(next.length - MAX_TOASTS);
        }
        return next;
      });

      const timerId = window.setTimeout(() => {
        dismissToast(id);
      }, durationMs);
      timersRef.current.set(id, timerId);
    },
    [dismissToast]
  );

  useEffect(() => {
    const timers = timersRef.current;
    return () => {
      timers.forEach((timerId) => window.clearTimeout(timerId));
      timers.clear();
    };
  }, []);

  const value = useMemo<ToastContextValue>(
    () => ({ toast, dismissToast }),
    [toast, dismissToast]
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="false"
        className="pointer-events-none fixed right-4 bottom-[calc(4.75rem+env(safe-area-inset-bottom))] left-4 z-50 flex flex-col items-stretch gap-2 md:right-5 md:bottom-5 md:left-auto md:w-88 md:items-end"
      >
        <AnimatePresence initial={false}>
          {toasts.map((item) => {
            const { border, accent, Icon } = VARIANT_STYLES[item.variant];
            return (
              <motion.div
                key={item.id}
                role={item.variant === "error" ? "alert" : "status"}
                initial={
                  prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: 12, scale: 0.97 }
                }
                animate={
                  prefersReducedMotion ? { opacity: 1 } : { opacity: 1, y: 0, scale: 1 }
                }
                exit={
                  prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: 8, scale: 0.97 }
                }
                transition={{ duration: prefersReducedMotion ? 0.1 : 0.18, ease: "easeOut" }}
                className={cn(
                  "pointer-events-auto flex w-full items-start gap-2.5 rounded-xl border bg-[#17202F]/95 px-3.5 py-2.5 shadow-xl backdrop-blur-md",
                  border
                )}
              >
                <Icon className={cn("mt-0.5 size-4 shrink-0", accent)} aria-hidden="true" />
                <div className="min-w-0 flex-1 space-y-0.5">
                  <p className="text-xs font-semibold text-foreground">{item.title}</p>
                  {item.description ? (
                    <p className="text-[11px] leading-snug text-muted-foreground">
                      {item.description}
                    </p>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => dismissToast(item.id)}
                  aria-label="Cerrar notificación"
                  className="inline-flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-white/10 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <X className="size-3.5" />
                </button>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast debe usarse dentro de ToastProvider");
  }
  return ctx;
}
