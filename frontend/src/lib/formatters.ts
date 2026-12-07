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
