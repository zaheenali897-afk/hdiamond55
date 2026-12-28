/* Two synthesized sounds, off until asked: a soft thump when snow lands and a small bell when a light comes on.
   Nothing is loaded; both are built from Web Audio nodes. */
const BELLS = [1046.5, 1174.7, 1318.5, 1568, 1760, 2093];

export function makeNoise(ac, random = Math.random) {
  const buf = ac.createBuffer(1, ac.sampleRate, ac.sampleRate), d = buf.getChannelData(0);
  for (let i = 0; i < d.length; i++) d[i] = random() * 2 - 1;
  return buf;
}
// low-passed noise, 20 ms in and 330 ms out
export function playThump(ac, out, noise, t, v, cutoff, offset) {
  const s = ac.createBufferSource(), f = ac.createBiquadFilter(), g = ac.createGain();
  s.buffer = noise; f.type = 'lowpass'; f.frequency.value = cutoff;
  g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(.16 * v, t + .02); g.gain.exponentialRampToValueAtTime(.001, t + .35);
  s.connect(f).connect(g).connect(out); s.start(t, offset, .4);
}
// three sine partials of a small bell
export function playBell(ac, out, t, v, f) {
  for (const [m, a] of [[1, 1], [2.76, .35], [5.4, .12]]) {
    const o = ac.createOscillator(), g = ac.createGain();
    o.frequency.value = f * m;
    g.gain.setValueAtTime(.035 * a * v, t); g.gain.exponentialRampToValueAtTime(.0001, t + 1.1 / m + .2);
    o.connect(g).connect(out); o.start(t); o.stop(t + 1.5);
  }
}

// log: nothing is played; every sound is written to `events` with its scene time instead, so a recording can add the sound afterwards.
export function createSound({ log = false } = {}) {
  let ac = null, noise = null, lastThump = 0, lastBell = 0, seed = 11;
  const random = log ? () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; } : Math.random;
  const api = {
    on: false, events: [],
    set(on) {
      api.on = on; if (log) return;
      if (on && !ac) { ac = new (window.AudioContext || window.webkitAudioContext)(); noise = makeNoise(ac); }
      ac?.resume();
    },
    thump(time, v) {
      if (!api.on || time - lastThump < .05) return; lastThump = time;
      const cutoff = 260 + random() * 420, offset = random() * .5;
      if (log) api.events.push({ t: time, kind: 'thump', v, cutoff, offset }); else playThump(ac, ac.destination, noise, ac.currentTime, v, cutoff, offset);
    },
    bell(time, v) {
      if (!api.on || time - lastBell < .045) return; lastBell = time;
      const f = BELLS[random() * 6 | 0];
      if (log) api.events.push({ t: time, kind: 'bell', v, f }); else playBell(ac, ac.destination, ac.currentTime, v, f);
    },
    close() { ac?.close(); },
  };
  return api;
}
