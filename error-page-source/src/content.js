/* Every word on the page. The three stages follow the story: snowed in, lights on, way out found.
   What differs per error page (code, first headline, last line) comes from the Django template: templates/errors/scene.html. */
const page = document.body.dataset;
export const CODE = page.code || '404';
export const HOME_URL = '/';                // where "Home" and "Take me home" lead; while it starts with #, a note is shown instead

export const COPY = {
  scene: 'A fir tree buried in snow, with a giant wooden marquee ' + CODE + ' with light bulbs standing behind it',
  nav: 'Home',
  home: 'Take me home',                     // also painted on the plate in the snow
  soundOn: 'Sound on',
  soundOff: 'Sound off',
  stages: [
    {
      title: document.getElementById('h').textContent,
      keep: 'keep' in page && page.last,     // pages with something to do (reload, try again) say so from the start
      lines: {
        desktop: 'Shake this window. Something may still be under there.',
        touch: 'Grab the tree and shake it. Something may still be under there.',
        phone: 'Shake your phone. Something may still be under there.',            // once the motion sensor reports
        tap: 'Tap anywhere to turn on the sensor, then shake your phone.',          // where the sensor needs permission first
      },
      actions: { shake: 'Shake it for me', sensor: 'Turn on shaking' },
    },
    { title: 'Still no page. But look, lights', line: 'The snow buried your way out. Press and hold to melt it.', action: 'Let it snow again' },
    { title: 'Found the way out', line: page.last, action: 'Let it snow again' },
  ],
  buriedNote: 'Still under the snow. Press and hold to melt it.',
  homeNote: 'This is where your home page opens.',
};
