/* The demo: a drawn cursor presses "Shake it for me", waits for the lights, melts the snow off the home button and lets it
   snow again. It uses the same handlers as a real pointer and runs on the scene clock, so with ?rec it is the same every time. */
import { DEMO } from '../settings.js';
import { clamp, mix } from './math.js';

const inOut = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;

export function createDemo(api, enabled) {
  const d = { on: enabled, marks: [], update, draw, stop };   // marks: [what, second] for everything the cursor does
  let T = 0, phase = 'wait', t0 = 0, then = null;
  let x = 0, y = 0, fx = 0, fy = 0, tx = 0, ty = 0, dur = 1;          // the cursor, and the move it is making
  let shown = 9e9, hidden = 9e9, press = -9, held = false, lit = -1, cx = 0, half = 0;

  const park = () => { const [W, H] = api.size(); return [W * DEMO.park[0], H * DEMO.park[1]]; };
  const go = (nx, ny, sec, next) => { fx = x; fy = y; tx = nx; ty = ny; dur = sec; t0 = T; then = next; phase = 'glide'; };
  const wait = (name) => { phase = name; t0 = T; };
  const mark = (what) => d.marks.push([what, +T.toFixed(4)]);
  const click = () => { press = T; mark('click'); api.press(); };
  const toButton = (next) => { const b = api.box('act'); go(b[0] + b[2] * .12, b[1] + b[3] * .1, DEMO.glide, next); };

  function update(dt) {
    if (!d.on) return;
    T += dt;
    if (phase === 'wait') { if (T >= DEMO.start) { [x, y] = park(); shown = T; hidden = 9e9; mark('show'); toButton(() => { click(); const [W, H] = api.size(); go(x + W * .03, y + H * .12, DEMO.glide, () => wait('watch')); }); } }
    else if (phase === 'glide') { const k = clamp((T - t0) / dur), e = inOut(k); x = mix(fx, tx, e); y = mix(fy, ty, e); api.move(x, y); if (k >= 1) then(); }
    else if (phase === 'watch') {                                       // until the lights are on and the new headline has been read
      if (api.stage() === 1 && lit < 0) { lit = T; mark('lights'); }
      if ((lit >= 0 && T - lit >= DEMO.beat) || T - t0 > DEMO.watchMax) {
        const b = api.box('home'); cx = b[0]; half = b[2] * DEMO.reach;
        go(cx - half, b[1], DEMO.glide, () => { api.down(x, y); held = true; mark('down'); wait('melt'); });
      }
    }
    else if (phase === 'melt') {                                        // press and hold, drifting slowly from side to side
      x = cx - half * Math.cos((T - t0) * Math.PI * 2 / DEMO.sweep); api.move(x, y);
      if (api.stage() === 2 || T - t0 > DEMO.meltMax) { api.up(); held = false; mark('up'); wait('found'); }
    }
    else if (phase === 'found') { if (T - t0 >= DEMO.beat) toButton(() => { click(); const p = park(); go(p[0], p[1], DEMO.glide, () => { hidden = T; mark('hide'); wait('rest'); }); }); }
    if (T >= DEMO.loop) { T -= DEMO.loop; d.marks.length = 0; phase = 'wait'; lit = -1; shown = 9e9; hidden = 9e9; press = -9; }
  }

  function draw() {
    const el = api.cursor, a = d.on ? clamp((T - shown) / .3) * (1 - clamp((T - hidden) / .4)) : 0, p = T - press;
    el.style.opacity = a;
    el.style.transform = `translate(${x}px,${y}px) scale(${held || (p >= 0 && p < .14) ? .86 : 1})`;
    const ring = el.firstElementChild, k = clamp(p / .4);              // a ring spreads from each click
    ring.style.opacity = p >= 0 && p < .4 ? .8 * (1 - k) : 0;
    ring.style.transform = `scale(${.2 + .8 * k})`;
    api.button.classList.toggle('press', d.on && p >= 0 && p < .18);
  }

  function stop() {                                                     // a real visitor takes over: the scene stays as it is
    if (!d.on) return;
    d.on = false; if (held) api.up(); held = false; api.hover(false);
  }
  return d;
}
