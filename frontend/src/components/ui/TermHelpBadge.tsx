import { useEffect, useId, useRef, useState } from "react";
import { HelpCircle } from "lucide-react";
import { GLOSSARY_TERMS } from "@/lib/glossary";
import type { GlossaryTermKey } from "@/lib/glossary";
import { cn } from "@/lib/utils";

export interface TermHelpBadgeProps {
  term: GlossaryTermKey;
  label?: string;
  className?: string;
}

export function TermHelpBadge({ term, label, className }: TermHelpBadgeProps) {
  const [open, setOpen] = useState(false);
  const [align, setAlign] = useState<"left" | "right" | "center">("center");
  const wrapperRef = useRef<HTMLSpanElement>(null);
  const popoverId = useId();
  const entry = GLOSSARY_TERMS[term];

  useEffect(() => {
    if (!open) return;

    const updateAlignment = () => {
      const el = wrapperRef.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const vw = window.innerWidth;
      if (rect.left < 140) {
        setAlign("left");
      } else if (vw - rect.right < 140) {
        setAlign("right");
      } else {
        setAlign("center");
      }
    };

    updateAlignment();

    const handlePointerDown = (e: PointerEvent) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
      }
    };

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    window.addEventListener("resize", updateAlignment);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("resize", updateAlignment);
    };
  }, [open]);

  const alignClass =
    align === "left"
      ? "left-0"
      : align === "right"
        ? "right-0"
        : "left-1/2 -translate-x-1/2";

  return (
    <span
      ref={wrapperRef}
      className={cn("relative inline-flex items-center align-middle", className)}
      onClick={(e) => e.stopPropagation()}
      onKeyDown={(e) => e.stopPropagation()}
    >
      <button
        type="button"
        aria-label={label ? `Qué significa ${label}` : `Qué significa ${entry.title}`}
        aria-expanded={open}
        aria-controls={open ? popoverId : undefined}
        onClick={(e) => {
          e.stopPropagation();
          setOpen((prev) => !prev);
        }}
        className="inline-flex size-5 cursor-pointer items-center justify-center rounded-full text-muted-foreground/80 transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <HelpCircle className="size-3.5" aria-hidden="true" />
      </button>

      {open ? (
        <div
          id={popoverId}
          role="dialog"
          aria-label={entry.title}
          className={cn(
            "absolute top-full z-50 mt-1.5 w-[min(260px,calc(100vw-2rem))] rounded-xl border border-border bg-popover p-3 text-left font-sans text-xs font-normal text-popover-foreground shadow-lg",
            alignClass
          )}
        >
          <p className="font-semibold text-foreground">{entry.title}</p>
          <p className="mt-1 leading-relaxed text-muted-foreground">
            {entry.description}
          </p>
        </div>
      ) : null}
    </span>
  );
}
