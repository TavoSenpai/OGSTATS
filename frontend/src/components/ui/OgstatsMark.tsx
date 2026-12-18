import { cn } from "@/lib/utils";

export interface OgstatsMarkProps {
  className?: string;
}

/**
 * Isotipo vectorial oficial de OGSTATS — "El Laboratorio Táctico".
 * Adapta sus colores automáticamente a los tokens semánticos del tema activo.
 */
export function OgstatsMark({ className }: OgstatsMarkProps) {
  return (
    <svg
      viewBox="0 0 32 32"
      aria-hidden="true"
      className={cn("size-7 shrink-0", className)}
    >
      <rect
        x="0.75"
        y="0.75"
        width="30.5"
        height="30.5"
        rx="7"
        className="fill-surface-callout stroke-border"
        strokeWidth="1.25"
      />
      <rect
        x="7"
        y="17"
        width="4.25"
        height="7.5"
        rx="1.25"
        className="fill-signal-neutral"
      />
      <rect
        x="13.875"
        y="13"
        width="4.25"
        height="11.5"
        rx="1.25"
        className="fill-signal-positive"
      />
      <rect
        x="20.75"
        y="8.25"
        width="4.25"
        height="16.25"
        rx="1.25"
        className="fill-primary"
      />
      <path
        d="M 9.1 14 L 16 10.2 L 22.9 6.2"
        fill="none"
        className="stroke-foreground"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="22.9" cy="6.2" r="1.75" className="fill-primary" />
    </svg>
  );
}
