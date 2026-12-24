/*
 * Product cards (homepage sections, “You may also like”).
 *
 * - A colour dot shows that colour's own photos on the card: main photo, all its thumbnails (first one active) and
 *   the highlighted dot, without reloading the page. The card's links then open the product in the same colour.
 * - A thumbnail shows that photo large and keeps the colour.
 * - Every card keeps its own state in its own elements: one card never changes another.
 *
 * The photos come from the dashboard (<script id="card-media">: {product: {colour: [{src, alt}]}}).
 * Clicks on the dots, thumbnails, wishlist heart and “Quick add” never open the product; the rest of the card does.
 */
(function () {
    var script = document.currentScript;
    var noPhoto = script ? script.dataset.noPhoto : '';
    var data = document.getElementById('card-media');
    var media = data ? JSON.parse(data.textContent) : {};
    var CONTROL = '[data-colour], [data-thumb]';

    function photosOf(card, colour) {
        var list = (media[card.dataset.product] || {})[colour] || [];
        return card.dataset.few ? list.slice(0, parseInt(card.dataset.few, 10)) : list;
    }

    /* Loads the photo first, then swaps it in, so the card never flashes empty. Only the last click counts. */
    function show(card, src, alt) {
        var img = card.querySelector('[data-card-image]');
        if (!img || img.getAttribute('src') === src) return;
        img.dataset.wanted = src;
        img.classList.add('is-changing');
        var next = new Image();
        next.onload = next.onerror = function (e) {
            if (img.dataset.wanted !== src) return;
            if (e.type === 'load') { img.src = src; if (alt) img.alt = alt; }
            img.classList.remove('is-changing');
        };
        next.src = src;
    }

    function markThumb(card, index) {
        card.querySelectorAll('[data-thumb]').forEach(function (t) {
            var on = parseInt(t.dataset.thumb, 10) === index;
            t.classList.toggle('is-active', on);
            t.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
    }

    function drawThumbs(card, photos) {
        var box = card.querySelector('[data-thumbs]');
        if (!box) return;
        box.textContent = '';
        box.scrollLeft = 0;
        photos.forEach(function (photo, i) {
            var t = document.createElement('img');
            t.className = box.dataset.thumbClass || '';
            t.loading = 'lazy';
            t.decoding = 'async';
            t.alt = photo.alt || '';
            t.dataset.thumb = i;
            t.tabIndex = 0;
            t.setAttribute('role', 'button');
            t.setAttribute('aria-label', 'Show photo ' + (i + 1));
            t.src = photo.src;
            box.appendChild(t);
        });
        if (box.classList.contains('pdp-card-thumbs')) box.hidden = photos.length < 2;
    }

    /* /product/ring/ → /product/ring/?colour=18k-rose-gold on every link of the card that opens the product */
    function carryColour(card, colour) {
        var path = card.dataset.href.split('?')[0];
        var url = path + '?colour=' + encodeURIComponent(colour);
        card.dataset.href = url;
        card.querySelectorAll('a[href]').forEach(function (a) {
            if (a.getAttribute('href').split('?')[0] === path) a.setAttribute('href', url);
        });
    }

    function pickColour(card, dot) {
        var colour = dot.dataset.colour, photos = photosOf(card, colour);
        card.querySelectorAll('[data-colour]').forEach(function (d) {
            d.classList.toggle('is-selected', d === dot);
            d.setAttribute('aria-pressed', d === dot ? 'true' : 'false');
        });
        drawThumbs(card, photos);
        markThumb(card, 0);
        if (photos.length) show(card, photos[0].src, photos[0].alt);
        else if (noPhoto) show(card, noPhoto, dot.title + ': photo coming soon');   // never another colour's photo
        carryColour(card, colour);
        var bag = card.querySelector('.card-quick input[name=colour]');   // “Quick add” puts the chosen colour in the bag
        if (bag && dot.dataset.colourId) bag.value = dot.dataset.colourId;
    }

    function use(control) {
        var card = control.closest('[data-card]');
        if (!card) return;
        if (control.hasAttribute('data-colour')) { pickColour(card, control); return; }
        var img = control;
        show(card, img.getAttribute('src'), img.alt);
        markThumb(card, parseInt(img.dataset.thumb, 10));
    }

    document.addEventListener('click', function (e) {
        var control = e.target.closest(CONTROL);
        if (control && control.closest('[data-card]')) {
            e.preventDefault();
            e.stopPropagation();
            use(control);
            return;
        }
        // A click just beside a dot or thumbnail is a near miss, not a wish to open the product.
        var row = e.target.closest('[data-card]') && e.target.querySelector(CONTROL) && !e.target.querySelector('[data-card-image]') && !e.target.matches('[data-card]');
        if (row || e.target.closest('.card-extras, .card-action')) e.stopPropagation();   // heart / quick add work on their own
    }, true);
    document.addEventListener('keydown', function (e) {
        var control = e.target.closest && e.target.closest(CONTROL);
        if (control && control.closest('[data-card]') && (e.key === 'Enter' || e.key === ' ')) {
            e.preventDefault();
            e.stopPropagation();
            use(control);
        }
    }, true);

    // The thumbnail of the photo shown at the start is highlighted (a card may also start with its own photo).
    document.querySelectorAll('[data-card]').forEach(function (card) {
        var img = card.querySelector('[data-card-image]');
        if (!img) return;
        card.querySelectorAll('[data-thumb]').forEach(function (t) {
            if (t.getAttribute('src') === img.getAttribute('src')) markThumb(card, parseInt(t.dataset.thumb, 10));
        });
    });
})();
