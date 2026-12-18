# Test report — V8 production release (9 December 2026)

All results below were produced by actually running the commands on the finished code, in a **fresh virtual
environment** installed only from `requirements.txt` (Python 3.12.16; the suite was also run on Python 3.13),
not from the `.venv` in your ZIP. Nothing here is estimated.

Test environment: Linux, PostgreSQL 16, Google Chrome (Playwright) for browser tests, and an S3-compatible
emulator (moto) standing in for Cloudflare R2. **Not available:** real Vercel / Render / Railway / Cloudflare
accounts — those platforms were simulated as described in section 4, and section 6 lists what could only be
verified on the real platforms.

## 1. Django checks
| Command | Result |
|---|---|
| `python manage.py check` (local, SQLite) | **No issues** |
| `python manage.py check --deploy` (production settings, `DEBUG=False`, PostgreSQL, bucket) | 2 advisory warnings only: W005 `SECURE_HSTS_INCLUDE_SUBDOMAINS`, W021 `SECURE_HSTS_PRELOAD` — left off on purpose (see CHANGELOG "Known") |
| `python manage.py makemigrations --check --dry-run` | **No changes detected** (SQLite and PostgreSQL) |
| `python manage.py migrate --check` | **OK** on your shipped `db.sqlite3` and on PostgreSQL |
| `python manage.py collectstatic --noinput` (WhiteNoise manifest) | **201 files copied, 497 post-processed**; 7 known harmless warnings (CHANGELOG "Known") |
| `collectstatic` with Vercel settings | **201 files copied** |
| `pip install -r requirements.txt` + `pip check` (clean Python 3.12 and 3.13 venvs) | **Installed, no broken requirements** |

## 2. Automated test suite (233 tests: 210 existing + 23 new)
| Database | Command | Result |
|---|---|---|
| SQLite | `python manage.py test --parallel 4` (final code, run 3×) | **Ran 233 — OK** (1 skipped: needs a second DB file) |
| PostgreSQL 16 | `python manage.py test --parallel 4` | **Ran 233 — OK** (3 skipped: SQLite-file-only commands) |
| SQLite, Python 3.13 | `python manage.py test --parallel 4` | **Ran 233 — OK** |

Before the fix, parallel runs failed at random (shared temporary media folder) and every run added ~330 files to
your real `media/`. After: `media/` still holds exactly your 74 files after all runs.

The 210 existing tests cover products, variations, galleries, attributes, prices/sale prices/stock/SKU, cart,
checkout, orders, invoices, refunds, customers, reviews and moderation, appointments, journal, pages, homepage
builder and the dashboard. New tests (`apps/website/tests.py`): health checks (internal host over HTTP, database
down → 503 without details), outage page + logging, other errors not hidden, unknown host still refused (400 —
previously crashed with 500), `migrate_safely`, media copy with identical names / never overwriting / verify /
bucket backup, "Choose options" removed + "Quick add" kept, upload-limit script only with a limit, and production
settings in a clean interpreter for Vercel, Render, Railway (DEBUG forced off, SQLite refused, temporary media
refused, secret-key checks, `DATABASE_URL` parsing incl. `%40` in passwords and `sslmode`, CSRF origins, HSTS).

## 3. Your real data: SQLite → PostgreSQL
Using a copy of your `db.sqlite3`: `backup_data` → `migrate_safely` on an empty PostgreSQL → `loaddata`.
- **265 records** in both; per-table counts identical (44 tables); a full re-export compared **field-for-field
  identical**.
- New records get correct IDs afterwards (sequences reset).
- Your 74 images copied to the bucket with `upload_media_to_storage`: dry-run 74, copied 74, `--verify` "All 74 …
  in storage", re-run "0 copied, 74 already in storage" (never overwrites).

## 4. Production server tests (Gunicorn, `DEBUG=False`, PostgreSQL, bucket)
### Platform simulations (platform environment variables set, clean install)
| Platform | Steps run | Result |
|---|---|---|
| Render | build (`collectstatic`), start (`migrate_safely && gunicorn`) on an empty DB | Migrations applied, Gunicorn on `0.0.0.0:$PORT`; `/healthz/` 200 on an internal host; home 200 via HTTPS proxy header; plain HTTP → 301 to HTTPS; unknown host 400; missing page 404; hashed CSS 200; headers HSTS 1 year, X-Frame-Options DENY, nosniff, Referrer-Policy |
| Railway | build, pre-deploy `migrate_safely`, start | `/readyz/` 200 with Host `healthcheck.railway.app`; home 200; second pre-deploy "up to date"; no errors in log |
| Vercel | build `collectstatic` with `VERCEL=1`, then the WSGI app (`config.wsgi.application`) run from a **read-only** copy of the project | `/`, `/shop/`, product page, `/journal/`, `/dashboard/login/`, `/healthz/`, `/readyz/` all 200; preview `*.vercel.app` host accepted; 100 images served from the bucket; connection reuse off; no writes to the project folder |

### Database failure and recovery (PostgreSQL stopped while the site runs)
`/healthz/` 200 · `/readyz/` 503 · `/` and `/shop/` 503 "We'll be back in a moment" · errors logged with full
detail · after restarting PostgreSQL: `/readyz/`, `/`, `/shop/` 200 again without restarting the app.

### Concurrent migrations
Two `migrate_safely` started at the same moment on an empty PostgreSQL: one applied 48 migrations, the other waited
for the lock and reported "up to date". `migrate --check` OK afterwards.

### Browser end-to-end test (Chrome) — **44 passed, 0 failed** (final run on the finished code)
- Homepage, shop, journal, FAQ, contact, appointments, bag, login, register, two product pages: HTTP 200, **no
  failed requests, no broken images, no JavaScript errors** (Google Fonts can't load in the test sandbox, which has
  no internet; ignored).
- Homepage: no "Choose options"; CSS served with hashed names; 87 images loaded from the bucket.
- Customer: register (logged in), add to bag, checkout → order created, invoice PDF downloads, review with photo
  (photo stored in the bucket), appointment request, contact form, logout.
- Dashboard: login; home, products, orders, reviews, customers, attributes, variations pages clean.
- Product: created with main photo + 2 gallery photos (all in the bucket), main photo replaced (new file stored with
  a unique name), gallery photo replaced, gallery photo removed (file deleted from the bucket), shop shows it.
- Orders: order detail, dashboard invoice, status changed to Processing. Reviews: approved.
- `/healthz/` and `/readyz/` 200.

### Vercel upload limit (browser)
With the 4.5 MB limit active, three photos totalling **24.5 MB** (worst case: random-noise images) were shrunk in
the browser and saved (2.5 MB total, all three in the bucket). Real photos keep up to 2400 px.

## 5. Security review
- Source code: no hard-coded secrets, passwords or keys; secrets only from environment variables.
- The ZIP's `.env` held a real `DJANGO_SECRET_KEY` (no database, e-mail or cloud credentials) → **rotate it**
  (DEPLOYMENT_GUIDE section 1). It is not in the new ZIP; `.gitignore` excludes `.env*` (except `.env.example`).
- `db.sqlite3` in the old ZIP contains your admin password hash → change the admin password after going live.
- No Git history was included, so there was none to check.

## 6. Could not be verified here (needs your accounts)
- A real deployment on Vercel, Render and Railway (simulated above with their environment variables, commands and
  read-only filesystem; their build systems themselves were not available).
- Cloudflare R2 itself (tested against an S3-compatible emulator; R2 uses the same S3 API).
- Real e-mail sending (no SMTP credentials; the console backend was used).
- Vercel's automatic `collectstatic` + CDN serving (documented Vercel behaviour; the same `collectstatic` was run
  successfully with Vercel settings).
