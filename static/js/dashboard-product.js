/*
 * Product editor sidebar (WooCommerce style): product image preview, gallery uploads with previews,
 * gallery order (drag & drop) and the single "Featured" photo; ring sizes select all / clear.
 */
(function () {
    // Ring sizes: select all / clear
    document.querySelectorAll('[data-check]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var on = btn.dataset.check === 'all';
            document.querySelectorAll('#ringSizes input[type=checkbox]').forEach(function (cb) { cb.checked = on; });
        });
    });

    // Product image: preview the chosen file before saving
    document.querySelectorAll('[data-preview-target]').forEach(function (input) {
        input.addEventListener('change', function () {
            var img = document.getElementById(input.dataset.previewTarget);
            if (!img || !input.files.length) return;
            img.src = URL.createObjectURL(input.files[0]);
            img.hidden = false;
        });
    });

    // Variation “Replace” / “Upload”: show the new primary image straight away
    document.addEventListener('change', function (e) {
        if (!e.target.matches('.var-replace input[type=file]') || !e.target.files.length) return;
        var box = e.target.closest('.var-primary');
        var img = box.querySelector('img');
        if (!img) {
            img = document.createElement('img'); img.alt = '';
            var empty = box.querySelector('.var-primary-empty'); if (empty) empty.remove();
            box.insertBefore(img, box.firstChild);
        }
        img.src = URL.createObjectURL(e.target.files[0]);
    });
    // Variation “Add photos”: say how many are waiting to be uploaded
    document.addEventListener('change', function (e) {
        if (!e.target.matches('.var-add-photos input[type=file]')) return;
        var label = e.target.closest('.var-add-photos');
        var note = label.nextElementSibling;
        if (note && note.classList.contains('help')) note.textContent = e.target.files.length + ' photo(s) will be added when you save.';
    });

    // Gallery uploads: every choice is ADDED to the list, with a preview and a remove button (up to 10 per save)
    var input = document.querySelector('input[name="gallery_upload"]');
    var preview = document.getElementById('uploadPreview');
    var MAX = 10, chosen = [];
    function render() {
        preview.innerHTML = '';
        chosen.forEach(function (file, i) {
            var box = document.createElement('div');
            box.className = 'upload-thumb';
            var img = document.createElement('img');
            img.src = URL.createObjectURL(file); img.alt = file.name;
            var btn = document.createElement('button');
            btn.type = 'button'; btn.className = 'upload-remove'; btn.setAttribute('aria-label', 'Remove ' + file.name);
            btn.textContent = '×';
            btn.addEventListener('click', function () { chosen.splice(i, 1); sync(); });
            box.appendChild(img); box.appendChild(btn); preview.appendChild(box);
        });
        var note = document.createElement('p');
        note.className = 'help upload-count';
        note.textContent = chosen.length ? chosen.length + ' of ' + MAX + ' photos ready — they are uploaded when you save.' : '';
        preview.appendChild(note);
    }
    function sync() {
        try {
            var dt = new DataTransfer();
            chosen.forEach(function (f) { dt.items.add(f); });
            input.files = dt.files;
        } catch (e) { /* very old browsers: only the last choice is kept */ }
        render();
    }
    if (input && preview) input.addEventListener('change', function () {
        var added = Array.prototype.filter.call(input.files, function (f) { return f.type.indexOf('image/') === 0; });
        added.forEach(function (f) {
            var dup = chosen.some(function (c) { return c.name === f.name && c.size === f.size; });
            if (!dup && chosen.length < MAX) chosen.push(f);
        });
        sync();
    });

    // Gallery: fade photos ticked for removal; mark a photo whose file will be replaced
    var grid = document.getElementById('galleryGrid');
    if (!grid) return;
    grid.addEventListener('change', function (e) {
        var item = e.target.closest('[data-gallery-item]');
        if (!item) return;
        if (e.target.name && e.target.name.slice(-7) === '-DELETE') item.classList.toggle('marked', e.target.checked);
        if (e.target.type === 'file' && e.target.files.length) {
            item.querySelector('.wc-gallery-photo img').src = URL.createObjectURL(e.target.files[0]);
            item.classList.add('replaced');
        }
        if (e.target.matches('.gi-featured input')) {   // only one featured photo
            items().forEach(function (other) {
                var box = other.querySelector('.gi-featured input');
                if (box !== e.target && e.target.checked) box.checked = false;
                other.classList.toggle('is-featured', box.checked);
            });
        }
    });

    // Gallery order: drag & drop
    function items() { return Array.prototype.slice.call(grid.querySelectorAll('[data-gallery-item]')); }
    function renumber() {
        items().forEach(function (item, i) {
            var order = item.querySelector('.gi-sort-input input');
            if (order) order.value = (i + 1) * 10;
        });
    }
    var dragged = null;
    grid.addEventListener('dragstart', function (e) {
        dragged = e.target.closest('[data-gallery-item]');
        if (dragged) { dragged.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; }
    });
    grid.addEventListener('dragend', function () { if (dragged) dragged.classList.remove('dragging'); dragged = null; renumber(); });
    grid.addEventListener('dragover', function (e) {
        if (!dragged) return;
        e.preventDefault();
        var over = e.target.closest('[data-gallery-item]');
        if (!over || over === dragged) return;
        var rect = over.getBoundingClientRect();
        grid.insertBefore(dragged, (e.clientY - rect.top) > rect.height / 2 ? over.nextSibling : over);
    });
    renumber();
})();
