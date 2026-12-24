"""CSS typed in the “Advanced” panel of a section, limited to that section.

Every selector gets the section in front of it, and anything that could reach outside (other at-rules, addresses of other
websites, HTML, escapes) is refused, so a mistake here can't touch the rest of the website or the dashboard."""
import re

GROUPS = re.compile(r"^@(media|supports|container)\b[^{};]*$", re.IGNORECASE)
KEYFRAMES = re.compile(r"^@(-webkit-)?keyframes\s+[A-Za-z][\w-]*$", re.IGNORECASE)
FORBIDDEN = re.compile(r"<|\\|expression\s*\(|javascript:|behavio[u]?r\s*:|-moz-binding|@import|@charset|@namespace|@font-face|image-set\s*\(", re.IGNORECASE)
URL = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.IGNORECASE | re.DOTALL)


class CssError(ValueError):
    pass


def _blocks(css):
    """[(prelude, body)] of one level. Quotes are respected, so a brace in a text doesn't count."""
    out, depth, quote, start, prelude = [], 0, "", 0, ""
    for i, c in enumerate(css):
        if quote:
            if c == quote:
                quote = ""
            elif c == "\n":
                raise CssError("A quotation mark is not closed.")
        elif c in "\"'":
            quote = c
        elif c == "{":
            if depth == 0:
                prelude, start = css[start:i].strip(), i + 1
            depth += 1
        elif c == "}":
            depth -= 1
            if depth < 0:
                raise CssError("There is a } too many.")
            if depth == 0:
                out.append((prelude, css[start:i]))
                start = i + 1
    if quote or depth:
        raise CssError("A quotation mark is not closed." if quote else "There is a } missing.")
    if css[start:].strip():
        raise CssError("Text after the last }: every rule needs { and }.")
    return out


def _split_selectors(text):
    parts, depth, current, quote = [], 0, "", ""
    for c in text:
        if quote:
            quote = "" if c == quote else quote
        elif c in "\"'":
            quote = c
        elif c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif c == "," and depth == 0:
            parts.append(current)
            current = ""
            continue
        current += c
    if depth:
        raise CssError(f"The brackets of “{text.strip()[:60]}” don't match.")
    return [p.strip() for p in [*parts, current]]


def _rules(css, root):
    out = []
    for prelude, body in _blocks(css):
        if prelude.startswith("@"):
            if GROUPS.match(prelude):
                out.append(f"{prelude}{{{_rules(body, root)}}}")
            elif KEYFRAMES.match(prelude):
                for _, inner in _blocks(body):
                    if "{" in inner:
                        raise CssError("This @keyframes is not correct.")
                out.append(f"{prelude}{{{body}}}")
            else:
                raise CssError(f"“{prelude.split()[0][:20]}” can't be used here. Allowed: @media, @supports, @container and @keyframes.")
            continue
        if ";" in prelude or not prelude:
            raise CssError("A rule has no selector, e.g. h1 { … }.")
        if "{" in body or "@" in body:
            raise CssError("Rules inside other rules can't be used here.")
        selectors = []
        for selector in _split_selectors(prelude):
            if not selector:
                raise CssError("There is an empty selector (a comma too many).")
            if re.match(r"^(&|:scope)", selector):
                selector = re.sub(r"^(&|:scope)", "", selector)
                if re.match(r"^\s*[+~]", selector):
                    raise CssError("A selector can't leave the section.")
                selectors.append(root + selector)
            else:
                if re.match(r"^[+~]", selector) or "&" in selector:
                    raise CssError("A selector can't leave the section.")
                selectors.append(f"{root} {selector}")
        out.append(f"{','.join(selectors)}{{{body.strip()}}}")
    return "".join(out)


def scoped(css, root):
    """The CSS with every rule limited to `root`. Raises CssError with an explanation when it can't be used."""
    css = re.sub(r"/\*.*?\*/", " ", css or "", flags=re.DOTALL)
    if "/*" in css:
        raise CssError("A comment is not closed: add */.")
    if not css.strip():
        return ""
    if found := FORBIDDEN.search(css):
        raise CssError(f"“{found.group(0).strip()}” can't be used here.")
    for _, address in URL.findall(css):
        if not re.match(r"^/(?!/)[^\s\"'()]*$", address.strip()):
            raise CssError("url(…) may only use files of this website, starting with /.")
    if css.lower().count("url(") != len(URL.findall(css)):
        raise CssError("A url(…) is not closed.")
    return _rules(css, root)
