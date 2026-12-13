import { useEffect, useState } from "react";
import { Trophy } from "lucide-react";
import { cn } from "@/lib/utils";

export interface EntityLogoProps {
  src?: string | null;
  name: string;
  kind?: "team" | "league";
  size?: 16 | 20 | 24;
  className?: string;
}

export function isSafeHttpsUrl(raw?: string | null): boolean {
  if (typeof raw !== "string") return false;
  const trimmed = raw.trim();
  if (!trimmed) return false;
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === "https:";
  } catch {
    return false;
  }
}

function extractInitials(name: string): string {
  const words = name
    .trim()
    .split(/\s+/)
    .filter((w) => w.length > 0);
  if (words.length === 0) return "?";
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return `${words[0][0]}${words[1][0]}`.toUpperCase();
}

export function EntityLogo({
  src,
  name,
  kind = "team",
  size = 20,
  className,
}: EntityLogoProps) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  const cleanSrc = typeof src === "string" ? src.trim() : "";

  if (isSafeHttpsUrl(cleanSrc) && !failed) {
    return (
      <img
        src={cleanSrc}
        width={size}
        height={size}
        loading="lazy"
        decoding="async"
        alt=""
        referrerPolicy="no-referrer"
        onError={() => setFailed(true)}
        style={{ width: size, height: size }}
        className={cn("shrink-0 object-contain", className)}
      />
    );
  }

  const iconSize = size === 24 ? 13 : size === 20 ? 11 : 9;
  const textSizeClass =
    size === 24 ? "text-[10px]" : size === 20 ? "text-[9px]" : "text-[8px]";

  return (
    <span
      aria-hidden="true"
      style={{ width: size, height: size }}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full border border-border/70 bg-muted/70 font-mono font-semibold leading-none text-muted-foreground select-none",
        textSizeClass,
        className
      )}
    >
      {kind === "league" ? (
        <Trophy style={{ width: iconSize, height: iconSize }} />
      ) : (
        extractInitials(name)
      )}
    </span>
  );
}
