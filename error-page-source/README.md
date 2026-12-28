# Error pages: snowed in

The scene behind 400, 403, 404, 405, 500 and 503. Django shows it with `templates/errors/scene.html`; the words that
differ per page are in `templates/<code>.html`, the shared ones in `src/content.js`. After a change here:

```
cd error-page-source && npm install && npm run build
```

and commit `static/error-page/`. The numerals 0, 3, 4 and 5 exist; another code needs its shapes in `engine.js`
(`glyph`, `shapes`, `bulbRun`). `DEMO.autoplay = false` in `src/settings.js` turns the drawn cursor off.

## What a person can do

- **Watch the demo.** A drawn cursor presses "Shake it for me", waits for the lights, melts the snow off the home
  button and lets it snow again, every 15 seconds.
- **Take over** with the first press, arrow key, real shake of the window or shake of the phone. The demo stops where
  it is and the scene is yours.
- **Shake the browser window** (desktop): grab its title bar and move it. A sharp stop throws the snow further.
- **Drag the tree** or flick the pointer across the scene; brushing a branch knocks its snow off.
- **Shake or tilt a phone.** Where the motion sensor needs permission, a tap on "Turn on shaking" asks for it.
- **Left and right arrow keys** tilt the world, for when there is no motion sensor.
- **Press and hold** on the snow to melt it. The home button only works once it is free.
- **Let it snow again** puts everything back.
- **Sound** is off until you press "Sound off" in the top right corner.

With `prefers-reduced-motion` there is no demo, the snowfall stands still and the words swap without a fade.

## Modes

- `?rec`: no loop and a fixed random seed. `await window.__render(t)` draws second `t` of the 15-second demo; the same
  `t` always gives the same frame. `window.__ready` resolves once the font is loaded, `window.__duration` is 15.
  `window.__state` holds the stage and what the demo cursor has done.
- `?rec&sound`: the same with the sound switched on. Nothing is played; every sound is listed in
  `window.__state.sounds` with its time, so it can be added to a recording afterwards.

## Licenses

- **Onest** (variable, Latin) by The Onest Project Authors, SIL Open Font License 1.1: `public/OFL-Onest.txt`.
- **three.js** 0.170.0, MIT, installed from npm.
- The broad numerals are built from the outlines of the 0, 3, 4 and 5 of **Inter** Black by The Inter Project Authors, SIL Open
  Font License 1.1. No Inter font file is shipped or loaded.
