/*
 * Upload size guard — only loaded when the host limits the size of one request (Vercel: 4.5 MB).
 *
 * Before a form with photos is sent, the total size is checked. When it is too big, large photos
 * (JPEG / PNG / WebP over 1 MB) are scaled down in the browser to at most 2400 px on the long side and
 * re-saved at high quality, then the form is sent as normal (same button, same fields). If it still
 * does not fit, nothing is sent and a clear message says what to do. On hosts without a limit
 * (Render, Railway, your own server) this file is not loaded and photos are uploaded unchanged.
 */
(function () {
    "use strict";
    var script = document.currentScript;
    var LIMIT = parseInt(script && script.getAttribute("data-limit"), 10) || 0;
    if (!LIMIT || typeof DataTransfer === "undefined" || !HTMLCanvasElement.prototype.toBlob) { return; }
    var OVERHEAD = 200 * 1024;                       // other form fields + multipart framing
    var RESIZABLE = /^image\/(jpeg|png|webp)$/;
    var STEPS = [2400, 2000, 1600];                  // long-side sizes tried in turn

    function fileInputs(form) {
        return Array.prototype.filter.call(form.querySelectorAll("input[type=file]"), function (i) {
            return !i.disabled && i.files && i.files.length;
        });
    }
    function total(form) {
        return fileInputs(form).reduce(function (sum, input) {
            return sum + Array.prototype.reduce.call(input.files, function (s, f) { return s + f.size; }, 0);
        }, 0);
    }
    function loadImage(file) {
        return new Promise(function (resolve, reject) {
            var url = URL.createObjectURL(file), img = new Image();
            img.onload = function () { URL.revokeObjectURL(url); resolve(img); };
            img.onerror = function () { URL.revokeObjectURL(url); reject(new Error("unreadable")); };
            img.src = url;
        });
    }
    function shrink(file, maxSide) {
        if (!RESIZABLE.test(file.type) || file.size < 1024 * 1024) { return Promise.resolve(file); }
        return loadImage(file).then(function (img) {
            var scale = Math.min(1, maxSide / Math.max(img.naturalWidth, img.naturalHeight));
            var canvas = document.createElement("canvas");
            canvas.width = Math.round(img.naturalWidth * scale);
            canvas.height = Math.round(img.naturalHeight * scale);
            canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
            var type = file.type === "image/jpeg" ? "image/jpeg" : "image/webp";   // WebP keeps transparency
            return new Promise(function (resolve) {
                canvas.toBlob(function (blob) {
                    if (!blob || blob.size >= file.size) { resolve(file); return; }
                    var name = file.name.replace(/\.[^.]+$/, "") + (type === "image/jpeg" ? ".jpg" : ".webp");
                    resolve(new File([blob], name, {type: type, lastModified: Date.now()}));
                }, type, 0.86);
            });
        }).catch(function () { return file; });
    }
    function shrinkForm(form, maxSide) {
        return Promise.all(fileInputs(form).map(function (input) {
            return Promise.all(Array.prototype.map.call(input.files, function (f) { return shrink(f, maxSide); }))
                .then(function (files) {
                    var dt = new DataTransfer();
                    files.forEach(function (f) { dt.items.add(f); });
                    input.files = dt.files;
                });
        }));
    }
    function mb(bytes) { return (bytes / 1048576).toFixed(1) + " MB"; }

    // For screens that upload photos one at a time (Dashboard › product › Variation images): the largest file a
    // request can hold, and the same scaling.
    window.HDUpload = {
        max: LIMIT - OVERHEAD,
        fit: function (file) {
            return STEPS.reduce(function (done, side) {
                return done.then(function (f) { return f.size <= LIMIT - OVERHEAD ? f : shrink(f, side); });
            }, Promise.resolve(file));
        }
    };

    document.addEventListener("submit", function (event) {
        var form = event.target;
        if (!(form instanceof HTMLFormElement) || form.dataset.uploadChecked === "1") { return; }
        if (total(form) + OVERHEAD <= LIMIT) { return; }
        event.preventDefault();
        event.stopImmediatePropagation();
        var submitter = event.submitter || null;
        var buttons = form.querySelectorAll("button[type=submit], input[type=submit]");
        Array.prototype.forEach.call(buttons, function (b) { b.dataset.wasDisabled = b.disabled ? "1" : ""; b.disabled = true; });
        var attempt = function (i) {
            return shrinkForm(form, STEPS[i]).then(function () {
                if (total(form) + OVERHEAD <= LIMIT || i === STEPS.length - 1) { return; }
                return attempt(i + 1);
            });
        };
        attempt(0).then(function () {
            Array.prototype.forEach.call(buttons, function (b) { b.disabled = b.dataset.wasDisabled === "1"; });
            var size = total(form) + OVERHEAD;
            if (size > LIMIT) {
                window.alert("These photos are too large to upload together (" + mb(size) + "; the limit is " +
                    mb(LIMIT) + ").\n\nPlease upload fewer photos at a time, then save again to add the rest.");
                return;
            }
            form.dataset.uploadChecked = "1";
            if (form.requestSubmit) { form.requestSubmit(submitter && submitter.form === form ? submitter : undefined); }
            else { form.submit(); }
            setTimeout(function () { delete form.dataset.uploadChecked; }, 0);
        });
    }, true);
}());
