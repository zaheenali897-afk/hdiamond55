/*
 * Product page (WooCommerce-style):
 * - photo grid (desktop) / swipe gallery with dots (mobile), click a photo to zoom
 * - metal colour → that colour's real photos (uploaded in the dashboard, never tinted)
 * - variable products: the exact variation matching the chosen options gives price, SKU, stock, availability
 *   and its own photos; impossible options are greyed out and can't be bought
 * - "Choose your stone": optional stone with its added price
 * All data comes from the database (rendered into #pdp-media and #variation-data by Django); the server checks
 * everything again when the bag form is sent.
 */
(function () {
    var root = document.querySelector('[data-pdp]');
    if (!root) return;
    var media = JSON.parse(document.getElementById('pdp-media').textContent);
    var grid = document.getElementById('pdpGrid');
    var dots = document.getElementById('pdpDots');
    var form = document.getElementById('pdpForm');
    var priceEl = document.getElementById('pdpPrice');
    var skuEl = document.getElementById('pdpSku');
    var availEl = document.getElementById('pdpAvailability');
    var msgEl = document.getElementById('pdpMessage');
    var noteEl = document.getElementById('pdpVariationNote');
    var stoneTotal = document.getElementById('pdpStoneTotal');
    var stonePanel = document.getElementById('stonePanel');
    var chooseStone = root.querySelector('[data-choose-stone]');
    var addButtons = root.querySelectorAll('[data-add-button]');
    var photos = [];
    var baseAmount = priceEl && priceEl.dataset.amount ? parseFloat(priceEl.dataset.amount) : null;

    function money(n) {
        return '£' + n.toLocaleString('en-GB', { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 });
    }
    function esc(s) {
        return String(s).replace(/[&<>"']/g, function (c) { return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]; });
    }
    function isColourAttribute(group) {
        var key = (group && group.dataset.attribute || '').toLowerCase();
        return key.indexOf('colour') !== -1 || key.indexOf('color') !== -1;
    }

    // ---------------- Gallery ----------------
    var shared = (media.shared && media.shared.length) ? media.shared : media['default'];
    function render(list) {
        if (!list || !list.length) list = shared;   // the parent product's own photos, never another colour's
        if (!list || !list.length) return;
        var same = list.length === photos.length && list.every(function (p, i) { return p.src === photos[i].src; });
        if (same) return;
        photos = list;
        grid.innerHTML = list.map(function (p, i) {
            return '<button type="button" class="pdp-shot" data-index="' + i + '" aria-label="Zoom photo ' + (i + 1) + '">' +
                '<img src="' + esc(p.src) + '" alt="' + esc(p.alt || '') + '"' + (i ? ' loading="lazy"' : '') + '></button>';
        }).join('');
        grid.scrollLeft = 0;
        renderDots();
    }
    function renderDots() {
        if (!dots) return;
        dots.innerHTML = photos.length > 1 ? photos.map(function (p, i) { return '<i class="' + (i ? '' : 'is-active') + '"></i>'; }).join('') : '';
    }
    grid.addEventListener('scroll', function () {   // mobile swipe: highlight the current dot
        if (!dots || !grid.clientWidth) return;
        var i = Math.round(grid.scrollLeft / grid.clientWidth);
        dots.querySelectorAll('i').forEach(function (d, n) { d.classList.toggle('is-active', n === i); });
    }, { passive: true });
    photos = Array.prototype.map.call(grid.querySelectorAll('.pdp-shot img'), function (img) { return { src: img.getAttribute('src'), alt: img.alt }; });
    renderDots();

    // ---------------- Zoom (lightbox) ----------------
    var box = document.getElementById('pdpLightbox');
    var boxImg = document.getElementById('pdpLightboxImage');
    var current = 0;
    function show(i) {
        current = (i + photos.length) % photos.length;
        boxImg.src = photos[current].src;
        boxImg.alt = photos[current].alt || '';
        boxImg.parentNode.classList.remove('is-zoomed');
    }
    function openBox(i) { if (!photos.length) return; show(i); box.hidden = false; document.body.classList.add('pdp-no-scroll'); box.querySelector('[data-close]').focus(); }
    function closeBox() { box.hidden = true; document.body.classList.remove('pdp-no-scroll'); }
    grid.addEventListener('click', function (e) {
        var shot = e.target.closest('.pdp-shot');
        if (shot && shot.dataset.index !== undefined) openBox(parseInt(shot.dataset.index, 10));
    });
    box.querySelector('[data-close]').addEventListener('click', closeBox);
    box.querySelector('[data-prev]').addEventListener('click', function () { show(current - 1); });
    box.querySelector('[data-next]').addEventListener('click', function () { show(current + 1); });
    box.addEventListener('click', function (e) { if (e.target === box) closeBox(); });
    document.addEventListener('keydown', function (e) {
        if (box.hidden) return;
        if (e.key === 'Escape') closeBox();
        if (e.key === 'ArrowLeft') show(current - 1);
        if (e.key === 'ArrowRight') show(current + 1);
    });
    var stage = boxImg.parentNode;   // click to zoom in, move the mouse to look around
    stage.addEventListener('click', function () { stage.classList.toggle('is-zoomed'); });
    stage.addEventListener('mousemove', function (e) {
        if (!stage.classList.contains('is-zoomed')) return;
        var r = stage.getBoundingClientRect();
        boxImg.style.transformOrigin = ((e.clientX - r.left) / r.width * 100) + '% ' + ((e.clientY - r.top) / r.height * 100) + '%';
    });

    // ---------------- Simple products: metal colour ----------------
    var colourInput = document.getElementById('colourInput');
    var colourName = document.getElementById('colourName');
    root.querySelectorAll('button.pdp-swatch').forEach(function (sw) {
        sw.addEventListener('click', function () {
            root.querySelectorAll('button.pdp-swatch').forEach(function (s) {
                s.classList.toggle('is-selected', s === sw);
                s.setAttribute('aria-pressed', s === sw ? 'true' : 'false');
            });
            if (colourInput) colourInput.value = sw.dataset.id;   // the colour that goes into the bag
            if (colourName) colourName.textContent = sw.dataset.name;
            render(media.colours[sw.dataset.colourKey] || shared);
        });
    });

    // ---------------- Variable products ----------------
    var variationsEl = document.getElementById('variation-data');
    var variations = variationsEl ? JSON.parse(variationsEl.textContent) : null;
    var groups = Array.prototype.slice.call(root.querySelectorAll('.variation-group'));
    var hidden = document.getElementById('variationInput');
    var startPrice = priceEl ? priceEl.innerHTML : '', startSku = skuEl ? skuEl.textContent : '', startAvail = availEl ? availEl.textContent : '';
    var match = null;

    function picked(group) {
        var radio = group.querySelector('input[type=radio]:checked');
        if (radio) return { id: parseInt(radio.value, 10), name: radio.dataset.name, key: radio.dataset.colourKey, swatch: group.dataset.display === 'swatches' };
        var select = group.querySelector('select');
        if (select && select.value) return { id: parseInt(select.value, 10), name: select.options[select.selectedIndex].text.replace(/ \(unavailable\)$/, ''), key: select.options[select.selectedIndex].text.replace(/ \(unavailable\)$/, '').trim().toLowerCase(), swatch: isColourAttribute(group) };
        return null;
    }
    function has(v, ids) { return ids.every(function (id) { return v.values.indexOf(id) !== -1; }); }

    // Add to bag needs a buyable match. "Choose your stone" stays clickable until the choice is complete (it then
    // asks for the missing options) and is disabled for a combination that exists but can't be bought.
    function setAdd(enabled, complete) {
        addButtons.forEach(function (b) { b.disabled = !enabled; });
        if (chooseStone) {
            chooseStone.disabled = !!complete && !enabled;
            if (chooseStone.disabled && stonePanel) stonePanel.hidden = true;
        }
    }

    function updateVariation() {
        var choice = groups.map(picked);
        groups.forEach(function (group, gi) {
            var sel = choice[gi];
            var name = group.querySelector('[data-selected-name]');
            if (name) name.textContent = sel ? sel.name : '';
            var others = choice.filter(function (p, i) { return p && i !== gi; }).map(function (p) { return p.id; });
            group.querySelectorAll('input[type=radio], option[value]').forEach(function (input) {
                if (!input.value) return;
                var id = parseInt(input.value, 10);
                var possible = variations.some(function (v) { return v.purchasable && has(v, others.concat([id])); });
                var label = input.closest('label');
                if (label) {
                    label.classList.toggle('is-unavailable', !possible);
                    label.classList.toggle('is-selected', input.checked);
                }
                if (input.tagName === 'OPTION') input.textContent = input.textContent.replace(/ \(unavailable\)$/, '') + (possible ? '' : ' (unavailable)');
            });
        });
        var complete = choice.every(Boolean);
        var ids = choice.filter(Boolean).map(function (p) { return p.id; });
        match = complete ? variations.filter(function (v) { return v.values.length === ids.length && has(v, ids); })[0] || null : null;
        hidden.value = match ? match.id : '';

        // photos: the variation's own gallery, else the chosen colour's photos, else the parent product's own photos
        var colour = choice.filter(function (p) { return p && p.swatch; })[0];
        render((match && media.variations[match.id]) || (colour && media.colours[colour.key]) || shared);

        if (!match) {
            priceEl.innerHTML = startPrice;
            skuEl.textContent = startSku;
            availEl.textContent = startAvail;
            noteEl.hidden = true;
            msgEl.className = 'pdp-stock' + (complete ? ' is-out' : '');
            msgEl.textContent = complete ? 'This combination is not available. Please choose different options.' : 'Choose your options to see price and availability.';
            baseAmount = null;
            setAdd(false, complete);
            updateStone();
            return;
        }
        priceEl.innerHTML = (match.on_sale ? '<s>' + money(match.regular_amount) + '</s> ' : '') + money(match.amount);
        skuEl.textContent = match.sku;
        availEl.textContent = match.availability;
        noteEl.textContent = match.description || '';
        noteEl.hidden = !match.description;
        baseAmount = match.amount;
        setAdd(match.purchasable, true);
        msgEl.className = 'pdp-stock' + (!match.purchasable ? ' is-out' : (match.stock !== null && match.stock <= 3 ? ' is-low' : ''));
        msgEl.textContent = !match.purchasable ? 'This option is not available right now — book an appointment to order.'
            : (match.stock !== null && match.stock <= 3 ? 'Only ' + match.stock + ' left' : match.availability);
        updateStone();
    }
    if (variations && groups.length) {
        form.addEventListener('change', function (e) { if (e.target.name !== 'stone') updateVariation(); });
        updateVariation();
    }

    // ---------------- Choose your stone ----------------
    function updateStone() {
        if (!stoneTotal) return;
        var chosen = form.querySelector('input[name=stone]:checked');
        var extra = chosen && chosen.dataset.price ? parseFloat(chosen.dataset.price) : 0;
        stoneTotal.hidden = !(extra && baseAmount !== null);
        if (!stoneTotal.hidden) stoneTotal.textContent = 'With this stone: ' + money(baseAmount + extra);
    }
    if (chooseStone && stonePanel) {
        chooseStone.addEventListener('click', function () {
            if (variations && !match) {
                msgEl.className = 'pdp-stock is-out';
                msgEl.textContent = 'Please choose your options first.';
                return;
            }
            stonePanel.hidden = !stonePanel.hidden;
            chooseStone.setAttribute('aria-expanded', stonePanel.hidden ? 'false' : 'true');
            if (!stonePanel.hidden) stonePanel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        });
        form.addEventListener('change', function (e) { if (e.target.name === 'stone') updateStone(); });
    }
})();
