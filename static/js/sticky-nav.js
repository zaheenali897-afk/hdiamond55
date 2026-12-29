/*
 * sticky-nav.js — the menu row that stays at the top (design: css/sticky-nav.css; the sticking itself is CSS).
 *
 * - header.is-stuck: the page has scrolled past the top of the header, so the row shows the logo and the bag.
 * - header.has-scroll: the links need more room than there is, so the arrows and the thin bar appear.
 */
(function () {
    var row = document.getElementById('siteMenu');
    var bar = document.getElementById('navScroll');
    var header = row && row.closest('header');
    if (!bar || !header || !window.IntersectionObserver) return;
    var list = row.querySelector('.nav-menu > ul');
    var above = header.querySelector('.nav-bar');
    var track = bar.querySelector('.nav-scroll-track');
    var thumb = bar.querySelector('.nav-scroll-thumb');
    var arrows = bar.querySelectorAll('.nav-scroll-arrow');
    var phone = window.matchMedia('(max-width: 767px)');
    var calm = window.matchMedia('(prefers-reduced-motion: reduce)');
    bar.hidden = false;   // without JavaScript the row still scrolls by touch, wheel and keyboard

    function room() { return Math.max(0, list.scrollWidth - list.clientWidth); }

    /* ---- the bar and the arrows follow the links ---- */
    function draw() {
        var max = room(), width = track.clientWidth;
        var size = Math.max(36, width * list.clientWidth / list.scrollWidth);
        thumb.style.width = size + 'px';
        thumb.style.transform = 'translateX(' + (max ? (width - size) * list.scrollLeft / max : 0) + 'px)';
        arrows[0].setAttribute('aria-disabled', list.scrollLeft <= 1);
        arrows[1].setAttribute('aria-disabled', list.scrollLeft >= max - 1);
    }
    function measure() {
        var scrolls = getComputedStyle(list).display === 'flex' && room() > 1;
        header.classList.toggle('has-scroll', scrolls);
        if (scrolls) draw();
    }
    function show(link) {
        if (!link || !header.classList.contains('has-scroll')) return;
        var a = link.getBoundingClientRect(), box = list.getBoundingClientRect();
        if (a.left < box.left || a.right > box.right) list.scrollLeft += a.left - box.left - (box.width - a.width) / 2;
    }
    function refresh() { measure(); show(list.querySelector(':scope > li > a.current')); }
    list.addEventListener('focusin', function (e) { if (e.target.matches('.nav-menu > ul > li > a:focus-visible')) show(e.target); });

    list.addEventListener('scroll', draw, { passive: true });
    arrows.forEach(function (arrow, i) {
        arrow.addEventListener('click', function () {
            list.scrollBy({ left: (i ? 1 : -1) * Math.max(160, list.clientWidth * .5), behavior: calm.matches ? 'auto' : 'smooth' });
        });
    });

    /* ---- a mouse wheel over the links moves them sideways; at either end the page scrolls as usual ---- */
    list.addEventListener('wheel', function (e) {
        if (e.ctrlKey || e.shiftKey || !header.classList.contains('has-scroll') || e.target.closest('.mega')) return;
        if (Math.abs(e.deltaX) >= Math.abs(e.deltaY)) return;   // trackpads scroll sideways by themselves
        if (e.deltaY < 0 ? list.scrollLeft <= 1 : list.scrollLeft >= room() - 1) return;
        e.preventDefault();
        list.scrollLeft += e.deltaMode === 1 ? e.deltaY * 30 : e.deltaY;
    }, { passive: false });

    /* ---- the bar can be dragged, or pressed anywhere ---- */
    track.addEventListener('pointerdown', function (e) {
        if (e.button) return;
        e.preventDefault();
        var t = thumb.getBoundingClientRect(), left = track.getBoundingClientRect().left;
        var grip = e.clientX >= t.left && e.clientX <= t.right ? e.clientX - t.left : t.width / 2;
        function move(e) { list.scrollLeft = (e.clientX - left - grip) / Math.max(1, track.clientWidth - t.width) * room(); }
        function end() {
            track.removeEventListener('pointermove', move);
            track.removeEventListener('pointerup', end);
            track.removeEventListener('pointercancel', end);
        }
        track.setPointerCapture(e.pointerId);
        track.addEventListener('pointermove', move);
        track.addEventListener('pointerup', end);
        track.addEventListener('pointercancel', end);
        move(e);
    });

    /* ---- stuck or not: has the part above the row left the window? ---- */
    new IntersectionObserver(function (entries) {
        var gone = !entries[entries.length - 1].isIntersecting;
        if (phone.matches || header.classList.contains('is-stuck') === gone) return;
        header.classList.toggle('is-stuck', gone);
        refresh();
    }, { rootMargin: '-1px 0px 0px' }).observe(above);   // -1px: its lower edge stops exactly at the window's edge
    // Keyboard focus in the part that has scrolled away: bring it back into view.
    above.addEventListener('focusin', function () {
        if (header.classList.contains('is-stuck')) window.scrollTo(0, 0);
    });

    function setAbove() {   // e.g. a longer announcement that takes two lines
        document.documentElement.style.setProperty('--bar-top', Math.max(0, Math.round(above.getBoundingClientRect().top - header.getBoundingClientRect().top)) + 'px');
        document.documentElement.style.setProperty('--header-above', (phone.matches ? 0 : Math.round(above.getBoundingClientRect().bottom - header.getBoundingClientRect().top)) + 'px');
    }
    function phoneChange() { if (phone.matches) header.classList.remove('is-stuck'); setAbove(); refresh(); }
    phone.addEventListener('change', phoneChange);
    new ResizeObserver(function () { setAbove(); measure(); }).observe(header);
    new ResizeObserver(measure).observe(list);
    if (document.fonts) document.fonts.ready.then(refresh);
    phoneChange();
})();
