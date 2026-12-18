import { cn } from "@/lib/utils";

export interface ChipItem {
  id: string;
  label: string;
  badge?: string | number;
  disabled?: boolean;
}

export interface HorizontalChipBarProps {
  items: ChipItem[];
  selectedId: string;
  onSelect: (id: string) => void;
  ariaLabel?: string;
  className?: string;
}

export function HorizontalChipBar({
  items,
  selectedId,
  onSelect,
  ariaLabel = "Filtros",
  className,
}: HorizontalChipBarProps) {
  return (
    <div
      role="group"
      aria-label={ariaLabel}
      className={cn(
        "flex items-center gap-2 overflow-x-auto py-1 [-ms-overflow-style:none] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden",
        className
      )}
    >
      {items.map((item) => {
        const isSelected = item.id === selectedId;
        return (
          <button
            key={item.id}
            type="button"
            aria-pressed={isSelected}
            disabled={item.disabled}
            onClick={() => onSelect(item.id)}
            className={cn(
              "inline-flex min-h-11 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border px-3.5 py-2 text-xs font-medium whitespace-nowrap transition-[color,background-color,border-color,transform] duration-150 select-none active:scale-[0.985] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-45 md:min-h-9",
              isSelected
                ? "border-foreground/30 bg-foreground/10 text-foreground"
                : "border-border bg-card text-muted-foreground hover:border-foreground/20 hover:bg-secondary hover:text-foreground"
            )}
          >
            <span>{item.label}</span>
            {item.badge !== undefined ? (
              <span
                className={cn(
                  "rounded-md px-1.5 py-0.5 font-mono text-[11px] leading-none font-semibold tabular-nums",
                  isSelected
                    ? "bg-foreground/15 text-foreground"
                    : "bg-secondary text-muted-foreground"
                )}
              >
                {item.badge}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
