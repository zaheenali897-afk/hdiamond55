/*
 * animation-fixes.js — loaded AFTER your original file.js (which is kept unchanged).
 *
 * file.js animates ".ring-grid .ring" twice. The second animation starts from the state the first one
 * leaves at page load (invisible), so the ring-style tiles fade from invisible to invisible and never
 * appear — on the original HTML site too. This removes ONLY that duplicate; the first ring animation
 * (and every other animation in file.js) runs exactly as written.
 */
(function () {
    if (!window.gsap) return;
    var tweens = gsap.getTweensOf('.ring-grid .ring');
    tweens.slice(1).forEach(function (tween) {
        if (tween.scrollTrigger) tween.scrollTrigger.kill();
        tween.kill();
    });
    if (window.ScrollTrigger) ScrollTrigger.refresh();
})();
