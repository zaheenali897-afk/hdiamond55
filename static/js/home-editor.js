/* home-editor.js — the editor of a homepage section (Dashboard › Homepage management).
 *
 * The page gets one JSON object: the section's definition (apps/website/homepage/schema.py) and its document (texts,
 * design, items). This file draws the controls from the definition, keeps the changes in `doc`, and shows them in the
 * preview, which the server renders with the website's own templates. Nothing is stored until “Save draft” or “Publish”. */
(function () {
    'use strict';
    var E = JSON.parse(document.getElementById('editorData').textContent);
    var csrf = document.querySelector('#editorCsrf input').value;
    var doc = E.document, pictures = E.pictures, products = E.products, reviews = E.reviews;
    var device = 'd', dirty = false, errors = {}, clean = JSON.stringify(doc);
    var panels = document.getElementById('edPanels'), alertBox = document.getElementById('edAlert'), state = document.getElementById('edState');
    var open = {};                 // which panels are open: {path: true}
    var DEVICES = { d: ['Computers', 'fa-desktop', 1280], t: ['Tablets', 'fa-tablet-screen-button', 820], m: ['Phones', 'fa-mobile-screen', 390] };

    /* ---------------- small helpers ---------------- */
    function el(tag, attributes, children) {
        var node = document.createElement(tag);
        Object.keys(attributes || {}).forEach(function (name) {
            var value = attributes[name];
            if (value === null || value === undefined || value === false) return;
            if (name === 'text') node.textContent = value;
            else if (name === 'on') Object.keys(value).forEach(function (event) { node.addEventListener(event, value[event]); });
            else node.setAttribute(name, value === true ? '' : value);
        });
        (children || []).forEach(function (child) { if (child) node.appendChild(typeof child === 'string' ? document.createTextNode(child) : child); });
        return node;
    }
    function fa(name) { return el('i', { 'class': name.indexOf(' ') < 0 ? 'fa-solid ' + name : name, 'aria-hidden': 'true' }); }
    function iconButton(name, title, action, css) {
        return el('button', { type: 'button', 'class': 'icon-btn ' + (css || ''), title: title, 'aria-label': title, on: { click: action } }, [fa(name)]);
    }
    function post(url, body) {
        var json = !(body instanceof FormData);
        return fetch(url, { method: 'POST', credentials: 'same-origin',
            headers: json ? { 'X-CSRFToken': csrf, 'Content-Type': 'application/json' } : { 'X-CSRFToken': csrf },
            body: json ? JSON.stringify(body) : body }).then(function (r) {
            return r.json().catch(function () { return { error: r.status === 413 ? 'This file is too large.' : 'The server did not answer as expected (' + r.status + '). Please try again.' }; })
                .then(function (data) { data.status = r.status; return data; });
        }).catch(function () { return { status: 0, error: 'No connection. Your changes are still here: please try again.' }; });
    }
    var ids = 0;
    function newId() { ids += 1; return 'ed' + ids; }
    function newKey() { return 'n' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8); }
    function copy(value) { return JSON.parse(JSON.stringify(value)); }

    /* ---------------- changes, status and messages ---------------- */
    function changed(path) {
        if (path) delete errors[path];
        dirty = JSON.stringify(doc) !== clean;
        showState();
        refreshSoon();
    }
    function showState() {
        state.textContent = dirty ? 'Unsaved changes' : state.dataset.saved;
        state.classList.toggle('is-dirty', dirty);
        document.getElementById('edSave').disabled = !dirty;
    }
    function say(text, kind, button) {
        alertBox.textContent = '';
        alertBox.className = 'ed-alert' + (kind ? ' is-' + kind : '');
        alertBox.hidden = !text;
        if (!text) return;
        alertBox.appendChild(el('span', { text: text }));
        if (button) alertBox.appendChild(button);
        alertBox.appendChild(iconButton('fa-xmark', 'Close', function () { say(''); }));
    }
    window.addEventListener('beforeunload', function (e) { if (dirty) e.preventDefault(); });

    function showErrors() {
        panels.querySelectorAll('[data-path]').forEach(function (box) {
            var message = errors[box.dataset.path], note = box.querySelector('.ed-error');
            box.classList.toggle('has-error', !!message);
            if (!message) { if (note) note.remove(); return; }
            if (!note) { note = el('p', { 'class': 'ed-error', role: 'alert' }); box.appendChild(note); }
            note.textContent = message;
        });
    }
    /* Open the panel that holds the first mistake, and go there. */
    function goToError() {
        var path = Object.keys(errors)[0];
        if (!path) return;
        var parts = path.split('.');
        if (parts[0] === 'items' && parts[1]) {
            open.items = true; open['items.' + parts[1]] = true;
            if (parts[2] === 'design') open['items.' + parts[1] + '.design.' + parts[3]] = true;
        } else if (parts[0] === 'content') {
            var owner = E.elements.filter(function (e) { return e.fields.some(function (f) { return 'content.' + f.id === path; }); })[0];
            if (owner) open['element.' + owner.key] = true;
            else { open.settings = true; open.section = true; open.advanced = true; }
        } else if (parts[1] === 'section') open.section = true;
        else { open['element.' + parts[1]] = true; open['design.' + parts[1]] = true; open.designs = true; }
        draw();
        var box = panels.querySelector('.has-error');
        if (box) { box.scrollIntoView({ block: 'center' }); var input = box.querySelector('input, textarea, select'); if (input) input.focus({ preventScroll: true }); }
    }

    /* ---------------- panels ---------------- */
    function panel(path, title, icon, fill, extra) {
        var body = el('div', { 'class': 'ed-panel-body', id: newId() });
        var head = el('button', { type: 'button', 'class': 'ed-panel-head', 'aria-expanded': !!open[path] + '', 'aria-controls': body.id },
            [icon ? fa(icon) : null, el('span', { text: title }), fa('fa-chevron-down')]);
        var box = el('section', { 'class': 'ed-panel' + (open[path] ? ' is-open' : ''), 'data-panel': path }, [el('div', { 'class': 'ed-panel-top' }, [head].concat(extra || [])), body]);
        var filled = false;
        function show() { if (!filled) { filled = true; fill(body); showErrors(); probe(); } }
        if (open[path]) show(); else body.hidden = true;
        head.addEventListener('click', function () {
            open[path] = !open[path];
            box.classList.toggle('is-open', open[path]);
            head.setAttribute('aria-expanded', open[path]);
            body.hidden = !open[path];
            if (open[path]) { show(); pointAt(path); }
        });
        return box;
    }

    /* ---------------- content fields ---------------- */
    function wrap(info, path, input, extra) {
        var id = input.id || (input.id = newId());
        return el('div', { 'class': 'ed-field', 'data-path': path }, [
            el('label', { 'for': id, text: info.label + (info.required ? ' *' : '') }), extra ? extra(input) : input,
            info.help ? el('small', { text: info.help }) : null]);
    }
    function options(select, choices, value) {
        choices.forEach(function (c) { var o = el('option', { value: c[0], text: c[1] }); if (String(c[0]) === String(value === null || value === undefined ? '' : value)) o.selected = true; select.appendChild(o); });
        return select;
    }
    /* One content field. `values` is the object it lives in. */
    function field(info, values, path, redraw) {
        var value = values[info.id];
        function set(v) { values[info.id] = v; changed(path); showErrors(); if (redraw) redraw(); }
        if (info.type === 'css' && !E.canCss) return null;
        if (info.type === 'bool') {
            var box = el('input', { type: 'checkbox', checked: !!value, on: { change: function () { set(box.checked); } } });
            return el('div', { 'class': 'ed-field ed-switch', 'data-path': path }, [el('label', {}, [box, el('span', { text: info.label })]), info.help ? el('small', { text: info.help }) : null]);
        }
        if (info.type === 'image') return imageField(info, value, path, set);
        if (info.type === 'icon') return iconField(info, value, path, set);
        if (info.type === 'colour') return wrap(info, path, el('span'), function () { return colourInput(value, set, info.label); });
        if (info.type === 'product' || info.type === 'review') return pickedField(info, value, path, set);
        if (info.type === 'select' || info.type === 'category') {
            var choices = info.type === 'category' ? [['', '—']].concat(E.categories) : info.choices;
            var select = options(el('select', { 'class': 'input', on: { change: function () { set(info.type === 'category' ? (select.value ? +select.value : null) : select.value); } } }), choices, value);
            return wrap(info, path, select);
        }
        if (info.type === 'number') {
            var number = el('input', { type: 'number', 'class': 'input', min: info.min, max: info.max, value: value, on: { input: function () { set(number.value); } } });
            return wrap(info, path, number);
        }
        var long = info.type === 'textarea' || info.type === 'css';
        var input = el(long ? 'textarea' : 'input', { 'class': 'input' + (info.type === 'css' ? ' code' : ''), type: long ? null : 'text', maxlength: info.maxlength,
            rows: long ? (info.type === 'css' ? 10 : 4) : null, spellcheck: info.type === 'css' ? 'false' : null, list: info.type === 'url' ? 'edLinks' : null,
            placeholder: info.type === 'url' ? '/shop/ or https://…' : null, on: { input: function () { set(input.value); } } });
        input.value = value === null || value === undefined ? '' : value;
        return wrap(info, path, input);
    }
    function colourInput(value, set, label) {
        var picker = el('input', { type: 'color', 'aria-label': label + ': pick a colour', value: /^#[0-9a-f]{6}$/i.test(value || '') ? value : '#ffffff' });
        var text = el('input', { type: 'text', 'class': 'input', maxlength: 7, placeholder: 'Original', 'aria-label': label + ': colour code', value: value || '' });
        var reset = iconButton('fa-rotate-left', 'Back to the original', function () { text.value = ''; mark(); set(''); });
        function mark() { box.classList.toggle('is-set', !!text.value); }
        picker.addEventListener('input', function () { text.value = picker.value.toUpperCase(); mark(); set(text.value); });
        text.addEventListener('input', function () {
            if (text.value && text.value[0] !== '#') text.value = '#' + text.value;
            if (/^#[0-9a-f]{6}$/i.test(text.value)) { picker.value = text.value; mark(); set(text.value.toUpperCase()); } else if (!text.value) { mark(); set(''); }
        });
        text.addEventListener('change', function () { if (text.value && !/^#[0-9a-f]{6}$/i.test(text.value)) { text.value = ''; mark(); set(''); } });
        var box = el('span', { 'class': 'ed-colour' }, [picker, text, reset]);
        mark();
        return box;
    }
    function imageField(info, value, path, set) {
        var box = el('div', { 'class': 'ed-field ed-image', 'data-path': path });
        function show() {
            box.textContent = '';
            var picture = value && pictures[value];
            var tile = el('button', { type: 'button', 'class': 'ed-tile', 'aria-label': (value ? 'Replace: ' : 'Choose: ') + info.label, on: { click: choose } },
                [picture ? el('img', { src: picture.thumb, alt: '' }) : fa('fa-image')]);
            box.appendChild(el('span', { 'class': 'ed-label', text: info.label + (info.required ? ' *' : '') }));
            box.appendChild(el('div', { 'class': 'ed-image-row' }, [tile, el('div', {}, [
                el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', text: value ? 'Replace' : 'Choose picture', on: { click: choose } }),
                value ? el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', text: 'Remove', on: { click: function () { pick(''); } } }) : null,
                el('small', { text: picture ? picture.title + (picture.width ? ' · ' + picture.width + ' × ' + picture.height : '') : 'You can also drop a file here.' })])]));
            if (info.help) box.appendChild(el('small', { text: info.help }));
        }
        function pick(name) { value = name; set(name); show(); showErrors(); }
        function choose() { library(function (picture) { pick(picture.name); }); }
        box.addEventListener('dragover', function (e) { e.preventDefault(); box.classList.add('is-over'); });
        box.addEventListener('dragleave', function () { box.classList.remove('is-over'); });
        box.addEventListener('drop', function (e) {
            e.preventDefault(); box.classList.remove('is-over');
            if (!e.dataTransfer.files.length) return;
            box.setAttribute('aria-busy', 'true');
            upload(e.dataTransfer.files[0]).then(function (picture) { pick(picture.name); }, function (error) { say(error.message, 'error'); })
                .then(function () { box.removeAttribute('aria-busy'); });
        });
        show();
        return box;
    }
    function glyph(name) {
        var drawing = document.getElementById('icon-' + name);
        return drawing ? drawing.content.cloneNode(true) : fa(name);
    }
    function iconField(info, value, path, set) {
        var box = el('div', { 'class': 'ed-field', 'data-path': path }, [el('span', { 'class': 'ed-label', text: info.label })]);
        var grid = el('div', { 'class': 'ed-icons', role: 'group', 'aria-label': info.label });
        var own = el('input', { type: 'text', 'class': 'input', placeholder: 'Other: a Font Awesome class, e.g. fa-solid fa-crown', 'aria-label': info.label + ': other icon', maxlength: 60 });
        var known = [['', 'No icon']].concat(E.lineIcons, E.icons);
        known.forEach(function (icon) {
            grid.appendChild(el('button', { type: 'button', title: icon[1], 'aria-label': icon[1], 'data-icon': icon[0], on: { click: function () { own.value = ''; choose(icon[0]); } } }, [icon[0] ? glyph(icon[0]) : fa('fa-ban')]));
        });
        function choose(name) { value = name; set(name); mark(); }
        function mark() { grid.querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.icon === (value || '')); }); }
        own.addEventListener('change', function () { choose(own.value.trim()); });
        if (value && !known.some(function (i) { return i[0] === value; })) own.value = value;
        mark();
        box.appendChild(grid); box.appendChild(own);
        return box;
    }
    function pickedField(info, value, path, set) {
        var known = info.type === 'product' ? products : reviews, box = el('div', { 'class': 'ed-field', 'data-path': path });
        function show() {
            box.textContent = '';
            var found = known[value];
            box.appendChild(el('span', { 'class': 'ed-label', text: info.label }));
            box.appendChild(el('div', { 'class': 'ed-image-row' }, [found && found.image ? el('img', { 'class': 'ed-tile', src: found.image, alt: '' }) : null, el('div', {}, [
                el('strong', { text: found ? found.name : 'Not chosen' }), found ? el('small', { text: found.category }) : null,
                found && !found.visible ? el('small', { 'class': 'hm-hidden', text: 'Not visible in the shop, so customers don\'t see this card.' }) : null,
                el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', text: 'Choose another', on: { click: function () {
                    picker(info.type, function (row) { known[row.id] = row; value = row.id; set(row.id); show(); }, true);
                } } })])]));
        }
        show();
        return box;
    }

    /* ---------------- design controls ---------------- */
    function design(element, designs, path, picture) {
        var box = el('div', { 'class': 'ed-design', 'data-probe': element.key });
        var values = function () { return designs[element.key] || {}; };
        function put(control, value) {
            var mine = designs[element.key] = values();
            if (control.dev) {
                var each = mine[control.name] || {};
                if (value === '' || value === null) delete each[device]; else each[device] = value;
                if (Object.keys(each).length) mine[control.name] = each; else delete mine[control.name];
            } else if (value === '' || value === null || value === false) delete mine[control.name];
            else mine[control.name] = value;
            if (!Object.keys(mine).length) delete designs[element.key];
            changed(path + element.key + '.' + control.name + (control.dev ? '.' + device : ''));
            showErrors();
        }
        var group = '';
        E.style[element.style].forEach(function (control) {
            if (control.group && control.group !== group) { group = control.group; box.appendChild(el('h4', { text: group })); }
            var value = values()[control.name];
            if (control.dev) value = (value || {})[device];
            box.appendChild(designControl(control, value, function (v) { put(control, v); },
                path + element.key + '.' + control.name + (control.dev ? '.' + device : ''), picture));
        });
        return box;
    }
    function designControl(control, value, set, path, picture) {
        var id = newId(), input, holder;
        var label = el('label', { 'for': id }, [control.label, control.dev ? el('span', { 'class': 'ed-device', title: 'For ' + DEVICES[device][0].toLowerCase() + ' only' }, [fa(DEVICES[device][1])]) : null]);
        var row = el('div', { 'class': 'ed-control ed-control--' + control.type, 'data-path': path, 'data-control': control.name });
        function mark(v) { row.classList.toggle('is-set', v !== '' && v !== null && v !== undefined && v !== false); }
        function send(v) { mark(v); set(v); }
        if (control.type === 'bool') {
            input = el('input', { type: 'checkbox', id: id, checked: !!value, on: { change: function () { send(input.checked); } } });
            row.appendChild(input); row.appendChild(label);
        } else if (control.type === 'colour') {
            holder = colourInput(value, send, control.label);
            holder.querySelector('[type=text]').id = id;
            row.appendChild(label); row.appendChild(holder);
        } else if (control.type === 'focus') {
            row.appendChild(label); row.appendChild(focusPoint(value, send, picture, id));
        } else {
            var reset = iconButton('fa-rotate-left', 'Back to the original', function () { input.value = ''; if (range) range.value = range.min; send(''); }, 'ed-reset'), range = null;
            if (control.type === 'select') {
                input = options(el('select', { 'class': 'input', id: id, on: { change: function () { send(input.value); } } }), [['', 'Original']].concat(control.choices), value);
                holder = el('span', { 'class': 'ed-inputs' }, [input, reset]);
            } else {
                input = el('input', { type: 'number', 'class': 'input', id: id, min: control.min, max: control.max, step: control.step, placeholder: '–', value: value === undefined ? '' : value });
                range = el('input', { type: 'range', min: control.min, max: control.max, step: control.step, 'aria-label': control.label + ' (slider)', value: value === undefined ? control.min : value });
                input.addEventListener('input', function () { if (input.value === '') { send(''); return; } if (!isNaN(+input.value)) { range.value = input.value; send(+input.value); } });
                range.addEventListener('input', function () { input.value = range.value; send(+range.value); });
                holder = el('span', { 'class': 'ed-inputs' }, [range, input, el('span', { 'class': 'ed-unit', text: control.unit }), reset]);
            }
            row.appendChild(label); row.appendChild(holder);
        }
        if (control.help) row.appendChild(el('small', { text: control.help }));
        mark(value);
        return row;
    }
    function focusPoint(value, set, picture, id) {
        var dot = el('span', { 'class': 'ed-dot' }), box = el('button', { type: 'button', id: id, 'class': 'ed-focus', title: 'Click the part of the picture that must stay in view. Arrow keys work too.' }, [dot]);
        var name = picture && picture(), info = name && pictures[name];
        if (info) box.insertBefore(el('img', { src: info.thumb, alt: '' }), dot);
        function show() { dot.hidden = !value; if (value) { dot.style.left = value[0] + '%'; dot.style.top = value[1] + '%'; } }
        box.addEventListener('click', function (e) {
            if (!e.detail) return;   // the keyboard: see below
            var r = box.getBoundingClientRect();
            value = [Math.round((e.clientX - r.left) / r.width * 100), Math.round((e.clientY - r.top) / r.height * 100)].map(function (n) { return Math.min(100, Math.max(0, n)); });
            show(); set(value);
        });
        box.addEventListener('keydown', function (e) {
            var step = { ArrowLeft: [-5, 0], ArrowRight: [5, 0], ArrowUp: [0, -5], ArrowDown: [0, 5] }[e.key];
            if (!step) return;
            e.preventDefault();
            value = (value || [50, 50]).map(function (n, i) { return Math.min(100, Math.max(0, n + step[i])); });
            show(); set(value);
        });
        show();
        return el('span', { 'class': 'ed-focus-box' }, [box, iconButton('fa-rotate-left', 'Back to the original', function () { value = null; show(); set(''); }, 'ed-reset')]);
    }

    /* ---------------- the form ---------------- */
    function elementPanel(element) {
        var path = 'element.' + element.key;
        return panel(path, element.label, { text: 'fa-font', picture: 'fa-image', button: 'fa-hand-pointer', columns: 'fa-table-columns', card: 'fa-square', overlay: 'fa-fill-drip' }[element.style], function (body) {
            element.fields.forEach(function (f) { var node = field(f, doc.content, 'content.' + f.id); if (node) body.appendChild(node); });
            if (element.help) body.appendChild(el('p', { 'class': 'ed-help', text: element.help }));
            if (!element.style) return;
            var controls = design(element, doc.design, 'design.', function () { var f = element.fields.filter(function (x) { return x.type === 'image'; })[0]; return f && doc.content[f.id]; });
            if (element.fields.length) {
                body.appendChild(el('details', { 'class': 'ed-more', open: open[path + '.look'], on: { toggle: function (e) { open[path + '.look'] = e.target.open; } } }, [el('summary', { text: 'Design' }), controls]));
            } else body.appendChild(controls);
        });
    }
    function draw() {
        var top = panels.scrollTop, items = E.items;
        panels.textContent = '';
        E.elements.forEach(function (e) { panels.appendChild(elementPanel(e)); });
        if (items) panels.appendChild(panel('items', items.label, 'fa-list', drawItems));
        if (E.settings.length) panels.appendChild(panel('settings', 'Display options', 'fa-toggle-on', function (body) {
            E.settings.forEach(function (f) { body.appendChild(field(f, doc.content, 'content.' + f.id)); });
        }));
        if (E.designs.length) panels.appendChild(panel('designs', 'Design of all ' + items.label.toLowerCase(), 'fa-palette', function (body) {
            body.appendChild(el('p', { 'class': 'ed-help', text: 'For all of them together. Open one ' + items.singular + ' to give it a design of its own.' }));
            E.designs.forEach(function (e) {
                body.appendChild(panel('design.' + e.key, e.label.replace(/^All .*?: /, '').replace(/^./, function (c) { return c.toUpperCase(); }), '', function (inner) { inner.appendChild(design(e, doc.design, 'design.')); }));
            });
        }));
        if (E.section.length) panels.appendChild(panel('section', 'Section: background, size, spacing', 'fa-vector-square', function (body) {
            E.section.forEach(function (f) { body.appendChild(field(f, doc.content, 'content.' + f.id)); });
            body.appendChild(design({ key: 'section', style: 'section' }, doc.design, 'design.'));
        }));
        if (E.advanced.length) panels.appendChild(panel('advanced', 'Advanced', 'fa-code', function (body) {
            E.advanced.forEach(function (f) { var node = field(f, doc.content, 'content.' + f.id); if (node) body.appendChild(node); });
            if (!E.canCss) body.appendChild(el('p', { 'class': 'ed-help', text: 'CSS can be changed by people with permission for Custom CSS.' }));
        }));
        panels.scrollTop = top;
        showErrors(); probe();
    }

    /* ---------------- items: cards, products, questions … ---------------- */
    function itemTitle(item) {
        var v = item.values, found = products[v['row:product']] || reviews[v['row:review']];
        if (found) return found.name;
        var category = v['row:category'] && E.categories.filter(function (c) { return c[0] === v['row:category']; })[0];
        var type = v['row:type'] && E.items.fields[0].choices.filter(function (c) { return c[0] === v['row:type']; })[0];
        var own = v['row:title'] || v['row:question'] || v['row:caption'] || v['row:alt_text'] || (item.origin && item.origin.title) || (category && category[1]) || (v['row:text'] || '').slice(0, 40) || v['row:button_text'];
        return (type ? type[1] + (own ? ': ' : '') : '') + (own || (type ? '' : 'New ' + E.items.singular));
    }
    function itemPicture(item) {
        var found = products[item.values['row:product']], name = item.values['row:image'] || (item.origin && item.origin.image);
        return name && pictures[name] ? pictures[name].thumb : found ? found.image : '';
    }
    function drawItems(body) {
        var spec = E.items, list = el('ol', { 'class': 'ed-items' });
        if (spec.help) body.appendChild(el('p', { 'class': 'ed-help', text: spec.help }));
        body.appendChild(el('div', { 'data-path': 'items' }));
        function redraw(focusKey) {
            list.textContent = '';
            doc.items.forEach(function (item, n) { list.appendChild(itemRow(item, n, redraw)); });
            if (!doc.items.length) list.appendChild(el('li', { 'class': 'hm-empty', text: 'Nothing here yet.' }));
            add.disabled = doc.items.length >= spec.limit;
            showErrors(); probe();
            if (focusKey) { var row = list.querySelector('[data-key="' + focusKey + '"] .ed-item-name'); if (row) row.focus(); }
        }
        function insert(values) {
            var item = copy(E.blank);
            item.key = newKey();
            Object.assign(item.values, values || {});
            doc.items.push(item);
            if (!values) { open['items.' + item.key] = true; }
            changed('items'); redraw(item.key);
        }
        var add = el('button', { type: 'button', 'class': 'btn btn-outline', on: { click: function () {
            if (spec.source === 'products' || spec.source === 'reviews') {
                var type = spec.source === 'products' ? 'product' : 'review', known = type === 'product' ? products : reviews;
                picker(type, function (row) { known[row.id] = row; var v = {}; v['row:' + type] = row.id; insert(v); });
            } else if (spec.source === 'gallery') library(function (picture) { insert({ 'row:image': picture.name }); }, true);
            else insert();
        } } }, [fa('fa-plus'), ' Add ' + spec.singular]);
        body.appendChild(list); body.appendChild(add);
        redraw();
        sortable(list, redraw);
    }
    function itemRow(item, n, redraw) {
        var path = 'items.' + item.key, spec = E.items, fixed = item.key.indexOf('shape-') === 0;
        var row = el('li', { 'class': 'ed-item', 'data-key': item.key, 'data-panel': path }), body = el('div', { 'class': 'ed-item-body', id: newId() });
        var toggles = 'row:is_active' in item.values, name, picture;
        function move(by) { return function () {
            var to = n + by;
            if (to < 0 || to >= doc.items.length) return;
            doc.items.splice(to, 0, doc.items.splice(n, 1)[0]);
            changed('items'); redraw(item.key);
        }; }
        function head() {
            picture = itemPicture(item);
            name.querySelector('span').textContent = itemTitle(item);
            var old = name.querySelector('img, .ed-no-image');
            if (old) old.remove();
            name.insertBefore(picture ? el('img', { src: picture, alt: '' }) : el('span', { 'class': 'ed-no-image' }), name.firstChild);
            row.classList.toggle('is-off', toggles && !item.values['row:is_active']);
        }
        name = el('button', { type: 'button', 'class': 'ed-item-name', 'aria-expanded': !!open[path] + '', 'aria-controls': body.id }, [el('span')]);
        var eye = toggles ? iconButton(item.values['row:is_active'] ? 'fa-regular fa-eye' : 'fa-regular fa-eye-slash', item.values['row:is_active'] ? 'Shown: click to hide' : 'Hidden: click to show', function () {
            item.values['row:is_active'] = !item.values['row:is_active']; changed('items'); redraw(item.key);
        }) : null;
        row.appendChild(el('div', { 'class': 'ed-item-head' }, [
            el('span', { 'class': 'hm-handle', title: 'Drag to reorder', 'aria-hidden': 'true' }, [fa('fa-grip-vertical')]), name,
            iconButton('fa-arrow-up', 'Move up', move(-1), 'ed-move'), iconButton('fa-arrow-down', 'Move down', move(1), 'ed-move'), eye,
            fixed || spec.source === 'products' || spec.source === 'reviews' || spec.source === 'categories' ? null : iconButton('fa-regular fa-copy', 'Duplicate', function () {
                if (doc.items.length >= spec.limit) return;
                var twin = copy(item); twin.key = newKey(); delete twin.origin;
                doc.items.splice(n + 1, 0, twin); changed('items'); redraw(twin.key);
            }),
            fixed ? null : iconButton('fa-regular fa-trash-can', 'Delete', function () {
                doc.items.splice(n, 1); changed('items'); redraw();
                say('“' + itemTitle(item) + '” removed.', '', el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', text: 'Undo', on: { click: function () {
                    doc.items.splice(Math.min(n, doc.items.length), 0, item); changed('items'); draw(); say('');
                } } }));
            }, 'danger')]));
        row.appendChild(body);
        head();
        function fill() {
            body.textContent = '';
            spec.fields.forEach(function (f) {
                if (f.id === 'row:is_active') return;
                var node = field(f, item.values, path + '.' + f.id, head);
                if (node) body.appendChild(node);
            });
            var look = el('details', { 'class': 'ed-more', open: open[path + '.look'], on: { toggle: function (e) { open[path + '.look'] = e.target.open; } } }, [el('summary', { text: 'Design of this ' + spec.singular + ' only' })]);
            spec.elements.forEach(function (e) {
                look.appendChild(panel(path + '.design.' + e.key, e.label, '', function (inner) {
                    inner.appendChild(design(e, item.design, path + '.design.', function () { return item.values['row:image'] || (item.origin && item.origin.image); }));
                }));
            });
            body.appendChild(look);
        }
        body.hidden = !open[path];
        if (open[path]) fill();
        name.addEventListener('click', function () {
            open[path] = !open[path];
            name.setAttribute('aria-expanded', open[path]);
            body.hidden = !open[path];
            if (open[path]) { fill(); showErrors(); probe(); pointAt(path); }
        });
        return row;
    }
    function sortable(list, redraw) {
        list.addEventListener('pointerdown', function (e) {
            var handle = e.target.closest('.hm-handle');
            if (!handle || e.button) return;
            e.preventDefault();
            var row = handle.closest('.ed-item');
            row.classList.add('is-dragging');
            function move(ev) {
                var over = document.elementFromPoint(ev.clientX, ev.clientY);
                while (over && over.parentNode !== list) over = over.parentElement;
                if (!over || over === row) return;
                list.insertBefore(row, row.compareDocumentPosition(over) & Node.DOCUMENT_POSITION_FOLLOWING ? over.nextSibling : over);
            }
            function end() {
                document.removeEventListener('pointermove', move);
                document.removeEventListener('pointerup', end);
                document.removeEventListener('pointercancel', end);
                row.classList.remove('is-dragging');
                var order = Array.prototype.map.call(list.children, function (li) { return li.dataset.key; });
                doc.items.sort(function (a, b) { return order.indexOf(a.key) - order.indexOf(b.key); });
                changed('items'); redraw();
            }
            document.addEventListener('pointermove', move);
            document.addEventListener('pointerup', end);
            document.addEventListener('pointercancel', end);
        });
    }

    /* ---------------- dialogs: products, reviews, pictures ---------------- */
    function dialog(title, content) {
        var before = document.activeElement;
        var box = el('dialog', { 'class': 'ed-dialog', 'aria-label': title }, [el('div', { 'class': 'ed-dialog-head' }, [el('h2', { text: title }), iconButton('fa-xmark', 'Close', function () { box.close(); })])].concat(content));
        box.addEventListener('close', function () { box.remove(); if (before && before.isConnected) before.focus(); });
        box.addEventListener('click', function (e) { if (e.target === box) box.close(); });
        document.body.appendChild(box);
        box.showModal();
        return box;
    }
    function searchBox(label, search) {
        var timer, input = el('input', { type: 'search', 'class': 'input', placeholder: label, 'aria-label': label });
        input.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { search(input.value); }, 250); });
        return input;
    }
    function picker(type, choose, once) {
        var list = el('div', { 'class': 'ed-dialog-body' }), latest = 0;
        var box = dialog(type === 'product' ? 'Choose a product' : 'Choose an approved review', [searchBox(type === 'product' ? 'Search by name, SKU or category' : 'Search in reviews', load), list]);
        function load(q) {
            var mine = latest += 1;
            fetch(E.urls[type === 'product' ? 'products' : 'reviews'] + '?q=' + encodeURIComponent(q || ''), { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (data) {
                if (mine !== latest) return;
                list.textContent = '';
                data.products.forEach(function (row) {
                    var there = !once && E.kind.indexOf('custom_') === 0 && doc.items.some(function (i) { return i.values['row:' + type] === row.id; });
                    var pick = el('button', { type: 'button', 'class': 'ed-pick', disabled: there, on: { click: function () { choose(row); if (once) box.close(); else { pick.disabled = true; mark.textContent = 'Added'; } } } }, [
                        row.image ? el('img', { src: row.image, alt: '', loading: 'lazy' }) : null, el('span', {}, [el('strong', { text: row.name }), el('small', { text: [row.sku, row.category, row.price].filter(Boolean).join(' · ') }),
                            row.visible ? null : el('small', { 'class': 'hm-hidden', text: 'Not visible in the shop' })])]);
                    var mark = el('em', { text: there ? 'Added' : '' });
                    pick.appendChild(mark);
                    list.appendChild(pick);
                });
                if (!data.products.length) list.appendChild(el('p', { 'class': 'hm-empty', text: 'Nothing found.' }));
                if (data.more) list.appendChild(el('p', { 'class': 'ed-help', text: 'There are more: type a part of the name.' }));
            }).catch(function () { list.textContent = 'The list could not be loaded. Please try again.'; });
        }
        load('');
    }
    function upload(file) {
        var fit = window.HDUpload ? window.HDUpload.fit(file) : Promise.resolve(file);
        return fit.then(function (ready) {
            if (window.HDUpload && ready.size > window.HDUpload.max) throw new Error('This picture is too large (' + (ready.size / 1048576).toFixed(1) + ' MB). Please make it smaller first.');
            var data = new FormData();
            data.append('file', ready);
            return post(E.urls.media, data);
        }).then(function (answer) {
            if (!answer.picture) throw new Error(answer.error || 'The upload failed. Please try again.');
            pictures[answer.picture.name] = answer.picture;
            return answer.picture;
        });
    }
    function library(choose, many) {
        var from = 'library', page = 1, q = '', latest = 0;
        var grid = el('div', { 'class': 'ed-grid' }), note = el('p', { 'class': 'ed-help', role: 'status' });
        var more = el('button', { type: 'button', 'class': 'btn btn-outline', text: 'Show more', hidden: true, on: { click: function () { page += 1; load(); } } });
        var file = el('input', { type: 'file', accept: 'image/jpeg,image/png,image/webp,image/avif,image/gif', multiple: many, 'class': 'ed-file' });
        var tabs = [['library', 'Library'], ['website', 'Already on the website']].map(function (t) {
            return el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', text: t[1], 'aria-pressed': t[0] === from + '', on: { click: function (e) {
                from = t[0]; page = 1; tabs.forEach(function (b) { b.setAttribute('aria-pressed', b === e.target); }); load();
            } } });
        });
        tabs[0].setAttribute('aria-pressed', 'true');
        var box = dialog('Pictures', [el('div', { 'class': 'ed-dialog-tools' }, tabs.concat([searchBox('Search by file name', function (v) { q = v; page = 1; load(); }), el('label', { 'class': 'btn btn-gold btn-sm' }, [fa('fa-upload'), 'Upload', file])])),
            note, el('div', { 'class': 'ed-dialog-body' }, [grid, more])]);
        function done(picture) { pictures[picture.name] = picture; choose(picture); if (!many) box.close(); }
        file.addEventListener('change', function () { send(Array.prototype.slice.call(file.files)); file.value = ''; });
        box.addEventListener('dragover', function (e) { e.preventDefault(); });
        box.addEventListener('drop', function (e) { e.preventDefault(); send(Array.prototype.slice.call(e.dataTransfer.files).slice(0, many ? 30 : 1)); });
        function send(files) {
            files.reduce(function (before, f, n) {
                return before.then(function () { note.textContent = 'Uploading ' + (files.length > 1 ? n + 1 + ' of ' + files.length : f.name) + '…'; return upload(f).then(done); });
            }, Promise.resolve()).then(function () { note.textContent = files.length > 1 ? files.length + ' pictures added.' : 'Uploaded.'; if (box.isConnected) { from = 'library'; page = 1; load(); } },
                function (error) { note.textContent = error.message; note.classList.add('ed-error'); });
            note.classList.remove('ed-error');
        }
        function load() {
            var mine = latest += 1;
            fetch(E.urls.media + '?from=' + from + '&page=' + page + '&q=' + encodeURIComponent(q), { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (data) {
                if (mine !== latest) return;
                if (page === 1) grid.textContent = '';
                data.pictures.forEach(function (picture) { grid.appendChild(tile(picture)); });
                more.hidden = !data.more;
                if (!grid.children.length) grid.appendChild(el('p', { 'class': 'hm-empty', text: q ? 'Nothing found.' : 'No pictures here yet. Upload one, or look under “Already on the website”.' }));
            }).catch(function () { note.textContent = 'The pictures could not be loaded. Please try again.'; });
        }
        function tile(picture) {
            var card = el('div', { 'class': 'ed-picture' }, [el('button', { type: 'button', title: picture.title, on: { click: function () {
                if (picture.id) { done(picture); return; }
                note.textContent = 'One moment…';
                var data = new FormData(); data.append('use', picture.name);
                post(E.urls.media, data).then(function (answer) { if (answer.picture) { note.textContent = ''; done(answer.picture); } else note.textContent = answer.error; });
            } } }, [el('img', { src: picture.thumb, alt: '', loading: 'lazy' }), el('span', { text: picture.title })])]);
            if (picture.id) card.appendChild(iconButton('fa-regular fa-trash-can', 'Delete from the library', function () {
                if (!card.classList.contains('is-sure')) { card.classList.add('is-sure'); note.textContent = 'Click the bin again to delete “' + picture.title + '” for good.'; return; }
                var data = new FormData(); data.append('delete', picture.id);
                post(E.urls.media, data).then(function (answer) { card.classList.remove('is-sure'); note.textContent = answer.ok ? 'Deleted.' : answer.error; if (answer.ok) card.remove(); });
            }, 'danger'));
            return card;
        }
        load();
    }

    /* ---------------- preview ---------------- */
    var stage = document.getElementById('edStage'), frame = stage.querySelector('iframe'), whole = document.getElementById('edWhole');
    var timer, latest = 0, loaded = false, busy = document.getElementById('edBusy'), animation = '';
    function refreshSoon() { clearTimeout(timer); timer = setTimeout(refresh, 300); }
    function refresh() {
        var mine = latest += 1;
        busy.hidden = false;
        post(E.urls.preview, { document: doc, whole: !!(whole && whole.checked) }).then(function (answer) {
            if (mine !== latest) return;
            busy.hidden = true;
            if (!answer.html) { say(answer.error || 'The preview could not be shown.', 'error'); return; }
            errors = answer.errors; showErrors();
            if (!loaded) { frame.onload = ready; frame.srcdoc = answer.html; return; }
            patch(new DOMParser().parseFromString(answer.html, 'text/html'));
        });
    }
    function sections(d) { return Array.prototype.slice.call(d.querySelectorAll('[data-section]')); }
    /* Only what changed is replaced, so the preview keeps its place. */
    function patch(fresh) {
        var page = frame.contentDocument, old = sections(page), now = sections(fresh);
        if (old.map(function (s) { return s.dataset.section; }).join() !== now.map(function (s) { return s.dataset.section; }).join()) { loaded = false; frame.onload = ready; frame.srcdoc = fresh.documentElement.outerHTML; return; }
        now.forEach(function (section, i) { if (section.outerHTML !== old[i].dataset.source) { var node = page.importNode(section, true); node.dataset.source = section.outerHTML; old[i].replaceWith(node); } });
        var css = fresh.getElementById('homepageCss'), there = page.getElementById('homepageCss');
        if (there && css) there.textContent = css.textContent;
        after();
    }
    function ready() {
        loaded = true;
        var page = frame.contentDocument;
        sections(page).forEach(function (s) { s.dataset.source = s.outerHTML; });
        page.head.appendChild(Object.assign(page.createElement('style'), { textContent: '.ed-hover{outline:2px dashed #B8955D!important;outline-offset:2px;cursor:pointer!important}.ed-flash{outline:3px solid #B8955D!important;outline-offset:2px}' }));
        var hovered;
        frame.contentWindow.addEventListener('mouseover', function (e) {
            if (hovered) hovered.classList.remove('ed-hover');
            var hit = find(e.target);
            hovered = hit && hit.node;
            if (hovered) hovered.classList.add('ed-hover');
        });
        frame.contentWindow.addEventListener('click', function (e) { var hit = find(e.target); if (hit) select(hit); }, true);
        after();
        if (whole && whole.checked) { var mine = page.querySelector(E.root); if (mine) mine.scrollIntoView(); }
    }
    function after() {
        fit(); probe();
        var page = frame.contentDocument, root = page.querySelector(E.root), hidden = document.getElementById('edHidden');
        hidden.hidden = !root || frame.contentWindow.getComputedStyle(root).display !== 'none';
        var now = root ? root.dataset.animate || '' : '';
        if (root && now !== animation && now && now !== 'none' && animation !== null) {   // show the chosen effect once
            root.classList.add('hs-wait'); void root.offsetHeight;
            frame.contentWindow.setTimeout(function () { root.classList.add('hs-in'); }, 60);
        }
        animation = now;
    }
    function parts(selector) { return selector.split(',').map(function (p) { return ':scope ' + p.trim(); }).join(','); }
    function nodesOf(root, selector) { if (!selector) return [root]; try { return Array.prototype.slice.call(root.querySelectorAll(parts(selector))); } catch (e) { return []; } }
    /* The part of the section under the mouse: the smallest one that contains it. */
    function find(target) {
        var root = target.closest && target.closest(E.root);
        if (!root) return null;
        var item = E.items && target.closest('[data-item]'), best = null;
        function look(list, inside, key) {
            list.forEach(function (e) {
                nodesOf(inside, e.selector).forEach(function (node) {
                    if (node.contains(target) && (!best || best.node.contains(node))) best = { node: node, element: e.key, item: key };
                });
            });
        }
        if (item) look(E.items.elements, item, item.dataset.item);
        if (!best) look(E.elements, root, null);
        return best || (E.section.length ? { node: root, element: 'section', item: null } : null);
    }
    function select(hit) {
        if (hit.item) {
            open.items = true;
            Object.keys(open).forEach(function (k) { if (/^items\.[^.]+$/.test(k)) open[k] = false; });
            open['items.' + hit.item] = true;
        } else {
            Object.keys(open).forEach(function (k) { if (/^element\.[^.]+$/.test(k)) open[k] = false; });
            open[hit.element === 'section' ? 'section' : 'element.' + hit.element] = true;
        }
        tab('edit');
        draw();
        var target = panels.querySelector('[data-panel="' + (hit.item ? 'items.' + hit.item : hit.element === 'section' ? 'section' : 'element.' + hit.element) + '"]');
        if (target) { target.scrollIntoView({ block: 'start', behavior: 'smooth' }); target.classList.add('is-found'); setTimeout(function () { target.classList.remove('is-found'); }, 1200); }
    }
    /* A panel was opened: show the part it is about in the preview. */
    function pointAt(path) {
        if (!loaded) return;
        var root = frame.contentDocument.querySelector(E.root), key = path.split('.'), node;
        if (!root) return;
        if (key[0] === 'items' && key[1]) node = root.querySelector('[data-item="' + key[1] + '"]');
        else if (key[0] === 'element') { var e = E.elements.filter(function (x) { return x.key === key[1]; })[0]; node = e && nodesOf(root, e.selector)[0]; }
        if (!node) return;
        node.scrollIntoView({ block: 'center', behavior: 'smooth' });
        node.classList.add('ed-flash');
        setTimeout(function () { node.classList.remove('ed-flash'); }, 1200);
    }
    /* Empty controls show the present value of the design, so it is clear what “original” means. */
    function hex(colour) {
        var n = /^rgba?\((\d+), (\d+), (\d+)(?:, ([\d.]+))?\)$/.exec(colour);
        return n && n[4] !== '0' ? '#' + [n[1], n[2], n[3]].map(function (v) { return (+v).toString(16).padStart(2, '0'); }).join('').toUpperCase() : '';
    }
    function probe() {
        if (!loaded) return;
        var root = frame.contentDocument.querySelector(E.root);
        if (!root) return;
        panels.querySelectorAll('[data-probe]').forEach(function (box) {
            var item = box.closest('.ed-item'), key = box.dataset.probe, inside = item ? root.querySelector('[data-item="' + item.dataset.key + '"]') : root;
            var list = item ? E.items.elements : E.elements.concat(E.designs), e = list.filter(function (x) { return x.key === key; })[0];
            var node = key === 'section' ? root : inside && e && nodesOf(inside, e.selector)[0];
            if (!node) return;
            var css = frame.contentWindow.getComputedStyle(node), px = function (v) { return isNaN(parseFloat(v)) ? '' : Math.round(parseFloat(v) * 10) / 10; };
            var now = { size: px(css.fontSize), colour: hex(css.color), bg: hex(css.backgroundColor), border_colour: parseFloat(css.borderTopWidth) ? hex(css.borderTopColor) : '', border: px(css.borderTopWidth),
                radius: px(css.borderTopLeftRadius), letter: px(css.letterSpacing) || 0, gap: px(css.columnGap), pad_y: px(css.paddingTop), pad_x: px(css.paddingLeft), opacity: Math.round(css.opacity * 100),
                line: css.lineHeight === 'normal' ? '' : Math.round(parseFloat(css.lineHeight) / parseFloat(css.fontSize) * 100) / 100, gap_after: px(css.marginBottom) };
            if (key !== 'section' && e && (e.style === 'button' || e.style === 'picture')) now.height = Math.round(node.offsetHeight);
            if (e && e.style === 'button') now.width = Math.round(node.offsetWidth);
            if (e && e.style === 'grid') now.columns = css.display === 'grid' ? css.gridTemplateColumns.split(' ').length : '';
            if (e && e.style === 'icon') now.size = Math.round(node.getBoundingClientRect().height);
            box.querySelectorAll('[data-control]').forEach(function (row) {
                var value = now[row.dataset.control], text = row.querySelector('input[type=text], input[type=number]');
                if (value === undefined || value === '' || !text) return;
                text.placeholder = value;
                var other = row.querySelector('input[type=range]') || row.querySelector('input[type=color]');
                if (other && !text.value) other.value = value;
            });
        });
    }
    function fit() {
        var width = DEVICES[device][2], room = stage.clientWidth - (device === 'd' ? 0 : 24), scale = Math.min(1, room / width);
        frame.style.width = width + 'px';
        frame.style.height = stage.clientHeight / scale + 'px';
        frame.style.transform = 'scale(' + scale + ')';
        frame.style.left = Math.max(0, (stage.clientWidth - width * scale) / 2) + 'px';
    }
    window.addEventListener('resize', fit);
    document.querySelectorAll('[data-device]').forEach(function (button) {
        button.addEventListener('click', function () {
            device = button.dataset.device;
            document.querySelectorAll('[data-device]').forEach(function (b) { b.setAttribute('aria-pressed', b === button); });
            fit(); draw();
            if (loaded) setTimeout(after, 60);
        });
    });
    if (whole) whole.addEventListener('change', function () { loaded = false; refresh(); });
    function tab(name) {
        document.body.dataset.tab = name;
        document.querySelectorAll('[data-tab-to]').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.tabTo === name); });
        fit();
    }
    document.querySelectorAll('[data-tab-to]').forEach(function (b) { b.addEventListener('click', function () { tab(b.dataset.tabTo); }); });

    /* ---------------- draft, publish, versions ---------------- */
    function send(action, more) {
        document.body.classList.add('is-sending');
        return post(E.urls.draft, Object.assign({ action: action, document: doc }, more || {})).then(function (answer) {
            document.body.classList.remove('is-sending');
            if (answer.ok) return answer;
            if (answer.errors) { errors = answer.errors; goToError(); }
            say(answer.error || 'That did not work. Please try again.', 'error', answer.stale ? el('button', { type: 'button', 'class': 'btn btn-sm', text: 'Publish anyway', on: { click: function () { publish(true); } } }) : null);
            return null;
        });
    }
    function saveDraft() {
        var sent = JSON.stringify(doc);
        send('save').then(function (answer) {
            if (!answer) return;
            clean = sent; dirty = JSON.stringify(doc) !== clean;
            state.dataset.saved = answer.draft ? 'Draft saved, not published' : 'Same as the live version';
            document.getElementById('edDiscard').disabled = !answer.draft;
            showState();
            say(answer.draft ? 'Draft saved. Customers still see the published version.' : 'There is nothing to save: this is the same as the live version.', 'ok');
        });
    }
    function reload() { dirty = false; window.onbeforeunload = null; location.reload(); }
    function publish(force) { send('publish', { force: force }).then(function (answer) { if (answer) reload(); }); }
    document.getElementById('edSave').addEventListener('click', saveDraft);
    document.getElementById('edPublish').addEventListener('click', function () { publish(false); });
    document.getElementById('edDiscard').addEventListener('click', function () { send('discard').then(function (answer) { if (answer) reload(); }); });
    document.querySelectorAll('[data-restore]').forEach(function (b) {
        b.addEventListener('click', function () { send('restore', { revision: b.dataset.restore }).then(function (answer) { if (answer) reload(); }); });
    });
    var visible = document.getElementById('edVisible');
    if (visible) visible.addEventListener('change', function () {
        fetch(visible.dataset.url, { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrf, Accept: 'application/json' } }).then(function (r) { return r.json(); })
            .then(function (a) { visible.checked = a.visible; say(a.visible ? 'This section is now shown on the homepage.' : 'This section is now hidden from customers.', 'ok'); })
            .catch(function () { visible.checked = !visible.checked; say('That did not work. Please try again.', 'error'); });
    });
    document.addEventListener('keydown', function (e) { if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); if (dirty) saveDraft(); } });

    document.body.dataset.tab = 'edit';
    animation = null;
    var first = E.elements[0];
    open[first && first.fields.length ? 'element.' + first.key : E.items ? 'items' : first ? 'element.' + first.key : 'section'] = true;
    draw(); showState(); fit(); refresh();
})();
