/* "Send review" form: show the chosen photo before it is sent. */
(function () {
    var form = document.querySelector('.review-form');
    if (!form) return;
    var input = form.querySelector('input[type=file]');
    var preview = document.getElementById('reviewPhotoPreview');
    if (!input || !preview) return;
    input.addEventListener('change', function () {
        var file = input.files && input.files[0];
        if (file && file.type.indexOf('image/') === 0) { preview.src = URL.createObjectURL(file); preview.hidden = false; }
        else { preview.removeAttribute('src'); preview.hidden = true; }
    });
})();
