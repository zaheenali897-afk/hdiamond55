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
     * visitors scrolled past whole screens of invisible cards. Same fades, distances, order and timing, but a row
     * is visible from the start and fades in only when it is scrolled into view from below. After a jump into the
     * middle of the page (menu link, End key, very fast scroll) it is simply there, never an empty space.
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
            var row = targets[0].parentNode;
            ScrollTrigger.create({
                trigger: row, start: 'top bottom', once: true,
                onEnter: function () {
                    if (row.getBoundingClientRect().top < window.innerHeight * 0.6) return;
                    gsap.from(targets, { x: from.x || 0, y: from.y || 0, opacity: 0, duration: from.duration, stagger: from.stagger || 0 });
                }
            });
        });
        ScrollTrigger.refresh();
    }
})();
