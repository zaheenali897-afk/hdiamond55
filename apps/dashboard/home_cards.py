"""The product cards of a homepage section, as edited in Dashboard › Homepage management.

The form sends the complete list in its new order, so a change can be previewed first and nothing is public until
the section is saved:
    card=<key>          every card in order; key = card id, or "new-<product id>" for a product just added
    card_active=<key>   cards that are switched on
    card_remove=<id>    cards to remove (the product itself is never touched)
"""
from apps.products.models import Product
from apps.website.models import HomeProductCard

CARD_LIMIT = 48


def saved_cards(section):
    return list(section.cards().select_related("product").prefetch_related("product__images"))


def posted_cards(section, post):
    """(cards in their new order — not saved, ids to remove, products skipped because they are already there)."""
    saved = {str(c.pk): c for c in saved_cards(section)}
    remove = {key for key in post.getlist("card_remove") if key in saved}
    keys = [k for k in dict.fromkeys(post.getlist("card")) if k not in remove]
    keys += [k for k in saved if k not in keys and k not in remove]  # a card the page didn't know about is kept
    new_ids = {k[4:] for k in keys if k.startswith("new-") and k[4:].isdigit()}
    products = {str(p.pk): p for p in Product.objects.filter(pk__in=new_ids).prefetch_related("images")}
    active = set(post.getlist("card_active"))
    cards, skipped = [], []
    used = {saved[k].product_id for k in keys if k in saved}
    for key in keys:
        if key in saved:
            card = saved[key]
        elif key.startswith("new-") and key[4:] in products:
            product = products[key[4:]]
            if product.pk in used:  # one product, one card
                skipped.append(product)
                continue
            used.add(product.pk)
            card = HomeProductCard(product=product, **(
                {"section": section.kind} if section.kind in section.PRODUCT_ROWS else {"home_section": section}))
        else:
            continue
        card.sort_order = len(cards)
        card.is_active = key in active
        cards.append(card)
    return cards[:CARD_LIMIT], [int(k) for k in remove], skipped


def save_cards(section, cards, remove):
    if remove:
        section.cards().filter(pk__in=remove).delete()
    for card in cards:
        if card.pk:
            HomeProductCard.objects.filter(pk=card.pk).update(sort_order=card.sort_order, is_active=card.is_active)
        else:
            if section.kind not in section.PRODUCT_ROWS:
                card.home_section = section
            card.save()


def card_rows(cards):
    """For the template: key, product and whether customers can see it."""
    return [{"key": str(c.pk) if c.pk else f"new-{c.product_id}", "card": c, "product": c.product} for c in cards]
