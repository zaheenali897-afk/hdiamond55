/*
 * animation-fixes.js — loaded AFTER your original file.js (which is kept unchanged).
 *
 * file.js animates ".ring-grid .ring" twice. The second animation starts from the state the first one
 * leaves at page load (invisible), so the ring-style tiles fade from invisible to invisible and never
 * appear — on the original HTML site too. This removes ONLY that duplicate; the first ring animation
 * keeps its look; when the rows start is set below.
 */
(function () {
    if (!window.gsap) return;
    var tweens = gsap.getTweensOf('.ring-grid .ring');
    tweens.slice(1).forEach(function (tween) {
        if (tween.scrollTrigger) tween.scrollTrigger.kill();
        tween.kill();
    });
    if (window.ScrollTrigger) startOnEntry();

    /*
     * file.js shows a row only when it has almost left the screen at the top (20% or 5% from the top edge), so
     * visitors scrolled past whole screens of invisible cards. Same fades, distances, order and timing, but each
     * row starts as it comes into view, and stays.
     */
    function startOnEntry() {
        ScrollTrigger.getAll().forEach(function (trigger) {
            var tween = trigger.animation;
            if (!tween || !tween.targets) return;
            var targets = tween.targets(), from = tween.vars;
            trigger.kill();
            tween.kill();
            if (!targets.length) return;
            gsap.set(targets, { clearProps: 'transform,translate,rotate,scale,opacity' });
            gsap.from(targets, {
                x: from.x || 0, y: from.y || 0, opacity: 0, duration: from.duration, stagger: from.stagger || 0,
                scrollTrigger: { trigger: targets[0].parentNode, start: 'top 95%', once: true }
            });
        });
        ScrollTrigger.refresh();
    }
})();
