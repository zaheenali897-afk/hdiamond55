# H Diamond Jewellery — Django shop + admin dashboard (V7)

The public website keeps the original design (your `index.html`, `singleproduct.html`, `style.css`
and `file.js`). Everything on it is managed from the admin dashboard at `/dashboard/`.

**Your original files are kept byte-for-byte unchanged** (`static/css/style.css`, `static/css/style2.css`,
`static/js/file.js`; an automated test checks their fingerprints). Everything extra is in separate files
loaded after them:
- `original-overrides.css`: buttons-as-links, and the correct hero image path
- `site-extra.css` / `shop.css`: shop, bag, checkout and account pages
- `responsive.css`: tablet and phone only; the desktop design is untouched
- `animation-fixes.js`: fixes one bug inside `file.js`, which animates the ring-style tiles twice so they never appeared, on the original HTML too. Only the duplicate is removed; every animation runs as written.

GSAP 3.12.5 (the same version as your original) is now bundled in `static/vendor/gsap/`, so the
animations don't depend on a CDN.

---

## 1. Strict data control (read this first)

The system **never creates business data by itself.**

| Created only by a person | How |
|---|---|
| Products, attributes, product variations | You, in the dashboard — plus the products found in your **original HTML** (one-time import, section 7a) |
| Customers | A real customer registering, or checking out |
| Orders, payments, refunds | A real checkout. Payments and refunds are recorded by you |
| Reviews | A customer's "Send review" form (saved as **Pending**), or **Add review** in the dashboard (marked "Added by our team") |
| Appointments, contact messages | Real visitors |

`python manage.py setup_site` runs on every start. It loads the original website **texts and
structure** only, and only once:
- site settings and homepage texts
- homepage cards, menus and footer links
- the FAQ from the original HTML
- categories, metal colours, diamond shapes and ring sizes
- draft legal pages
- the products in your original `index.html` / `singleproduct.html` (one-time, see section 7a)

It never overwrites your edits. Once it has run, it does nothing again.

**Upgrading from the first version?** That version added sample customers, orders and reviews
(`@example.com`) and starter products. List them, then delete them only if you want to:

```bash
python manage.py purge_demo_data                                  # dry run: only LISTS what it would delete
python manage.py purge_demo_data --confirm                        # deletes sample customers/orders/reviews/appointments
python manage.py purge_demo_data --starter-products --confirm     # also deletes the 9 starter products (only if never ordered)
```

**Back up first** (section 6). Real customers and orders are never touched.

---

## 2. Run it on your computer

### Windows
1. Install Python 3.12 (recommended; 3.13 also works — avoid pre-release versions such as 3.15) from https://www.python.org/downloads/ and tick **"Add python.exe to PATH"**.
2. Unzip this folder, e.g. to `Documents\hdiamond`.
3. **Copy your images** into `static\images\` (see section 7).
4. Double-click **`START-WINDOWS.bat`**.

The first run takes 1–2 minutes. It:
- creates `.venv` and installs the packages
- creates `.env` with a new random secret key
- sets up the database
- **asks you to choose the admin username and password**

No password is built in.

### Mac / Linux
```bash
bash start-mac-linux.sh
```

| What | Address |
|---|---|
| Website | http://127.0.0.1:8000/ |
| Admin dashboard | http://127.0.0.1:8000/dashboard/ |
| Login | the admin account **you** created on the first run |

Need another admin later? Run `python manage.py createsuperuser`.
Forgot the password? Use "Forgot your password?" on the dashboard login (it needs email set up), or run
`python manage.py changepassword <username>`.

### Manual setup (any system)
```bash
python -m venv .venv
.venv\Scripts\activate            # Windows   (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # Mac/Linux: cp .env.example .env  — then set DJANGO_SECRET_KEY
python manage.py migrate
python manage.py setup_site
python manage.py createsuperuser
python manage.py runserver
```

---

## 3. The admin dashboard

| Area | What you can do |
|---|---|
| **Overview** | Revenue, sales chart, orders by status, best sellers, low stock, pending reviews, upcoming appointments |
| **Orders** | Search and filter, then open an order to see the items **with the chosen variation**, prices, discount, delivery, total, payments, and the shipping **and billing** address. From there you can:<br>• change the status (optionally emailing the customer)<br>• record a payment<br>• **cancel** (stock goes back)<br>• **refund**, full or partial, with optional restock (needs permission)<br>• add internal notes<br>• print or download the PDF invoice |
| **Customers** | Search, see details, order history, addresses, wishlist and reviews. **Edit** and **block/unblock** need permission |
| **Coupons, Appointments, Contact messages** | Full management |
| **Products** | Simple or **Variable** products: name, description, category, SKU, regular and sale price, stock, status, featured. **Gallery**: upload several images at once (preview before saving), tick one as **Featured** (shown first on cards and the product page), **drag or use the arrows to reorder**, remove single images, and give images a metal colour |
| **Product variations** | For a variable product, each combination of options (e.g. *Yellow Gold + Size N*) has its own SKU, price, sale price, stock, availability, image, **description** and active switch. You add every variation yourself (there is a "copy" button to save typing). The product's price and stock are worked out from its variations |
| **Attributes** | Your own options (Metal colour, Ring size, Carat…) and their values, shown as buttons, swatches or a dropdown |
| **Categories, Metal colours, Diamond shapes, Ring sizes** | Full add / edit / delete |
| **Reviews** | Filter by status, source and rating. Customers' **photos** show here. **Approve / Reject / Delete**. **Add review** is for real feedback received another way: it is labelled "Added by our team" on the website. A customer's own words can't be edited; only the status changes |
| **Homepage settings** | Every heading, text, button and image of the original homepage |
| **Homepage sections** | **Show/hide** and **reorder** every section; give any section a background colour or image. **Add your own sections**: banner, image + text, text block or gallery. Built-in sections can be hidden but not deleted |
| **Homepage cards** | The cards inside sections (feature icons, "three ways to begin", ring styles…) |
| **Website pages** | Your own pages (About, Privacy, Terms…) with intro, image and extra blocks. Drafts are only visible to staff, and menu links to drafts are hidden |
| **Page headings & texts** | The heading, intro text and SEO texts of the built-in pages: shop, product, bag, checkout, account, **sign in, create account, wishlist**, journal, appointments, FAQ, contact |
| **Menus & footer, Footer settings, FAQs, Journal, Payment icons** | Full management |
| **Site settings / Appearance** | Top bar, header, contact details, delivery fees, brand logo, **website colours** |
| **Custom CSS** | Extra CSS for the whole site, one page type (home, shop, category, product, **bag**, **checkout**, account, **wishlist**, journal, FAQ, contact, appointments), all custom pages, one custom page, or the dashboard. CSS for one page type only loads on those pages. You can:<br>• save a **draft**<br>• **preview** it (only you see it)<br>• **publish** it<br>• go back to an earlier version<br>• **reset** to your original design (the previous CSS is kept, so a reset can be undone)<br><br>Your original CSS files are never changed |
| **Dashboard theme** | 19 dashboard colours, each with a colour picker and a hex box. Changes preview instantly; you can undo the preview, save, or reset to the original. The public website is never affected |
| **Password** | Change your own password. The login page has a secure "Forgot your password?" reset by email |

Important buttons (delete, cancel, refund, publish, reset) open a confirmation dialog first. Buttons show a
loading spinner while a form is being saved, and any image you pick shows a preview before you save.

### Staff permissions
Superusers can do everything. Other staff accounts (`is_staff`) can use the dashboard. Give them these
extra permissions in **Django admin → Users** (`/django-admin/`) only if they need them:

| Permission | Allows |
|---|---|
| `orders | order | Can process refunds` | Refunds, and recording a "Refunded" payment |
| `auth | user | Can change user` | Editing and blocking customers |
| `products | review | Can delete review` | Deleting reviews |
| `website | custom style | Can change custom style` | Custom CSS editor |
| `dashboard | dashboard theme | Can change dashboard theme` | Dashboard colours |

---

## 4. What customers can do
- Browse, filter and search the shop.
- On a variable product, pick the options (e.g. metal and size). Price, SKU, stock and photo update for that exact variation; combinations that are out of stock or switched off can't be chosen. The variation goes into the bag, the checkout, the order, the emails and the invoice.
- Use coupons. Check out as a guest or with an account, with a separate **billing address** if needed. Cash on Delivery is the payment method for now.
- Register, log in, reset a forgotten password by email, save addresses, see orders and download invoices.
- Keep a wishlist and book appointments.
- **Send a review**, optionally with a **photo**: it is saved as *Pending* and only shown after you approve it. A hidden spam trap, a limit per hour and duplicate checks block abuse.
- Use the contact form: messages go to **Dashboard → Contact messages** and are emailed to the site email.

---

## 5. Going live (production)

> **Vercel, Render or Railway?** Follow **[DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)** — it has the exact steps,
> commands and environment variables for each platform (PostgreSQL + permanent image storage).
> The steps below are for your **own Linux server (VPS)**; [HOSTING_GUIDE.md](HOSTING_GUIDE.md) has the details.

1. A Linux server with Python 3.12+, PostgreSQL (recommended) and nginx.
2. Put the code in `/srv/hdiamond/app`, create a virtualenv in `/srv/hdiamond/venv`, and run `pip install -r requirements.txt`.
3. Create `.env` from `.env.example` and set at least:
   - `DJANGO_SECRET_KEY`: a new long random value. Never reuse the one from your computer.
   - `DJANGO_DEBUG=False`
   - `DJANGO_ALLOWED_HOSTS=hdiamondjewellery.co.uk,www.hdiamondjewellery.co.uk`
   - `DJANGO_CSRF_TRUSTED_ORIGINS=https://hdiamondjewellery.co.uk,https://www.hdiamondjewellery.co.uk`
   - `DATABASE_ENGINE=postgresql` plus the `DB_*` values
   - the SMTP `EMAIL_*` values, and `DJANGO_ADMINS` to receive error emails
   - `LOG_DIR=/var/log/hdiamond` (optional rotating log file)
4. Set up the database and static files:
   ```bash
   python manage.py migrate
   python manage.py setup_site
   python manage.py createsuperuser
   python manage.py collectstatic --noinput
   python manage.py check --deploy
   ```
5. Use the files in `deploy/`:
   - `gunicorn.service`: systemd service running gunicorn
   - `nginx.conf`: serves `/static/` and `/media/` and proxies to gunicorn (add HTTPS with certbot)
   - `backup.sh`: nightly backup (see below)
6. Once HTTPS works on every page, set `DJANGO_HSTS_SECONDS=31536000`.

`collectstatic` uses a WhiteNoise storage that tolerates the `url('hero.avif')` reference inside your original
CSS (it would otherwise stop the deployment). It logs a warning instead of failing.

Static files are served by WhiteNoise as well, so the site also works on simple hosts (Render, Railway…).
With `DEBUG=False`, these are switched on automatically:
- secure cookies, HTTPS redirect and clickjacking protection
- friendly 404/500 pages
- email alerts for server errors

### Moving from SQLite to PostgreSQL
```bash
python manage.py backup_data --no-media           # with the OLD (SQLite) settings
# set DATABASE_URL=postgresql://... (or DATABASE_ENGINE=postgresql + DB_* values) in .env
python manage.py migrate_safely
python manage.py loaddata backups/<date_time>/data.json
python manage.py count_records          # compare with the same command on the old database
```

---

---

## Upgrading your live site to V7 (WooCommerce-style admin screens)
Same steps as below: one additive migration. See REPORT-V7.md for what changed.

## Upgrading your live site to V6 (WooCommerce-style products, new product page)
Nothing is deleted or renamed: V6 only adds columns and three small tables (tags, stone options, variation photos).
See REPORT-V6.md for what's new and HOSTING_GUIDE.md for a full server setup.
1. Back up (`python manage.py backup_data`, and `pg_dump` on PostgreSQL). Keep `.env`, `db.sqlite3`, `media/`.
2. Upload the new files (not over your `.env`, database or `media/`), then in the project folder:
   ```bash
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py collectstatic --noinput
   python manage.py check
   ```
3. Reload the web app. Then in the dashboard: *Website → Product page settings* (WhatsApp number, button labels,
   shipping/returns text) and, if you sell stones, *Catalogue → Stone options*.


Nothing is deleted or renamed: V5 only adds columns and two small tables.
1. Back up (`python manage.py backup_data`, and `pg_dump` on PostgreSQL). Keep `.env`, `db.sqlite3`, `media/`.
2. Upload the new files, then in the project folder:
   ```bash
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py import_original_products     # only if you haven't run it before (V4)
   python manage.py setup_site                   # once: adds what the original homepage shows (see REPORT-V5.md)
   python manage.py collectstatic --noinput
   ```
3. Reload the web app, then copy your original images into `static/images/` (section 7).

`setup_site` only ADDS what's missing (the 4 + 4 homepage product cards, the payment-icon rows, the FAQ
entries of your original homepage if you only have the first one, the original image file names). It never
changes or deletes your edits, and runs this step only once.

## Upgrading your live site to V4 (original products)
Same steps as below (backup → upload → `pip install` → `migrate` → `collectstatic` → reload), then:
```bash
python manage.py import_original_products --dry-run   # see what it would do
python manage.py import_original_products
```
If you already created these products by hand (same SKU or name), they are skipped and left untouched.
`purge_demo_data --starter-products` never deletes imported products.

## Upgrading your live V2 site to V3 (e.g. PythonAnywhere)
Your data is safe: V3 only **adds** database columns and tables. Nothing is deleted or renamed.
1. Back up first: `python manage.py backup_data` (on PostgreSQL also run `pg_dump`).
2. Upload the new files over the old project. Keep your `.env`, `db.sqlite3` and `media/` folder.
3. In a console in the project folder (with your virtualenv active):
   ```bash
   pip install -r requirements.txt
   python manage.py migrate          # adds: variation description, featured gallery image, review photo,
                                     #       checkout / wishlist CSS, sign-in / register / wishlist texts
   python manage.py collectstatic --noinput
   ```
4. Reload the web app (PythonAnywhere: **Web** tab → **Reload**).

Any CSS you had written for "Bag & checkout" is copied automatically to the new separate "Checkout"
entry, so nothing on the live site changes.

---

## 6. Backups & restore

```bash
python manage.py backup_data                 # -> backups/<date_time>/ : data.json, media.zip (and db.sqlite3 when using SQLite)
python manage.py backup_data --output D:\backups
```
On a server, `deploy/backup.sh` (run nightly from cron) does the same, plus a native `pg_dump` when
using PostgreSQL. It deletes backups older than `KEEP_DAYS` (30).

**Restore** into a fresh database:
```bash
python manage.py migrate
python manage.py loaddata backups/<date_time>/data.json
# then unzip media.zip into the media/ folder
```
With SQLite you can also just put the backed-up `db.sqlite3` back in place, with the site stopped.
Backups contain customer data: keep them private.

**Updating to a new version:** always back up first. `backup_data` also works *before* `migrate`: it saves a
complete copy of the SQLite database and tells you that the JSON part will be made after the upgrade.
(The simplest backup of all is copying `db.sqlite3` and the `media` folder somewhere safe.)
Then run `pip install -r requirements.txt`, `python manage.py migrate` and `python manage.py collectstatic --noinput`.
Migrations only add tables and columns. Your existing products, customers, orders and reviews are kept,
and approved reviews stay approved.

### Unzipped a new version into a new folder? Your old data comes with it automatically
The first time you double-click `START-WINDOWS.bat` in a new folder, it looks for your old project folder
next to it and asks: *"Bring your old products, attributes, photos, customers and orders here? [Y/n]"* —
press Enter. It copies the old `db.sqlite3` and `media` photos (the old folder is only read) and upgrades them.
By hand, or when the old folder is somewhere else:

```bash
python manage.py bring_old_data "C:\Users\you\Music\old-hdiamond-folder"
```

### "Conflicting migrations detected" when upgrading
This means the old database was already changed by a **different** upgraded version of the project.
Don't run `makemigrations --merge`. Instead, unzip this version into a **new, empty folder** and double-click
**`UPGRADE-FROM-OLD-DATABASE.bat`** there (before `START-WINDOWS.bat`). It asks for your old database and old folder
(press Enter for `D:\hdiamond-backup\db.sqlite3` and `D:\hdiamond-jewellery`) and does everything below for you.

The same by hand:

```bash
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python manage.py import_old_database D:\hdiamond-backup\db.sqlite3
```

The import:
- only **reads** the old file and never changes it
- copies everything: accounts with their passwords, products, orders, payments, reviews (approved and rejected
  stay as they were), appointments, wishlists, coupons, settings and pages
- upgrades the result to this version
- lists anything that only the other version had (it stays in the old file)

Then copy the old `media` folder (and `static\images`) into the new folder and start with `START-WINDOWS.bat`.

---

## 7. Images (automatic)

Your original image files are not in the ZIP. Copy them from your old website into `static/images/`
with the **same file names** (the full list is in `static/images/PUT-YOUR-IMAGES-HERE.txt`), for example
`hero.avif`, `h-diamond-logo-B6GJXuLm.webp`, `round-DOH6jLY6.avif`, `gold (1).png`, `style-trilogy-BUG4BXa5.jpg`.

**That's all.** The next time any page of the website is opened, each file is put in its original place:
logo, hero, homepage cards, ring styles, shapes, colour swatches, workshop and "London jewellery house"
photos, payment icons, the 8 homepage product cards, and the products' main pictures and galleries.
No command and no restart needed (on a live server too, no `collectstatic` needed for these files).

Rules:
- A picture only goes where there is no picture yet. An image you uploaded in the dashboard is never replaced.
- A picture you remove in the dashboard is never added back.
- Each card/shape/colour/icon has an **Original image file** field in the dashboard: type a file name from
  `static/images/` there to use a different picture (clear the uploaded picture first).

You can also run it by hand (it then lists any file names still missing):
```bash
python manage.py setup_site --attach-images
```

---

## 7a. Your original products (one-time import)

`original-site/` holds your original `index.html` and `singleproduct.html` (unchanged). They are the
source of truth for the first product catalogue. The 8 product cards in them are **2 real products**
(the same card is repeated): **Amelina Solitaire Engagement Ring** (SKU `005-ROUND`, Engagement
favourites) and **Valeria Oval Solitaire Engagement Ring** (New this season).

The import runs by itself the first time `setup_site` runs (every start script does this). Run it by hand:
```bash
python manage.py import_original_products --dry-run   # report only, saves nothing
python manage.py import_original_products             # import + report (CREATED / UPDATED / SKIPPED)
python manage.py setup_site --no-products              # set the site up WITHOUT importing the products
```
Safe to run any number of times:
- never creates a duplicate (stable SKU and slug; a product with the same SKU or name is left alone)
- never changes a product you edited in the dashboard, and never re-creates one you deleted
- never deletes anything; it only adds missing pictures

**Pictures:** copy these files from your old site into `static/images/`, then run the import again
(or `setup_site --attach-images`):
`1789740463860-005-ROUND-Gold-1.jpg`, `1789740463877-005-ROUND-Gold-2.jpg`,
`1789740463884-005-ROUND-Gold-3.jpg`, `1789740463902-005-ROUND-Gold-4.jpg`, `style-trilogy-BUG4BXa5.jpg`.
The report lists any that are still missing. A picture you remove in the dashboard is never added back.

**Check in the dashboard** (Products → edit), because the HTML did not contain them:
- Valeria has no SKU in the HTML → it was given `HD-VALERIA-OVAL-SOLITAIRE` (change it if you like)
- Valeria has no ring sizes or delivery time in the HTML → empty; add them
- Valeria uses the same 4 gallery photos as Amelina, exactly as your HTML does
- No stock numbers in the HTML → both are **Made to order** with stock 0 (customers can buy; your
  stock never goes negative). Untick "Made to order" and enter stock if you hold them ready-made.
- Colour and size are choices on the product (no price differences in the HTML), so no variations were created.

---

## 8. Good to know
- **Emails** are printed in the terminal until you set the SMTP values in `.env`.
- **Payments:** Cash on Delivery works now. An order shows "Paid" only after you record the payment.
  Card gateways plug into `apps/orders/payments.py`, which explains how. Card numbers are never stored.
- **Animations:** `static/js/file.js` is your original file, unchanged. GSAP is loaded from cdnjs exactly as before.
- **Tests:** `python manage.py test apps` runs 107 automated tests.

## Project structure
```
config/              settings, main URLs
apps/products/       products, attributes, variations, categories, colours, shapes, sizes, reviews, shop pages
apps/website/        site settings, homepage + homepage sections, page texts, pages, custom CSS, menus, FAQs, contact
                     (+ commands: setup_site, purge_demo_data, backup_data, ensure_admin)
apps/cart/           shopping bag + coupons
apps/orders/         checkout, orders, payments, refunds, notes, PDF invoices
apps/customers/      registration, login, password reset, account, addresses
apps/wishlist/  apps/appointments/  apps/blog/
apps/dashboard/      the admin dashboard (views*.py, forms.py, theme model, tests/)
templates/           frontend/ (home_sections/), products/, cart/, orders/, accounts/, dashboard/, 404/500 pages
static/css/          style.css & style2.css (your originals, unchanged), site-extra.css, shop.css, dashboard.css
static/js/file.js    your original animation file (unchanged)
static/images/       ← your image files go here
deploy/              nginx, gunicorn and backup examples
media/               uploaded images (created automatically)
```
#   h d i a m o n d - p r o j e c t - 2 0 2 6  
 