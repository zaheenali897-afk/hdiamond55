# V9 report: colour variations repaired, end to end

V9 is built on V8 (`hdiamond-v8.zip`). The V8 variation system (variable products, variation photos and galleries,
swatches, bag, checkout and stock locking) was already in place and mostly worked. V9 fixes the reasons it did not
work for you, and closes the gaps that were left. Design, URLs and existing data are unchanged.
No customers, orders, reviews or products were created.

## Root causes found
1. **No colour to build variations from.** `setup_site` only created the "Metal Colour" and "Ring Size"
   attributes when the site had *no attributes at all*. Migration 0012 creates "Diamond Shape" first, so these two
   were never made. Your database had only "Diamond Shape", so Rose Gold / White Gold variations were impossible.
   Your metal colours existed, but only in the old lookup table, which variations do not use.
2. **Variable product silently invisible.** "Valeria Oval Solitaire Engagement Ring" is a variable product with
   0 variations. The shop hides such products (correctly, as nothing is buyable), but the dashboard still said
   "updated" and left it published. Nothing explained why it never appeared.
3. **Main image missing on the product page.** When a product had gallery photos, its main image was left out of
   the product page.
4. **Wrong-colour fallback.** A colour or variation with no photos fell back to *every* gallery photo, including
   other colours' photos.
5. **Stock could be exceeded in the bag.** "Add to bag" checked only the quantity being added, not what was
   already in the bag, and changing the quantity in the bag was not checked at all. Checkout did refuse it, but
   only at the last step.
6. **Bag/order photos.** A variation with a gallery but no main photo showed the parent photo in the bag. Order
   lines kept no photo, so the dashboard order showed the product's current photo instead of the colour bought.

## What changed
| Area | Change |
|---|---|
| Data | New migration `products 0013` adds "Metal Colour" (swatches, from your metal colours, with their hex codes and swatch pictures) and "Ring Size" (dropdown, from your ring sizes), **only if missing**. Nothing is changed or deleted. `setup_site` uses the same rule. |
| Admin | Publishing a variable product with no enabled variation keeps it as a draft and shows an error saying why. The same applies to Bulk actions › Publish. Saving a published variable product whose variations are all unbuyable shows a warning. |
| Product page | Before a colour is chosen, and for colours without photos, the page shows the parent's own photos (featured photo, main image, untagged gallery photos), never another colour's. The main image is now shown. |
| Bag | Adding and changing quantities are checked on the server against stock, counting what is already in the bag (lines with a different stone share stock). The bag photo is the variation's photo, then its first gallery photo, then its colour photo. |
| Orders | New field `OrderItem.image` (migration `orders 0006`) keeps the photo of the option bought. The dashboard order page shows it. |

Already correct in V8 and kept: one bag line per variation, server-side prices, variation SKU / price / label
snapshots on order lines, row-locked stock reduction at checkout, made-to-order handling, stock returned on
cancel/refund, admin variation photo upload/reorder/"make primary"/delete.

## Files
- New: `apps/products/variation_attributes.py`, `apps/products/migrations/0013_add_missing_variation_attributes.py`,
  `apps/orders/migrations/0006_orderitem_image.py`, `apps/products/tests/test_variation_system_v9.py`, this report.
- Changed: `apps/cart/cart.py`, `apps/cart/views.py`, `apps/dashboard/views.py`, `apps/orders/models.py`,
  `apps/orders/services.py`, `apps/orders/tests.py` (one test updated: too much stock is now refused at
  "Add to bag", not at checkout), `apps/products/media.py`, `apps/products/views.py`,
  `apps/website/management/commands/setup_site.py`, `static/js/product-page.js`,
  `templates/dashboard/orders/detail.html`.

## Tests run (actual results)
- `python manage.py test`: **257 tests, OK** on SQLite (10 PostgreSQL-only skipped) and **OK on PostgreSQL 16**
  (12 SQLite-only skipped). 24 of these are new (`test_variation_system_v9.py`).
- Headless Chrome, desktop (1366 px) and phone (390 px), with a Rose / White Gold ring:
  - Rose Gold is preselected and shows its 3 photos.
  - Clicking White Gold shows its 2 photos, £1,500 struck through to £1,400, its SKU and "Only 1 left".
  - The arrow keys move between swatches.
  - Adding both colours gives two bag lines, each with its own photo and price.
  - Adding a second White Gold is refused with a message.
  - No JavaScript errors. The only 404 is `/favicon.ico`, which was already missing.

## Known limitations
- The product page keeps your existing photo **grid** (desktop) and swipe gallery (phone), with click-to-zoom.
  It was not changed into a "main image + thumbnails" layout, so that your page design stays the same.
- If every photo of a product is tagged with a colour and a colour has none, there are no parent photos to fall
  back on, so all photos are shown. The product editor already warns about colours without photos.
- Colour photos uploaded in the product gallery are matched to variations by name. "18K Rose Gold" in the gallery
  matches the "18K Rose Gold" swatch. A differently named value (e.g. "Rose Gold") needs its photos on the
  variation itself.

## Your database
- `db.sqlite3` and `.env` are **not in this ZIP** (they hold your admin login and secrets).
- Keep your current `db.sqlite3`, copy this code over it, and run `python manage.py migrate`. The start scripts
  do this for you. Your 3 products, images and settings are kept.
- Then open Valeria in the dashboard, generate its variations and click Publish.
- On Render/Railway, `migrate_safely` runs both new migrations on the next deploy. No new environment variables.
