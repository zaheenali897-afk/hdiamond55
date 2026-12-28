import './styles/tokens.css';
import './styles/global.css';
import { CODE, COPY, HOME_URL } from './content.js';
import { DEMO, SEED } from './settings.js';
import { createScene } from './scene/engine.js';
import { seedRandom } from './lib/random.js';

const params = new URLSearchParams(location.search);
const rec = params.has('rec') || window.__RENDERING__ === true;       // frame-exact mode: no loop, window.__render(t) draws second t

// the words: content.js is the one place they live
const $ = id => document.getElementById(id);
$('scene').setAttribute('aria-label', COPY.scene);
$('home').textContent = COPY.home;
$('sound').textContent = COPY.soundOff;
document.querySelector('header a').textContent = COPY.nav;
document.querySelectorAll('[data-home]').forEach(a => { a.href = HOME_URL; });

// every face and weight the page draws, the plate's canvas text included
const fonts = Promise.all(['400 17px Onest', '500 15px Onest', '600 19px Onest'].map(f => document.fonts.load(f))).catch(() => {});

$('act').hidden = false;                                              // without this script it would do nothing
if (!rec) {
  // If WebGL is missing the page stays as it is: the copy and a plain home button.
  try { createScene($('scene'), { code: CODE }); } catch (e) { $('act').hidden = true; console.warn('The 3D scene could not start:', e); }
} else {
  let scene = null, frame = 0;
  const start = () => {
    seedRandom(SEED);
    if (scene) {                                                       // going back in time: a fresh canvas and a fresh scene, replayed from 0
      scene.dispose();
      const old = $('scene'), next = old.cloneNode(false);
      next.removeAttribute('style'); next.removeAttribute('width'); next.removeAttribute('height');
      old.replaceWith(next);
    }
    scene = createScene($('scene'), { rec: true, sound: params.has('sound'), code: CODE });
    frame = 0;
  };
  window.__duration = DEMO.loop;
  window.__render = (t) => {
    t = t % DEMO.loop; if (t < 0) t += DEMO.loop;
    const n = Math.round(t * 60);
    if (!scene || n < frame) start();
    while (frame < n) { scene.step(1 / 60); frame++; }
    scene.draw();
    window.__state = { t, stage: scene.stage, marks: scene.marks, sounds: scene.sounds };   // for checks and for adding sound to a recording
  };
  window.__ready = fonts.then(() => { start(); return true; });
}
