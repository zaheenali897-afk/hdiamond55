/*
 * home-animations.js — runs the homepage animations (your original file.js, unchanged) on desktop only.
 *
 * Tablets and phones never download GSAP, ScrollTrigger or file.js. When a desktop window becomes narrow, every
 * animation and scroll trigger is stopped and its inline styles are removed; when it becomes wide again they start
 * afresh. file.js contains animations only: the shop's functions are in other files.
 */
(function () {
    var files = document.currentScript.dataset;
    var small = window.matchMedia('(max-width: 1000px)');
    var touch = window.matchMedia('(hover: none) and (pointer: coarse)');
    var runs = 0, busy = false, running = false;
    var animations = [];   // kept from the start: GSAP forgets finished and waiting ones after a second

    function wanted() { return !small.matches && !touch.matches; }

    /* Scripts run in this order. A second run needs a new address and module scope ("let tl" can't be declared twice). */
    function load(list, done) {
        list.forEach(function (src, i) {
            var script = document.createElement('script');
            if (runs > 1) {
                script.type = 'module';
                src += (src.indexOf('?') < 0 ? '?' : '&') + 'run=' + runs;
            }
            script.async = false;
            script.src = src;
            if (i === list.length - 1) script.onload = done;
            document.body.appendChild(script);
        });
    }

    function start() {
        busy = true;
        runs += 1;
        var list = [files.animations, files.fixes];
        if (runs === 1) list.unshift(files.gsap, files.scrollTrigger);
        load(list, function () {
            busy = false;
            running = true;
            animations = gsap.globalTimeline.getChildren(true, true, true);
            update();   // the window may have changed while the files were loading
        });
    }

    function stop() {
        running = false;
        var elements = [];
        animations.forEach(function (animation) {
            if (animation.targets) elements = elements.concat(animation.targets().filter(function (t) { return t instanceof Element; }));
        });
        ScrollTrigger.getAll().forEach(function (trigger) { trigger.kill(); });
        animations.concat(gsap.globalTimeline.getChildren(true, true, true)).forEach(function (animation) { animation.kill(); });
        // The styles GSAP wrote; anything else in a style attribute (e.g. the hero picture) stays.
        elements.forEach(function (element) {
            ['transform', 'translate', 'rotate', 'scale', 'opacity'].forEach(function (name) { element.style.removeProperty(name); });
            delete element._gsap;   // GSAP's memory of those styles, so a new start measures the element afresh
        });
        animations = [];
    }

    function update() {
        if (busy) return;
        if (wanted() && !running) start();
        else if (!wanted() && running) stop();
    }

    small.addEventListener('change', update);
    touch.addEventListener('change', update);
    update();
})();
