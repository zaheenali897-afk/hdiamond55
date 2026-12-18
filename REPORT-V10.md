# V10 report: Render deploy with your old data on the first deploy

Built on V9. No migrations were added or changed. Design, URLs and features are unchanged.

## Important: what was rehearsed, and with which data
Your real old `db.sqlite3`, old `media` folder and domain were **not** provided (the brief still contained the
placeholders). Everything below was rehearsed with a **stand-in old database** built through the real site flows
(admin, variable product with 2 colour variations and their photos, 3 registered customers who placed orders and
wrote reviews, a coupon, an appointment, a custom page and homepage section, `setup_site` content), then rolled
back to the **V8** schema so the upgrade step was real. Domain used: `hdiamondjewellery.co.uk` (from the project).
Cloudflare R2 was replaced by a local S3-compatible server (moto); Render by the same commands, environment
variables and Gunicorn config on PostgreSQL 16 with `RENDER=true`, `DEBUG=False`, HTTPS.

## Changes
| File | Change |
|---|---|
| `apps/website/management/commands/import_seed_once.py` | **New.** One-time import of the `backup_data` export from `private/seed/data.json` in the private bucket (outside `media/`). Runs only if the live database has no users, products or orders. One transaction + PostgreSQL advisory lock + re-check inside the lock. Rows created by migrations are matched by unique fields, singleton id or built-in homepage-section kind and updated in place; foreign keys and many-to-many links are re-pointed; clashing ids get fresh ids. Verifies every row, resets sequences inside the transaction, checks that every referenced photo is in the bucket. Any failure: rollback, non-zero exit, deploy stops. `--upload` (never replaces) and `--delete-seed` (refuses unless the target database already has data). |
| `apps/dashboard/tests/test_import_seed_once.py` | **New.** 8 tests: round trip + second run no-op, seed not read when data exists, sequences (PostgreSQL), migration-row matching with id clash and re-pointed FKs/M2M, rollback on error, invalid export refused, key inside `media/` refused, `SEED_IMPORT=off`. |
| `render.yaml` | `preDeployCommand: migrate_safely && import_seed_once`; start command is Gunicorn only. `DJANGO_ALLOWED_HOSTS` = domain + www. Added `AWS_LOCATION=media`, `SEED_DATA_KEY`. Web plan stays paid (`starter`). |
| `config/settings.py` (Neon, 18 Dec) | Neon hosts: `sslmode=require` by default; `-pooler` host replaced by the direct host unless `NEON_USE_POOLER=True` (then `CONN_MAX_AGE=0` and no server-side cursors). SQLite or a non-PostgreSQL `DATABASE_URL` still stops the site on Render. |
| `render.yaml` (Neon, 18 Dec) | Render database removed; `DATABASE_URL` is `sync: false` (paste the Neon string). |
| `config/storage.py` | `manifest_strict = False`: a missing static file gives one 404 asset instead of a 500 page. |
| `config/settings.py` | `AWS_S3_REGION_NAME=auto` without `AWS_S3_ENDPOINT_URL` stops start-up with a clear message. |
| `.gitignore` | `data.json`, `*.json.gz`, `seed/`, `counts-*.txt`, `*.pem`, `*.key`. |
| Docs | `RENDER-GUIDE-ROMAN-URDU.md` (new), `DEPLOYMENT_GUIDE.md` (Render section), `CHANGELOG.md`. |

## Test results (actual)
- Test suite: **265 tests OK on SQLite** (2 skipped) and **265 OK on PostgreSQL 16** (3 skipped).
- Old data: backup copy made first; the old file's SHA-256 was unchanged afterwards. Copy upgraded V8 → V9/V10
  (`orders 0006`, `products 0013`); `count_records` identical before and after the upgrade (327 records).
- Photos: 73 uploaded, `--verify` "All 73 picture(s) ... are in storage", second run copied 0.
- Deploy 1 on empty PostgreSQL: 327 rows imported, 16 migration-created homepage sections reused (no duplicates).
  `count_records` old vs live: **identical**. Field-by-field comparison of `dumpdata`: **0 differences** in 327 objects.
  Old admin and customer passwords log in.
- Deploy 2: "Seed import not needed; nothing changed." Counts before/after identical. A third run after
  `--delete-seed` also does nothing.
- Two imports started at the same moment: one imported, the other reported "already imported".
- Failures: broken export, missing seed file, seed key inside `media/`, one photo missing from the bucket — each
  stopped with exit code 1 and the database still held only the 16 migration rows.
- HTTP check (HTTPS, `DEBUG=False`, real host header), both deploys: 37 public pages, 283 dashboard pages,
  231 photo loads from the bucket, static assets, and 12 forms (register, login with an old password, wrong
  password, add variation to bag, coupon, checkout, thank-you, invoice PDF, review, contact, appointment, password
  reset, admin login, dashboard new product with photo upload). **No 500 errors.** Status ≥ 400 seen:
  - `400` for an unknown host (`evil.example`) — correct protection.
  - `404` for `/this-page-does-not-exist/` — expected test.
  - `404` for `/journal/ring-size-guide/` — the footer "Ring size guide" links (created by `setup_site`) point to
    a journal post that does not exist in the data. Content gap, not code: create that post or change the link.
  - On deploy 2 the appointment form correctly refused the same slot as deploy 1 ("already booked").
- Rows the new version adds that are not in the old data: none from the import. When pages and the dashboard are
  first opened, the site itself creates `website.SystemPage` (13), `website.CustomStyle` (22) and
  `dashboard.DashboardTheme` (1) default rows.
- `check --deploy`: only W005/W021 (HSTS subdomains/preload, deliberately off) and W009 because Render's generated
  key is 44 characters (256 random bits — strong; Django's warning only checks length).

## Not tested
A real Neon database (Neon's connection-string handling was tested by parsing pooled and direct example URLs; the rehearsal ran on local PostgreSQL 16 — Neon is standard PostgreSQL), real Render, real Cloudflare R2, your real old data, your real domain/DNS/certificates, e-mail sending, and real
browsers (requests were made by a script, so JavaScript was not run in this pass).
