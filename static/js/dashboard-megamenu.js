/* dashboard-megamenu.js — drag and drop order, and showing only the fields that matter in the mega menu forms. */
(function () {
    var csrf = document.currentScript.dataset.csrf;

    /* ---- drag and drop (mouse, touch and pen). The arrow buttons do the same without dragging. ---- */
    document.querySelectorAll('[data-sort]').forEach(function (list) {
        function rows() { return Array.prototype.filter.call(list.children, function (el) { return el.dataset.id; }); }
        function order() { return rows().map(function (el) { return el.dataset.id; }).join(','); }
        rows().forEach(function (row) {
            var handle = row.querySelector('.mm-handle');   // the first handle is the row's own
            handle.addEventListener('pointerdown', function (e) {
                if (e.button) return;
                e.preventDefault();
                var before = order();
                row.classList.add('is-dragging');
                function move(ev) {
                    var over = document.elementFromPoint(ev.clientX, ev.clientY);
                    while (over && over.parentNode !== list) over = over.parentElement;
                    if (!over || over === row || !over.dataset.id) return;
                    var forward = row.compareDocumentPosition(over) & Node.DOCUMENT_POSITION_FOLLOWING;
                    list.insertBefore(row, forward ? over.nextSibling : over);
                }
                function end() {
                    document.removeEventListener('pointermove', move);
                    document.removeEventListener('pointerup', end);
                    document.removeEventListener('pointercancel', end);
                    row.classList.remove('is-dragging');
                    var now = order();
                    if (now === before) return;
                    fetch(list.dataset.sort, { method: 'POST', credentials: 'same-origin',
                        headers: { 'X-CSRFToken': csrf, 'Content-Type': 'application/x-www-form-urlencoded' },
                        body: 'order=' + encodeURIComponent(now) })
                        .then(function (r) { if (!r.ok) throw new Error(r.status); })
                        .catch(function () { alert('The new order could not be saved. The page will reload.'); location.reload(); });
                }
                document.addEventListener('pointermove', move);
                document.addEventListener('pointerup', end);
                document.addEventListener('pointercancel', end);
            });
        });
    });

    /* ---- forms: only the fields of the chosen type ---- */
    var form = document.querySelector('form[data-switch]');
    if (!form) return;
    var chooser = form.querySelector('[name=' + form.dataset.switch + ']');
    function update() {
        form.querySelectorAll('[data-show-for]').forEach(function (input) {
            input.closest('.field').hidden = input.dataset.showFor.split(' ').indexOf(chooser.value) < 0;
        });
    }
    chooser.addEventListener('change', update);
    update();

    form.querySelectorAll('[data-picture-select]').forEach(function (select) {
        var img = document.createElement('img');
        img.className = 'mm-preview';
        img.alt = '';
        select.insertAdjacentElement('afterend', img);
        function show() {
            var src = select.selectedOptions[0] && select.selectedOptions[0].dataset.picture;
            img.hidden = !src;
            if (src) img.src = src;
        }
        select.addEventListener('change', show);
        show();
    });
})();
