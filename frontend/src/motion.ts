// Browsers always have matchMedia; where it is missing (jsdom) the safe choice is no animation.
export const prefersReducedMotion = () =>
  window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? true
