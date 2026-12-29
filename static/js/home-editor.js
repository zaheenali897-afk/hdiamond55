/* home-editor.js — the visual editor of the homepage, and of the header and footer of every page (Dashboard › Homepage management).
 *
 *   left     the sections of the homepage and the elements of the open one
 *   middle   the homepage itself, rendered by the server with the website's own templates
 *   right    the settings of the one element that is selected
 *
 * The page holds one JSON object per section: its definition (apps/website/homepage/schema.py) and its document (texts,
 * design, items). Every element writes to its own place in the document (`place()`), never to a shared one. Nothing is
 * stored until “Save draft” or “Publish”. */
(function () {
    'use strict';
    var S = JSON.parse(document.getElementById('editorShared').textContent);   // the same for every section
    var csrf = document.querySelector('#editorCsrf input').value;
    var E, doc, pictures = {}, products = {}, reviews = {};
    var device = 'd', dirty = false, errors = {}, clean = '', busySwitching = false;
    var sel = { key: 'section', item: null };          // the selected element: its key, and the item it belongs to
    var open = {}, closed = {};                        // tree rows that are open, panels that are closed
    var tree = document.getElementById('edTree'), panels = document.getElementById('edPanels');
    var alertBox = document.getElementById('edAlert'), state = document.getElementById('edState');
    var DEVICES = { d: ['Computers', 'fa-desktop', 1280], t: ['Tablets', 'fa-tablet-screen-button', 820], m: ['Phones', 'fa-mobile-screen', 390] };
    var SCREENS = ['d', 't', 'm'];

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
    function get(url) {
        return fetch(url, { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } }).then(function (r) { if (!r.ok) throw new Error(); return r.json(); });
    }
    var ids = 0;
    function newId() { ids += 1; return 'ed' + ids; }
    function newKey() { return 'n' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8); }
    function copy(value) { return JSON.parse(JSON.stringify(value)); }

    function byId(id) { return document.getElementById(id); }
    function by(list, key) { return list.filter(function (x) { return x.key === key; })[0]; }
    function capital(text) { return text.charAt(0).toUpperCase() + text.slice(1); }

    /* ---------------- the document: which element is where ---------------- */
    var SECTION = { key: 'section', label: 'Section settings', style: 'section', fields: [] };
    var ICON = { text: 'fa-font', picture: 'fa-image', backdrop: 'fa-image', button: 'fa-hand-pointer', button_in_row: 'fa-hand-pointer', row: 'fa-ellipsis', columns: 'fa-table-columns',
        card: 'fa-square', overlay: 'fa-fill-drip', icon: 'fa-gem', badge: 'fa-tag', section: 'fa-sliders',
        line: 'fa-font', link: 'fa-link', menu_link: 'fa-link', tool: 'fa-icons', glyph: 'fa-icons', bar: 'fa-window-minimize', menu_bar: 'fa-bars', strip: 'fa-arrows-left-right', part: 'fa-sliders' };
    function collectionOf(key) { return Object.keys(E.collections).filter(function (name) { return by(doc[name], key); })[0]; }
    /* Everything about one element: its definition, and the object that holds only its own design. */
    function place(at) {
        at = at || sel;
        if (at.item) {
            var name = collectionOf(at.item), item = name && by(doc[name], at.item), spec = name && E.collections[name];
            var element = spec && by(spec.elements, at.key);
            return element ? { element: element, item: item, spec: spec, list: name, designs: item.design, values: item.values,
                path: name + '.' + item.key + '.design.', content: name + '.' + item.key + '.' } : null;
        }
        var own = at.key === 'section' && E.kind !== 'global' ? SECTION : by(E.elements, at.key) || by(E.shared, at.key);
        return own ? { element: own, designs: doc.design, values: doc.content, path: 'design.', content: 'content.' } : null;
    }
    /* A free element (heading, text, picture …) has only the parts of its type. */
    var PART = { heading: 'title', text: 'text', image: 'image', button: 'button' };
    function elementsOf(spec, item) {
        if (!spec.free) return inOrder(spec.elements.filter(function (e) { return e.fields.length || item.design[e.key] || isThere(spec, item, e); }), item.design.order || spec.order);
        return spec.elements.filter(function (e) { return e.key === PART[item.values['row:type']] || e.key === 'card'; }).reverse();
    }
    /* Parts without a content of their own (a badge, stars) are listed only where the page has them. */
    function isThere(spec, item, element) { var root = rootNode(), card = root && root.querySelector('[data-item="' + item.key + '"]'); return !card || element === spec.elements[0] || nodesOf(card, element.selector).length > 0; }
    function inOrder(list, order) {
        var movable = list.filter(function (e) { return order.indexOf(e.key) >= 0; }).sort(function (a, b) { return order.indexOf(a.key) - order.indexOf(b.key); });
        return list.map(function (e) { return order.indexOf(e.key) >= 0 ? movable.shift() : e; });
    }
    function main(spec, item) { return spec.free ? elementsOf(spec, item)[0].key : spec.elements[0].key; }
    function itemName(spec, item, list) { return capital(spec.free ? typeName(item) : spec.singular + ' ' + (doc[list].indexOf(item) + 1)); }
    function typeName(item) { var t = E.collections[collectionOf(item.key) || 'blocks'].elements[0].fields[0].choices.filter(function (c) { return c[0] === item.values['row:type']; })[0]; return t ? t[1] : 'Element'; }
    function nameOf(at) {
        var p = place(at);
        if (!p) return '';
        return p.item ? itemName(p.spec, p.item, p.list) + (p.element.key === main(p.spec, p.item) ? '' : ' › ' + p.element.label) : p.element === SECTION ? E.title : p.element.label;
    }
    function canHide(at) { var p = place(at); return !!p && (('row:is_active' in (p.item ? p.values : {}) && p.element.key === main(p.spec, p.item)) || E.style[p.element.style].some(function (c) { return c.name === 'hide_d'; })); }
    function hidden(design) { return !!design && SCREENS.every(function (d) { return design['hide_' + d]; }); }

    /* ---------------- changes, undo, status and messages ---------------- */
    var past = [], future = [], present = '', recording;
    function changed(path) {
        if (path) delete errors[path];
        clearTimeout(recording);
        recording = setTimeout(record, 500);
        touched();
    }
    function record() {
        clearTimeout(recording);
        var now = JSON.stringify(doc);
        if (now === present) return;
        past.push(present); if (past.length > 100) past.shift();
        future = []; present = now;
        showState();
    }
    function step(from, to) {
        record();
        if (!from.length) return;
        to.push(present); present = from.pop();
        doc = JSON.parse(present); errors = {};
        if (!place()) sel = { key: E.kind === 'global' ? E.elements[0].key : 'section', item: null };
        touched(); draw();
    }
    function touched() { dirty = JSON.stringify(doc) !== clean; showState(); drawTreeSoon(); refreshSoon(); }
    function showState() {
        state.textContent = dirty ? 'Unsaved changes' : E.state.draft || (E.state['new'] ? 'Draft, not published yet' : 'Same as the live version');
        state.classList.toggle('is-dirty', dirty);
        byId('edSave').disabled = !dirty;
        byId('edDiscard').disabled = E.state['new'] || !(E.state.draft || dirty);
        byId('edUndo').disabled = !past.length && JSON.stringify(doc) === present;
        byId('edRedo').disabled = !future.length;
    }
    function say(text, kind, button) {
        alertBox.textContent = '';
        alertBox.className = 'ed-alert' + (kind ? ' is-' + kind : '');
        alertBox.hidden = !text;
        clearTimeout(say.timer);
        if (!text) { if (stage) fit(); return; }
        alertBox.appendChild(el('span', { text: text }));
        if (button) alertBox.appendChild(button);
        alertBox.appendChild(iconButton('fa-xmark', 'Close', function () { say(''); }));
        if (kind !== 'error') say.timer = setTimeout(function () { say(''); }, 8000);
        if (stage) fit();
    }
    function undoButton() { return el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', text: 'Undo', on: { click: function () { say(''); step(past, future); } } }); }
    window.addEventListener('beforeunload', function (e) { if (dirty) e.preventDefault(); });

    function showErrors() {
        panels.querySelectorAll('[data-path]').forEach(function (box) {
            var message = errors[box.dataset.path], note = box.querySelector('.ed-error');
            box.classList.toggle('has-error', !!message);
            if (!message) { if (note) note.remove(); return; }
            if (!note) { note = el('p', { 'class': 'ed-error', role: 'alert' }); box.appendChild(note); }
            note.textContent = message;
        });
        tree.querySelectorAll('[data-node]').forEach(function (row) {
            var at = JSON.parse(row.dataset.node);
            row.classList.toggle('has-error', Object.keys(errors).some(function (path) { var x = whereIs(path); return x && x.item === at.item && x.key === at.key; }));
        });
    }
    /* The element that the path of a mistake belongs to. */
    function whereIs(path) {
        var parts = path.split('.'), list = E.collections[parts[0]];
        if (list) {
            var item = by(doc[parts[0]], parts[1]);
            if (!item) return null;
            if (parts[2] === 'design') return { key: parts[3], item: item.key };
            var owner = list.elements.filter(function (e) { return e.fields.some(function (f) { return f.id === parts[2]; }); })[0];
            return { key: (owner || list.elements[0]).key, item: item.key };
        }
        if (parts[0] === 'design') return { key: parts[1] === 'grid' ? 'section' : parts[1], item: null };
        var e = E.elements.filter(function (x) { return x.fields.some(function (f) { return 'content.' + f.id === path; }); })[0];
        return { key: e ? e.key : 'section', item: null };
    }
    function goToError() {
        var first = Object.keys(errors)[0], at = first && whereIs(first);
        if (!at) return;
        closed = {};
        select(at, true);
        var box = panels.querySelector('.has-error'), input = box && box.querySelector('input, textarea, select');
        if (box) box.scrollIntoView({ block: 'center' });
        if (input) input.focus({ preventScroll: true });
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
        if (info.type === 'css' && !S.canCss) return null;
        if (info.type === 'bool') {
            var box = el('input', { type: 'checkbox', checked: !!value, on: { change: function () { set(box.checked); } } });
            return el('div', { 'class': 'ed-field ed-switch', 'data-path': path }, [el('label', {}, [box, el('span', { text: info.label })]), info.help ? el('small', { text: info.help }) : null]);
        }
        if (info.type === 'image') return imageField(info, value, path, set);
        if (info.type === 'icon') return iconField(info, value, path, set);
        if (info.type === 'colour') return wrap(info, path, el('span'), function () { return colourInput(value, set, info.label); });
        if (info.type === 'product' || info.type === 'review') return pickedField(info, value, path, set);
        if (info.type === 'select' || info.type === 'category') {
            var choices = info.type === 'category' ? [['', '—']].concat(S.categories) : info.choices;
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
                picture && info.type === 'image' && !info.dev && info.id ? el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', text: 'Remove white background', title: 'Makes a copy with a see-through background, so that a background colour shows around the object. The original stays in the library.', on: { click: function () { cutOut(); } } }) : null,
                el('small', { text: picture ? picture.title + (picture.width ? ' · ' + picture.width + ' × ' + picture.height : '') : 'You can also drop a file here.' })])]));
            if (info.help) box.appendChild(el('small', { text: info.help }));
        }
        function pick(name) { value = name; set(name); show(); showErrors(); }
        function cutOut() {
            var data = new FormData(); data.append('cutout', value);
            box.setAttribute('aria-busy', 'true');
            post(S.media, data).then(function (answer) {
                box.removeAttribute('aria-busy');
                if (!answer.picture) { say(answer.error, 'error'); return; }
                pictures[answer.picture.name] = answer.picture; pick(answer.picture.name);
                say('The white background is gone: this picture now lets the background colour through.', 'ok');
            });
        }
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
    function setDesign(designs, key, control, value) {
        var mine = designs[key] = designs[key] || {};
        if (control.dev) {
            var each = mine[control.name] || {};
            if (value === '' || value === null) delete each[device]; else each[device] = value;
            if (Object.keys(each).length) mine[control.name] = each; else delete mine[control.name];
        } else if (value === '' || value === null || value === false) delete mine[control.name];
        else mine[control.name] = value;
        if (!Object.keys(mine).length) delete designs[key];
    }
    /* The controls of an element, in panels: Text style, Size, Spacing, Border … */
    function designPanels(element, at, pictureName) {
        var groups = [], box = el('div', { 'data-probe': element.key });
        E.style[element.style].forEach(function (control) {
            var last = groups[groups.length - 1];
            if (!last || last.name !== control.group) groups.push(last = { name: control.group, controls: [] });
            last.controls.push(control);
        });
        groups.forEach(function (group) {
            var used = function () { var mine = at.designs[element.key] || {}; return group.controls.some(function (c) { return mine[c.name] !== undefined; }); };
            box.appendChild(panel(group.name, function (body) {
                var square = null;
                group.controls.forEach(function (control) {
                    var path = at.path + element.key + '.' + control.name + (control.dev ? '.' + device : '');
                    var value = (at.designs[element.key] || {})[control.name];
                    if (control.dev) value = (value || {})[device];
                    var row = designControl(control, value, function (v) { setDesign(at.designs, element.key, control, v); changed(path); showErrors(); }, path, pictureName);
                    if (control.sides) {
                        if (!square || square.dataset.sides !== control.sides) {
                            square = el('div', { 'class': 'ed-sides', 'data-sides': control.sides, role: 'group', 'aria-label': control.sides }, [el('span', {}, [control.sides, deviceMark()])]);
                            body.appendChild(square);
                        }
                        row.querySelector('label').textContent = capital(control.label.split(': ').pop());
                        square.appendChild(row);
                    } else body.appendChild(row);
                    if (at.item && !at.spec.free && doc[at.list].length > 1) row.appendChild(toAll(at, control));
                });
            }, used));
        });
        return box;
    }
    function deviceMark() { return el('span', { 'class': 'ed-device', title: 'For ' + DEVICES[device][0].toLowerCase() + ' only' }, [fa(DEVICES[device][1])]); }
    /* The only way one item's design reaches another: copy it there, on request. Every item keeps a design of its own. */
    function toAll(at, control) {
        return iconButton('fa-clone', 'Copy this value to all ' + at.spec.label.toLowerCase(), function () {
            copyToAll(at, function (mine, theirs) {
                if (mine[control.name] === undefined) delete theirs[control.name]; else theirs[control.name] = copy(mine[control.name]);
            }, '“' + control.label + '”');
        }, 'ed-all');
    }
    function copyToAll(at, take, what) {
        var key = at.element.key;
        record();
        doc[at.list].forEach(function (item) {
            if (item === at.item) return;
            var theirs = item.design[key] || {};
            take(at.item.design[key] || {}, theirs);
            if (Object.keys(theirs).length) item.design[key] = theirs; else delete item.design[key];
        });
        changed(); record();
        say(what + ' copied to all ' + doc[at.list].length + ' ' + at.spec.label.toLowerCase() + '. Each can still be changed on its own.', 'ok', undoButton());
    }
    function designControl(control, value, set, path, picture) {
        var id = newId(), input, holder;
        var label = el('label', { 'for': id }, [control.label, control.dev ? el('span', { 'class': 'ed-device', title: 'For ' + DEVICES[device][0].toLowerCase() + ' only' }, [fa(DEVICES[device][1])]) : null]);
        var row = el('div', { 'class': 'ed-control ed-control--' + control.type, 'data-path': path, 'data-control': control.name });
        function mark(v) { row.classList.toggle('is-set', v !== '' && v !== null && v !== undefined && v !== false); }
        function send(v) { mark(v); set(v); }
        if (control.type === 'image') return imageField({ label: control.label, type: 'image' }, value, path, set);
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

    /* ---------------- right: the settings of the selected element ---------------- */
    function panel(name, fill, used) {
        var id = newId(), body = el('div', { 'class': 'ed-panel-body', id: id }), is = !closed[name], filled = false;
        var head = el('button', { type: 'button', 'class': 'ed-panel-head', 'aria-expanded': is + '', 'aria-controls': id }, [el('span', { text: name }), used && used() ? el('em', { title: 'Has a design of its own', text: '●' }) : null, fa('fa-chevron-down')]);
        var box = el('section', { 'class': 'ed-panel' + (is ? ' is-open' : '') }, [head, body]);
        function show() { if (!filled) { filled = true; fill(body); } }
        if (is) show(); else body.hidden = true;
        head.addEventListener('click', function () {
            is = !is;
            if (is) delete closed[name]; else closed[name] = true;
            box.classList.toggle('is-open', is); head.setAttribute('aria-expanded', is); body.hidden = !is;
            if (is) { show(); showErrors(); probe(); }
        });
        return box;
    }
    var NAMES = /admin_title|anchor/;
    function draw() { drawTree(); drawPanels(); marks(); }
    function drawPanels() {
        var at = place(), top = panels.dataset.of === JSON.stringify(sel) ? panels.scrollTop : 0;
        panels.dataset.of = JSON.stringify(sel);
        panels.textContent = '';
        if (!at) return;
        var element = at.element, isSection = element === SECTION, shared = by(E.shared, element.key);
        panels.appendChild(el('div', { 'class': 'ed-what' }, [
            el('div', {}, [el('small', { text: isSection || E.kind === 'global' ? (E.part ? 'Every page' : 'Homepage') : E.title + (at.item ? ' › ' + itemName(at.spec, at.item, at.list) : shared ? ' › All ' + E.collections.items.label.toLowerCase() : '') }),
                el('h2', {}, [fa(ICON[element.style]), el('span', { text: element.label })])]), tools(at)]));
        if (E.intro.text && (isSection || E.kind === 'global')) panels.appendChild(el('p', { 'class': 'ed-intro' }, [E.intro.text + ' ', E.intro.link ? el('a', { href: E.intro.url, text: E.intro.link }) : null]));
        if (shared) panels.appendChild(el('p', { 'class': 'ed-intro', text: 'The website fills this section by itself, so these ' + E.collections.items.label.toLowerCase() + ' have one design together. To design each on its own, use “Edit one by one” on the left.' }));
        if (at.item && isLocked(at)) panels.appendChild(el('p', { 'class': 'ed-intro', text: 'This link opens a mega menu, so it can be hidden but not deleted. What is in that menu is edited under Website › Mega menu.' }));
        if (element.help) panels.appendChild(el('p', { 'class': 'ed-intro', text: element.help }));
        function put(body, fields, values, path) {
            fields.forEach(function (f) { var node = field(f, values, path + f.id, drawTreeSoon); if (node) body.appendChild(node); });
        }
        if (isSection) {
            panels.appendChild(panel('Background and text', function (body) { put(body, E.section.filter(function (f) { return !NAMES.test(f.id); }), doc.content, 'content.'); }));
            if (E.settings.length) panels.appendChild(panel('Display options', function (body) { put(body, E.settings, doc.content, 'content.'); }));
            if (E.grid) {
                var grid = designPanels(E.grid, at);
                panels.appendChild(grid);
            }
        } else if (element.fields.length) panels.appendChild(panel('Content', function (body) {
            element.fields.forEach(function (f) {
                if (f.id === 'row:is_active') return;   // the eye
                var node = field(f, at.values, at.content + f.id, f.id === 'row:type' ? function () { draw(); } : drawTreeSoon);
                if (node) body.appendChild(node);
            });
        }));
        panels.appendChild(designPanels(element, at, function () {
            var f = element.fields.filter(function (x) { return x.type === 'image'; })[0];
            return (f && at.values[f.id]) || (at.item && at.item.origin && at.item.origin.image);
        }));
        if (isSection && E.advanced.length) panels.appendChild(panel('Name and advanced', function (body) {
            put(body, E.section.filter(function (f) { return NAMES.test(f.id); }), doc.content, 'content.');
            put(body, E.advanced, doc.content, 'content.');
            if (!S.canCss) body.appendChild(el('p', { 'class': 'ed-help', text: 'CSS can be changed by people with permission for Custom CSS.' }));
        }));
        var foot = el('div', { 'class': 'ed-foot' });
        if (at.item && !at.spec.free && doc[at.list].length > 1) foot.appendChild(el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', id: 'edToAll',
            'data-confirm': 'Copy the whole design of this element to all ' + at.spec.label.toLowerCase() + '? It replaces the design of the same element there. Texts and pictures stay as they are.', on: { click: function () {
                copyToAll(at, function (mine, theirs) { Object.keys(theirs).forEach(function (k) { delete theirs[k]; }); Object.assign(theirs, copy(mine)); }, 'The design of “' + element.label + '”');
            } } }, [fa('fa-clone'), ' Apply design to all ' + at.spec.label.toLowerCase()]));
        foot.appendChild(el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', id: 'edReset', on: { click: function () {
            record(); delete at.designs[element.key]; if (isSection) delete doc.design.grid;
            changed(); record(); draw();
            say('Original design of “' + (isSection ? E.title : element.label) + '” is back.', 'ok', undoButton());
        } } }, [fa('fa-rotate-left'), ' Reset this design']));
        if (isSection && E.kind.indexOf('custom_') === 0) {
            foot.appendChild(el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', on: { click: function () { leave(function () { var f = byId('editorCsrf'); f.method = 'post'; f.action = E.urls.duplicate; f.submit(); }); } } }, [fa('fa-regular fa-copy'), ' Duplicate section']));
            foot.appendChild(el('a', { 'class': 'btn btn-outline btn-sm', href: E.urls['delete'] }, [fa('fa-regular fa-trash-can'), ' Delete section']));
        }
        panels.appendChild(foot);
        panels.scrollTop = top;
        showErrors(); probe();
    }
    /* Move, duplicate, hide and delete the selected element. */
    function tools(at) {
        var box = el('div', { 'class': 'ed-tools' }), key = at.element.key, isCard = at.item && key === main(at.spec, at.item);
        if (at.element === SECTION || E.kind === 'global' || by(E.shared, key)) return box;
        var order = orderOf(sel);
        if (order) {
            var n = order.keys.indexOf(order.key);
            box.appendChild(iconButton('fa-arrow-up', 'Move up', function () { move(sel, -1); }, 'ed-up')); box.appendChild(iconButton('fa-arrow-down', 'Move down', function () { move(sel, 1); }, 'ed-down'));
            box.children[0].disabled = n === 0; box.children[1].disabled = n === order.keys.length - 1;
        }
        if (isCard && canCopy(at)) box.appendChild(iconButton('fa-regular fa-copy', 'Duplicate', function () { duplicate(at); }));
        if (canHide(sel)) box.appendChild(eye(sel));
        if (isCard && canDelete(at)) box.appendChild(iconButton('fa-regular fa-trash-can', 'Delete', function () { remove(at); }, 'danger'));
        return box;
    }
    function canCopy(at) { return at.item.key.indexOf('shape-') !== 0 && ['products', 'reviews', 'categories'].indexOf(at.spec.source) < 0 && doc[at.list].length < at.spec.limit; }
    function isLocked(at) { return E.locked.indexOf(at.item.key) >= 0; }
    function canDelete(at) { return !isLocked(at) && at.item.key.indexOf('shape-') !== 0; }
    function duplicate(at) {
        var twin = copy(at.item); twin.key = newKey(); delete twin.origin;
        record(); doc[at.list].splice(doc[at.list].indexOf(at.item) + 1, 0, twin); changed(); record();
        select({ key: sel.key, item: twin.key }, true);
    }
    function remove(at) {
        var title = itemName(at.spec, at.item, at.list);
        record(); doc[at.list].splice(doc[at.list].indexOf(at.item), 1); changed(); record();
        select({ key: 'section', item: null });
        say('“' + title + '” deleted.', '', undoButton());
    }
    /* Shown / hidden: an item as a whole, or one element on every screen. */
    function isOff(at) { var p = place(at), card = p.item && p.element.key === main(p.spec, p.item); return card && 'row:is_active' in p.item.values ? !p.item.values['row:is_active'] : hidden(p.designs[p.element.key]); }
    function eye(at) {
        var off = isOff(at);
        return iconButton(off ? 'fa-regular fa-eye-slash' : 'fa-regular fa-eye', off ? 'Hidden: click to show' : 'Shown: click to hide', function (e) {
            e.stopPropagation();
            var p = place(at);
            record();
            if (p.item && p.element.key === main(p.spec, p.item) && 'row:is_active' in p.item.values) p.item.values['row:is_active'] = off;
            else SCREENS.forEach(function (d) { setDesign(p.designs, p.element.key, { name: 'hide_' + d }, !off); });
            changed(); record(); draw();
        }, off ? 'ed-eye is-off' : 'ed-eye');
    }
    /* The list an element can be moved in: {keys, key, set}. */
    function orderOf(at) {
        var p = place(at);
        if (!p) return null;
        if (p.item && p.element.key === main(p.spec, p.item)) return doc[p.list].length < 2 ? null : { keys: doc[p.list].map(function (i) { return i.key; }), key: p.item.key, set: function (keys) {
            doc[p.list].sort(function (a, b) { return keys.indexOf(a.key) - keys.indexOf(b.key); }); } };
        var normal = p.item ? (p.spec.free ? [] : p.spec.order) : E.order;
        if (normal.indexOf(p.element.key) < 0) return null;
        var design = p.item ? p.item.design : doc.design;
        return { keys: (design.order || normal).slice(), key: p.element.key, set: function (keys) { if (keys.join() === normal.join()) delete design.order; else design.order = keys; } };
    }
    function move(at, by) {
        var order = orderOf(at);
        if (!order) return;
        var from = order.keys.indexOf(order.key), to = from + by;
        if (to < 0 || to >= order.keys.length) return;
        order.keys.splice(to, 0, order.keys.splice(from, 1)[0]);
        record(); order.set(order.keys); changed(); record(); draw();
    }

    /* ---------------- left: sections and elements ---------------- */
    var treeTimer;
    function drawTreeSoon() { clearTimeout(treeTimer); treeTimer = setTimeout(drawTree, 120); }
    function node(at, label, icon, more) {
        more = more || {};
        var id = JSON.stringify(at), chosen = JSON.stringify(sel) === id, kids = more.kids, path = E.id + id;
        if (kids && open[path] === undefined && at.item && at.item === sel.item) open[path] = true;
        var is = kids && open[path], order = orderOf(at);
        var name = el('button', { type: 'button', 'class': 'ed-name', 'aria-current': chosen ? 'true' : null, on: { click: function () { if (kids) open[path] = !(chosen && open[path]); select(at); } } },
            [more.image ? el('img', { src: more.image, alt: '' }) : fa(icon), el('span', {}, [label, more.note ? el('small', { text: more.note }) : null])]);
        var row = el('div', { 'class': 'ed-row' + (chosen ? ' is-chosen' : '') + (more.eye !== false && isOff(at) ? ' is-off' : ''), 'data-node': id, 'data-key': order ? order.key : null }, [
            order ? el('button', { type: 'button', 'class': 'ed-handle', title: 'Drag to move (or arrow keys)', 'aria-label': 'Move ' + label, on: { keydown: function (e) {
                var by = { ArrowUp: -1, ArrowDown: 1 }[e.key]; if (by) { e.preventDefault(); move(at, by); } } } }, [fa('fa-grip-vertical')]) : el('span', { 'class': 'ed-handle' }),
            name, more.eye === false ? null : eye(at),
            kids ? el('button', { type: 'button', 'class': 'icon-btn ed-fold', 'aria-expanded': !!is + '', 'aria-label': 'Elements of ' + label, on: { click: function () { open[path] = !is; drawTree(); } } }, [fa('fa-chevron-down')]) : null]);
        var li = el('li', { 'data-move': order ? order.key : null }, [row]);
        if (is) li.appendChild(kids());
        return li;
    }
    function list(css, rows, at) { var ol = el('ol', { 'class': css }, rows); if (at) sortable(ol, at); return ol; }
    function elementNodes() {
        var root = rootNode();
        return inOrder(E.elements.filter(function (e) { return !e.parent; }), doc.design.order || E.order).map(function (e) {
            var singles = !root ? [] : E.elements.filter(function (x) { return x.parent === e.key && (doc.design[x.key] || nodesOf(root, x.selector).length); });
            var note = e.fields[0] && (e.fields[0].type === 'text' || e.fields[0].type === 'textarea') ? String(doc.content[e.fields[0].id] || '').slice(0, 60) : '';
            return node({ key: e.key, item: null }, e.label, ICON[e.style], { note: note, eye: E.kind !== 'global' && canHide({ key: e.key, item: null }),
                kids: singles.length < 2 ? null : function () { return list('ed-kids', singles.map(function (x) { return node({ key: x.key, item: null }, x.label, ICON[x.style], { note: nodesOf(root, x.selector)[0] ? nodesOf(root, x.selector)[0].textContent.trim().slice(0, 50) : '' }); })); } });
        });
    }
    function itemNodes(name) {
        var spec = E.collections[name];
        return doc[name].map(function (item) {
            var first = main(spec, item), parts = elementsOf(spec, item).filter(function (e) { return e.key !== first; });
            return node({ key: first, item: item.key }, itemName(spec, item, name), spec.free ? ICON[by(spec.elements, first).style] : 'fa-square', { note: itemTitle(spec, item), image: itemPicture(item),
                kids: (spec.free && item.values['row:type'] === 'line') || !parts.length ? null : function () {
                    return list('ed-kids', parts.map(function (e) { return node({ key: e.key, item: item.key }, e.label, ICON[e.style]); }), { key: first, item: item.key });
                } });
        });
    }
    function group(title, rows, foot) { return el('li', { 'class': 'ed-group' }, [el('h3', { text: title }), rows, foot]); }
    function drawTree() {
        clearTimeout(treeTimer);
        var focus = document.activeElement && tree.contains(document.activeElement) && document.activeElement, was = focus && focus.closest('[data-node], [data-section-row]');
        was = was && [was.dataset.node ? '[data-node=' + JSON.stringify(was.dataset.node) + ']' : '[data-section-row="' + was.dataset.sectionRow + '"]', '.' + (focus.classList[0] === 'icon-btn' ? focus.classList[1] : focus.classList[0])];
        var top = tree.scrollTop;
        tree.textContent = '';
        tree.appendChild(sectionRow({ id: null, title: 'Homepage design', icon: 'fa-palette', url: S.design, draft: E.designDraft, shown: true }));
        var all = el('ol', { 'class': 'ed-sections' }, E.sections.map(sectionRow));
        if (E.parts[0]) tree.appendChild(el('ol', { 'class': 'ed-sections' }, [sectionRow(E.parts[0])]));
        tree.appendChild(all); sortable(all, null);
        tree.appendChild(el('a', { 'class': 'btn btn-outline btn-sm ed-add-section', href: S.add }, [fa('fa-plus'), ' Add section']));
        if (E.parts[1]) tree.appendChild(el('ol', { 'class': 'ed-sections' }, [sectionRow(E.parts[1])]));
        tree.scrollTop = top;
        showErrors();
        if (was) { var again = tree.querySelector(was[0]); again = again && (again.querySelector(was[1]) || again.querySelector('.ed-name')); if (again) again.focus({ preventScroll: true }); }
    }
    function sectionRow(s) {
        var mine = s.id === E.id;
        var row = el('div', { 'class': 'ed-row ed-section-row' + (s.shown ? '' : ' is-off') + (mine ? ' is-open' : ''), 'data-section-row': s.id || 'design' }, [
            s.id && !s.part ? el('button', { type: 'button', 'class': 'ed-handle', title: 'Drag to move the section (or arrow keys). Works at once.', 'aria-label': 'Move ' + s.title, on: { keydown: function (e) {
                var by = { ArrowUp: -1, ArrowDown: 1 }[e.key], n = E.sections.indexOf(s) + by;
                if (!by || n < 0 || n >= E.sections.length) return;
                e.preventDefault();
                var ids = E.sections.map(function (x) { return x.id; }); ids.splice(n, 0, ids.splice(n - by, 1)[0]); sortSections(ids);
            } } }, [fa('fa-grip-vertical')]) : el('span', { 'class': 'ed-handle' }),
            el('button', { type: 'button', 'class': 'ed-name', 'aria-expanded': mine + '', on: { click: function () { if (mine) select({ key: E.kind === 'global' ? E.elements[0].key : 'section', item: null }); else go(s.url); } } }, [fa(s.icon), el('span', { text: s.title })]),
            s.draft || (mine && dirty) ? el('span', { 'class': 'ed-dot-draft', title: 'Has a draft that is not published' }) : null,
            s.id && !s.part && !(mine && E.state['new']) ? iconButton(s.shown ? 'fa-regular fa-eye' : 'fa-regular fa-eye-slash', (s.shown ? 'Shown on the homepage: click to hide' : 'Hidden: click to show') + ' (at once)', function () { toggle(s); }, 'ed-eye' + (s.shown ? '' : ' is-off')) : null]);
        var li = el('li', { 'data-move': s.id }, [row]);
        if (!mine) return li;
        var inside = el('ol', { 'class': 'ed-open' });
        if (E.kind !== 'global') inside.appendChild(node({ key: 'section', item: null }, SECTION.label, 'fa-sliders', { eye: false }));
        var own = elementNodes();
        if (own.length) inside.appendChild(el('li', {}, [list('ed-elements', own, { key: (doc.design.order || E.order)[0], item: null })]));
        Object.keys(E.collections).forEach(function (name) {
            var spec = E.collections[name], rows = itemNodes(name), auto = name === 'items' && !rows.length && E.shared.length;
            var add = el('div', { 'class': 'ed-add' }, [adder(name, spec)]);
            if (auto && autoNodes().length) {
                rows = E.shared.map(function (e) { return node({ key: e.key, item: null }, e.label, ICON[e.style]); });
                add.insertBefore(el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', id: 'edOneByOne', text: 'Edit one by one', title: 'Turns the ' + spec.label.toLowerCase() + ' shown now into your own list, each with its own design', on: { click: oneByOne } }), add.firstChild);
            }
            inside.appendChild(group((auto && rows.length ? 'All ' + spec.label.toLowerCase() + ' (filled automatically)' : spec.label), list('ed-items', rows, doc[name][0] ? { key: main(spec, doc[name][0]), item: doc[name][0].key } : null), add));
        });
        li.appendChild(inside);
        return li;
    }
    function adder(name, spec) {
        if (doc[name].length >= spec.limit) return el('small', { text: 'At most ' + spec.limit + '.' });
        if (!spec.free) return el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', on: { click: function () { add(name, spec); } } }, [fa('fa-plus'), ' Add ' + spec.singular]);
        var menu = options(el('select', { 'class': 'input', 'aria-label': 'Add an element', on: { change: function () { insert(name, { 'row:type': menu.value }); } } }), [['', '+ Add element…']].concat(spec.elements[0].fields[0].choices), '');
        return menu;
    }
    function add(name, spec) {
        var type = { products: 'product', reviews: 'review' }[spec.source];
        if (type) picker(type, function (row) { (type === 'product' ? products : reviews)[row.id] = row; var v = {}; v['row:' + type] = row.id; insert(name, v); });
        else if (spec.source === 'gallery' || spec.source === 'icons') library(function (picture) { insert(name, { 'row:image': picture.name }); }, true);
        else insert(name, {});
    }
    function insert(name, values) {
        var item = copy(E.blank[name]), spec = E.collections[name];
        item.key = newKey();
        Object.assign(item.values, values);
        if (spec.free && values['row:type'] === 'heading') item.values['row:title'] = 'New heading';
        if (spec.free && values['row:type'] === 'text') item.values['row:text'] = 'New text';
        if (spec.free && values['row:type'] === 'button') { item.values['row:button_text'] = 'New button'; item.values['row:url'] = '/shop/'; }
        record(); doc[name].push(item); changed(); record();
        select({ key: main(spec, item), item: item.key }, true);
    }
    /* What the website chose by itself becomes the owner's own list; the design they had together goes to each of them. */
    function autoNodes() { var root = rootNode(); return root && E.collections.items ? Array.prototype.slice.call(root.querySelectorAll('[data-auto]')).concat(E.collections.items.source === 'products' ? Array.prototype.slice.call(root.querySelectorAll('[data-product]')) : []) : []; }
    function oneByOne() {
        var spec = E.collections.items, field = { products: 'row:product', reviews: 'row:review', categories: 'row:category' }[spec.source], seen = {};
        record();
        autoNodes().forEach(function (n) {
            var id = +(n.dataset.auto || n.dataset.product);
            if (!id || seen[id] || doc.items.length >= spec.limit) return;
            seen[id] = true;
            var item = copy(E.blank.items), picture = n.querySelector('img'), title = n.dataset.name || (n.querySelector('h1, h2, h3, h4, .hs-title') || n).textContent.trim().slice(0, 60);
            item.key = newKey(); item.values[field] = id;
            if (spec.source === 'products') products[id] = products[id] || { id: id, name: title, image: picture ? picture.currentSrc || picture.src : '', visible: true, category: '' };
            if (spec.source === 'reviews') reviews[id] = reviews[id] || { id: id, name: title, visible: true, category: '' };
            E.shared.forEach(function (e) { if (doc.design[e.key]) item.design[e.key.slice(6)] = copy(doc.design[e.key]); });
            doc.items.push(item);
        });
        if (!doc.items.length) return;
        E.shared.forEach(function (e) { delete doc.design[e.key]; });
        changed(); record();
        select({ key: spec.elements[0].key, item: doc.items[0].key });
        say('These ' + spec.label.toLowerCase() + ' are now your own list: the website no longer adds new ones by itself. Delete them all to go back.', '', undoButton());
    }
    function itemTitle(spec, item) {
        var v = item.values, found = products[v['row:product']] || reviews[v['row:review']];
        if (found) return found.name;
        var category = v['row:category'] && S.categories.filter(function (c) { return c[0] === v['row:category']; })[0];
        return v['row:label'] || v['row:name'] || v['row:title'] || v['row:question'] || v['row:caption'] || v['row:alt_text'] || (item.origin && item.origin.title) || (category && category[1]) || (v['row:text'] || '').slice(0, 60) || v['row:button_text'] || '';
    }
    function itemPicture(item) {
        var found = products[item.values['row:product']], name = item.values['row:image'] || (item.origin && item.origin.image);
        return name && pictures[name] ? pictures[name].thumb : found ? found.image : '';
    }
    /* Drag a row by its handle. `at` = any element of this list; null = the sections themselves. */
    function sortable(list, at) {
        list.addEventListener('pointerdown', function (e) {
            var handle = e.target.closest('button.ed-handle'), row = handle && handle.closest('li');
            if (!row || row.parentNode !== list || e.button) return;
            e.preventDefault(); e.stopPropagation();
            var moved = false;
            row.classList.add('is-dragging');
            function drag(ev) {
                var over = document.elementFromPoint(ev.clientX, ev.clientY);
                while (over && over.parentNode !== list) over = over.parentElement;
                var edge = tree.getBoundingClientRect();
                if (ev.clientY < edge.top + 30) tree.scrollTop -= 12; else if (ev.clientY > edge.bottom - 30) tree.scrollTop += 12;
                if (!over || over === row || !over.dataset.move) return;
                var box = over.getBoundingClientRect(), after = !!(row.compareDocumentPosition(over) & Node.DOCUMENT_POSITION_FOLLOWING);
                if (after ? ev.clientY < box.top + box.height / 2 : ev.clientY > box.top + box.height / 2) return;   // no flicker between rows of different height
                moved = true;
                list.insertBefore(row, after ? over.nextSibling : over);
            }
            function end() {
                ['pointermove', 'pointerup', 'pointercancel'].forEach(function (name, n) { document.removeEventListener(name, n ? end : drag); });
                row.classList.remove('is-dragging');
                if (!moved) return;
                var keys = Array.prototype.map.call(list.children, function (li) { return li.dataset.move; }).filter(Boolean);
                if (!at) { sortSections(keys); return; }
                var order = orderOf(JSON.parse(row.firstChild.dataset.node));
                record(); order.set(keys); changed(); record(); draw();
            }
            document.addEventListener('pointermove', drag); document.addEventListener('pointerup', end); document.addEventListener('pointercancel', end);
        });
    }
    function sortSections(ids) {
        var data = new FormData(); data.append('order', ids.join());
        post(S.order, data).then(function (answer) {
            if (!answer.ok) { say(answer.error || 'The order could not be saved. Please reload the page.', 'error'); drawTree(); return; }
            E.sections.sort(function (a, b) { return ids.map(String).indexOf(String(a.id)) - ids.map(String).indexOf(String(b.id)); });
            drawTree(); restart(); say('The new order is on the website now.', 'ok');
        });
    }
    function toggle(s) {
        fetch(s.toggle, { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrf, Accept: 'application/json' } }).then(function (r) { return r.json(); }).then(function (a) {
            s.shown = a.visible; drawTree(); restart();
            say('“' + s.title + '” is now ' + (a.visible ? 'shown on the homepage.' : 'hidden from customers.'), 'ok');
        }).catch(function () { say('That did not work. Please try again.', 'error'); });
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
            fetch(S[type === 'product' ? 'products' : 'reviews'] + '?q=' + encodeURIComponent(q || ''), { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (data) {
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
            return post(S.media, data);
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
            fetch(S.media + '?from=' + from + '&page=' + page + '&q=' + encodeURIComponent(q), { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (data) {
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
                post(S.media, data).then(function (answer) { if (answer.picture) { note.textContent = ''; done(answer.picture); } else note.textContent = answer.error; });
            } } }, [el('img', { src: picture.thumb, alt: '', loading: 'lazy' }), el('span', { text: picture.title })])]);
            if (picture.id) card.appendChild(iconButton('fa-regular fa-trash-can', 'Delete from the library', function () {
                if (!card.classList.contains('is-sure')) { card.classList.add('is-sure'); note.textContent = 'Click the bin again to delete “' + picture.title + '” for good.'; return; }
                var data = new FormData(); data.append('delete', picture.id);
                post(S.media, data).then(function (answer) { card.classList.remove('is-sure'); note.textContent = answer.ok ? 'Deleted.' : answer.error; if (answer.ok) card.remove(); });
            }, 'danger'));
            return card;
        }
        load();
    }

    /* ---------------- middle: the homepage ---------------- */
    var stage = byId('edStage'), frame = stage.querySelector('iframe'), busy = byId('edBusy');
    var timer, latest = 0, loaded = false, animation = null, hovered = null, markBox = null;
    function refreshSoon() { clearTimeout(timer); timer = setTimeout(refresh, 300); }
    function restart() { loaded = false; refresh(); }
    /* The whole homepage once; after that only the section that is being edited. */
    function refresh() {
        clearTimeout(timer);
        var mine = latest += 1, whole = !loaded || !E.id || !rootNode();
        busy.hidden = false;
        post(E.urls.preview, { document: doc, whole: whole }).then(function (answer) {
            if (mine !== latest) return;
            busy.hidden = true;
            if (!answer.html) { say(answer.error || 'The preview could not be shown.', 'error'); return; }
            errors = answer.errors; showErrors();
            if (!loaded || (whole && E.id)) { show(answer.html); return; }
            var fresh = new DOMParser().parseFromString(answer.html, 'text/html'), page = frame.contentDocument;
            var now = sections(fresh);
            if (!E.id && now.length !== sections(page).length) { show(answer.html); return; }
            now.forEach(function (section) {
                var old = page.querySelector('[data-section="' + section.dataset.section + '"]');
                if (!old || section.outerHTML === old.source) return;
                var node = page.importNode(section, true);
                node.source = section.outerHTML;
                old.replaceWith(node);
            });
            if (!E.id) page.getElementById('homepageCss').textContent = fresh.getElementById('homepageCss').textContent;
            after();
        });
    }
    function show(html) {
        var top = loaded || frame.contentWindow ? frame.contentWindow.scrollY : 0;
        frame.onload = function () { ready(top); };
        frame.srcdoc = html;
    }
    function sections(d) { return Array.prototype.slice.call(d.querySelectorAll('[data-section]')); }
    function rootNode() { return loaded && E.id ? frame.contentDocument.querySelector('[data-section="' + E.id + '"]') : null; }
    function ready(top) {
        loaded = true;
        var page = frame.contentDocument, view = frame.contentWindow;
        sections(page).forEach(function (s) { s.source = s.outerHTML; });
        page.head.appendChild(Object.assign(page.createElement('style'), { textContent:
            '[data-section]{cursor:pointer}.ed-mark{position:absolute;z-index:99999;pointer-events:none;box-sizing:border-box;border:2px solid #B8955D}.ed-mark.is-hover{border:1px dashed #1D2B4A}' +
            '.ed-mark span{position:absolute;left:-2px;bottom:100%;padding:3px 8px;background:#B8955D;color:#fff;font:500 12px/1.4 Poppins,sans-serif;white-space:nowrap}.ed-mark.is-hover span{background:#1D2B4A}.ed-mark.is-low span{bottom:auto;top:0}' }));
        markBox = ['is-hover', 'is-chosen'].map(function (name) { var box = page.createElement('div'); box.className = 'ed-mark ' + name; box.hidden = true; box.appendChild(page.createElement('span')); page.documentElement.appendChild(box); return box; });
        view.addEventListener('mouseover', function (e) { hovered = find(e.target); mark(markBox[0], hovered); });
        page.documentElement.addEventListener('mouseleave', function () { hovered = null; mark(markBox[0], null); });
        view.addEventListener('click', function (e) { var hit = find(e.target); if (hit) pick(hit); }, true);
        if (view.ResizeObserver) new view.ResizeObserver(function () { marks(); }).observe(page.body);
        view.addEventListener('transitionend', marks); view.addEventListener('animationend', marks);
        if (top) view.scrollTo(0, top);
        after();
        if (!top) reveal(true);
    }
    var known = '';
    function after() {
        fit(); probe(); marks();
        var root = rootNode(), now = root ? root.dataset.animate || '' : '';
        if (root && now !== animation && now && now !== 'none' && animation !== null) {   // show the chosen effect once
            root.classList.add('hs-wait'); void root.offsetHeight;
            frame.contentWindow.setTimeout(function () { root.classList.add('hs-in'); }, 60);
        }
        animation = now;
        var shape = JSON.stringify([E.id, autoNodes().length, E.elements.filter(function (e) { return root && e.parent && nodesOf(root, e.selector).length; }).length, root ? root.querySelectorAll('[data-item]').length : 0]);
        if (shape !== known) { known = shape; drawTree(); }   // single paragraphs and automatic cards are read from the page
    }
    function nodesOf(root, selector) {
        if (!selector) return [root];
        try { return Array.prototype.slice.call(root.querySelectorAll(selector.split(/,(?![^(]*\))/).map(function (p) { return ':scope ' + p.trim(); }).join(','))); } catch (e) { return []; }
    }
    function nodeOf(at) {
        var root = rootNode(), p = root && place(at);
        if (!p) return null;
        if (p.element === SECTION) return root;
        var inside = p.item ? root.querySelector('[data-item="' + p.item.key + '"]') : root;
        return inside ? nodesOf(inside, p.element.selector)[0] || null : null;
    }
    function mark(box, hit) {
        var node = hit && hit.node && hit.node.isConnected ? hit.node : null, r = node && node.getBoundingClientRect();
        box.hidden = !r || !(r.width || r.height);
        if (box.hidden) return;
        var view = frame.contentWindow, y = r.top + view.scrollY;
        box.style.cssText = 'left:' + (r.left + view.scrollX) + 'px;top:' + y + 'px;width:' + r.width + 'px;height:' + r.height + 'px';
        box.classList.toggle('is-low', y < 26);
        box.firstChild.textContent = hit.name;
    }
    /* The header has parts that are only there while its menu or its search is open, or after scrolling: show the selected one. */
    function pose() {
        var root = rootNode();
        if (!root || E.kind !== 'site_header') return;
        var list = sel.item && collectionOf(sel.item) === 'menu', small = device !== 'd';
        var menu = small && (/^(menu_button|account_menu|menu_note|search_box)$/.test(sel.key) || (device === 'm' && (list || /^menu_/.test(sel.key))));
        root.classList.toggle('menu-open', menu);
        root.classList.toggle('is-stuck', !menu && device !== 'm' && /^row_/.test(sel.key));
        var search = root.querySelector('.header-search');
        if (search) search.classList.toggle('open', sel.key === 'search_box' || sel.key === 'search');
    }
    function marks() {
        if (!loaded || !markBox) return;
        pose();
        var node = nodeOf(sel);
        mark(markBox[1], { node: node, name: nameOf(sel) });
        if (hovered && !hovered.node.isConnected) hovered = null;
        mark(markBox[0], hovered && hovered.node !== node ? hovered : null);
        byId('edHidden').hidden = !(E.id && sel.key !== 'section' && (!node || frame.contentWindow.getComputedStyle(node).display === 'none'));
    }
    /* The element under the mouse: the smallest one that contains it. Another section answers only with its name. */
    function find(target) {
        var root = target.closest && target.closest('[data-section]');
        if (!root) return null;
        if (root.dataset.section !== String(E.id)) {
            var s = E.parts.concat(E.sections).filter(function (x) { return String(x.id) === root.dataset.section; })[0];
            return s ? { node: root, section: s, target: target, name: s.title } : null;
        }
        var card = target.closest('[data-item]'), best = null;
        function look(list, inside, key) {
            list.forEach(function (e) {
                nodesOf(inside, e.selector).forEach(function (node) {
                    if (node.contains(target) && (!best || best.node.contains(node))) best = { node: node, at: { key: e.key, item: key } };
                });
            });
        }
        var name = card && collectionOf(card.dataset.item);
        if (name) { look(elementsOf(E.collections[name], by(doc[name], card.dataset.item)), card, card.dataset.item); }
        if (!best) look(E.elements.filter(function (e) { return e.style !== 'columns'; }).concat(doc.items.length ? [] : E.shared), root, null);
        best = best || { node: root, at: { key: 'section', item: null } };
        best.name = nameOf(best.at);
        return best;
    }
    function pick(hit) {
        if (hit.at) { select(hit.at); tab('settings'); return; }
        var target = hit.target;
        go(hit.section.url, function () { var now = target.isConnected && find(target); if (now && now.at) select(now.at); });
    }
    function select(at, scroll) {
        sel = { key: at.key, item: at.item || null };
        if (sel.item) open[E.id + JSON.stringify({ key: main(place().spec, place().item), item: sel.item })] = true;
        var single = E.elements.filter(function (e) { return e.key === sel.key && e.parent; })[0];
        if (single && !sel.item) open[E.id + JSON.stringify({ key: single.parent, item: null })] = true;
        draw();
        var row = tree.querySelector('.is-chosen');
        if (row) row.scrollIntoView({ block: 'nearest' });
        if (scroll !== false) reveal();
    }
    /* Bring the selected element into view, if it isn't. */
    function reveal(now) {
        var node = nodeOf(sel), r = node && node.getBoundingClientRect(), view = frame.contentWindow;
        if (r && (now || r.bottom < 60 || r.top > view.innerHeight - 60)) node.scrollIntoView({ block: r.height > view.innerHeight ? 'start' : 'center', behavior: now ? 'auto' : 'smooth' });
    }
    /* Empty controls show the present value of the design, so it is clear what “original” means. */
    function hex(colour) {
        var n = /^rgba?\((\d+), (\d+), (\d+)(?:, ([\d.]+))?\)$/.exec(colour);
        return n && n[4] !== '0' ? '#' + [n[1], n[2], n[3]].map(function (v) { return (+v).toString(16).padStart(2, '0'); }).join('').toUpperCase() : '';
    }
    function probe() {
        var root = rootNode();
        if (!root) return;
        panels.querySelectorAll('[data-probe]').forEach(function (box) {
            var key = box.dataset.probe, grid = key === 'grid', node = grid ? nodesOf(root, E.grid.selector)[0] : nodeOf(sel), style = grid ? E.grid.style : place().element.style;
            if (!node) return;
            var css = frame.contentWindow.getComputedStyle(node), px = function (v) { return isNaN(parseFloat(v)) ? '' : Math.round(parseFloat(v) * 10) / 10; };
            var now = { size: px(css.fontSize), colour: hex(css.color), bg: hex(css.backgroundColor), border_colour: parseFloat(css.borderTopWidth) ? hex(css.borderTopColor) : '', border: px(css.borderTopWidth),
                radius: px(css.borderTopLeftRadius), letter: px(css.letterSpacing) || 0, gap: px(css.columnGap), row_gap: px(css.rowGap), pad_y: px(css.paddingTop), pad_x: px(css.paddingLeft), opacity: Math.round(css.opacity * 100),
                line: css.lineHeight === 'normal' ? '' : Math.round(parseFloat(css.lineHeight) / parseFloat(css.fontSize) * 100) / 100, gap_after: px(css.marginBottom),
                mt: px(css.marginTop), mr: px(css.marginRight), mb: px(css.marginBottom), ml: px(css.marginLeft), pt: px(css.paddingTop), pr: px(css.paddingRight), pb: px(css.paddingBottom), pl: px(css.paddingLeft) };
            if (/button|picture|backdrop|card|bar/.test(style)) now.height = Math.round(node.offsetHeight);
            if (/button/.test(style)) now.width = Math.round(node.offsetWidth);
            if (style === 'grid') now.columns = css.display === 'grid' ? css.gridTemplateColumns.split(' ').length : '';
            if (style === 'icon') now.size = Math.round(node.getBoundingClientRect().height);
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
        if (room <= 0) return;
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
            byId('edFor').textContent = DEVICES[device][0];
            fit(); drawPanels();
            setTimeout(function () { if (loaded) { after(); reveal(true); } }, 80);
        });
    });
    function tab(name) {
        document.body.dataset.tab = name;
        document.querySelectorAll('[data-tab-to]').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.tabTo === name); });
        fit();
    }
    document.querySelectorAll('[data-tab-to]').forEach(function (b) { b.addEventListener('click', function () { tab(b.dataset.tabTo); }); });

    /* ---------------- drafts, publishing, versions, other sections ---------------- */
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
    function mineInList() { return E.parts.concat(E.sections).filter(function (s) { return s.id === E.id; })[0]; }
    function saveDraft(quiet) {
        record();
        var sent = JSON.stringify(doc);
        return send('save').then(function (answer) {
            if (!answer) return false;
            clean = sent; dirty = JSON.stringify(doc) !== clean;
            E.state.draft = answer.draft ? 'Draft saved, not published' : '';
            if (mineInList()) mineInList().draft = answer.draft; else E.designDraft = answer.draft;
            showState(); drawTree();
            if (!quiet) say(answer.draft ? 'Draft saved. Customers still see the published version.' : 'There is nothing to save: this is the same as the live version.', 'ok');
            return true;
        });
    }
    /* Before leaving a section its changes are saved as a draft; with a mistake in them the editor stays here. */
    function leave(then) { if (!dirty) then(); else saveDraft(true).then(function (ok) { if (ok && !dirty) then(); }); }
    function go(url, then, back) {
        if (busySwitching) return;
        leave(function () {
            busySwitching = true; busy.hidden = false;
            get(url).then(function (data) {
                busySwitching = false; busy.hidden = true;
                if (!back) history.pushState(null, '', url);
                start(data, null);
                if (then) then(); else reveal();
            }, function () { busySwitching = false; busy.hidden = true; say('This section could not be opened. Please reload the page.', 'error'); });
        });
    }
    window.addEventListener('popstate', function () { go(location.pathname, null, true); });
    function reload(message) {
        return get(location.pathname).then(function (data) { start(data, sel); restart(); say(message, 'ok'); }, function () { dirty = false; location.reload(); });
    }
    function publish(force) { record(); send('publish', { force: force }).then(function (answer) { if (answer) reload(answer.message); }); }
    byId('edSave').addEventListener('click', function () { saveDraft(); });
    byId('edPublish').addEventListener('click', function () { publish(false); });
    byId('edDiscard').addEventListener('click', function () { send('discard').then(function (answer) { if (answer) reload(answer.message); }); });
    byId('edUndo').addEventListener('click', function () { step(past, future); });
    byId('edRedo').addEventListener('click', function () { step(future, past); });
    byId('edPreviewDraft').addEventListener('click', function (e) {   // the page shows saved drafts, so save first
        if (!dirty) return;
        e.preventDefault();
        var page = window.open('', '_blank'), url = this.href;
        saveDraft(true).then(function (ok) { if (ok && page) page.location = url; else if (page) page.close(); });
    });
    document.addEventListener('keydown', function (e) {
        if (!(e.ctrlKey || e.metaKey) || document.querySelector('dialog[open]')) return;
        var key = e.key.toLowerCase(), typing = /^(textarea|input)$/i.test(e.target.tagName) && !/^(checkbox|range|color)$/.test(e.target.type);
        if (key === 's') { e.preventDefault(); if (dirty) saveDraft(); }
        if (!typing && (key === 'z' || key === 'y')) { e.preventDefault(); if (key === 'y' || e.shiftKey) step(future, past); else step(past, future); }
    });
    function drawVersions() {
        var box = byId('edVersions');
        box.textContent = '';
        box.parentNode.open = false;
        E.versions.forEach(function (v) {
            box.appendChild(el('p', {}, [el('span', {}, [v.when + (v.note ? ' · ' + v.note : ''), el('small', { text: v.by })]), v.live ? el('em', { text: 'Live now' }) :
                el('button', { type: 'button', 'class': 'btn btn-outline btn-sm', 'data-restore': v.id, text: 'Restore', 'data-confirm': 'Load this earlier version as your draft? It replaces your present draft. Customers see it only after you publish.', on: { click: function () {
                    send('restore', { revision: v.id }).then(function (answer) { if (answer) reload(answer.message); });
                } } })]));
        });
        if (!E.versions.length) box.appendChild(el('p', { text: 'Every version you publish is kept here.' }));
    }

    /* Show the data of a section. `keep`: the element that should stay selected, if it still exists. */
    function start(data, keep) {
        E = data; doc = E.document;
        SECTION.style = E.sectionStyle; SECTION.label = E.part ? 'Whole ' + E.title.toLowerCase() : 'Section settings';
        Object.assign(pictures, E.pictures); Object.assign(products, E.products); Object.assign(reviews, E.reviews);
        clean = present = JSON.stringify(doc); past = []; future = []; dirty = false; errors = {}; animation = null;
        clearTimeout(recording); clearTimeout(timer); latest += 1;
        E.sections.forEach(function (s) { s.toggle = S.toggle.replace('/0/', '/' + s.id + '/'); });
        document.title = E.title;
        byId('edTitle').textContent = E.title;
        byId('edAbout').textContent = E.state.about + (E.state['new'] ? ' · New: not on the website yet' : E.state.visible ? '' : ' · Hidden') + ' · ';
        sel = keep && place(keep) ? keep : { key: 'section', item: null };
        if (!place()) sel = { key: E.elements[0].key, item: null };
        if (E.state.stale) say('The live version was changed after this draft was started (for example under Homepage settings or Site settings). Publishing the draft replaces those changes. Discard the draft to continue with the live version.', 'error');
        else say('');
        drawVersions(); showState(); draw();
    }
    tab('elements');
    start(JSON.parse(byId('editorData').textContent), null);
    fit(); refresh();
})();
