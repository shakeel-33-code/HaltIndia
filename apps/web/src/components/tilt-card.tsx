"use client";

import { motion, useMotionValue, useReducedMotion, useSpring, useTransform } from "motion/react";
import type { PointerEvent, ReactNode } from "react";

export function TiltCard({
  children,
  className = "",
  intensity = 7,
}: {
  children: ReactNode;
  className?: string;
  intensity?: number;
}) {
  const reducedMotion = useReducedMotion();
  const pointerX = useMotionValue(0.5);
  const pointerY = useMotionValue(0.5);
  const spring = { stiffness: 180, damping: 24, mass: 0.55 };
  const rotateY = useSpring(useTransform(pointerX, [0, 1], [-intensity, intensity]), spring);
  const rotateX = useSpring(useTransform(pointerY, [0, 1], [intensity, -intensity]), spring);
  const glareX = useTransform(pointerX, [0, 1], ["15%", "85%"]);
  const glareY = useTransform(pointerY, [0, 1], ["10%", "90%"]);

  function update(event: PointerEvent<HTMLDivElement>) {
    if (reducedMotion || event.pointerType === "touch") return;
    const rect = event.currentTarget.getBoundingClientRect();
    pointerX.set((event.clientX - rect.left) / rect.width);
    pointerY.set((event.clientY - rect.top) / rect.height);
  }

  function reset() {
    pointerX.set(0.5);
    pointerY.set(0.5);
  }

  return (
    <motion.div
      className={`relative [transform-style:preserve-3d] ${className}`}
      style={reducedMotion ? undefined : { rotateX, rotateY, transformPerspective: 1100 }}
      onPointerMove={update}
      onPointerLeave={reset}
      onPointerCancel={reset}
    >
      {children}
      {!reducedMotion ? (
        <motion.span
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 rounded-[inherit] opacity-0 transition-opacity duration-300 group-hover:opacity-100"
          style={{
            background: useTransform(
              [glareX, glareY],
              ([x, y]) => `radial-gradient(circle at ${x} ${y}, rgba(255,255,255,.28), transparent 34%)`,
            ),
          }}
        />
      ) : null}
    </motion.div>
  );
}
