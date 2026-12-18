export type GlossaryTermKey =
  | "rendimiento"
  | "acierto"
  | "cuota_justa"
  | "ventaja"
  | "bajas"
  | "sin_empate"
  | "goles_esperados"
  | "fuerza"
  | "ataque_nba"
  | "brier"
  | "clv";

export interface GlossaryEntry {
  title: string;
  description: string;
}

export const GLOSSARY_TERMS: Record<GlossaryTermKey, GlossaryEntry> = {
  rendimiento: {
    title: "Balance personal",
    description:
      "Porcentaje de ganancia o pérdida simulando apostar siempre la misma cantidad (1 unidad) en cada jugada cerrada.",
  },
  acierto: {
    title: "Porcentaje de acierto",
    description:
      "Proporción de recomendaciones ganadas frente al total de jugadas ya finalizadas.",
  },
  cuota_justa: {
    title: "Cuota justa",
    description:
      "Precio mínimo que debería pagar una casa de apuestas para que la jugada sea equilibrada según la probabilidad calculada.",
  },
  ventaja: {
    title: "Ventaja",
    description:
      "Diferencia positiva entre la probabilidad calculada y la probabilidad implícita de la cuota de mercado.",
  },
  bajas: {
    title: "Impacto de bajas",
    description:
      "Ajuste automático en Goles esp. y probabilidades cuando faltan jugadores clave por lesión o suspensión.",
  },
  sin_empate: {
    title: "Sin Empate",
    description:
      "Si el partido termina empatado, la jugada se anula y se devuelve el monto apostado.",
  },
  goles_esperados: {
    title: "Goles esp.",
    description:
      "Promedio de goles proyectado para cada equipo según su ataque, defensa y forma reciente.",
  },
  fuerza: {
    title: "Fuerza del equipo",
    description:
      "Calificación histórica de nivel competitivo: a mayor puntaje, mayor solidez frente a rivales de su liga.",
  },
  ataque_nba: {
    title: "Ataque (NBA)",
    description:
      "Puntos que anota el equipo por cada 100 posesiones. Sirve para medir su eficiencia ofensiva real.",
  },
  brier: {
    title: "Brier Score",
    description:
      "Calificación de precisión de las probabilidades (de 0 a 1). Más cerca de 0 es mejor; 0.250 equivale a azar (50/50).",
  },
  clv: {
    title: "Mejora de cuota (CLV)",
    description:
      "Mide si se tomó una cuota mejor que la del cierre antes del partido. Positivo significa haber entrado a mejor precio.",
  },
};
