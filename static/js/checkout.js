/* Checkout and “Pay order”: the ways to pay follow the country and the currency. Without JavaScript a button does the same. */
(function () {
    'use strict';
    var form = document.querySelector('form[data-checkout]');
    var box = document.getElementById('payOptions');
    if (!form || !box) { return; }
    var same = form.querySelector('[name=billing_same_as_shipping]');
    var billing = document.getElementById('billingFields');
    var button = form.querySelector('[data-place]');
    var asked = 0;

    function value(name) {
        var field = form.querySelector('[name=' + name + ']');
        return field ? field.value : '';
    }

    function show() {
        var options = box.querySelector('.pay-options');
        var line = document.getElementById('payLine');
        var chosen = box.querySelector('[name=payment_method]:checked');
        if (!options) { return; }
        if (!window.ApplePaySession) {  // Apple Pay only works on Apple devices
            box.querySelectorAll('[data-device=apple]').forEach(function (icon) { icon.hidden = true; });
        }
        if (line) {
            line.hidden = !/[A-Z]{3}$/.test(options.dataset.pay);  // pounds are already in the total
            line.lastElementChild.textContent = options.dataset.pay;
        }
        if (button) {
            button.disabled = !chosen;
            button.textContent = chosen && chosen.dataset.online ? 'Continue to payment' : 'Place order';
        }
    }

    function load() {
        var turn = ++asked;
        var method = box.querySelector('[name=payment_method]:checked');
        var query = new URLSearchParams({
            country: value('country'), billing_country: same && !same.checked ? value('billing_country') : '',
            currency: value('currency'), payment_method: method ? method.value : ''
        });
        if (!form.dataset.options) { return; }
        box.setAttribute('aria-busy', 'true');
        if (button) { button.disabled = true; }
        fetch(form.dataset.options + '?' + query, { credentials: 'same-origin' })
            .then(function (answer) { if (!answer.ok) { throw new Error(answer.status); } return answer.text(); })
            .then(function (html) { if (turn === asked) { box.innerHTML = html; show(); } })
            .catch(function () { if (turn === asked && button) { button.disabled = false; } })  // the server checks everything again
            .finally(function () { if (turn === asked) { box.removeAttribute('aria-busy'); } });
    }

    form.addEventListener('change', function (event) {
        var name = event.target.name;
        if (name === 'billing_same_as_shipping' && billing) { billing.style.display = same.checked ? 'none' : ''; }
        if (['country', 'billing_country', 'billing_same_as_shipping'].indexOf(name) >= 0) { load(); }
        if (name === 'currency') {
            if (form.dataset.options) { load(); } else { location.search = 'currency=' + encodeURIComponent(event.target.value); }
        }
        if (name === 'payment_method') { show(); }
    });
    if (same && billing) { billing.style.display = same.checked ? 'none' : ''; }
    show();
})();
