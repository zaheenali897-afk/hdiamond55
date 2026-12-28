// A recording must give the same frame for the same time, so with ?rec every Math.random() comes from a fixed seed.
// A page that already runs on its own seeded generator is left alone.
export function seedRandom(seed) {
  if (!/\[native code\]/.test(Function.prototype.toString.call(Math.random)) && !Math.random.seeded) return;
  let s = seed >>> 0;
  Math.random = () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
  Math.random.seeded = true;
}
