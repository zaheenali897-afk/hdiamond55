export const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
export const mix = (a, b, t) => a + (b - a) * t;
export const ss = (a, b, v) => { v = clamp((v - a) / (b - a)); return v * v * (3 - 2 * v); };

// The curve of the CSS keyword "ease", cubic-bezier(.25,.1,.25,1): x in 0..1 gives y in 0..1.
export function cssEase(x) {
  if (x <= 0) return 0;
  if (x >= 1) return 1;
  let t = x;
  for (let i = 0; i < 6; i++) {
    const u = 1 - t, bx = 3 * u * u * t * .25 + 3 * u * t * t * .25 + t * t * t;
    const dx = 3 * u * u * .25 + 6 * u * t * (.25 - .25) + 3 * t * t * (1 - .25);
    t -= (bx - x) / (dx || 1);
  }
  const u = 1 - t;
  return 3 * u * u * t * .1 + 3 * u * t * t + t * t * t;
}
