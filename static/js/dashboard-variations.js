/*
 * "Product data" box, WooCommerce style:
 * Product type (Simple / Variable) → tabs General · Inventory · Shipping · Attributes · Variations · Advanced.
 * Attributes: add global / new attributes, tick values, "Visible on the product page", "Used for variations".
 * Variations: "Generate variations" saves the product and creates every missing combination in the database;
 * "Add manually"; bulk prices / stock; per-row gallery order. Everything else is saved with Publish / Update.
 */
(function () {
    var box = document.getElementById('product-data');
    if (!box) return;
    var typeSelect = box.querySelector('select[name="product_type"]');
    var rows = document.getElementById('variationRows');
    var form = box.closest('form');
    var tpl = document.getElementById('variationTemplate');
    var total = document.querySelector('input[name="variations-TOTAL_FORMS"]');
    var attrData = JSON.parse(document.getElementById('attribute-data').textContent);

    // ---------- Simple / Variable ----------
    function syncType() {
        var variable = typeSelect && typeSelect.value === 'variable';
        document.querySelectorAll('.variable-only').forEach(function (el) { el.hidden = !variable; });
        document.querySelectorAll('.simple-only').forEach(function (el) { el.hidden = variable; });
        var active = box.querySelector('.wc-tab.is-active');
        if (!active || active.hidden) showTab(variable ? (liveRows().length ? 'variations' : 'attributes') : 'general');
    }
    // ---------- Tabs ----------
    function showTab(name) {
        box.querySelectorAll('.wc-tab').forEach(function (t) {
            var on = t.dataset.tab === name;
            t.classList.toggle('is-active', on);
            t.setAttribute('aria-selected', on ? 'true' : 'false');
        });
        box.querySelectorAll('.wc-panel').forEach(function (p) { p.hidden = p.dataset.panel !== name; });
    }
    box.querySelectorAll('.wc-tab').forEach(function (t) {
        t.addEventListener('click', function () { showTab(t.dataset.tab); });
    });

    // ---------- Sale schedule (product and each variation) ----------
    box.addEventListener('click', function (e) {
        var link = e.target.closest('[data-schedule]');
        if (!link) return;
        var scope = link.closest('.var-row') || link.closest('.wc-panel');
        var fields = scope && scope.querySelector('[data-schedule-fields]');
        if (fields) fields.hidden = !fields.hidden;
    });

    // ---------- Attributes ----------
    function usedForVariations(attr) {
        var cb = box.querySelector('[data-attribute-box="' + attr + '"] [data-for-variations]');
        return !cb || cb.checked;
    }
    function checkedValues() {   // {attributeId: [{id, label}]} — only attributes used for variations
        var out = {};
        box.querySelectorAll('input[name="variation_values"]:checked').forEach(function (cb) {
            if (!usedForVariations(cb.dataset.attribute)) return;
            (out[cb.dataset.attribute] = out[cb.dataset.attribute] || []).push({ id: cb.value, label: cb.dataset.label });
        });
        return out;
    }
    box.querySelectorAll('[data-select]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var on = btn.dataset.select === 'all';
            btn.closest('.wc-attr').querySelectorAll('input[name="variation_values"]').forEach(function (cb) { cb.checked = on; });
            refresh();
        });
    });
    // Add a global attribute to this product / remove it (its values are unticked; nothing is deleted)
    var addGlobal = box.querySelector('[data-add-global]');
    function attrEmpty() {
        var any = box.querySelector('.wc-attr:not([hidden])') || !box.querySelector('[data-custom-box]').hidden;
        box.querySelector('[data-attr-empty]').hidden = !!any;
    }
    if (addGlobal) addGlobal.addEventListener('change', function () {
        var attrBox = box.querySelector('[data-attribute-box="' + addGlobal.value + '"]');
        if (attrBox) {
            attrBox.hidden = false;
            addGlobal.options[addGlobal.selectedIndex].hidden = true;
            attrBox.scrollIntoView({ block: 'nearest' });
        }
        addGlobal.value = '';
        attrEmpty();
    });
    box.querySelectorAll('[data-remove-attr]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var attrBox = btn.closest('.wc-attr');
            attrBox.querySelectorAll('input[name="variation_values"]').forEach(function (cb) { cb.checked = false; });
            attrBox.hidden = true;
            var opt = addGlobal && addGlobal.querySelector('option[value="' + attrBox.dataset.attributeBox + '"]');
            if (opt) opt.hidden = false;
            refresh();
            attrEmpty();
        });
    });
    var customBox = box.querySelector('[data-custom-box]');
    box.querySelector('[data-add-custom]').addEventListener('click', function () {
        customBox.hidden = false; customBox.querySelector('input').focus(); attrEmpty();
    });
    box.querySelector('[data-close-custom]').addEventListener('click', function () {
        customBox.hidden = true;
        customBox.querySelectorAll('input').forEach(function (i) { i.value = ''; });
        attrEmpty();
    });
    attrEmpty();
    box.addEventListener('change', function (e) {
        if (e.target.name === 'variation_values' || e.target.name === 'variation_attr') refresh();
    });

    // ---------- Rows ----------
    function liveRows() {
        return Array.prototype.filter.call(rows.querySelectorAll('[data-var-row]'), function (r) {
            var del = r.querySelector('input[name$="-DELETE"]');
            return !(del && del.checked);
        });
    }
    function field(row, name) { return row.querySelector('[name$="-' + name + '"]'); }
    function summary(row) {
        var price = field(row, 'regular_price'), sale = field(row, 'sale_price'), stock = field(row, 'stock_quantity');
        var avail = field(row, 'availability'), active = field(row, 'is_active');
        var parts = [];
        if (price && price.value) {
            parts.push(sale && sale.value ? '£' + sale.value + ' (was £' + price.value + ')' : '£' + price.value);
        } else parts.push('<span class="bad">No price</span>');
        if (avail && avail.value === 'made_to_order') parts.push('Made to order');
        else if (avail && avail.value === 'unavailable') parts.push('Not available');
        else parts.push('Stock ' + (stock && stock.value ? stock.value : 0));
        if (active && !active.checked) parts.push('<span class="bad">Disabled</span>');
        row.querySelector('[data-summary]').innerHTML = parts.join(' · ');
    }
    function refresh() {
        var chosen = checkedValues();
        var all = rows.querySelectorAll('[data-var-row]');
        all.forEach(function (row, i) {
            row.querySelector('[data-num]').textContent = i + 1;
            var order = field(row, 'sort_order'); if (order) order.value = i;
            row.querySelectorAll('.var-attr-wrap').forEach(function (wrap) {
                var used = !!chosen[wrap.dataset.attribute];
                var select = wrap.querySelector('select');
                wrap.hidden = !used && !select.value;   // attributes this product doesn't use are hidden
                Array.prototype.forEach.call(select.options, function (opt) {
                    if (!opt.value) return;
                    var ticked = (chosen[wrap.dataset.attribute] || []).some(function (v) { return v.id === opt.value; });
                    opt.hidden = !ticked && opt.value !== select.value;
                });
            });
            var del = row.querySelector('input[name$="-DELETE"]');
            row.classList.toggle('is-removed', !!(del && del.checked));
            summary(row);
        });
        var n = liveRows().length;
        box.querySelector('[data-var-count]').textContent = n;
        rows.querySelectorAll('[data-var-gallery]').forEach(function (list) {
            list.querySelectorAll('[data-sort]').forEach(function (input, i) { input.value = (i + 1) * 10; });
        });
        box.querySelector('[data-empty]').hidden = n > 0;
        paginate();
    }
    // ---------- Pages of 15 variations (all rows stay in the form, so every row is saved) ----------
    var PER_PAGE = 15, page = 0;
    var pager = box.querySelector('[data-pager]');
    function pageCount() { return Math.max(1, Math.ceil(rows.querySelectorAll('[data-var-row]').length / PER_PAGE)); }
    function paginate() {
        var all = rows.querySelectorAll('[data-var-row]');
        page = Math.min(Math.max(page, 0), pageCount() - 1);
        all.forEach(function (row, i) { row.classList.toggle('is-paged-out', Math.floor(i / PER_PAGE) !== page); });
        pager.hidden = pageCount() < 2;
        pager.querySelector('[data-page-label]').textContent = (page + 1) + ' of ' + pageCount();
        pager.querySelector('[data-page="-1"]').disabled = page === 0;
        pager.querySelector('[data-page="1"]').disabled = page >= pageCount() - 1;
    }
    function showRow(row) {
        var index = Array.prototype.indexOf.call(rows.querySelectorAll('[data-var-row]'), row);
        if (index >= 0) { page = Math.floor(index / PER_PAGE); paginate(); }
    }
    pager.addEventListener('click', function (e) {
        var btn = e.target.closest('[data-page]');
        if (!btn) return;
        page += parseInt(btn.dataset.page, 10);
        paginate();
        box.querySelector('.var-toolbar').scrollIntoView({ block: 'nearest' });
    });
    function addRow(values) {   // values: {attributeId: valueId}
        var index = parseInt(total.value, 10);
        var holder = document.createElement('div');
        holder.innerHTML = tpl.innerHTML.replace(/__prefix__/g, index);
        var row = holder.firstElementChild;
        Object.keys(values || {}).forEach(function (attr) {
            var select = row.querySelector('.var-attr-wrap[data-attribute="' + attr + '"] select');
            if (select) select.value = values[attr];
        });
        var active = field(row, 'is_active'); if (active) active.checked = true;
        rows.appendChild(row);
        total.value = index + 1;
        return row;
    }
    // "Generate variations" is a real submit: the server saves the product and creates the missing combinations.
    box.querySelector('[data-generate]').addEventListener('click', function (e) {
        var chosen = checkedValues();
        if (!Object.keys(chosen).length) {
            e.preventDefault();
            alert('First add attributes and tick their values (with “Used for variations” on).');
            showTab('attributes');
            return;
        }
        var count = Object.keys(chosen).reduce(function (n, a) { return n * chosen[a].length; }, 1);
        var guess = (document.querySelector('input[name="regular_price"]') || {}).value || '';
        var first = rows.querySelector('input[name$="-regular_price"]');
        if (!guess && first) guess = first.value;
        var price = prompt('Up to ' + count + ' combination(s). Regular price for the NEW variations (£) — you can change each one afterwards:', guess);
        if (price === null || !price.replace(/[£,\s]/g, '')) { e.preventDefault(); return; }
        document.getElementById('generatePrice').value = price.replace(/[£,\s]/g, '');
    });
    box.querySelector('[data-add-row]').addEventListener('click', function () {
        var row = addRow({}); row.classList.add('is-open'); refresh(); showRow(row);
    });
    rows.addEventListener('click', function (e) {
        var btn = e.target.closest('[data-toggle-row]');
        if (btn) btn.closest('[data-var-row]').classList.toggle('is-open');
    });
    rows.addEventListener('input', function (e) { var r = e.target.closest('[data-var-row]'); if (r) summary(r); });
    // Variation gallery: drag photos to reorder
    var draggedPhoto = null;
    rows.addEventListener('dragstart', function (e) {
        draggedPhoto = e.target.closest && e.target.closest('.var-gallery-item');
        if (draggedPhoto) { draggedPhoto.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; }
    });
    rows.addEventListener('dragover', function (e) {
        if (!draggedPhoto) return;
        var over = e.target.closest('.var-gallery-item');
        if (!over || over === draggedPhoto || over.parentNode !== draggedPhoto.parentNode) return;
        e.preventDefault();
        var r = over.getBoundingClientRect();
        over.parentNode.insertBefore(draggedPhoto, (e.clientX - r.left) > r.width / 2 ? over.nextSibling : over);
    });
    rows.addEventListener('dragend', function () {
        if (draggedPhoto) draggedPhoto.classList.remove('dragging');
        draggedPhoto = null;
        refresh();
    });
    rows.addEventListener('change', function () { refresh(); });
    box.querySelector('[data-expand-all]').addEventListener('click', function () {
        var onPage = liveRows().filter(function (r) { return !r.classList.contains('is-paged-out'); });
        var open = !onPage.every(function (r) { return r.classList.contains('is-open'); });
        onPage.forEach(function (r) { r.classList.toggle('is-open', open); });
    });

    // ---------- Row selection ----------
    function selectedRows() {
        return liveRows().filter(function (r) { var c = r.querySelector('[data-row-select]'); return c && c.checked; });
    }
    box.querySelector('[data-select-all-rows]').addEventListener('change', function (e) {
        liveRows().forEach(function (r) { var c = r.querySelector('[data-row-select]'); if (c) c.checked = e.target.checked; });
    });

    // ---------- Deleting variations (WooCommerce: deleted straight away, after a confirmation) ----------
    // Saved rows are deleted by saving the page with their Delete box ticked, so other changes are saved too.
    // A row added on this page and never saved is simply dropped.
    var saveNow = box.querySelector('[data-save-now]');
    function isSaved(row) { var id = row.querySelector('input[name$="-id"]'); return !!(id && id.value); }
    function deleteRows(rowsToDelete, question) {
        if (!rowsToDelete.length || !confirm(question)) return;
        var anySaved = false;
        rowsToDelete.forEach(function (r) {
            r.querySelector('input[name$="-DELETE"]').checked = true;
            if (isSaved(r)) anySaved = true; else r.hidden = true;
        });
        refresh();
        if (anySaved) form.requestSubmit ? form.requestSubmit(saveNow) : saveNow.click();
    }
    rows.addEventListener('click', function (e) {
        var btn = e.target.closest('[data-remove-row]');
        if (!btn) return;
        var row = btn.closest('[data-var-row]');
        deleteRows([row], isSaved(row) ? 'Delete this variation now? Other changes on this page are saved at the same time.'
                                       : 'Remove this new variation?');
    });

    // ---------- Bulk actions (selected rows, or all rows when none are selected) ----------
    box.querySelector('[data-bulk-go]').addEventListener('click', function () {
        var action = box.querySelector('[data-bulk]').value;
        if (!action) return;
        var targets = selectedRows().length ? selectedRows() : liveRows();
        if (action === 'delete_selected') {
            if (!selectedRows().length) { alert('Tick the variations to delete first.'); return; }
            deleteRows(targets, 'Delete the ' + targets.length + ' selected variation(s) now? Other changes on this page are saved at the same time.');
            return;
        }
        if (!targets.length) { alert('There are no variations yet.'); return; }
        function ask(text) { var v = prompt(text); return v === null ? null : v.replace(/[£,\s]/g, ''); }
        var value;
        if (action === 'regular' && (value = ask('Regular price for every variation (£):')) !== null) {
            targets.forEach(function (r) { field(r, 'regular_price').value = value; });
        } else if ((action === 'increase' || action === 'decrease') && (value = ask('Percentage to ' + action + ' the regular prices by (e.g. 10):')) !== null) {
            var pct = parseFloat(value);
            if (isNaN(pct) || pct <= 0) { alert('Enter a percentage greater than 0.'); return; }
            targets.forEach(function (r) {
                var f = field(r, 'regular_price'), p = parseFloat(f.value);
                if (isNaN(p)) return;
                var next = action === 'increase' ? p * (1 + pct / 100) : p * (1 - pct / 100);
                f.value = Math.max(next, 0).toFixed(2);
                var sale = field(r, 'sale_price');   // a sale price must stay below the new regular price
                if (sale && sale.value && parseFloat(sale.value) >= parseFloat(f.value)) sale.value = '';
            });
        } else if (action === 'sale' && (value = ask('Sale price for every variation (£):')) !== null) {
            targets.forEach(function (r) { field(r, 'sale_price').value = value; });
        } else if (action === 'clear_sale') {
            targets.forEach(function (r) { field(r, 'sale_price').value = ''; });
        } else if (action === 'stock' && (value = ask('Stock for every variation:')) !== null) {
            targets.forEach(function (r) { field(r, 'stock_quantity').value = value; });
        } else if (action === 'made_to_order' || action === 'from_stock') {
            targets.forEach(function (r) { field(r, 'availability').value = action === 'made_to_order' ? 'made_to_order' : 'stock'; });
        } else if (action === 'enable' || action === 'disable') {
            targets.forEach(function (r) { field(r, 'is_active').checked = action === 'enable'; });
        } else if (action === 'delete') {
            deleteRows(liveRows(), 'Delete ALL ' + liveRows().length + ' variations of this product now? This cannot be undone.');
            return;
        }
        refresh();
    });

    if (typeSelect) typeSelect.addEventListener('change', syncType);
    refresh();
    syncType();
    if ((location.hash === '#product-data' || location.hash === '#variations') && typeSelect && typeSelect.value === 'variable') {
        showTab(location.hash === '#variations' || liveRows().length ? 'variations' : 'attributes');
        box.scrollIntoView();
    }
    if (rows.querySelector('.has-errors')) { showTab('variations'); showRow(rows.querySelector('.has-errors')); }
    var firstError = box.querySelector('.wc-panel .errorlist');
    if (firstError && !rows.querySelector('.has-errors')) showTab(firstError.closest('.wc-panel').dataset.panel);
})();
