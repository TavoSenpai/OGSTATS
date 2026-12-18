import type { MatchReport } from "@/types/api";

/**
 * Formatea una probabilidad (0..1 o 0..100) como porcentaje legible.
 * Por defecto asume escala 0..1 (ej. 0.684 -> "68.4%").
 */
export function formatProbability(
  prob: number | null | undefined,
  decimals = 1
): string {
  if (prob == null || !Number.isFinite(prob)) {
    return "--";
  }
  const pct = prob <= 1 && prob >= 0 ? prob * 100 : prob;
  return `${pct.toFixed(decimals)}%`;
}

/**
 * Formatea un momio decimal (ej. 1.85 -> "1.85").
 */
export function formatDecimalOdd(odd: number | null | undefined): string {
  if (odd == null || !Number.isFinite(odd) || odd <= 1) {
    return "--";
  }
  return odd.toFixed(2);
}

/**
 * Convierte un momio decimal (> 1.0) a momio americano entero.
 */
export function decimalToAmericanOdd(
  odd: number | null | undefined
): number | null {
  if (odd == null || !Number.isFinite(odd) || odd <= 1) {
    return null;
  }
  if (odd >= 2.0) {
    return Math.round((odd - 1) * 100);
  }
  return Math.round(-100 / (odd - 1));
}

/**
 * Formatea un momio americano con signo explícito ("+120", "-145").
 * Si se pasa un momio decimal en `decimalFallback`, lo convierte automáticamente
 * cuando `americanOdd` es nulo.
 */
export function formatAmericanOdd(
  americanOdd: number | null | undefined,
  decimalFallback?: number | null
): string {
  const resolved =
    americanOdd != null && Number.isFinite(americanOdd) && americanOdd !== 0
      ? Math.round(americanOdd)
      : decimalToAmericanOdd(decimalFallback);

  if (resolved == null || !Number.isFinite(resolved)) {
    return "--";
  }
  return resolved > 0 ? `+${resolved}` : `${resolved}`;
}

/**
 * Reemplaza cualquier separador "@" en textos de enfrentamiento por "vs".
 * Ej: "LAL @ BOS" -> "LAL vs BOS", "@ BOS" -> "vs BOS".
 */
export function normalizeMatchup(text: string): string {
  return text
    .replace(/\s*@\s*/g, " vs ")
    .replace(/\s{2,}/g, " ")
    .trim();
}

/**
 * Construye un texto de enfrentamiento sin usar nunca "@".
 */
export function formatMatchup(home: string, away: string): string {
  const cleanHome = normalizeMatchup(home);
  const cleanAway = normalizeMatchup(away);
  if (!cleanHome) return cleanAway;
  if (!cleanAway) return cleanHome;
  return `${cleanHome} vs ${cleanAway}`;
}

/**
 * Extrae la hora local (HH:MM) de una fecha ISO UTC. Devuelve "" si no es válida.
 */
export function formatLocalTime(isoDate: string | null | undefined): string {
  if (!isoDate) return "";
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) return "";
  try {
    return new Intl.DateTimeFormat("es-MX", {
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(parsed);
  } catch {
    return "";
  }
}

/**
 * Combina fecha local (YYYY-MM-DD) y hora local (HH:MM) cuando es válida.
 */
export function formatDateWithTime(
  localDate: string,
  isoDate: string | null | undefined,
  timeValid: boolean | undefined = true,
  localTime?: string | null
): string {
  if (timeValid === false) {
    return localDate;
  }
  const time = (localTime && localTime.trim()) || formatLocalTime(isoDate);
  return time ? `${localDate} · ${time}` : localDate;
}

/**
 * Convierte un timestamp ISO UTC (ej. "2026-12-08T20:00Z") a fecha y hora local
 * legible ("YYYY-MM-DD · HH:MM"). Devuelve "—" si es nulo o inválido.
 */
export function formatIsoDateTime(isoDate: string | null | undefined): string {
  const raw = typeof isoDate === "string" ? isoDate.trim() : "";
  if (!raw) return "—";
  if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) return raw;

  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return "—";

  const y = parsed.getFullYear();
  const m = String(parsed.getMonth() + 1).padStart(2, "0");
  const d = String(parsed.getDate()).padStart(2, "0");
  const localDate = `${y}-${m}-${d}`;
  const time = formatLocalTime(raw);
  return time ? `${localDate} · ${time}` : localDate;
}

/**
 * Calcula métricas acumuladas y proyectadas en vivo de córners y tarjetas.
 */
export function getLiveCornersCardsSummary(
  lp: NonNullable<MatchReport["live_progression"]>
) {
  const ls = lp.live_stats;
  const rem = lp.remaining_projections;
  const cornersHome = Number(ls.corners_home ?? 0);
  const cornersAway = Number(ls.corners_away ?? 0);
  const cornersActual = cornersHome + cornersAway;
  const cornersProy = cornersActual + Number(rem.corners_total ?? 0);

  const cardsH =
    Number(ls.yellow_cards_home ?? 0) + Number(ls.red_cards_home ?? 0);
  const cardsA =
    Number(ls.yellow_cards_away ?? 0) + Number(ls.red_cards_away ?? 0);
  const cardsActual = cardsH + cardsA;
  const cardsProy = cardsActual + Number(rem.cards_total ?? 0);
  const reds = Number(ls.red_cards_home ?? 0) + Number(ls.red_cards_away ?? 0);

  return {
    cornersHome,
    cornersAway,
    cornersActual,
    cornersProy,
    cardsH,
    cardsA,
    cardsActual,
    cardsProy,
    reds,
  };
}

/**
 * Suma o resta días a una fecha ISO YYYY-MM-DD devolviendo YYYY-MM-DD.
 */
export function addDaysIso(baseIso: string, days: number): string {
  const dt = new Date(`${baseIso}T12:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() + days);
  return dt.toISOString().slice(0, 10);
}

/**
 * Normaliza textos estadísticos visibles homologando cualquier mención a xG
 * o goles esperados hacia "Goles esp.".
 */
export function formatStatCopy(text: string): string {
  if (!text) return "";
  return text
    .replace(/\bgoles\s+esperados\b/gi, "Goles esp.")
    .replace(/\bxG\b/gi, "Goles esp.")
    .replace(/Goles esp\.\s*(?:proyectad[oa]s?|estimad[oa]s?)/gi, "Goles esp.")
    .replace(/\s{2,}/g, " ")
    .trim();
}

/**
 * Filtra etiquetas de evidencia redundantes (ej. "Total proy: ...") y
 * normaliza su terminología con `formatStatCopy`.
 */
export function filterRedundantEvidenceTags(
  tags: string[],
  hasGoalsChip = false
): string[] {
  if (!Array.isArray(tags) || tags.length === 0) return [];
  return tags
    .map((tag) => formatStatCopy(tag))
    .filter((tag) => {
      if (!tag) return false;
      if (/^total\s+proy(?:ectado)?\b/i.test(tag)) return false;
      if (hasGoalsChip && /^goles\s+esp\.\s*:?\s*\d/i.test(tag)) return false;
      return true;
    });
}
