/* dashboard-homepage.js — a homepage section's form: product cards (choose, order, remove) and the preview of unsaved
 * changes. Nothing is stored here: the cards are fields of the form and are saved with it. */
(function () {
    var script = document.currentScript;
    var form = document.getElementById('sectionForm');
    if (!form) return;
    var PRODUCTS = script.dataset.products, PREVIEW = script.dataset.preview;

    /* ---------------- product cards ---------------- */
    var list = document.getElementById('hmCards');
    function cards() { return Array.prototype.slice.call(list.children); }
    function refresh() {
        document.getElementById('hmEmpty').hidden = !!list.children.length;
        cards().forEach(function (li) { li.classList.toggle('is-off', !li.querySelector('[name=card_active]').checked); });
    }
    if (list) {
        list.addEventListener('change', refresh);
        list.addEventListener('click', function (e) {
            var button = e.target.closest('button'), li = e.target.closest('.hm-card');
            if (!button || !li) return;
            if (button.hasAttribute('data-up') && li.previousElementSibling) list.insertBefore(li, li.previousElementSibling);
            if (button.hasAttribute('data-down') && li.nextElementSibling) list.insertBefore(li.nextElementSibling, li);
            if (button.hasAttribute('data-remove')) {
                var key = li.querySelector('[name=card]').value;
                if (key.indexOf('new-') !== 0) {      // told to the server; the product itself stays
                    var gone = document.createElement('input');
                    gone.type = 'hidden'; gone.name = 'card_remove'; gone.value = key;
                    form.appendChild(gone);
                }
                li.remove();
            } else { button.focus(); }
            refresh();
        });
        list.addEventListener('pointerdown', function (e) {
            var handle = e.target.closest('.hm-handle');
            if (!handle || e.button) return;
            e.preventDefault();
            var row = handle.closest('.hm-card');
            row.classList.add('is-dragging');
            function move(ev) {
                var over = document.elementFromPoint(ev.clientX, ev.clientY);
                over = over && over.closest('#hmCards > .hm-card');
                if (!over || over === row) return;
                var forward = row.compareDocumentPosition(over) & Node.DOCUMENT_POSITION_FOLLOWING;
                list.insertBefore(row, forward ? over.nextSibling : over);
            }
            function end() {
                document.removeEventListener('pointermove', move);
                document.removeEventListener('pointerup', end);
                document.removeEventListener('pointercancel', end);
                row.classList.remove('is-dragging');
            }
            document.addEventListener('pointermove', move);
            document.addEventListener('pointerup', end);
            document.addEventListener('pointercancel', end);
        });
        refresh();
        picker();
    }

    /* ---------------- choose products ---------------- */
    function picker() {
        var modal = document.getElementById('pickerModal'), box = document.getElementById('pickerList');
        var search = document.getElementById('pickerSearch'), add = document.getElementById('pickerAdd');
        var chosen = new Map(), timer, asked = 0;
        document.body.appendChild(modal);   // outside the form: its search box is not a form field
        function text(tag, value, cls) {
            var el = document.createElement(tag);
            el.textContent = value;
            if (cls) el.className = cls;
            return el;
        }
        function update() {
            add.disabled = !chosen.size;
            add.textContent = chosen.size ? 'Add ' + chosen.size + ' product' + (chosen.size > 1 ? 's' : '') : 'Add selected';
        }
        function load() {
            var mine = ++asked;
            box.textContent = 'Loading…';
            fetch(PRODUCTS + '?q=' + encodeURIComponent(search.value), { credentials: 'same-origin' })
                .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
                .then(function (data) {
                    if (mine !== asked) return;
                    var there = cards().map(function (li) { return li.dataset.product; });
                    box.textContent = data.products.length ? '' : 'No products found.';
                    data.products.forEach(function (p) {
                        var used = there.indexOf(String(p.id)) !== -1;
                        var label = text('label', '', 'hm-pick' + (used ? ' is-there' : ''));
                        var tick = document.createElement('input');
                        tick.type = 'checkbox';
                        tick.checked = used || chosen.has(p.id);
                        tick.disabled = used;
                        tick.addEventListener('change', function () {
                            if (tick.checked) chosen.set(p.id, p); else chosen.delete(p.id);
                            update();
                        });
                        var img = document.createElement('img');
                        img.alt = ''; img.loading = 'lazy';
                        if (p.image) img.src = p.image;
                        var name = text('span', '');
                        name.appendChild(text('strong', p.name));
                        name.appendChild(text('small', [p.sku, p.category, used ? 'already in this section' : '',
                            p.visible ? '' : 'draft, not shown to customers'].filter(Boolean).join(' · ')));
                        label.append(tick, img, name, text('span', p.price, 'muted'));
                        label.lastChild.style.flex = 'none';
                        box.appendChild(label);
                    });
                    if (data.more) box.appendChild(text('p', 'More products match: type a name or SKU to find them.', 'muted'));
                })
                .catch(function () { if (mine === asked) box.textContent = 'The products could not be loaded. Please try again.'; });
        }
        function close() { modal.hidden = true; }
        document.querySelector('[data-picker-open]').addEventListener('click', function () {
            chosen.clear(); update();
            search.value = '';
            modal.hidden = false;
            search.focus();
            load();
        });
        modal.querySelectorAll('[data-picker-close]').forEach(function (b) { b.addEventListener('click', close); });
        modal.addEventListener('click', function (e) { if (e.target === modal) close(); });
        document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
        search.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(load, 250); });
        search.addEventListener('keydown', function (e) { if (e.key === 'Enter') e.preventDefault(); });
        add.addEventListener('click', function () {
            chosen.forEach(function (p) {
                var li = document.getElementById('hmCardTemplate').content.firstElementChild.cloneNode(true);
                li.dataset.product = p.id;
                li.querySelector('[name=card]').value = li.querySelector('[name=card_active]').value = 'new-' + p.id;
                if (p.image) li.querySelector('img').src = p.image;
                li.querySelector('strong').textContent = p.name;
                li.querySelector('small').textContent = p.price + (p.visible ? '' : ' · draft, not shown to customers');
                list.appendChild(li);
            });
            refresh();
            close();
        });
    }

    /* ---------------- preview of what is in the form now ---------------- */
    var modal = document.getElementById('previewModal');
    var frame = modal.querySelector('iframe'), stage = modal.querySelector('.hm-preview-stage');
    var width = 1440, opener;
    function fit() {   // the real screen width, scaled down to fit
        var scale = Math.min(1, stage.clientWidth / width);
        frame.style.width = width + 'px';
        frame.style.height = stage.clientHeight / scale + 'px';
        frame.style.transform = 'scale(' + scale + ') translateX(-50%)';
        modal.querySelectorAll('[data-size]').forEach(function (b) { b.classList.toggle('is-on', parseInt(b.dataset.size, 10) === width); });
    }
    function message(words) { frame.srcdoc = '<p style="padding:30px;font:15px system-ui,sans-serif">' + words + '</p>'; }
    document.querySelectorAll('[data-preview-open]').forEach(function (button) {
        button.addEventListener('click', function () {
            opener = button;
            var data = new FormData();
            new FormData(form).forEach(function (value, name) { if (!(value instanceof File)) data.append(name, value); });
            modal.hidden = false;
            fit();
            message('Loading the preview…');
            fetch(PREVIEW, { method: 'POST', body: data, credentials: 'same-origin' })
                .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
                .then(function (html) { frame.srcdoc = html; })
                .catch(function () { message('The preview could not be loaded. Please reload the page and try again.'); });
            modal.querySelector('[data-preview-close]').focus();
        });
    });
    function closePreview() { if (modal.hidden) return; modal.hidden = true; frame.srcdoc = ''; if (opener) opener.focus(); }
    modal.querySelector('[data-preview-close]').addEventListener('click', closePreview);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closePreview(); });
    modal.querySelectorAll('[data-size]').forEach(function (b) {
        b.addEventListener('click', function () { width = parseInt(b.dataset.size, 10); fit(); });
    });
    window.addEventListener('resize', function () { if (!modal.hidden) fit(); });
})();
