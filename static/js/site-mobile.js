/*
 * site-mobile.js — tablet and phone behaviour of every page: the menu button, the back-to-top button and
 * scrolling without motion. The design is in responsive.css; on desktop nothing here is visible or active.
 */
(function () {
    var small = window.matchMedia('(max-width: 1000px)');
    var touch = window.matchMedia('(hover: none) and (pointer: coarse)');

    /* ---- menu ---- */
    var toggle = document.getElementById('menuToggle');
    var header = toggle && toggle.closest('header');
    function setMenu(open) {
        header.classList.toggle('menu-open', open);
        toggle.setAttribute('aria-expanded', open);
    }
    if (header) {
        toggle.addEventListener('click', function () { setMenu(!header.classList.contains('menu-open')); });
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && header.classList.contains('menu-open')) { setMenu(false); toggle.focus(); }
        });
        document.addEventListener('click', function (e) {   // a link to a part of this page, or a tap outside the menu
            if (header.classList.contains('menu-open') && (e.target.closest('.nav-menu a') || !header.contains(e.target))) setMenu(false);
        });
        small.addEventListener('change', function () { setMenu(false); });
    }

    /* ---- back to top: appears after one screen, jumps without animation ---- */
    var top = document.getElementById('backToTop');
    if (top) {
        // The original style.css makes <body> the scrolling element of the homepage; other pages scroll the window.
        var update = function () { top.hidden = Math.max(window.scrollY, document.body.scrollTop) < window.innerHeight; };
        document.addEventListener('scroll', update, { capture: true, passive: true });
        update();
        top.addEventListener('click', function () {
            window.scrollTo(0, 0);
            document.body.scrollTop = 0;
        });
    }

    /* ---- other scripts that ask for smooth scrolling (product page) jump straight there on tablets and phones ---- */
    var scrollIntoView = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = function (options) {
        if (options && typeof options === 'object' && (small.matches || touch.matches)) {
            options = Object.assign({}, options, { behavior: 'auto' });
        }
        return scrollIntoView.call(this, options);
    };
})();
