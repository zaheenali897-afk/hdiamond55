/*
 * mega-menu.js — opens and closes the mega menus of the header (styles: css/mega-menu.css).
 *
 * Desktop: opens on hover, or on a click / tap / Enter while closed; a click on the link of an open menu follows it.
 * Closes when the pointer or the keyboard focus leaves, on a click outside and on Escape.
 * Tablet and phone (max-width: 1000px): accordions inside the site menu.
 */
(function () {
    var nav = document.querySelector('.nav-menu');
    if (!nav) return;
    var items = Array.prototype.slice.call(nav.querySelectorAll('li.has-mega'));
    if (!items.length) return;
    var small = window.matchMedia('(max-width: 1000px)');
    var header = nav.closest('header');
    var timer;

    function link(li) { return li.querySelector(':scope > a'); }
    function set(li, open) {
        li.classList.toggle('is-open', open);
        link(li).setAttribute('aria-expanded', open);
    }
    function show(li) {
        clearTimeout(timer);
        if (!small.matches) header.style.setProperty('--mega-top', Math.max(0, header.getBoundingClientRect().bottom) + 'px');
        if (li && !li.classList.contains('was-opened')) {
            li.classList.add('was-opened');
            li.offsetWidth;                          // lay the panel out first, so that it also fades in the first time
        }
        items.forEach(function (other) { set(other, other === li); });
    }
    function closeAll() { show(null); }
    function later(fn, ms) { clearTimeout(timer); timer = setTimeout(fn, ms); }

    items.forEach(function (li) {
        li.addEventListener('pointerenter', function (e) {
            if (small.matches || e.pointerType !== 'mouse') return;
            // a short delay, so that moving the pointer across the row does not flash every menu
            later(function () { show(li); }, items.some(function (i) { return i.classList.contains('is-open'); }) ? 120 : 90);
        });
        li.addEventListener('pointerleave', function (e) {
            if (!small.matches && e.pointerType === 'mouse') later(closeAll, 220);
        });
        link(li).addEventListener('click', function (e) {
            if (e.ctrlKey || e.metaKey || e.shiftKey) return;
            if (small.matches && !header.classList.contains('menu-open')) return;   // tablet row (sticky-nav.css): plain links
            var open = li.classList.contains('is-open');
            if (open && !small.matches) return;      // second click: follow the link
            e.preventDefault();
            e.stopPropagation();                     // site-mobile.js closes the whole menu when a link is clicked
            if (open) closeAll(); else show(li);
        });
        link(li).addEventListener('keydown', function (e) {
            if (e.key !== 'ArrowDown' || small.matches) return;
            e.preventDefault();
            show(li);
            var first = li.querySelector('.mega-body a, .mega-promo a');
            if (first) first.focus();
        });
        li.addEventListener('focusout', function (e) {
            if (!small.matches && e.relatedTarget && !li.contains(e.relatedTarget)) set(li, false);
        });
        li.querySelectorAll('.mega-heading').forEach(function (heading) {
            heading.addEventListener('click', function () {
                if (!small.matches) return;
                heading.setAttribute('aria-expanded', heading.parentNode.classList.toggle('is-open'));
            });
        });
    });

    document.addEventListener('keydown', function (e) {
        if (e.key !== 'Escape') return;
        var open = items.filter(function (li) { return li.classList.contains('is-open'); })[0];
        if (!open) return;
        var inside = open.contains(document.activeElement);
        closeAll();
        if (inside) link(open).focus();
    });
    document.addEventListener('pointerdown', function (e) {
        if (!small.matches && !items.some(function (li) { return li.contains(e.target); })) closeAll();
    });

    // Column headings are only buttons on tablets and phones; on desktop they are plain headings.
    function headings() {
        nav.querySelectorAll('.mega-heading').forEach(function (h) {
            h.tabIndex = small.matches ? 0 : -1;
            if (small.matches) h.setAttribute('aria-expanded', h.parentNode.classList.contains('is-open'));
            else h.removeAttribute('aria-expanded');
        });
    }
    small.addEventListener('change', function () { closeAll(); headings(); });
    headings();
})();
