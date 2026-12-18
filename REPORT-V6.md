# V6 report: WooCommerce-style products, new product page, homepage cards, hosting

Built on your V5 upload, kept unchanged as a backup. Homepage design, URLs, admin login, data, photos and reviews are preserved.
The migrations only **add** fields and tables; nothing is renamed or deleted.
No customers, orders, reviews or products were created by the upgrade.

## What's new

### Products (dashboard → Products)
- **List**
  - Search by name, SKU, brand, tag or variation SKU.
  - Filter by category (subcategories included), status and type (simple/variable).
  - Sort by column.
- **Duplicate** button on the list and the edit page. The copy is hidden; its SKUs end in `-COPY`; photos, variations and variation photos are copied as separate files.
- **Save as draft** saves the product hidden.
- **New fields**
  - Brand, tags (comma-separated; managed in Catalogue → Tags).
  - Sale start and end date/time.
  - Weight, dimensions.
  - Product details, Shipping and Returns text (product page accordions; empty = the site-wide text).
  - Stone options.

### Attributes and variations
- **Attributes and values** are created in the dashboard: Catalogue → Attributes, or "Add custom attribute" on a product. Nothing is hard-coded.
- **Per attribute:** "Used for variations" switch. Unticked attributes appear as product information on the shop (e.g. "Gold Purity: 18K").
- **Generate variations**
  - Asks for a price, then saves every combination of the ticked values straight to the database.
  - Existing combinations are skipped (no duplicates); max 200 per click.
  - New rows are "Made to order".
- **Each variation:** name, combination, main photo + its own gallery (upload several, tick to delete), regular and sale price, sale dates, SKU, stock, availability, weight, dimensions, description, enabled.
- **Bulk actions** (selected rows, or all rows if none are ticked):
  - Set price, set sale price, increase or decrease by %.
  - Set stock, enable all, disable all.
  - Delete selected, delete all.

### Product page (laid out like your reference image)
- **Photo gallery:** big photo, thumbnails, click to zoom (lightbox), swipe on phones.
- **Right column:** name, price (sale strike-through), description, specs (available in, setting price, delivery, brand, SKU, availability, info attributes).
- **Choices:** metal colour swatches, diamond shape, ring-size dropdown, other attributes as buttons.
  - Choosing a colour shows that colour's **real uploaded photos**, from the variation gallery or from gallery photos tagged with that metal colour.
  - When the choice matches one variation, the page updates price, sale, SKU, stock and availability.
  - Choices that don't exist are greyed out. An unavailable combination can't be added to the bag.
- **Choose your stone:** stone options from Catalogue → Stone options (name, description, photo, added price). The total updates.
  - The stone and its price are stored in the bag and in the order.
- **Buttons:** Book appointment (prefills the product), Call us, WhatsApp (opens a chat with the product name), Add to wishlist, Add to bag.
  - Labels, WhatsApp number and message are in **Website → Product page settings**.
- **Accordions:** Product details, Shipping & handling, Returns. Site-wide text lives in Product page settings; each product can override it.

### Homepage cards
- Same layout as before; the pixel comparison against your original `index.html` is unchanged from V5.
- Cards come from real products: name, photo, price, sale price.
- Additions:
  - Sale badge.
  - Wishlist heart (asks to sign in if signed out).
  - Colour dots that **switch the card photo without leaving the page**.
  - "Quick add" (products with no choices other than colour), otherwise "Choose options".
- Homepage settings: number of cards and an optional category per row (Engagement favourites / Fresh from London). Order and on/off stay in Homepage cards.

### Cart and orders
- The bag stores product, variation, colour, size, stone and price.
- Stock and availability are re-checked when adding and at checkout.

### Hosting
- PostgreSQL via `DATABASE_URL` or `DB_*` variables; optional `DB_SSLMODE`.
- `gunicorn.conf.py`; updated Nginx config (photo uploads up to 160 MB) and systemd service.
- `HOSTING_GUIDE.md` with 15 sections; `.env.example` covering every setting. No secrets, Windows paths or localhost addresses in the code.

## Tests actually run
- **Automated tests:** 182 pass on SQLite and on PostgreSQL 16 (17 new ones in `apps/dashboard/tests/test_woocommerce_upgrade.py`).
- **Checks:**
  - `manage.py check`: clean.
  - `makemigrations --check`: clean.
  - `check --deploy` with `DEBUG=False` and HSTS on: only the optional HSTS notices remain (subdomains, preload).
- **Browser (Chrome)**
  - Variable product, end to end:
    - Made with a new value plus a custom attribute; 24 variations generated.
    - Per-colour galleries uploaded; sale price and a disabled variation set.
    - Shop page: colour → photos switch; exact match → price, SKU and stock update; unavailable choice → blocked.
    - Stone → total £2,349 → bag → order with the stone saved.
  - Homepage card dots switch the photo and stay on the homepage; heart and card click work.
  - Phone (390 px) and tablet (820 px): product page, homepage and bag show no horizontal overflow and no JavaScript errors.

## Not done, and why
- **Diamond shape per variation photo:** shape is a choice on the page. Photos switch by **metal colour**, because that is how jewellery photos are normally shot. To switch photos by shape, make Shape an attribute "used for variations" and upload a gallery on those variations.
- **Payment gateways:** unchanged from V5 (the checkout methods you already had). Card payments need your Stripe/PayPal account keys.
- **The old 3-step bar** ("Choose setting / diamond / complete ring") is kept as it was; it is not a guided wizard.

## Manual setup after upgrading
1. Website → **Product page settings**: check the WhatsApp number, button labels, Shipping and Returns text.
2. Catalogue → **Stone options**: add your stones and prices, then tick them on each ring.
3. For each variable product:
   - Upload photos per colour: either in each variation's gallery, or in the product gallery with "Metal colour" set on each photo.
   - The metal colour names must match the colour attribute values (e.g. "18K Rose Gold").
4. Homepage settings: card count and category per row, if you want them filtered.

## Files
**New**
- `apps/products/media.py`
- `apps/products/migrations/0009_woocommerce_extras.py`
- `apps/orders/migrations/0005_orderitem_stone.py`
- `apps/website/migrations/0008_product_page_settings.py`
- `apps/dashboard/tests/test_woocommerce_upgrade.py`
- `static/css/product-page.css`, `static/js/product-page.js`, `static/js/card-swatches.js`
- `templates/products/_related_card.html`, `templates/frontend/home_sections/_card_extras.html`
- `gunicorn.conf.py`, `HOSTING_GUIDE.md`, `REPORT-V6.md`

**Modified**
- **Apps**
  - `apps/products/` models, views, forms
  - `apps/cart/` cart, views
  - `apps/orders/` models, services
  - `apps/website/` models, views
  - `apps/appointments/views.py`
  - `apps/dashboard/` forms, views, urls, resources
- **Templates**
  - `templates/products/detail.html`
  - `templates/frontend/base.html`
  - `templates/frontend/home_sections/favourites.html`, `new.html`
  - `templates/dashboard/base.html`
  - `templates/dashboard/products/` form, list, `_product_data`, `_variation_row`
- **Static:** `static/css/dashboard.css`, `static/css/site-extra.css`, `static/js/dashboard-variations.js`
- **Config and deploy:** `config/settings.py`, `.env.example`, `deploy/nginx.conf`, `deploy/gunicorn.service`
- **Docs:** `README.md`
- **Tests updated where the markup changed on purpose:** `customers/tests.py`, `products/tests/test_views.py`, `dashboard/tests/` (original_layout, sales_and_content, v3_features)

## Commands
```bash
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                # Windows: copy .env.example .env  — then set DJANGO_SECRET_KEY
python manage.py migrate
python manage.py runserver          # http://127.0.0.1:8000  (dashboard: /dashboard/)
python manage.py test               # run the automated tests
```
