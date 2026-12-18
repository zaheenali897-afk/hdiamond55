# V4 report — original HTML products

## What was found in your HTML
| Product | Where | SKU | Price | Metals | Sizes | Shape | Delivery |
|---|---|---|---|---|---|---|---|
| Amelina Solitaire Engagement Ring | Engagement favourites (4 identical cards) + singleproduct.html | 005-ROUND | from £1,195 | Yellow, Rose, White 18K | D, D½, E, E½, F | Round | 3–4 weeks |
| Valeria Oval Solitaire Engagement Ring | Fresh from London (4 identical cards) | none in HTML → `HD-VALERIA-OVAL-SOLITAIRE` | from £1,195 | Yellow, White, Rose 18K | none in HTML | Oval | none in HTML |

8 cards = 2 products. Repeated cards were not turned into extra products, so the homepage now shows
1 card in each section. Add more products in the dashboard and tick Featured or New to fill the rows.

## What changed
- `original-site/` contains your original HTML, unchanged. The importer reads it.
- New command `import_original_products` (`--dry-run`, `--source`, `--images`) prints a report.
  It runs once from `setup_site` and can be skipped with `--no-products`.
- New table `OriginalProductImport` records each imported product. This is how re-runs are kept safe:
  no duplicates, edited products are skipped, deleted products are not re-created, and removed pictures
  are not added back.
- New product option **Made to order**. Your HTML gives no stock numbers, so both products were
  imported as made to order with stock 0.
- Bug fixed: when an order was cancelled, the stock was given back even if none had been taken.
  Each order line now records how much stock it actually used.
- `purge_demo_data --starter-products` no longer deletes imported products. The real SKU 005-ROUND
  was on its old starter list.
- The homepage cards show the card text from your HTML. The "Fresh from London" card shows its
  thumbnails, as in the original.
- The data-control rules are unchanged: no customers, orders, payments, reviews or appointments
  are ever created.

## Not done (missing from the HTML, left for you to fill in)
- Valeria: SKU (a placeholder was used), ring sizes, delivery time, long description.
- **Product pictures:** none were included in the files you uploaded. Copy the 5 files listed in
  README 7a into `static/images/` and run `python manage.py import_original_products`.

## Tests actually run
- 143 automated tests on SQLite: OK, 1 skipped.
- The same 143 tests on PostgreSQL 16: OK, 3 skipped (SQLite-only backup tests).
- `check`: OK. `makemigrations --check`: no changes. `check --deploy`: only the HSTS notice, which you
  set in `.env` once HTTPS is confirmed.
- 15 new tests cover:
  - parsing and the exact values above;
  - the import and running it again;
  - dry run, protecting existing products, and edited or deleted products;
  - attaching pictures once;
  - setup_site and purge;
  - homepage sections and the product page;
  - colour and size → bag → checkout → cancel, checking that no stock is created;
  - out-of-stock products being blocked;
  - wishlist and the dashboard edit page.
- Browser check (Chrome, 1440px and 390px) with stand-in pictures under the real file names:
  - homepage → product page → Rose Gold + E½ → bag → checkout → thank-you page;
  - no JavaScript errors.
  - The stand-in pictures were not shipped.
