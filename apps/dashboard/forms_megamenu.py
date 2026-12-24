"""Forms of Dashboard › Mega menu, and the header/footer link form (safe addresses only)."""
from django import forms

from apps.megamenu.library import picture_choices, picture_url, pictures
from apps.megamenu.links import validate_menu_url
from apps.megamenu.models import MegaMenu, MegaMenuColumn, MegaMenuItem
from apps.products.stone_filters import GROUPS
from apps.website.models import NavLink

from .forms import DashboardModelForm


class PictureSelect(forms.Select):
    """A list of the website's own pictures; each option carries its address for the preview."""

    def create_option(self, name, value, *args, **kwargs):
        option = super().create_option(name, value, *args, **kwargs)
        if value:
            option["attrs"]["data-picture"] = picture_url(str(value))
        return option


def picture_field(current):
    choices = picture_choices()
    if current and current not in pictures():
        choices.append((current, current))  # keep a picture that is no longer in the list
    return forms.ChoiceField(label="…or a picture of the website", choices=choices, required=False,
                             widget=PictureSelect(attrs={"class": "input", "data-picture-select": "1"}),
                             help_text="Used when no picture is uploaded.")


class NavLinkForm(DashboardModelForm):
    class Meta:
        model = NavLink
        fields = ["location", "label", "url", "open_in_new_tab", "sort_order", "is_active"]

    def clean_url(self):
        url = self.cleaned_data["url"].strip()
        validate_menu_url(url)
        return url


class MegaMenuForm(DashboardModelForm):
    class Meta:
        model = MegaMenu
        fields = ["name", "nav_link", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["nav_link"].label_from_instance = lambda link: link.label
        self.fields["nav_link"].empty_label = "— not shown —"


class MegaMenuColumnForm(DashboardModelForm):
    # Which fields belong to which type of column (the others are hidden by js/dashboard-megamenu.js)
    SHOW_FOR = {"pictures_per_row": "images", "picture_size": "images", "show_line": "links images",
                "heading": "links images", "promo_text": "promo", "promo_highlight": "promo", "image": "promo",
                "library_image": "promo", "image_position": "promo"}

    class Meta:
        model = MegaMenuColumn
        fields = ["kind", "heading", "width", "pictures_per_row", "picture_size", "promo_text", "promo_highlight",
                  "image", "library_image", "image_position", "button_label", "button_url", "button_new_tab",
                  "show_line", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["library_image"] = picture_field(self.instance.library_image)
        mark(self)


class MegaMenuItemForm(DashboardModelForm):
    SHOW_FOR = {**dict.fromkeys(["category", "tag", "shape", "gemstone", "colour", "diamond_type", "style", "label",
                                 "page_title", "description", "slug"], "products"),
                "page": "page", "built_in_page": "page", "custom_url": "url"}

    class Meta:
        model = MegaMenuItem
        fields = ["title", "column", "destination", "category", "shape", "gemstone", "colour", "diamond_type", "style",
                  "tag", "label", "page_title", "slug", "description", "page", "built_in_page", "custom_url",
                  "open_in_new_tab", "image", "library_image", "icon", "icon_image", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        menu = self.instance.column.menu
        self.fields["column"].queryset = MegaMenuColumn.objects.filter(menu=menu).exclude(kind="promo")
        self.fields["library_image"] = picture_field(self.instance.library_image)
        self.fields["slug"].help_text = MegaMenuItem._meta.get_field("slug").help_text
        for field, param in MegaMenuItem.FILTER_FIELDS.items():
            self.fields[field].empty_label = "— any —"
            if field != "tag":
                self.fields[field].queryset = GROUPS[param].values().select_related("attribute")
                self.fields[field].label_from_instance = lambda value: value.value
        self.fields["category"].empty_label = "— all jewellery —"
        mark(self)


def mark(form):
    for name, kinds in form.SHOW_FOR.items():
        form.fields[name].widget.attrs["data-show-for"] = kinds
