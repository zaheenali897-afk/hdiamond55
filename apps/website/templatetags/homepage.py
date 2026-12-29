"""{% load homepage %} — pictures, buttons and icons of the homepage sections (see apps/website/homepage/)."""
from django import template
from django.utils.html import escape, format_html, format_html_join
from django.utils.safestring import mark_safe

from apps.website.homepage.rendering import LARGE, Picture

from .original import BLANK

register = template.Library()
FIXED_HEIGHT = {"image-box", "image-box2", "shape-image", "feature-icon", "step-icon", "cs-icon", "cs-card-image"}  # by the stylesheets


def _picture(image, assets):
    if isinstance(image, Picture):
        return image
    return Picture(getattr(image, "name", image) or "", assets)


@register.simple_tag(takes_context=True)
def home_picture(context, image, css="", alt="", own_alt="", mobile="", dom_id="", sizes="(max-width: 1000px) 100vw, 50vw"):
    """<img> of a section: smaller copies for smaller screens and another picture on phones, when there are any."""
    assets = context["section"].assets
    picture, phone = _picture(image, assets), _picture(mobile, assets)
    attributes = [("src", picture.up_to(LARGE) if picture else BLANK)]
    if picture and picture.srcset:
        attributes += [("srcset", picture.srcset), ("sizes", sizes)]
    if dom_id:
        attributes.append(("id", dom_id))
    if css:
        attributes.append(("class", css))
    attributes.append(("alt", own_alt or alt))
    # Loaded only when it is almost in view, if its place is certain: otherwise the page would move while loading.
    known = picture.asset and picture.asset.width and picture.asset.height and not phone
    if known:
        attributes.append(("style", f"--ratio:{picture.asset.width} / {picture.asset.height}"))
    if known or css in FIXED_HEIGHT:
        attributes += [("loading", "lazy"), ("decoding", "async")]
    img = format_html("<img {}>", format_html_join(" ", '{}="{}"', attributes))
    if not phone:
        return img
    return format_html('<picture style="display:contents"><source media="(max-width: 600px)" srcset="{}">{}</picture>',
                       phone.srcset or phone.url, img)


@register.simple_tag(takes_context=True)
def hero_background(context, image):
    picture = _picture(image, context["section"].assets)
    return format_html(" style=\"background-image:url('{}')\"", picture.up_to(LARGE)) if picture else ""


@register.simple_tag
def home_icon(name, css=""):
    """A Font Awesome icon or one of the website's line icons."""
    if not name:
        return ""
    if name.startswith("line-"):
        return mark_safe(template.loader.render_to_string("frontend/_benefit_icon.html", {"icon": name}).strip())  # noqa: S308 — own template
    return format_html('<i class="{}"></i>', f"{name} {css}".strip())


@register.simple_tag
def site_icon(name, attributes=""):
    """An icon of the header or footer, always inside <i> (the original stylesheets size and place it by that)."""
    if not name:
        return ""
    attributes = mark_safe(f" {attributes}" if attributes else "")  # noqa: S308 — written in the template
    if name.startswith("line-"):
        return format_html('<i class="line-icon"{}>{}</i>', attributes, home_icon(name))
    return format_html('<i class="{}"{}></i>', name, attributes)


@register.simple_tag(takes_context=True)
def section_button(context, key, text, url, css="", icon="", link=False):
    """A button of a section, with its icon and “open in a new tab” choice. `icon` = the original design's icon."""
    if not text:
        return ""
    extras = context["section"].extras or {}
    return _button(text, url, css, extras.get(f"{key}_icon", icon), extras.get(f"{key}_new_tab"), link)


@register.simple_tag
def item_button(item, css="", default_url="/shop/"):
    if not item.button_text:
        return ""
    return _button(item.button_text, item.url or default_url, css, item.button_icon, item.new_tab, False)


def _button(text, url, css, icon, new_tab, link):
    content = format_html("{} {}", home_icon(icon), text) if icon else escape(text)
    css = format_html(' class="{}"', css) if css else ""
    if link:
        tab = mark_safe(' target="_blank" rel="noopener"') if new_tab else ""  # noqa: S308 — fixed text
        return format_html('<a{} href="{}"{}>{}</a>', css, url or "#", tab, content)
    return format_html('<button type="button"{} data-href="{}"{}>{}</button>', css, url, " data-new-tab" if new_tab else "", content)


@register.simple_tag
def opens(item):
    """Attributes of a card that opens a page as a whole."""
    get = item.get if isinstance(item, dict) else lambda name: getattr(item, name, "")
    if not get("url"):
        return ""
    return format_html(' data-href="{}"{} role="link" tabindex="0"', get("url"), " data-new-tab" if get("new_tab") else "")


class PartNode(template.Node):
    def __init__(self, name, nodelist):
        self.name, self.nodelist = name, nodelist

    def render(self, context):
        return self.nodelist.render(context)


class PartsNode(template.Node):
    child_nodelists = ("nodelist",)

    def __init__(self, order, nodelist):
        self.order, self.nodelist = order, nodelist

    def render(self, context):
        order = self.order.resolve(context, ignore_failures=True)
        if not order:
            return self.nodelist.render(context)
        places = [i for i, node in enumerate(self.nodelist) if isinstance(node, PartNode)]
        parts = sorted((self.nodelist[i] for i in places), key=lambda p: order.index(p.name) if p.name in order else len(order))
        nodes = list(self.nodelist)
        for i, part in zip(places, parts, strict=True):
            nodes[i] = part
        return mark_safe("".join(node.render_annotated(context) for node in nodes))


@register.tag
def parts(parser, token):
    """{% parts design.order %}{% part "title" %}…{% endpart %}…{% endparts %}: the parts in the order chosen in the editor."""
    _, order = token.split_contents()
    nodelist = parser.parse(("endparts",))
    parser.delete_first_token()
    return PartsNode(parser.compile_filter(order), nodelist)


@register.tag
def part(parser, token):
    _, name = token.split_contents()
    nodelist = parser.parse(("endpart",))
    parser.delete_first_token()
    return PartNode(name.strip("\"'"), nodelist)
