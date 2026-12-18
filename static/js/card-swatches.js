/*
 * Product cards (homepage rows, “You may also like”): clicking a colour dot shows that colour's real photo on the
 * card, without leaving the page. Clicks on the dots, the wishlist heart and “Quick add” never open the product;
 * clicking anywhere else on the card still does.
 */
(function () {
    function pick(dot) {
        var card = dot.closest('[data-card]');
        if (!card) return;
        var img = card.querySelector('[data-card-image]');
        if (img && dot.dataset.swatchImage) img.src = dot.dataset.swatchImage;
        card.querySelectorAll('[data-swatch-image]').forEach(function (d) { d.classList.toggle('is-selected', d === dot); });
    }
    document.addEventListener('click', function (e) {
        var dot = e.target.closest('[data-swatch-image]');
        if (dot) {
            e.preventDefault();
            e.stopPropagation();
            pick(dot);
            return;
        }
        if (e.target.closest('.card-extras, .card-action')) e.stopPropagation();   // heart / quick add work on their own
    }, true);
    document.addEventListener('keydown', function (e) {
        var dot = e.target.closest && e.target.closest('[data-swatch-image]');
        if (dot && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); e.stopPropagation(); pick(dot); }
    }, true);
})();
