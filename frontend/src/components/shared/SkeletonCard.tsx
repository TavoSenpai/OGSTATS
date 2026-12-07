import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export interface SkeletonCardProps {
  lines?: number;
  showHeader?: boolean;
  showBar?: boolean;
  className?: string;
}

export function SkeletonCard({
  lines = 3,
  showHeader = true,
  showBar = true,
  className,
}: SkeletonCardProps) {
  return (
    <div
      className={cn(
        "space-y-3 rounded-xl border border-border bg-card p-4",
        className
      )}
    >
      {showHeader ? (
        <div className="flex items-center justify-between gap-3">
          <Skeleton className="h-4 w-24" />
          <Skeleton className="h-5 w-14 rounded-full" />
        </div>
      ) : null}

      <div className="space-y-2">
        {Array.from({ length: lines }).map((_, idx) => (
          <Skeleton
            key={idx}
            className={cn("h-4", idx === lines - 1 ? "w-2/3" : "w-full")}
          />
        ))}
      </div>

      {showBar ? <Skeleton className="h-2.5 w-full rounded-full" /> : null}
    </div>
  );
}
