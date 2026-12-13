import type { ReactNode } from "react";
import { motion } from "motion/react";

export interface HeaderRevealProps {
  children: ReactNode;
  className?: string;
  delay?: number;
}

/**
 * Nivel 1: Aparición suave de cabecera y controles desde arriba.
 */
export function HeaderReveal({
  children,
  className,
  delay = 0,
}: HeaderRevealProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: -18 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.26, ease: "easeOut", delay }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

export const FadeDown = HeaderReveal;

export interface StaggerGridProps {
  children: ReactNode;
  className?: string;
}

const GRID_VARIANTS = {
  hidden: {},
  visible: {
    transition: {
      staggerChildren: 0.045,
    },
  },
};

/**
 * Nivel 2: Contenedor de cascada para tarjetas y KPIs.
 */
export function StaggerGrid({ children, className }: StaggerGridProps) {
  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={GRID_VARIANTS}
      className={className}
    >
      {children}
    </motion.div>
  );
}

export interface StaggerCardProps {
  children: ReactNode;
  index: number;
  className?: string;
}

/**
 * Nivel 2: Entrada en cascada con spring y tope de 0.32s.
 */
export function StaggerCard({ children, index, className }: StaggerCardProps) {
  const delay = Math.min(index * 0.045, 0.32);
  return (
    <motion.div
      initial={{ opacity: 0, y: 18, scale: 0.965 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{
        type: "spring",
        stiffness: 320,
        damping: 28,
        delay,
      }}
      className={className}
    >
      {children}
    </motion.div>
  );
}
