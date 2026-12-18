# V7 report: WooCommerce-style admin screens and a stylesheet clean-up

V7 is built on V6. Your V6 build (the same as `H-DIAMOND-JEWELLERY-COMPLETE_6.zip`) was kept as the backup.
- The upload `H-DIAMOND-JEWELLERY-COMPLETE_5.zip` is the older V5, so it was not used as the base. That would have thrown away the V6 work.
- Everything in V6 is still here (see REPORT-V6.md): variations, colour photos, the new product page, homepage cards, the stone choice and hosting files.
- One additive migration; nothing is renamed or deleted.
- No customers, orders, reviews or products were created.

## Update (8 Dec): "TooManyFieldsSent" when saving products with many variations
- **The error:** Django refuses any form with more than 1,000 fields by default. The product editor sends about 20 per variation, so any product with more than ~45 variations could not be saved, which also blocked deleting variations.
- **The fix:** the limit is now 20,000, set in `config/settings.py` as `DATA_UPLOAD_MAX_NUMBER_FIELDS`. You can change it in `.env`.
- **Tests:** deleting 3 of 60 variations in the browser sent 1,348 fields and worked. A new test saves a product with 80 variations. 197 tests pass on SQLite and PostgreSQL.

## Update (8 Dec, later): deleting variations
- **Remove** on a variation now deletes it straight away after you confirm, as in WooCommerce. Before, it only marked the variation, which was deleted when you clicked Update.
  - Other unsaved changes on the page are saved at the same time.
  - A message says how many variations were deleted.
- **Bulk actions › Delete selected variations / Delete all variations** also delete straight away after a confirmation.
- A new variation that was never saved is simply removed from the page.
- **Fixed:** saving a product crashed (server error) if one of its saved photos was missing from `media/`, for example after moving the site without copying the media folder. Only new uploads are checked now.
- **Unticking an attribute value that variations still use** (e.g. Silver) now shows a message explaining why the value stays ticked, and how to delete those variations.
- **Tests:** 196 pass on SQLite and PostgreSQL (4 new deletion tests). All three ways of deleting were tested in the browser.

## Update (8 Dec): admin look and the homepage card button
- **Product screens restyled in the WordPress / WooCommerce admin look** of your screenshots, on the product list and editor only; the rest of the dashboard keeps its design.
  - Light grey page, white boxes with thin grey borders and square corners.
  - 13px system font, blue links, blue-outlined buttons and a blue Publish/Update button.
  - Grey Product data tab column with blue links.
- **The list now follows WordPress's layout**
  - Status links with search, then a bar with bulk actions, filters and an item count with « ‹ 1 of 2 › » paging.
  - Striped table with blue sortable headings, repeated at the bottom.
  - A second "Bulk actions" bar under the table.
- **Homepage cards:** "Quick add" / "Choose options" is now the **last item of each card**, under the price. It appears on hover on computers and is always shown on touch screens.
  - The "Fresh from London" section is **40px taller** so the button fits inside it. Your original 500px row has no room under the 400px cards.
  - The cards themselves don't move, and everything above that section still matches your original homepage.
- **Tests:** 192 pass on SQLite and PostgreSQL. The browser checks for the admin (generate, photos, replace, bulk actions, sorting) and the desktop, tablet and phone checks were run again after the restyle.

## New in V7

### Admin: product screens laid out like WooCommerce (in your dashboard's own colours and fonts)
- **Product list**
  - Status counts: All, Published and Drafts.
  - Bulk actions: Publish, Move to draft, Mark/remove featured, Delete permanently. Bulk delete **keeps products that have customer reviews**, so reviews are never lost.
  - Filters: category, product type, stock status (in stock, low, out of stock, made to order), brand and label. Product search.
  - Columns: photo, name with hover links (Edit · Duplicate · View · Delete), SKU, stock status, price (a range for variable products, strike-through for sales), categories, tags, brand, featured star (click to toggle), date.
  - Sortable columns: Name, SKU, Price, Date.
- **Edit screen: main column**
  - Product name with permalink and slug.
  - Product description.
  - **Product data** box: product type plus the tabs General, Inventory, Shipping, Attributes, Variations and Advanced.
  - Product short description.
  - Product page information: the three accordions.
- **Edit screen: sidebar**
  - **Publish:** Save draft, View/Preview, status, dates, "Copy to a new draft", Delete, and Publish/Update. Publish and Update stay on the product, as in WooCommerce.
  - **Product image:** preview, Replace, Remove.
  - **Product gallery:** drag to reorder, metal colour per photo, Featured, **Replace** (the old file is deleted), Remove, alt text, and adding several photos at once.
  - **Categories, Tags, Brand, Labels.**
- **SKU is optional:** left empty, a unique SKU is made from the product name.
- **Attributes tab**
  - "Add new" creates a custom attribute with values separated by `|`.
  - "Add global attribute…" adds an existing attribute; "Remove" takes it off the product.
  - Per attribute: values, **Visible on the product page**, and Used for variations.
  - Works for simple products too, where attributes show as product information.
- **Variations tab**
  - Generate variations, Add manually and bulk actions.
  - **15 variations per page.** Every row is still saved, and bulk actions apply to all rows.
  - Each closed row fits on one line.
- **Each variation**
  - **Variation gallery:** primary photo with Replace/Upload, the gallery (drag to reorder, ☆ "make primary", delete) and Add photos.
  - Name, SKU, Enabled, regular price, sale price with **Schedule** (start and end), stock status, stock quantity, weight, dimensions, description.

### Shop front: stylesheet review and fixes
- **One set of design tokens**
  - Navy, gold, cream, lines, muted text, success/danger, fonts and the selected-swatch ring, at the top of `shop.css`.
  - Every added stylesheet uses them, so colour changes in Dashboard › Site settings now reach the product page too. Before, it had its own hard-coded copies.
- **One button system**
  - `.btn-navy`, `.btn-gold` and `.btn-line` are used on the product page, bag, checkout and account pages.
  - The off-brand WhatsApp-green button is now an outline button in your colours.
- **Removed**
  - Duplicate rules (`.card-badge`, rating inputs, the footer button).
  - About 60 lines of dead CSS and two unused scripts from the old product page.
  - One rule that forced every dropdown on phones to full width.
  - Every `!important` in the shop-front stylesheets.
  - Inline styles in the bag, checkout and review form.
- **Typography:** your original files give every element Georgia. That is kept, so body text stays serif and headings stay EB Garamond. Labels, buttons and form fields now consistently use Montserrat, which is loaded. Before, they used "Plus Jakarta Sans", which was never loaded.
- **Checkout:** radio buttons and checkboxes are navy instead of the browser's blue.
- **Product page**
  - On arrival, the default metal colour is selected and its photos show (WooCommerce "default form values"), so the photos no longer jump on the first click.
  - Photos sit two per row; with an odd number, the first spans the row.
  - Tablet layout is a centred column.
  - Prices format the same everywhere ("£1,299", not "£1,299.00").
  - "Choose your stone" is disabled for a combination that exists but can't be bought.
- **Homepage cards**
  - Product photos are no longer stretched; they are cropped to fit.
  - A database card's title lines up exactly with the original cards beside it.
- **Phones:** the "1 Choose setting · 2 · 3" bar stays on one compact row.
- **File organisation**
  - `responsive.css` now holds all tablet/phone rules for your original header, homepage and footer.
  - `site-extra.css` holds the added homepage components.
  - Your original `style.css` and `style2.css` are untouched.

## Checked
- **Automated tests:** 192 pass on SQLite and on PostgreSQL 16 (10 new ones in `apps/dashboard/tests/test_wc_admin_layout.py`).
- **Checks**
  - `manage.py check`: clean.
  - `makemigrations --check`: clean.
  - `check --deploy` with `DEBUG=False` and HSTS on: only the optional HSTS notices remain (subdomains, preload).
- **Browser (Chrome), admin:** no JavaScript errors.
  - New variable product, with global attributes plus a new "Diamond Type" attribute → 8 variations generated.
  - Variation primary photo, gallery and a scheduled sale saved.
  - "Make primary" swapped the photos with no file lost; a deleted photo was removed.
  - Replacing a product gallery photo removed the old file.
  - Bulk "Move to draft" worked; sorting by price worked.
- **Browser (Chrome), shop:** no JavaScript errors.
  - Rose, Silver, White and Yellow Gold each show their own three photos.
  - Rose / Pear / L shows £1,434 struck through, £1,299, SKU SSRG002-RO-PE-L and "Only 2 left".
  - The unavailable Silver size N shows a message and both buttons are disabled.
- **Screen sizes:** desktop (1440), tablet (820) and phone (390) for the product page, homepage, bag, checkout, shop and admin product list. No page can scroll sideways.
- **Homepage vs your original `index.html`**
  - Same height and section positions.
  - 0.086% of pixels differ, the same as V5: the known spelling fixes plus card photos no longer being stretched.

## Not done, and why
- **WooCommerce's "Downloadable", "Virtual", "Shipping class" and "GTIN":** not added. They don't apply to made-to-order jewellery, and an unused switch would be a placeholder.
- **A rich-text editor for descriptions:** not added. Paragraphs are separated by an empty line. A WYSIWYG editor would need an external script and would let pasted styling break the shop's typography.
- **Diamond shape photos:** they still come from your shape images. In the test screenshots they show as coloured circles because I used test images.

## Migration
- `apps/products/migrations/0010_product_hidden_attributes.py` adds one table: the attributes hidden from the product page.

## Files
**New**
- `templates/dashboard/products/_row.html`, `_sort.html`, `_list_head.html`, `_bulk_select.html`, `_wp_pages.html`
- `templates/frontend/home_sections/_card_action.html`
- `static/js/dashboard-product.js`
- `apps/dashboard/tests/test_wc_admin_layout.py`
- the migration above
- this report

**Deleted** (unused since V6): `static/js/product-gallery.js`, `static/js/product-variations.js`

**Modified**
- **Python**
  - `apps/dashboard/` views, forms, urls
  - `apps/products/` models, views
- **Templates**
  - `templates/dashboard/base.html`
  - `templates/dashboard/products/` form, `_product_data`, `_variation_row`, list
  - `templates/products/detail.html`, `_related_card.html`
  - `templates/frontend/home_sections/` favourites, new, `_card_extras`
  - `templates/cart/cart.html`
  - `templates/orders/checkout.html`
- **CSS:** `static/css/` shop, site-extra, product-page, responsive, original-overrides, dashboard
- **JavaScript:** `static/js/` dashboard-variations, product-page, card-swatches
- **Docs:** `README.md`

## Commands
```bash
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                # Windows: copy .env.example .env  — then set DJANGO_SECRET_KEY
python manage.py migrate
python manage.py runserver          # http://127.0.0.1:8000  — dashboard: /dashboard/
python manage.py test               # automated tests
```
Upgrading a live site: back up first, upload the files (not your `.env`, database or `media/`), then run `pip install -r requirements.txt`, `python manage.py migrate` and `python manage.py collectstatic --noinput`, and reload. Full steps are in `HOSTING_GUIDE.md`.

## Update — Diamond shapes as an attribute

- The attribute marked **"Use as Diamond shapes"** (created as "Diamond Shape") is now the one place for shapes:
  homepage "Shop by shape" strip, shop `?shape=` filter, product page shape picture, dashboard "Diamond shapes" menu.
- Add/rename/reorder/hide a shape or change its picture in Dashboard → Attributes → Diamond Shape.
- Products: tick shape values in the product's Attributes tab (simple products) or use them in variations.
- Migrations: `0011_attribute_is_diamond_shape` (new flag), `0012_copy_diamond_shapes_to_attribute`
  (copies the old shape list with pictures and order, and each product's old shape; nothing deleted).
- The old "Diamond shape" field on products is kept (not deleted) and still read as a fallback.
- Files: apps/products/shapes.py (new), models.py, views.py, website/views.py, website/image_sync.py,
  dashboard views_catalogue.py/urls.py/forms.py, setup_site, import_original_products, templates
  (product detail, product data Advanced tab, attribute form, dashboard nav).
- Tests: apps/dashboard/tests/test_diamond_shapes_attribute.py (7). Full suite 204 tests OK on SQLite and PostgreSQL.

## Update — Colour click doesn't change the ring photo

- Cause: the product only has yellow-gold photos, all set to "All colours", so every colour shows the same photos.
  Photos are never tinted or faked, so a colour needs its own uploaded photos.
- New: the product editor's gallery box now lists the colours that have no photos of their own.
- Fix per product: upload each colour's photos and choose the colour in "These new images show the colour"
  (or set "Colour" on an existing photo). Tested: after that, clicking Rose Gold switches to the rose photos.

## Update — KeyError 'value' on Attributes → Add

- Cause: two option rows with no name (e.g. only a colour, picture or order filled) crashed the duplicate check.
- Fix: blank option rows (no name, colour or picture) are ignored; a row with a colour/picture but no name now shows
  "This field is required" instead of crashing. 2 new tests; 207 tests OK.

## Update — Old database brought over automatically

- New command `python manage.py bring_old_data [old folder]`: copies the old folder's `db.sqlite3` and `media`
  photos into the new folder (backup of the current database first; old folder only read; photos never overwritten),
  then runs `migrate`. If the upgrade fails the previous database is put back.
- `START-WINDOWS.bat` / `start-mac-linux.sh` run it with `--auto` the first time a new folder is started: it finds the
  old project folder next to it and asks once (Enter = yes). Does nothing when the folder already has data.
- Tested on a copy of an older-version database (custom attribute + photo came across, migrations applied). 210 tests OK.
