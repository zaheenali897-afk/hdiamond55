"""One clear message at the top of a dashboard form that couldn't be saved: which fields and why."""
from django.contrib import messages
from django.utils.html import format_html, format_html_join


def _items(form, prefix=""):
    if form is None:
        return []
    items = []
    if hasattr(form, "forms"):  # a formset (e.g. gallery images, variations): its rows and its own errors
        word = {"variations": "Variation", "images": "Gallery image"}.get(getattr(form, "prefix", ""), "Row")
        for err in form.non_form_errors():
            items.append((prefix or f"{word}s", err))
        for i, sub in enumerate(form.forms, 1):
            items += _items(sub, f"{prefix or word} {i} – ")
        return items
    for name, errors in form.errors.items():
        if name == "__all__":
            label = prefix.rstrip(" –") or "Form"
        else:
            field = form.fields.get(name)
            label = prefix + str(field.label if field is not None and field.label else name.replace("_", " ").capitalize())
        for err in errors:
            items.append((label, err))
    return items


def report_form_errors(request, *forms, intro="Not saved yet — please fix:"):
    items = []
    for form in forms:
        items += _items(form)
    if not items:
        messages.error(request, intro.replace(" — please fix:", "."))
        return
    has_file = any(getattr(f, "files", None) for f in forms if f is not None)
    tail = " Pictures you chose must be chosen again (browsers clear them after a failed save)." if has_file else ""
    messages.error(request, format_html(
        "{} <ul class=\"error-summary\">{}</ul>{}", intro,
        format_html_join("", "<li><strong>{}</strong>: {}</li>", items[:12]), tail))
