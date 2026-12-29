"""The CSS of the homepage design: every control of schema.STYLE becomes a rule here, limited to its own section.

Computers, tablets and phones have separate designs on this website, so a value for one of them applies to that one only;
what isn't set keeps the original design. !important, because the original stylesheets must lose from a choice made in the
dashboard, whatever their selector."""
from django.core.files.storage import default_storage

from .custom_css import CssError, scoped
from .schema import FONTS, KINDS, STYLE, collections, elements_of

DEVICES = {"d": "(min-width:1001px)", "t": "(min-width:601px) and (max-width:1000px)", "m": "(max-width:600px)"}
SHADOW = {"none": "none", "soft": "0 2px 10px rgba(29,43,74,.08)", "medium": "0 8px 26px rgba(29,43,74,.14)",
          "strong": "0 16px 46px rgba(29,43,74,.24)"}
RESPONSIVE = {kind: {c["name"] for c in controls if c["dev"]} for kind, controls in STYLE.items()}
SIDES = {"left": "0 auto 0 0", "center": "0 auto", "right": "0 0 0 auto"}


def root_of(section):
    return f".hs-{section.pk}:not(#_)"  # :not(#_) matches everything, with the weight of an id


class Sheet:
    def __init__(self):
        self.rules = {None: [], "wide": [], "d": [], "t": [], "m": []}

    def add(self, device, selector, *declarations):
        body = ";".join(f"{d}!important" for d in declarations if d)
        if body:
            self.rules[device].append(f"{selector}{{{body}}}")

    def css(self):
        out = "".join(self.rules[None])
        for device, query in {"wide": "(min-width:768px)", **DEVICES}.items():
            if self.rules[device]:
                out += f"@media {query}{{{''.join(self.rules[device])}}}"
        return out


def under(root, selector):
    if not selector:
        return root
    return ",".join(f"{root} {part.strip()}" if part.strip() else root for part in selector.split(","))


def num(value):
    return f"{value:g}"


def rgba(colour, percent):
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{num(percent / 100)})"


def css_url(name):
    """url('…') of a stored picture."""
    return "url('{}')".format(default_storage.url(name).replace("\\", "%5C").replace("'", "%27").replace("\n", ""))


def _background(values, colour=None):
    """Colour, gradient and picture. The parts are written one by one, so what isn't set keeps the original design."""
    colour = values.get("bg") or colour
    out = [f"background-color:{colour}" if colour else ""]
    layers = [css_url(values["bg_image"])] if values.get("bg_image") else []
    if values.get("bg2"):
        direction, first = values.get("bg_direction", "to bottom"), colour or "transparent"
        layers.append(f"radial-gradient(circle,{first},{values['bg2']})" if direction == "circle" else f"linear-gradient({direction},{first},{values['bg2']})")
    if layers:
        out += [f"background-image:{','.join(layers)}", f"background-size:{values.get('bg_size', 'cover')}",
                f"background-position:{values.get('bg_position', 'center')}", f"background-repeat:{values.get('bg_repeat', 'no-repeat')}"]
    elif colour:
        out.append("background-image:none")
    return out


SPACE = {"mt": "margin-top", "mr": "margin-right", "mb": "margin-bottom", "ml": "margin-left",
         "pt": "padding-top", "pr": "padding-right", "pb": "padding-bottom", "pl": "padding-left"}


def _align_text(value, inline=False):
    side = {"left": "flex-start", "center": "center", "right": "flex-end"}[value]
    return [f"text-align:{value}", f"justify-content:{side}", "align-self:stretch", "justify-self:stretch", "display:block" if inline else "",
            "margin-left:0", "margin-right:0", "padding-left:var(--hs-inset,0px)", "padding-right:var(--hs-inset,0px)",
            "width:auto", "max-width:none"]


def _align_button(value):
    if value == "full":
        return ["display:flex", "width:100%", "align-items:center", "justify-content:center", "align-self:stretch", "margin-left:0", "margin-right:0"]
    side = {"left": "start", "center": "center", "right": "end"}[value]
    top_right_bottom_left = SIDES[value].split()
    left = "auto" if value in ("center", "right") else "0"
    right = "auto" if value in ("center", "left") and len(top_right_bottom_left) else "0"
    return ["display:flex", "width:fit-content", "align-items:center", "justify-content:center", f"align-self:{side}", f"justify-self:{side}",
            f"margin-left:{left}", f"margin-right:{right}"]


def _border(values, sheet, selector):
    if values.get("border") is not None or values.get("border_colour"):
        width = values.get("border", 1)
        sheet.add(None, selector, f"border-width:{width}px", "border-style:solid" if width else "border-style:none",
                  f"border-color:{values['border_colour']}" if values.get("border_colour") else "")
    if values.get("radius") is not None:
        sheet.add(None, selector, f"border-radius:{values['radius']}px")


def _lines(values, sheet, selector):
    colour = values.get("line_colour")
    for side in ("top", "bottom"):
        width = values.get(f"line_{side}")
        if width is not None or colour:
            sheet.add(None, selector, f"border-{side}-color:{colour}" if colour else "",
                      f"border-{side}-width:{width}px" if width is not None else "", ("border-%s-style:%s" % (side, "solid" if width else "none")) if width is not None else "")


def _inside(selector, *tags):
    return ",".join(f"{part} {tag}" for part in selector.split(",") for tag in tags)


def _hover(sheet, selector, *declarations):
    hovered = ",".join(f"{part}:hover" for part in selector.split(","))
    sheet.add(None, hovered, *declarations)


def element_css(sheet, element, values, root):
    """Rules of one element. `values`: {control: value} or, for responsive controls, {control: {"d": …, "t": …, "m": …}}."""
    selector = under(root, element.selector)

    def each(name):
        value = values.get(name)
        if isinstance(value, dict):
            yield from ((device, value[device]) for device in DEVICES if value.get(device) not in (None, ""))

    kind = {"button_in_row": "button", "backdrop": "picture", "line": "text", "link": "text", "menu_link": "text"}.get(element.style, element.style)
    if kind == "text":
        # a link of the bottom row is the list entry itself; the first one has a link inside it, with its own text style
        words = f"{selector},{selector}>a" if element.style == "link" and not element.selector else selector
        sheet.add(None, words,
                  f"font-family:{FONTS[values['font']][1]}" if values.get("font") else "",
                  f"font-weight:{values['weight']}" if values.get("weight") else "",
                  f"color:{values['colour']}" if values.get("colour") else "",
                  f"line-height:{num(values['line'])}" if values.get("line") is not None else "",
                  f"letter-spacing:{num(values['letter'])}px" if values.get("letter") is not None else "",
                  f"text-transform:{values['case']}" if values.get("case") else "",
                  f"font-style:{values['italic']}" if values.get("italic") else "",
                  "height:auto" if values.get("line") is not None else "", f"background:{values['bg']}" if values.get("bg") else "")
        _border(values, sheet, selector)
        for device, value in each("size"):
            sheet.add(device, words, f"font-size:{value}px", "" if values.get("line") is not None else "line-height:1.25", "height:auto")
        for device, value in each("align"):
            sheet.add(device, selector, *_align_text(value, element.inline))
        for device, value in each("gap_after"):
            sheet.add(device, selector, f"margin-bottom:{value}px", "padding-bottom:0", "display:block" if element.inline else "")
        if values.get("current_colour"):
            sheet.add(None, ",".join(f"{part}.current" for part in words.split(",")), f"color:{values['current_colour']}")
        if values.get("hover_colour"):
            _hover(sheet, words, f"color:{values['hover_colour']}")
    elif kind in ("tool", "glyph"):  # an icon of the header or footer: a font icon or a drawing, and its text
        parts = ("i", "p", "svg")  # not the number on it: that is an element of its own
        everything = f"{selector},{_inside(selector, *parts)}"
        if values.get("colour"):
            sheet.add(None, everything, f"color:{values['colour']}")
        if values.get("hover_colour"):
            hovered = ",".join(f"{part}:hover" for part in selector.split(","))
            sheet.add(None, f"{hovered},{_inside(hovered, *parts)}", f"color:{values['hover_colour']}")
        for device, value in each("size"):
            sheet.add(device, f"{selector},{_inside(selector, 'i')}" if kind == "glyph" else _inside(selector, "i"), f"font-size:{value}px")
            sheet.add(device, _inside(selector, "svg"), f"width:{value}px", f"height:{value}px")
            sheet.add(device, _inside(selector, ".menu-line"), f"width:{value}px")
        if kind == "glyph":
            sheet.add(None, selector, f"background:{values['bg']}" if values.get("bg") else "", f"border-radius:{values['radius']}px" if values.get("radius") is not None else "")
        label = _inside(selector, "p")
        sheet.add(None, label, f"font-family:{FONTS[values['font']][1]}" if values.get("font") else "", f"font-weight:{values['weight']}" if values.get("weight") else "",
                  f"text-transform:{values['case']}" if values.get("case") else "")
        for device, value in each("label_size"):
            sheet.add(device, label, f"font-size:{value}px")
        for device, value in each("gap"):
            sheet.add(device, f"{selector},{_inside(selector, 'div')}", f"gap:{value}px")
    elif kind in ("bar", "menu_bar"):  # a row of the header or footer; never "overflow", which would cut the menus off
        if values.get("bg") or values.get("bg2") or values.get("bg_image"):
            sheet.add(None, selector, *_background(values))
        _lines(values, sheet, selector)
        sheet.add(None, selector, f"box-shadow:{SHADOW[values['shadow']]}" if values.get("shadow") else "")
        for device, value in each("height"):
            sheet.add(device, selector, f"height:{value}px", "min-height:0", "box-sizing:border-box")
        for device, value in each("width"):
            sheet.add(device, selector, f"width:{value}%", "margin-left:auto", "margin-right:auto")
        for device, value in each("arrange"):
            sheet.add(device, selector, f"justify-content:{value}")
        if values.get("row_height") is not None:
            sheet.rules["wide"].append(f":root{{--nav-row:{values['row_height']}px}}")
    elif kind == "picture":
        fit = values.get("fit")
        focus = values.get("focus")
        if element.background:
            sheet.add(None, selector, f"background-size:{'100% 100%' if fit == 'fill' else fit}" if fit else "", "background-repeat:no-repeat" if fit else "",
                      f"background-position:{focus[0]}% {focus[1]}%" if focus else "")
        else:
            if not fit and (focus or values.get("height")):
                fit = "cover"
            sheet.add(None, selector, f"object-fit:{fit}" if fit else "", f"object-position:{focus[0]}% {focus[1]}%" if focus else "")
        _border(values, sheet, selector)
        sheet.add(None, selector, f"background-color:{values['bg']}" if values.get("bg") else "",
                  f"box-shadow:{SHADOW[values['shadow']]}" if values.get("shadow") else "",
                  f"opacity:{num(values['opacity'] / 100)}" if values.get("opacity") is not None else "", "box-sizing:border-box")
        for device, value in each("width"):
            sheet.add(device, selector, f"width:{value}%", "max-width:none", "min-width:0", "flex:none")
        for device, value in each("aspect"):
            sheet.add(device, selector, f"aspect-ratio:{value}", "height:auto", "min-height:0", "max-height:none", "" if fit else "object-fit:cover")
        for device, value in each("height"):
            sheet.add(device, selector, f"height:{value}px", "min-height:0", "max-height:none", "aspect-ratio:auto")
        for device, value in each("align"):
            left, right = {"left": ("0", "auto"), "center": ("auto", "auto"), "right": ("auto", "0")}[value]
            sheet.add(device, selector, "display:block", f"margin-left:{left}", f"margin-right:{right}",
                      f"align-self:{ {'left': 'flex-start', 'center': 'center', 'right': 'flex-end'}[value]}")
        hover = values.get("hover")
        if hover and hover != "none":
            sheet.add(None, selector, "transition:scale .4s ease,opacity .3s ease,filter .3s ease")
            _hover(sheet, selector, {"zoom": "scale:1.05", "fade": "opacity:.75", "bright": "filter:brightness(1.12)"}[hover])
        elif hover == "none":
            _hover(sheet, selector, "scale:none", "filter:none")
    elif kind == "icon":
        sheet.add(None, selector, f"color:{values['colour']}" if values.get("colour") else "", f"background:{values['bg']}" if values.get("bg") else "",
                  f"border-radius:{values['radius']}px" if values.get("radius") is not None else "")
        for device, value in each("pad"):
            sheet.add(device, selector, f"padding:{value}px", "box-sizing:content-box")
        for device, value in each("size"):
            sheet.add(device, selector, f"width:{value}px", f"height:{value}px", f"font-size:{value}px", f"line-height:{value}px")
    elif kind == "badge":
        sheet.add(None, selector, f"background:{values['bg']}" if values.get("bg") else "", f"color:{values['colour']}" if values.get("colour") else "",
                  f"font-weight:{values['weight']}" if values.get("weight") else "", f"text-transform:{values['case']}" if values.get("case") else "")
        _border(values, sheet, selector)
        for device, value in each("size"):
            sheet.add(device, selector, f"font-size:{value}px", "line-height:1.3", "height:auto", "width:auto")
    elif kind == "row":
        for device, value in each("align"):
            side = {"left": "flex-start", "center": "center", "right": "flex-end", "full": "stretch"}[value]
            sheet.add(device, selector, "display:flex", "flex-wrap:wrap", "gap:12px", f"justify-content:{side}", "text-align:left", "width:100%")
            sheet.add(device, f"{selector}>*", "flex:1 1 100%" if value == "full" else "flex:none", "width:100%" if value == "full" else "")
        for device, value in each("gap"):
            sheet.add(device, selector, "display:flex", "flex-wrap:wrap", f"gap:{value}px")
    elif kind == "button":
        words = f"{selector},{selector}>div" if element.selector.endswith(".book") else selector  # its two texts have styles of their own
        sheet.add(None, words, f"color:{values['colour']}" if values.get("colour") else "",
                  f"font-family:{FONTS[values['font']][1]}" if values.get("font") else "", f"font-weight:{values['weight']}" if values.get("weight") else "",
                  f"text-transform:{values['case']}" if values.get("case") else "", f"letter-spacing:{num(values['letter'])}px" if values.get("letter") is not None else "")
        sheet.add(None, selector, f"background:{values['bg']}" if values.get("bg") else "",
                  f"box-shadow:{SHADOW[values['shadow']]}" if values.get("shadow") else "",
                  "transition:background-color .2s ease,color .2s ease,translate .2s ease,scale .2s ease,box-shadow .2s ease")
        _border(values, sheet, selector)
        if values.get("hover_colour"):
            sheet.add(None, ",".join(part.replace(selector, f"{selector}:hover") for part in words.split(",")), f"color:{values['hover_colour']}")
        _hover(sheet, selector, f"background:{values['hover_bg']}" if values.get("hover_bg") else "",
               f"border-color:{values['hover_border']}" if values.get("hover_border") else "",
               {"lift": "translate:0 -3px", "grow": "scale:1.04", "shine": f"box-shadow:{SHADOW['medium']}"}.get(values.get("hover"), ""))
        for device, value in each("size"):
            sheet.add(device, words, f"font-size:{value}px", "line-height:1.3")
        for device, value in each("pad_y"):
            sheet.add(device, selector, f"padding-top:{value}px", f"padding-bottom:{value}px", "height:auto", "min-height:0")
        for device, value in each("pad_x"):
            sheet.add(device, selector, f"padding-left:{value}px", f"padding-right:{value}px", "width:auto", "min-width:0")
        for device, value in each("align"):
            if element.group:
                side = {"left": "flex-start", "center": "center", "right": "flex-end", "full": "stretch"}[value]
                sheet.add(device, under(root, element.group), "display:flex", "flex-wrap:wrap", "gap:0 12px", f"justify-content:{side}", "text-align:left")
                sheet.add(device, selector, "flex:1 1 100%" if value == "full" else "flex:none", "width:100%" if value == "full" else "")
            else:
                sheet.add(device, selector, *_align_button(value))
        for device, value in each("width"):  # after the position, which would undo it
            sheet.add(device, selector, f"width:{value}px", "flex:0 1 auto", "max-width:100%", "min-width:0", "box-sizing:border-box", "padding-left:8px" if not values.get("pad_x") else "",
                      "padding-right:8px" if not values.get("pad_x") else "")
        for device, value in each("height"):
            sheet.add(device, selector, f"height:{value}px", "min-height:0", "box-sizing:border-box", "padding-top:0", "padding-bottom:0")
    elif kind == "card":
        for device, value in each("align"):
            sheet.add(device, selector, f"text-align:{value}")
        if values.get("bg") or values.get("bg2") or values.get("bg_image"):
            sheet.add(None, selector, *_background(values))
        sheet.add(None, selector,
                  f"box-shadow:{SHADOW[values['shadow']]}" if values.get("shadow") else "",
                  f"opacity:{num(values['opacity'] / 100)}" if values.get("opacity") is not None else "",
                  "overflow:hidden" if values.get("radius") else "")
        _border(values, sheet, selector)
        for device, value in each("pad"):
            sheet.add(device, selector, f"padding:{value}px", "box-sizing:border-box")
        for device, value in each("width"):
            sheet.add(device, selector, f"width:{value}%", "max-width:none", "min-width:0", "flex:none", "box-sizing:border-box")
        for device, value in each("height"):
            sheet.add(device, selector, f"height:{value}px", "min-height:0", "box-sizing:border-box")
        for device, value in each("min_height"):
            sheet.add(device, selector, f"min-height:{value}px", "box-sizing:border-box")
        hover = values.get("hover")
        if hover in ("lift", "shadow"):
            sheet.add(None, selector, "transition:translate .25s ease,box-shadow .25s ease")
            _hover(sheet, selector, "translate:0 -6px" if hover == "lift" else "", f"box-shadow:{SHADOW['medium']}")
        elif hover == "none":
            _hover(sheet, selector, "translate:none", "transform:none")
    elif kind in ("grid", "strip"):
        for device, value in each("columns"):
            if element.selector == ".GRID":  # the ring styles are written in rows of four: make them one grid
                sheet.add(device, f"{root} .ring-grid", "display:contents")
                sheet.add(device, selector, "gap:20px")
            sheet.add(device, selector, "display:grid", f"grid-template-columns:repeat({value},minmax(0,1fr))", "align-items:stretch")
        for name, rule in (("gap", "gap"), ("row_gap", "row-gap")):
            for device, value in each(name):
                sheet.add(device, selector, f"{rule}:{value}px")
                if element.selector == ".GRID" and not (values.get("columns") or {}).get(device):
                    sheet.add(device, f"{root} .ring-grid", f"{rule}:{value}px")
                    sheet.add(device, selector, "display:flex", "flex-direction:column", "justify-content:flex-start")
    elif kind == "overlay" and values.get("overlay"):
        sheet.add(None, selector, "position:relative")
        sheet.add(None, f"{selector}::after", "content:''", "position:absolute", "inset:0",
                  f"background:{rgba(values['overlay'], values.get('overlay_opacity', 40))}", "pointer-events:none")
    elif kind == "columns":
        for device, value in each("layout"):
            if value.startswith("column"):
                sheet.add(device, selector, "display:flex", f"flex-direction:{value}", "height:auto")
                sheet.add(device, f"{selector}>*", "width:100%", "max-width:none", "flex:none", "height:auto", "margin-top:0", "margin-bottom:0", "box-sizing:border-box")
                sheet.add(device, f"{selector}>.hero-image", "height:auto", "min-height:420px" if device == "d" else "min-height:300px")
            else:
                sheet.add(device, selector, "display:flex", f"flex-direction:{'row-reverse' if value == 'reverse' else 'row'}")
                if device != "d":
                    sheet.add(device, f"{selector}>*", "flex:1 1 0", "width:auto", "min-width:0", "max-width:none", "box-sizing:border-box")
                    sheet.add(device, f"{selector}>.hero-image", "align-self:stretch", "height:auto")
                elif element.display == "grid":
                    sheet.add(device, f"{selector}>*", "flex:1 1 0", "min-width:0")
        for device, value in each("gap"):
            sheet.add(device, selector, f"gap:{value}px")
        for device, value in each("valign"):
            sheet.add(device, selector, f"align-items:{value}")
            sheet.add(device, f"{selector}>*", "margin-top:0", "margin-bottom:0")
    # For every kind, last: these win over what the positions above set.
    for name, rule in SPACE.items():
        for device, value in each(name):
            sheet.add(device, selector, f"{rule}:{value}px", "box-sizing:border-box" if name[0] == "p" else "", "display:block" if element.inline else "")
    for device in DEVICES:
        if values.get(f"hide_{device}"):
            sheet.add(device, selector, "display:none")


def part_css(sheet, section, kind, values, root):
    """The header or the footer as a whole."""
    k = KINDS[kind]
    own = {**values, "bg": section.background_colour, "bg_image": section.background_image.name if section.background_image else ""}
    if own["bg"] or own["bg_image"] or own.get("bg2"):
        if k.clear:
            sheet.add(None, under(root, k.clear), "background-color:transparent")
        sheet.add(None, root, *_background(own))
    if section.text_colour:
        texts = [f":where({part})" for e in elements_of(kind) if e.style in ("text", "line", "link", "menu_link", "tool")
                 for part in under(root, e.selector).split(",") for part in ([part, *_inside(part, "i", "p", "svg").split(",")] if e.style == "tool" else [part])]
        texts += [f":where({root} .footer-legal li)", f":where({root} .search > i)"]
        sheet.add(None, ",".join(f"{part}:not(#_)" for part in texts), f"color:{section.text_colour}")  # weaker than any colour of their own
    _lines(values, sheet, root)
    sheet.add(None, root, f"box-shadow:{SHADOW[values['shadow']]}" if values.get("shadow") else "")
    for device in DEVICES:
        for side in ("top", "right", "bottom", "left"):
            value = (values.get(f"pad_{side}") or {}).get(device)
            if value is not None:
                sheet.add(device, root, f"padding-{side}:{value}px", "box-sizing:border-box")
        if values.get(f"hide_{device}"):
            sheet.add(device, root, "display:none")
    if kind == "site_header":  # what is placed by the height of the bar on tablets and phones (sticky-nav.css, responsive.css)
        for device, height in ((section.design or {}).get("bar", {}).get("height") or {}).items():
            if device in "tm":
                sheet.rules[device].append(f":root{{--bar-height:{height}px}}")


def section_css(sheet, section, kind, values, root):
    k = KINDS[kind]
    has_background = section.background_colour or section.background_image or values.get("bg2")
    if values.get("overlay") and values.get("overlay_opacity") != 0:
        sheet.add(None, root, "position:relative", "isolation:isolate")
        sheet.add(None, f"{root}::before", "content:''", "position:absolute", "inset:0", "z-index:-1",
                  f"background:{rgba(values['overlay'], values.get('overlay_opacity', 40))}")
    if has_background or (values.get("content_width") and k.clear):
        if k.clear:
            sheet.add(None, under(root, k.clear), "background-color:transparent")
        if not has_background:
            sheet.add(None, root, f"background-color:{k.base}")
    if section.text_colour:
        for element in elements_of(kind):
            if element.style == "text":
                sheet.add(None, under(root, element.selector), f"color:{section.text_colour}")
    if values.get("bg2") and not section.background_image:
        sheet.add(None, root, *_background(values, section.background_colour))
    if section.background_image:
        sheet.add(None, root, *(f"background-{name}:{values['bg_' + name]}" for name in ("position", "size", "repeat") if values.get("bg_" + name)))
    if values.get("section_width"):
        sheet.add(None, root, f"max-width:{values['section_width']}px", "margin-left:auto", "margin-right:auto")
    if values.get("content_width"):
        sheet.add(None, f"{root}>*:not(style)", f"max-width:{values['content_width']}px", "margin-left:auto", "margin-right:auto", "box-sizing:border-box")
    _border(values, sheet, root)
    sheet.add(None, root, f"box-shadow:{SHADOW[values['shadow']]}" if values.get("shadow") else "",
              f"opacity:{num(values['opacity'] / 100)}" if values.get("opacity") is not None else "", "overflow:hidden" if values.get("radius") else "")
    inside = {"pad_top": (k.top, "padding-top"), "pad_bottom": (k.bottom, "padding-bottom"),
              "pad_left": (k.sides, "padding-left"), "pad_right": (k.sides, "padding-right")}
    for device in DEVICES:
        def get(name):
            value = values.get(name)
            return value.get(device) if isinstance(value, dict) else None
        for name, (box, rule) in inside.items():
            if get(name) is not None:
                sheet.add(device, under(root, box), f"{rule}:{get(name)}px", "box-sizing:border-box")
        for name, rule in (("margin_top", "margin-top"), ("margin_bottom", "margin-bottom")):
            if get(name) is not None:
                sheet.add(device, root, f"{rule}:{get(name)}px", "display:flow-root")
        if get("height") is not None:
            sheet.add(device, under(root, k.main), f"height:{get('height')}px", "min-height:0", "box-sizing:border-box")
            if kind in ("hero", "custom_hero"):
                sheet.add(device, under(root, ".hero-image"), "height:100%" if device == "d" else "")
        if get("min_height") is not None:
            sheet.add(device, under(root, k.main), f"min-height:{get('min_height')}px", "box-sizing:border-box")
        if get("max_height") is not None:
            sheet.add(device, root, f"max-height:{get('max_height')}px", "overflow:hidden")
        if get("align"):
            for element in elements_of(kind):
                if element.style == "text":
                    sheet.add(device, under(root, element.selector), *_align_text(get("align"), element.inline))
                elif element.style in ("button", "row"):
                    element_css(sheet, element, {"align": {device: get("align")}}, root)
        if values.get(f"hide_{device}"):
            sheet.add(device, root, "display:none")


def _align_content(sheet, value, elements, root):
    """The alignment of a box: every element in it follows, unless it has one of its own (written later, so it wins)."""
    for element in elements:
        if element.style in ("text", "button", "picture", "row"):
            element_css(sheet, element, {"align": value}, root)


def css_of_section(section, items=(), blocks=(), **lists):
    """All CSS of one section. `items`: its cards etc., `blocks`: the elements added to it, each with .design and .item_key.
    `lists`: the lists of the header or footer, by name."""
    kind, design, root = section.kind, section.design or {}, root_of(section)
    sheet = Sheet()
    (part_css if section.is_part else section_css)(sheet, section, kind, design.get("section", {}), root)
    every = elements_of(kind)
    for box, inside in (("content", [e for e in every if not e.key.startswith("items_") and e.selector.startswith(".hero-content")]),
                        ("items_card", [e for e in every if e.key.startswith("items_")])):
        if value := design.get(box, {}).get("align"):
            _align_content(sheet, value, inside, root)
    for element in every:
        if design.get(element.key):
            element_css(sheet, element, design[element.key], root)
    specs = collections(kind)
    for name, rows in {"items": items, "blocks": blocks, **lists}.items():
        for item in rows:
            own = getattr(item, "design", None) or {}
            if name in specs and own:
                # The key is part of the selector, so these rules reach this one item and nothing else.
                card = f"{root} {specs[name].card}[data-item=\"{item.item_key}\"]"
                if value := own.get("card", {}).get("align"):
                    _align_content(sheet, value, specs[name].elements, card)
                for element in specs[name].elements:
                    if own.get(element.key):
                        element_css(sheet, element, own[element.key], card)
    css = sheet.css()
    if (section.extras or {}).get("css"):
        try:
            css += scoped(section.extras["css"], root)
        except CssError:
            pass  # checked when it was saved
    return css


def css_of_homepage(design):
    sheet = Sheet()
    for element in KINDS["global"].elements:
        if (design or {}).get(element.key):
            element_css(sheet, element, design[element.key], ".page-home .home-section")
    return sheet.css()


__all__ = ["css_of_section", "css_of_homepage", "root_of"]
