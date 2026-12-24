/* section-effects.js — the “Animation when it comes into view” of a homepage section (Dashboard › Homepage management).
 * Works at every width. Without JavaScript, or when the visitor prefers less movement, the section is simply there. */
(function () {
    var quiet = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (quiet || !('IntersectionObserver' in window)) return;
    var observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
            if (!entry.isIntersecting) return;
            observer.unobserve(entry.target);
            entry.target.classList.add('hs-in');
        });
    }, { rootMargin: '0px 0px -8% 0px' });
    document.querySelectorAll('[data-animate]').forEach(function (section) {
        if (section.dataset.animate === 'none') return;
        section.classList.add('hs-wait');
        observer.observe(section);
    });
})();
