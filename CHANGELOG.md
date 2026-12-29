# Changelog

## V16 — Header and footer in the visual editor (29 December 2026)

Migration: `website 0015` (one new column each on menu links and payment icons). No new packages or environment variables.
- Dashboard › Header and Dashboard › Footer (also in Homepage management) open the same editor as the homepage sections: click an
  element in the preview, change its text, link, picture, icon, colours, sizes, spacing, border, effects and "Show on", per screen.
- Links and payment icons can be added, removed, sorted, hidden and designed one by one; texts, pictures and buttons can be added.
- Draft, preview, publish, earlier versions and "Publish all" work as for the homepage. Customers see nothing before publishing.
- The data stays where it was: Site settings, Footer settings, Appearance, Menus and Payment icons show the same values.
- A menu link that opens a mega menu can be hidden, not deleted. The panels themselves are still edited under Mega menu.
- Staff need the permissions for site settings, menu links and payment icons as well as for homepage sections.
- The homepage editor's preview now also shows the header, footer, brand colours and custom CSS.
- Until something is published, the header and footer look exactly as before.
- Code: `apps/website/homepage/parts.py`; the elements are the kinds `site_header` and `site_footer` in `schema.py`.

## V15.1 — Error pages (28 December 2026)

No migration, no new Python packages, no new environment variables.
- 400, 403, 404, 405, 500 and 503 and the "form expired" page all show the snowed-in scene, each with its own numerals and
  words. They need no database. Without 3D or JavaScript the same words and the way home show as plain text.
- Opening an address that only takes forms (405) was an empty page; a browser now gets the error page.
- Answers for programs (dashboard saves, payment webhooks, health checks) are unchanged.
- Source: `error-page-source/` (three.js, built with Vite). The built files are in `static/error-page/` and are committed, so
  deployment needs no Node. Font: Onest, SIL OFL 1.1.

## V15 — Worldwide payments (28 December 2026)

Migrations: `payments 0001`, `payments 0002` (cash on delivery as it was, and a list of currencies), `orders 0007` (new
columns only). New package: `cryptography`. No new environment variables. Nothing changes for customers until the owner
adds a provider in Dashboard › Payments.
- Providers: Stripe (Visa, Mastercard, American Express, Discover, Apple Pay, Google Pay), PayPal, Safepay, JazzCash, bank
  transfer with own instructions, cash on delivery. Easypaisa is listed as not connected: its guide is not public.
- Dashboard › Payments (owner only): add, test, switch on or off; keys (encrypted, never shown again, password needed),
  test or live mode, merchant country, currencies, ways to pay, customer countries, order limits; exchange rates.
- The checkout shows only what fits the delivery country, billing country, currency, merchant country and order total. The
  server checks it all again (`payments/eligibility.py`).
- Prices stay in pounds. A customer can pay in another currency and sees the exact amount first; if it changes, the order
  is not sent before they see the new amount. Rates: European Central Bank, then ExchangeRate-API, or set by hand.
- An order is paid only when the provider itself confirms the exact amount and currency. An unpaid order keeps its items
  for an hour, can be paid again from the order page, and then gives the items back.
- The country field in the checkout and the address book is now a list.
- A new provider is one file in `payments/gateways/`; checkout, dashboard and webhooks need no change.

## V14.2 — Security (28 December 2026)

No migration, no new packages, no new environment variables.
- Staff accounts: every dashboard page and action checks its own permission on the server (`dashboard/permissions.py`).
  Without permissions a staff account sees an empty overview; a page without a rule is refused. The menu shows only what
  the account may open. The owner is not limited. Staff can't change other staff accounts or groups, and stay out while
  no owner is recorded.
- A customer who changes their email address needs their password and confirms the new address by a link (one hour, once,
  signed in). The old address gets a notice.
- Limits per hour. Per connection: password reset 10, registration 15, bookings 5, orders 10, email change 5. Per email
  address: password reset 3, bookings 3, orders 5, email change 3. The contact form and reviews count each visitor
  separately, not everybody behind the hosting proxy as one.
- Review photos are saved without location, phone and time.
- The dashboard signs out after 8 hours without use (customers: 14 days, as before).
- Only this website's own Vercel addresses are accepted, not every *.vercel.app address. A Content-Security-Policy is sent
  in report-only mode: it blocks nothing yet.

## V14.1 — Homepage spacing and pictures (24 December 2026)

One data migration (`website 0014`: "Gemstone rings" shows the emerald ring instead of the plain band, unless another
picture was chosen in the dashboard).
- Rows are visible from the start and fade in only when scrolled into view from below, so a jump into the page never
  meets an empty space (`animation-fixes.js`).
- Less space around "What we make", under the "Settings with presence" subtitle and above the workshop section.
- Benefits strip: 32px between the eight items on computers; long labels take two lines.

## V14 — Every element on its own (24 December 2026)

No migration. The homepage looks the same until something is changed and published.
- "Design of all banners" (cards, questions …) is gone: every banner, picture, heading, text and button has its own
  design. A shared design of before is copied into each item when its section is next edited (`documents.unshare`), so
  nothing changes in looks. Copying a value or a whole design to the other items happens only on request.
- The editor has three panes: sections and elements, the homepage itself (a click selects an element, also in another
  section), and the settings of the selected element. Undo and redo; add, copy, hide, move and delete in the tree.
- New: space outside and inside per side, shape, background and border of pictures, gradients and background pictures of
  boxes, button borders, hiding single elements per screen, the order of the elements in a banner, single paragraphs and
  bullet points, the button row of the hero, and headings, texts, pictures, buttons and lines added to any section.
- Products, reviews and categories that the website chooses by itself share one design until "Edit one by one".
- "Remove white background" makes a see-through copy of a picture, so a background colour shows around the object.

## V13 — Homepage editor (24 December 2026)

One additive migration (`website 0013`: new fields and the tables for drafts, earlier versions and the picture library).
- Dashboard › Homepage management › Edit: every section has its own editor with a live preview beside it (computer,
  tablet, phone; alone or in the whole homepage). A click in the preview opens the matching fields.
- Texts, pictures (also another one for phones, alt text, focal point), buttons, icons, cards, questions, products and
  approved reviews; fonts, colours, sizes, spacing, borders, shadows, overlays, animations. Sizes and spacing are set per
  device. Each card can have its own design. "Homepage design" sets headings, texts and buttons of all sections.
- Save draft, preview, publish, discard, and the last 30 published versions of each section to go back to.
- Eleven types of sections to add; they are drafts until published, and can be copied and deleted.
- Picture library with smaller WebP copies. A picture that anything still uses is never deleted.
- CSS for one section: checked and limited to that section; needs the permission for Custom CSS. No scripts.
- What can be edited is defined in one place: `apps/website/homepage/schema.py`. The original CSS/JS files are unchanged.

## V12.8 — Sticky menu (24 December 2026)

- The menu row stays at the top while the page scrolls, with the logo on the left and the bag on the right. It scrolls
  sideways with arrows and a thin bar when the links need more room (`sticky-nav.css`, `sticky-nav.js`).
- Tablets show the same row under the header; phones keep the menu button, and their header stays at the top.

## V12.7 — "Gemstone rings" picture (24 December 2026)

- The card shows the owner's silver ring picture, whole, in the same frame (data migration `website 0012`).

## V12.6 — Section spacing (24 December 2026)

- "Three ways to begin" and "What we make": 80px above the heading, above the cards and below them (tablets 60px, phones 40px).
- "Three ways to begin": the 80px side padding of `style.css` also applies on 1001-1280px screens.

## V12.5 — Benefits strip (24 December 2026)

- The original website's eight benefits with its gold line icons (SVG), one row on computers. Data migration
  `website 0011` changes only cards that still had their first title and icon.

## V12.4 — Homepage review (24 December 2026)

One data migration (`website 0010`: picture of the "Gemstone rings" card, only if it is still the original one).
- Rows fade in as they come into view (`animation-fixes.js`), so there are no empty screens while scrolling.
- Less space around "What we make"; hero heading "Engagement Rings / in Hatton Garden"; five guarantees on computers.
- Booking buttons in the page sections are gold, other buttons navy; the hero's "Book a visit" is a text link.

## V12.3 — No public admin sign-in form (24 December 2026)

One additive migration (`dashboard 0003`: one yes/no field).
- `/dashboard/` and `/django-admin/`, sign-in and password-reset forms included, answer 403 to everybody but the
  recorded owner (`dashboard/middleware.py`). The separate dashboard sign-in and reset pages are removed.
- The owner signs in on the normal customer page and is taken to the dashboard.
- Staff accounts are blocked too; the owner can switch them on in Owner email settings (password needed).

## V12.2 — Owner email settings (24 December 2026)

One additive migration (`dashboard 0002`: two new tables; the only superuser is recorded as the owner).
- Dashboard › Settings › Owner email settings: password, code to the new address, confirm. The old address gets a
  notice, every device is signed out, old password-reset links stop working. Rules in `dashboard/owner.py`.
- Only the recorded owner has full admin rights (dashboard and /django-admin/). Limited staff accounts keep theirs.
- The profile page and Django admin can't change the owner's address or make a second full admin.
- The dashboard sign-in accepts the email address as well as the username.
- `python manage.py recover_owner_email` for a lost password AND mailbox (DEPLOYMENT_GUIDE.md).

## V12.1 — Diamond shapes on one line (24 December 2026)

- Homepage shapes strip: equal columns on one line on computers, never a second line; tablets and phones scroll sideways.
- A shape renamed in the dashboard is recognised by its slug, so set-up commands don't add it a second time.

## V12 — Homepage management and colour galleries (24 December 2026)

One additive migration (`website 0009`: new fields, a link from product cards to sections); no record is deleted.
- Dashboard › Homepage › Homepage management: product sections (Best Sellers, New Arrivals, Ready to Ship, any name)
  with texts, button, colours, background, spacing, layout, columns per device; drag to order; hide, delete.
- Product cards per section: choose existing products, order, switch off, remove. Every part of the card has a switch.
- Preview of unsaved changes at computer, tablet and phone width. Staff only; nothing is stored.
- Products › edit › Variation images & gallery: each metal colour's photos (upload, replace, delete, order, main).
  It uses the existing product gallery; a variation's own photos join it at the first change, files stay in place.
- Homepage cards: a dot shows that colour's photos, thumbnails change the photo, each card on its own
  (`website/product_rows.py`, `js/card-swatches.js`). The product page opens in the chosen colour (`?colour=`).
- A colour without photos shows the shared photos or “Photo coming soon”, never another colour's photo.

## V11 — Mega menu with dashboard management (24 December 2026)

Two additive migrations (`megamenu 0001` new tables, `0002` starting content); no existing record is deleted.
- Header mega menus (Engagement Rings, Wedding Rings, Jewellery, Diamonds, Gemstones): `apps/megamenu`,
  `css/mega-menu.css`, `js/mega-menu.js`. Accordions on tablets and phones.
- Dashboard › Website › Mega menu: menus, columns, items, order (drag or arrows), pictures, icons, promotion, visibility.
- `/collection/<slug>/`: the shop page with an item's filters applied, own title, SEO text and breadcrumbs.
- Shop filters: gemstone, stone colour, diamond type, setting style, ready to ship; removable filter chips.
  Tick these attributes on a product (Products › edit › Attributes); until then its name and material are used.
- Menu links only accept safe addresses. "Bespoke design" links fill in the appointment form's interest.
- Vercel production builds back up the database and apply waiting migrations (`vercel_release`).

## V10 — First deploy brings your old data (17 December 2026)

Built on V9. Full details: `REPORT-V10.md`. **No migrations, no model, design or URL changes.**
- New `import_seed_once`: imports the `backup_data` export from a private bucket location during Render's
  pre-deploy, only into an empty database, in one locked transaction; reuses rows made by migrations; resets
  sequences; checks every row and photo; `--upload` / `--delete-seed` helpers.
- `render.yaml`: pre-deploy runs `migrate_safely` then `import_seed_once`; domain, `AWS_LOCATION`, `SEED_DATA_KEY` set.
- A static file missing from the build no longer turns a page into a 500 error (`manifest_strict = False`).
- `AWS_S3_REGION_NAME=auto` without an R2 endpoint is refused at start-up with a clear message.
- Database is **Neon PostgreSQL**: `render.yaml` no longer creates a Render database; `DATABASE_URL` is asked for. Neon hosts get `sslmode=require`, and a `-pooler` host is switched to Neon's direct host (session locks and long transactions are unreliable through PgBouncer) unless `NEON_USE_POOLER=True`.
- `.gitignore`: data exports and key files. Beginner guide: `RENDER-GUIDE-ROMAN-URDU.md`.

## V9 — Colour variations repaired end to end (17 December 2026)

Built on V8. Full details: `REPORT-V9.md`. Two additive migrations (`products 0013` data only, `orders 0006` one new
field); nothing renamed or deleted. 257 tests pass on SQLite and PostgreSQL.
- "Metal Colour" and "Ring Size" attributes are created when missing (they were skipped once "Diamond Shape" existed).
- Variable products without an enabled variation can't be published (editor and bulk action); a clear error says why.
- Product page: the main image is shown; colours without photos fall back to the parent's photos, never another colour's.
- Bag: stock is checked on add and on quantity change, counting what is already in the bag.
- Bag/order photo is the chosen variation's; order lines keep that photo (`OrderItem.image`).

## V8 — Production deployment release (9 December 2026)

Built on V7 (`REPORT-V5.zip`). Website design, pages, URLs, models, migrations and business logic are unchanged
except where listed. **No migrations were added, changed or removed**, so your database needs no upgrade.
No customers, orders, reviews or products are created anywhere.

### Audit findings (what was wrong or missing in V7)
| # | Finding | Severity |
|---|---|---|
| 1 | No Vercel, Render or Railway configuration files at all (no `vercel.json`, `render.yaml`, `railway.json`, Python version file), although README/HOSTING_GUIDE described Vercel support | High |
| 2 | Uploaded images stored on the local disk only; on Vercel they went to `/tmp/media` (deleted constantly), on Render/Railway to a disk wiped on every deploy | **Critical** (data loss) |
| 3 | Render/Railway accepted SQLite silently (data lost on every deploy); only Vercel refused it | **Critical** |
| 4 | Health check missing; platform health checks would also have been redirected to HTTPS or refused by the host check | High |
| 5 | No safe migration step for platforms (risk of concurrent migrations with several instances) | High |
| 6 | `DEBUG=True` could reach production; a placeholder/short `SECRET_KEY` was accepted | High |
| 7 | Any "400 Bad Request" (e.g. unknown host) crashed into a **500 error**: the site's context processors assumed the login/session middleware had already run | Medium (real bug) |
| 8 | Gunicorn bound to `127.0.0.1:8000` only, so it could not receive traffic on Render/Railway (`$PORT`) | High |
| 9 | Database outage showed the generic error page; no connect timeout (workers could hang) | Medium |
| 10 | Test suite wrote ~330 junk images into your real `media/` folder, and parallel test runs failed randomly (shared temp folder deleted by another test class) | Medium |
| 11 | `deploy/backup.sh` skipped `pg_dump` when `DATABASE_URL` was used | Low |
| 12 | The ZIP contained `.env` with a real `DJANGO_SECRET_KEY`, a Windows `.venv` built with Python 3.15 (pre-release), `__pycache__` and `staticfiles/` | Medium |
| 13 | Homepage cards still showed the "Choose options" button | Requested change |
| 14 | Vercel refuses requests over 4.5 MB, so photo uploads of normal size would fail there | Platform limit |

Verified as fine (no change needed): all 30 migrations consistent (`makemigrations --check` clean), all models
work on PostgreSQL 16 (full test suite), no hard-coded secrets in the source code, no Windows paths in code,
static file references (except three harmless ones, see "Known") resolve.

### Added
- **`vercel.json`, `.vercelignore`** — Vercel's zero-configuration Django runtime (`config/wsgi.py`, 60 s limit).
- **`render.yaml`** — Render Blueprint: web service + PostgreSQL 16, build/start commands, `/healthz/` health check,
  generated secret key.
- **`railway.json`** — Railpack build, `collectstatic` at build, migrations as pre-deploy command, `/readyz/` health check.
- **`.python-version`** (`3.12`) — read by all three platforms.
- **Permanent media storage** (`MEDIA_STORAGE=s3`): any S3-compatible bucket — Cloudflare R2 (recommended), AWS S3,
  Backblaze B2, DigitalOcean Spaces, Supabase Storage, Wasabi, MinIO. Never overwrites a file with the same name
  (like the disk), private bucket with signed links by default, optional public/CDN domain. Local `media/` stays the
  default on your computer.
- **`/healthz/`** (app alive, no database) and **`/readyz/`** (also `SELECT 1` on the database; 503 when down).
  Answered before host/HTTPS checks; return only a status, never error details.
- **Database outage page** — `templates/503.html` with `Retry-After`; the full error is logged (and e-mailed to
  `DJANGO_ADMINS`). Other errors are not caught or hidden.
- **`python manage.py migrate_safely`** — `migrate` behind a PostgreSQL advisory lock (tested: two instances started
  together → one migrates, the other waits and finds nothing to do). Fails loudly; never resets anything.
- **`python manage.py upload_media_to_storage`** — copies existing `media/` files to the bucket with identical names
  (database references keep working), `--dry-run`, `--verify`, `--source`; never overwrites or deletes.
- **`python manage.py count_records`** — per-table record counts to prove a database move is complete.
- **`static/js/upload-limit.js`** — loaded only where the host limits request size (Vercel): shrinks large photos in
  the browser so saves stay under 4.5 MB; otherwise explains the limit. Not loaded on Render/Railway/your server.
- **`config/test_runner.py`** — tests always use a temporary media folder and local storage (never `media/`, never
  the bucket).
- **`apps/website/tests.py`** — 23 new tests: health checks, outage page, migrations, media commands, card button,
  upload script, and production settings for Vercel/Render/Railway (run in a clean interpreter).
- **`DEPLOYMENT_GUIDE.md`**, this **`CHANGELOG.md`**, **`TEST_REPORT.md`**.

### Changed
- `config/settings.py`
  - Detects Vercel, Render and Railway; their own domains are added to `ALLOWED_HOSTS` automatically.
  - Every allowed host is also a trusted HTTPS origin for forms (a missing `DJANGO_CSRF_TRUSTED_ORIGINS` no longer
    breaks login/checkout).
  - `DEBUG` is always off on platforms; missing, placeholder or short secret keys are refused.
  - Database via `DATABASE_URL` parsed by `dj-database-url` (passwords with special characters, `sslmode`,
    `channel_binding` …), 10 s connect timeout, connection reuse with health checks (Vercel: no reuse),
    `DB_DISABLE_SERVER_SIDE_CURSORS` for poolers. SQLite refused on all three platforms. `DATABASE_ENGINE`/`DB_*`
    still work for your own server.
  - Media: refuses temporary disk storage on platforms (clear message) unless a permanent volume is declared
    (`ALLOW_LOCAL_MEDIA` + `MEDIA_ROOT` + `SERVE_MEDIA`). Vercel always needs the bucket.
  - Static: WhiteNoise compressed + cache-busted files on Render/Railway/server; plain storage on Vercel (its CDN
    serves them).
  - HSTS on by default (1 year) on platforms; proxy HTTPS header trusted on platforms.
  - "Automatic picture detection" (writes to the database during page loads) now off by default on platforms
    (`AUTO_ATTACH_ORIGINAL_IMAGES`); unchanged on your computer.
- `gunicorn.conf.py` — listens on `0.0.0.0:$PORT` on platforms (still `127.0.0.1:8000` for Nginx), 2 workers × 2
  threads by default on small instances, worker recycling (`max_requests`), logs to stdout.
- `config/wsgi.py` — also exposes `app`. `config/urls.py` — serves media from a permanent volume when `SERVE_MEDIA=True`.
- `requirements.txt` — added `dj-database-url 3.1.2`, `django-storages[s3] 1.14.6`, `boto3 1.44.21`; `tzdata` pinned
  (Windows only). Clean install verified on Python 3.12 and 3.13 (`pip check`: no conflicts).
- `apps/website/management/commands/backup_data.py` — with a bucket, `media.zip` is downloaded from the bucket.
- `deploy/backup.sh` — `pg_dump` also when `DATABASE_URL` is used.
- `.gitignore` (adds `.env.*`, dumps, platform folders), `.env.example` (every variable, placeholders only).
- `START-WINDOWS.bat`, `start-mac-linux.sh` — prefer Python 3.12, then 3.13.
- README / HOSTING_GUIDE — point to DEPLOYMENT_GUIDE.md; Python version notes.

### Fixed
- 400 Bad Request pages crashed with a 500 error (`apps/website/context_processors.py`,
  `apps/dashboard/context_processors.py`).
- Tests polluted `media/` and failed randomly in parallel (`apps/products/tests/helpers.py`, test runner).
- Repeated identical collectstatic warnings are now logged once each (`config/storage.py`).

### Removed
- Homepage product cards: the **"Choose options"** link (requested). "Quick add" for products without choices stays;
  clicking a card still opens the product page. No CSS, sizes, spacing or layout changed.
- From the delivered ZIP: `.env`, `.venv`, `__pycache__`, `staticfiles/`, `db.sqlite3`, `media/` (your data is
  delivered unchanged in the separate data ZIP).

### Known / not changed on purpose
- `collectstatic` logs 3 + 4 "referenced file not found" warnings: `url('hero.avif')` / logo in the original
  `style.css`/`style2.css` (kept byte-for-byte, overridden by `original-overrides.css`) and Font Awesome's `.ttf`
  fallbacks (the `.woff2` fonts used by all current browsers are present). No browser requests fail (tested).
- `check --deploy` keeps two advisory warnings: `SECURE_HSTS_INCLUDE_SUBDOMAINS` and `SECURE_HSTS_PRELOAD` are off,
  because switching them on would force HTTPS on every subdomain of your domain (e-mail, etc.) permanently.
- Replacing a photo keeps the old file in storage (existing behaviour; nothing is ever lost). Removing a gallery
  photo deletes its file (existing behaviour, verified with the bucket).
- No favicon is uploaded (Dashboard › Settings), so browsers' automatic `/favicon.ico` request returns 404.
