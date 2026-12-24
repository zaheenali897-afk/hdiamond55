"""Dashboard › Mega menu: menus, their columns and items (order, visibility, texts, pictures and destinations)."""
from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Max
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View

from apps.megamenu.models import MegaMenu, MegaMenuColumn, MegaMenuItem
from apps.website.models import NavLink

from .form_errors import report_form_errors
from .forms_megamenu import MegaMenuColumnForm, MegaMenuForm, MegaMenuItemForm
from .views import StaffRequiredMixin


def menu_url(menu_pk, anchor=""):
    return reverse("dashboard:mega_menu_edit", args=[menu_pk]) + (f"#{anchor}" if anchor else "")


def next_order(queryset):
    last = queryset.aggregate(m=Max("sort_order"))["m"]
    return 0 if last is None else last + 1


class MegaMenuListView(StaffRequiredMixin, View):
    """The header links in order, each with its mega menu."""

    def get(self, request):
        links = NavLink.objects.filter(location=NavLink.Location.HEADER).select_related("mega_menu")
        menus = MegaMenu.objects.annotate(n_columns=Count("columns", distinct=True), n_items=Count("columns__items"))
        by_link = {m.nav_link_id: m for m in menus if m.nav_link_id}
        rows = [{"link": link, "menu": by_link.get(link.pk)} for link in links]
        return render(request, "dashboard/megamenu/list.html", {
            "rows": rows, "unassigned": [m for m in menus if not m.nav_link_id]})


class MegaMenuFormView(StaffRequiredMixin, View):
    def render_form(self, form, menu):
        columns = menu.columns.prefetch_related("items") if menu.pk else []
        return render(self.request, "dashboard/megamenu/menu.html", {"form": form, "menu": menu, "columns": columns})

    def get_object(self, pk):
        return get_object_or_404(MegaMenu, pk=pk) if pk else MegaMenu()

    def get(self, request, pk=None):
        return self.render_form(MegaMenuForm(instance=self.get_object(pk), initial={"nav_link": request.GET.get("link")}
                                             if not pk else None), self.get_object(pk))

    def post(self, request, pk=None):
        menu = self.get_object(pk)
        form = MegaMenuForm(request.POST, instance=menu)
        if not form.is_valid():
            report_form_errors(request, form)
            return self.render_form(form, self.get_object(pk))
        menu = form.save()
        messages.success(request, f"Mega menu “{menu}” {'saved' if pk else 'created. Now add its columns'}.")
        return redirect(menu_url(menu.pk))


class MegaMenuColumnFormView(StaffRequiredMixin, View):
    def get_object(self, menu_pk, pk):
        menu = get_object_or_404(MegaMenu, pk=menu_pk)
        return get_object_or_404(MegaMenuColumn, pk=pk, menu=menu) if pk else MegaMenuColumn(menu=menu)

    def render_form(self, form, column):
        return render(self.request, "dashboard/megamenu/form.html", {
            "form": form, "object": column, "menu": column.menu, "what": "column", "switch": "kind",
            "delete_url": reverse("dashboard:mega_delete", args=["column", column.pk]) if column.pk else ""})

    def get(self, request, menu_pk, pk=None):
        column = self.get_object(menu_pk, pk)
        return self.render_form(MegaMenuColumnForm(instance=column), column)

    def post(self, request, menu_pk, pk=None):
        column = self.get_object(menu_pk, pk)
        form = MegaMenuColumnForm(request.POST, request.FILES, instance=column)
        if not form.is_valid():
            report_form_errors(request, form)
            return self.render_form(form, self.get_object(menu_pk, pk))
        if not pk:
            form.instance.sort_order = next_order(column.menu.columns)
        column = form.save()
        messages.success(request, f"Column “{column}” {'saved' if pk else 'added'}.")
        return redirect(menu_url(menu_pk, f"column-{column.pk}"))


class MegaMenuItemFormView(StaffRequiredMixin, View):
    def get_object(self, column_pk, pk):
        column = get_object_or_404(MegaMenuColumn.objects.select_related("menu"), pk=column_pk)
        return get_object_or_404(MegaMenuItem, pk=pk, column=column) if pk else MegaMenuItem(column=column)

    def render_form(self, form, item):
        return render(self.request, "dashboard/megamenu/form.html", {
            "form": form, "object": item, "menu": item.column.menu, "what": "item", "switch": "destination",
            "public_url": item.url if item.pk else "",
            "delete_url": reverse("dashboard:mega_delete", args=["item", item.pk]) if item.pk else ""})

    def get(self, request, column_pk, pk=None):
        item = self.get_object(column_pk, pk)
        return self.render_form(MegaMenuItemForm(instance=item), item)

    def post(self, request, column_pk, pk=None):
        item = self.get_object(column_pk, pk)
        form = MegaMenuItemForm(request.POST, request.FILES, instance=item)
        if not form.is_valid():
            report_form_errors(request, form)
            return self.render_form(form, self.get_object(column_pk, pk))
        if not pk or form.instance.column_id != column_pk:  # new here: goes to the end of the column
            form.instance.sort_order = next_order(form.instance.column.items)
        item = form.save()
        messages.success(request, f"“{item}” {'saved' if pk else 'added'}.")
        if "add_another" in request.POST:
            return redirect("dashboard:mega_item_add", column_pk=item.column_id)
        return redirect(menu_url(item.column.menu_id, f"column-{item.column_id}"))


# What can be shown / hidden, reordered or deleted: name in the address -> model
KINDS = {"menu": MegaMenu, "column": MegaMenuColumn, "item": MegaMenuItem, "link": NavLink}


def back_to(obj):
    if isinstance(obj, MegaMenuItem):
        return menu_url(obj.column.menu_id, f"column-{obj.column_id}")
    if isinstance(obj, MegaMenuColumn):
        return menu_url(obj.menu_id, f"column-{obj.pk}" if obj.pk else "")
    return reverse("dashboard:mega_menus")


def siblings(kind, obj):
    """The rows that share one order with `obj`."""
    return {"column": lambda: obj.menu.columns.all(), "item": lambda: obj.column.items.all(),
            "link": lambda: NavLink.objects.filter(location=NavLink.Location.HEADER)}[kind]()


def get_object(kind, pk, allowed):
    if kind not in allowed:
        raise Http404
    found = KINDS[kind].objects.filter(location=NavLink.Location.HEADER) if kind == "link" else KINDS[kind].objects.all()
    return get_object_or_404(found, pk=pk)


def save_order(model, pks):
    with transaction.atomic():
        for i, pk in enumerate(pks):
            model.objects.filter(pk=pk).update(sort_order=i)


class MegaToggleView(StaffRequiredMixin, View):
    def post(self, request, kind, pk):
        obj = get_object(kind, pk, KINDS)
        obj.is_active = not obj.is_active
        obj.save(update_fields=["is_active"])
        messages.success(request, f"“{getattr(obj, 'label', obj)}” is now {'shown' if obj.is_active else 'hidden'} on the website.")
        return redirect(back_to(obj))


class MegaMoveView(StaffRequiredMixin, View):
    """The arrow buttons: one place up / left or down / right."""

    def post(self, request, kind, pk, direction):
        obj = get_object(kind, pk, {"column", "item", "link"})
        pks = [row.pk for row in siblings(kind, obj)]
        at = pks.index(obj.pk)
        to = at - 1 if direction == "up" else at + 1
        if 0 <= to < len(pks):
            pks[at], pks[to] = pks[to], pks[at]
        save_order(KINDS[kind], pks)
        return redirect(back_to(obj))


class MegaOrderView(StaffRequiredMixin, View):
    """Drag and drop: the complete new order of one group, as order=3,1,2 (JSON answer)."""

    def post(self, request, kind):
        try:
            pks = [int(x) for x in request.POST.get("order", "").split(",")]
        except ValueError:
            return HttpResponseBadRequest("Invalid order")
        obj = get_object(kind, pks[0], {"column", "item", "link"})
        if sorted(pks) != sorted(row.pk for row in siblings(kind, obj)):
            return HttpResponseBadRequest("The list has changed. Reload the page and try again.")
        save_order(KINDS[kind], pks)
        return JsonResponse({"ok": True})


class MegaDeleteView(StaffRequiredMixin, View):
    NOTES = {"menu": "Its columns and items are deleted too. The header link and all products stay.",
             "column": "Its items are deleted too. Products and categories stay.",
             "item": "Only this menu link is deleted. Products and categories stay."}

    def get(self, request, kind, pk):
        obj = get_object(kind, pk, self.NOTES)
        return render(request, "dashboard/confirm_delete.html", {
            "object": obj, "object_type": f"mega menu {kind}".replace("menu menu", "menu"), "note": self.NOTES[kind],
            "cancel_url": back_to(obj)})

    def post(self, request, kind, pk):
        obj = get_object(kind, pk, self.NOTES)
        name = str(obj)
        target = menu_url(obj.menu_id) if kind == "column" else back_to(obj)
        obj.delete()
        messages.success(request, f"“{name}” deleted.")
        return redirect(target)
