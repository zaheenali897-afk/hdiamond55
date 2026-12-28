/* Settings worth tuning */
export const S = {
  treeH: 6.2, radius: 2.15, levels: 21,     // tree shape
  stick: 1,                                 // higher = snow holds on longer
  stubborn: .012,                           // share of snow that only melting removes
  meltRadius: 78, meltSpeed: 1.5,           // px, amount per second
  slosh: 1.1, carry: 1.7,                   // how hard window shaking throws the snow around, and how much a sudden stop adds
  auto: 5.5,                                // same for the "Shake it for me" button
  depth: 1,                                 // how deep the snow lies once it has all come down and levelled
  snow: 1.42,                               // clump size; volume grows with its cube
  bulbs: ['#ffc56e','#ffc56e','#ffb050','#ff5a3c','#ffd79a'],
};

/* The demo: a drawn cursor plays the page until the first real press, key, shake or window move. Times are seconds. */
export const DEMO = {
  autoplay: true,                           // false: the page waits for its visitor, as a 404 page in production would
  loop: 15,                                 // length of one run; with ?rec, window.__render(t) repeats after this
  start: .5,                                // the cursor appears
  park: [.76, .66],                         // where it waits, as shares of the window's width and height
  glide: 1,                              // a move from one place to the next
  beat: .8,                                 // a pause to read the new headline
  sweep: 2.6, reach: .3,                    // while melting it wanders across the button: one pass, and how far (share of the button's width)
  watchMax: 7, meltMax: 9,                  // give up waiting for the lights, and for the button to come free
};

/* A fixed seed for Math.random() while recording (?rec) */
export const SEED = 404;
