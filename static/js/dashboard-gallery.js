/* dashboard-gallery.js — Dashboard › product › “Variation images & gallery”. Every change is saved at once
 * (ColourGalleryView); the answer is the colour's new gallery. */
(function () {
    var panel = document.getElementById('colourGalleries');
    if (!panel) return;
    var url = panel.dataset.url, csrf = document.querySelector('[name=csrfmiddlewaretoken]').value;

    function status(group, words, error) {
        var p = group.querySelector('.vg-status');
        p.textContent = words || '';
        p.hidden = !words;
        p.classList.toggle('is-error', !!error);
    }
    function current(slug) { return panel.querySelector('[data-colour-gallery="' + slug + '"]'); }

    /* The sidebar form holds the same photos: keep its order, featured photo and removed photos in step. */
    function follow(answer) {
        var byId = {};
        answer.images.forEach(function (i) { byId[i.id] = i; });
        document.querySelectorAll('[data-gallery-item]').forEach(function (li) {
            var id = li.querySelector('input[name$="-id"]').value, image = byId[id];
            var gone = li.querySelector('input[name$="-DELETE"]');
            if (!image) { gone.checked = true; li.hidden = true; return; }
            li.querySelector('input[name$="-sort_order"]').value = image.sort;
            li.querySelector('input[name$="-is_featured"]').checked = image.featured;
            li.classList.toggle('is-featured', image.featured);
            var img = li.querySelector('.wc-gallery-photo img');
            if (img.src.split('?')[0] !== new URL(image.src, location.href).href.split('?')[0]) img.src = image.src;
        });
        answer.joined.forEach(function (id) {   // a variation's own photos that are now in the colour's gallery
            if (id[0] === 'g') {
                var sort = document.querySelector('[name="vimg_sort_' + id.slice(1) + '"]');
                if (sort) sort.closest('.var-gallery-item').remove();
            } else {
                document.querySelectorAll('[data-var-row] input[name$="-id"][value="' + id.slice(1) + '"]').forEach(function (input) {
                    var img = input.closest('[data-var-row]').querySelector('.var-primary > img');
                    if (img) img.remove();
                });
            }
        });
    }

    function send(slug, values, words) {
        var group = current(slug), body = new FormData();
        body.append('colour', slug);
        Object.keys(values).forEach(function (k) { body.append(k, values[k]); });
        group.setAttribute('aria-busy', 'true');
        status(group, words || 'Saving…');
        return fetch(url, { method: 'POST', body: body, credentials: 'same-origin', headers: { 'X-CSRFToken': csrf } })
            .then(function (r) {
                return r.json().catch(function () {
                    throw new Error(r.status === 413 ? 'This photo is too large to upload.' : 'The change could not be saved. Please reload the page and try again.');
                });
            })
            .then(function (answer) {
                if (answer.error) throw new Error(answer.error);
                var box = document.createElement('div');
                box.innerHTML = answer.html;
                if (box.firstElementChild) { group.replaceWith(box.firstElementChild); status(current(slug), 'Saved. The website is updated.'); }
                else group.remove();
                follow(answer);
            })
            .catch(function (e) {
                group.removeAttribute('aria-busy');
                status(group, e instanceof TypeError ? 'No connection. Please try again.' : e.message, true);
                throw e;
            });
    }

    /* One photo per request, one after the other. Very large photos are scaled down first where the host needs it. */
    function upload(slug, files, first) {
        files = Array.prototype.slice.call(files);
        var total = files.length;
        return files.reduce(function (done, file, i) {
            return done.then(function () { return window.HDUpload ? window.HDUpload.fit(file) : file; }).then(function (photo) {
                var values = Object.assign({ photo: photo }, first);
                return send(slug, values, total > 1 ? 'Uploading ' + (i + 1) + ' of ' + total + '…' : 'Uploading…');
            });
        }, Promise.resolve()).catch(function () { /* the message is already shown */ });
    }
    function quiet() { /* the message is already shown */ }

    panel.addEventListener('change', function (e) {
        var input = e.target;
        if (!input.dataset.upload || !input.files.length) return;
        var slug = input.closest('[data-colour-gallery]').dataset.colourGallery;
        if (input.dataset.upload === 'replace') upload(slug, input.files, { action: 'replace', photo_id: input.closest('[data-photo]').dataset.photo });
        else if (input.dataset.upload === 'main') upload(slug, input.files, { action: 'upload', main: '1' });
        else upload(slug, input.files, { action: 'upload' });
    });
    function order(group) {
        return Array.prototype.map.call(group.querySelectorAll('[data-photo]'), function (li) { return li.dataset.photo; }).join(',');
    }
    panel.addEventListener('click', function (e) {
        var zoom = e.target.closest('[data-zoom]');
        if (zoom) {
            var box = document.createElement('div');
            box.className = 'vg-zoom';
            box.appendChild(Object.assign(document.createElement('img'), { src: zoom.src, alt: zoom.alt }));
            box.addEventListener('click', function () { box.remove(); });
            document.body.appendChild(box);
            return;
        }
        var button = e.target.closest('[data-do]');
        if (!button) return;
        var group = button.closest('[data-colour-gallery]'), li = button.closest('[data-photo]'), slug = group.dataset.colourGallery;
        if (button.dataset.do === 'earlier') {
            li.parentNode.insertBefore(li, li.previousElementSibling);
            send(slug, { action: 'order', order: order(group) }).catch(quiet);
        } else send(slug, { action: button.dataset.do, photo_id: li.dataset.photo }).catch(quiet);
    });
    document.addEventListener('keydown', function (e) {
        var box = e.key === 'Escape' && document.querySelector('.vg-zoom');
        if (box) box.remove();
    });

    /* Drag a photo inside its own colour (mouse, touch, pen). */
    panel.addEventListener('pointerdown', function (e) {
        var handle = e.target.closest('.hm-handle');
        if (!handle || e.button) return;
        e.preventDefault();
        var li = handle.closest('[data-photo]'), list = li.parentNode, group = li.closest('[data-colour-gallery]');
        var before = order(group);
        li.classList.add('is-dragging');
        function move(ev) {
            var over = document.elementFromPoint(ev.clientX, ev.clientY);
            over = over && over.closest('[data-photo]');
            if (!over || over === li || over.parentNode !== list) return;
            var forward = li.compareDocumentPosition(over) & Node.DOCUMENT_POSITION_FOLLOWING;
            list.insertBefore(li, forward ? over.nextSibling : over);
        }
        function end() {
            document.removeEventListener('pointermove', move);
            document.removeEventListener('pointerup', end);
            document.removeEventListener('pointercancel', end);
            li.classList.remove('is-dragging');
            var now = order(group);
            if (now !== before) send(group.dataset.colourGallery, { action: 'order', order: now }).catch(quiet);
        }
        document.addEventListener('pointermove', move);
        document.addEventListener('pointerup', end);
        document.addEventListener('pointercancel', end);
    });

    /* Drop picture files on a colour to add them. */
    panel.addEventListener('dragover', function (e) {
        var group = e.target.closest('[data-colour-gallery]');
        if (!group || Array.prototype.indexOf.call(e.dataTransfer.types, 'Files') === -1) return;
        e.preventDefault();
        group.classList.add('is-over');
    });
    ['dragleave', 'drop'].forEach(function (type) {
        panel.addEventListener(type, function (e) {
            var group = e.target.closest('[data-colour-gallery]');
            if (group) group.classList.remove('is-over');
            if (type === 'drop' && group && e.dataTransfer.files.length) {
                e.preventDefault();
                upload(group.dataset.colourGallery, e.dataTransfer.files, { action: 'upload' });
            }
        });
    });
})();
