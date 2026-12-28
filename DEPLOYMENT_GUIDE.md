# Deployment guide — Vercel, Render and Railway

This guide puts the H Diamond Jewellery website online with:

- **PostgreSQL** for all data (products, orders, customers, reviews…). Never SQLite online.
- **A permanent bucket** for uploaded images (product photos, galleries, variation photos, review photos,
  homepage and banner pictures). Images survive every redeploy and restart.
- **Python 3.12** everywhere (set in `.python-version`; read by Vercel, Render and Railway).

The same project works on all three platforms. **Pick one.** Recommended order for a shop:
**Render** or **Railway** (classic always-on server, migrations run automatically, no upload size limit),
then **Vercel** (serverless; works, but has the limits listed in section 7).

Commands are given for **Windows PowerShell** (your computer) and **Mac/Linux** where they differ.
Lines starting with `#` are comments; don't type them.

---

## 0. What you will need

| Account | Why | Cost |
|---|---|---|
| GitHub | All three platforms deploy from a GitHub repository | Free |
| Cloudflare (R2) | Permanent storage for uploaded images | Free up to 10 GB, no download fees |
| **One** of: Render, Railway, Vercel (+ Neon) | Runs the website and the PostgreSQL database | See section 7 |
| Your domain registrar | Point `hdiamondjewellery.co.uk` at the platform | — |

On your computer: Python 3.12 (https://www.python.org/downloads/), Git (https://git-scm.com/downloads), and
for backups the PostgreSQL command-line tools (https://www.postgresql.org/download/).

---

## 1. Security first (do this once)

1. **Rotate the secret key.** The `.env` file that was in your ZIP contained a real `DJANGO_SECRET_KEY`. Treat it as
   leaked. Never use it online. Each platform gets its own new key (Render generates one automatically; for the
   others generate one with the command below). Also replace the key in your local `.env`:
   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(50))"
   ```
2. **Change your admin password** after going live (Dashboard › Password). The `db.sqlite3` in the ZIP contains
   your admin account's password hash, so anyone with that ZIP could try to guess it.
3. That `.env` contained **no** database password, e-mail password or cloud keys, so nothing else needs rotating.
4. `.env`, `db.sqlite3`, `media/`, `backups/` and `staticfiles/` are in `.gitignore`: they are never uploaded.

## 2. Put the project on GitHub

Open PowerShell **in the project folder** (the folder that contains `manage.py`):
```powershell
git init
git add .
git status            # check: .env, db.sqlite3 and media/ must NOT be in the list
git commit -m "H Diamond Jewellery - production ready"
```
Create an **empty private** repository on https://github.com/new (e.g. `hdiamond-website`), then:
```powershell
git branch -M main
git remote add origin https://github.com/YOUR-GITHUB-NAME/hdiamond-website.git
git push -u origin main
```

## 3. Create the image bucket (Cloudflare R2)

1. https://dash.cloudflare.com › **R2 Object Storage** › **Create bucket** › name `hdiamond-media`, location
   *Europe* (or Automatic) › Create. Leave it **private** (the site uses signed links).
2. R2 › **Manage R2 API Tokens** › **Create API token** › permission **Object Read & Write**, *Apply to specific
   bucket* › `hdiamond-media` › Create.
3. Copy these four values (the secret is shown only once):

| Variable | Value |
|---|---|
| `AWS_ACCESS_KEY_ID` | "Access Key ID" from the token page |
| `AWS_SECRET_ACCESS_KEY` | "Secret Access Key" from the token page |
| `AWS_S3_ENDPOINT_URL` | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` (shown on the token page / bucket settings) |
| `AWS_STORAGE_BUCKET_NAME` | `hdiamond-media` |

Plus `MEDIA_STORAGE=s3` and `AWS_S3_REGION_NAME=auto`.

*Optional (faster images):* R2 › bucket › Settings › **Custom Domains** › add `media.hdiamondjewellery.co.uk`,
then also set `AWS_S3_CUSTOM_DOMAIN=media.hdiamondjewellery.co.uk` and `AWS_QUERYSTRING_AUTH=False`.

*Other providers work the same way* (AWS S3: leave `AWS_S3_ENDPOINT_URL` empty and set the region, e.g.
`eu-west-2`; Backblaze B2, DigitalOcean Spaces, Supabase Storage, Wasabi: use their S3 endpoint).

---

## 4A. Render

**What the repository already contains:** `render.yaml` (web service + PostgreSQL), `.python-version`,
`gunicorn.conf.py`, `/healthz/` health check.

| Setting | Value (already in `render.yaml`) |
|---|---|
| Build command | `pip install --upgrade pip && pip install -r requirements.txt && python manage.py collectstatic --noinput` |
| Database | Neon PostgreSQL: `DATABASE_URL` = Neon connection string (pooled or direct; migrations/import use the direct host automatically, see `NEON_USE_POOLER`) |
| Pre-deploy command | `python manage.py migrate_safely && python manage.py import_seed_once` |
| Start command | `gunicorn config.wsgi:application -c gunicorn.conf.py` |
| Health check path | `/healthz/` |
| Python | 3.12 (from `.python-version`) |

Steps:
1. https://dashboard.render.com › **New › Blueprint** › connect GitHub › pick `hdiamond-website` › **Apply**.
2. Render asks for the values marked `sync: false`: `DJANGO_ALLOWED_HOSTS` (e.g.
   `hdiamondjewellery.co.uk,www.hdiamondjewellery.co.uk`) and the four bucket values from section 3.
   `DATABASE_URL` and `DJANGO_SECRET_KEY` are filled in automatically.
3. Wait for the first deploy ("Live"). Open `https://<your-service>.onrender.com/healthz/` → `{"status": "ok"}`.
4. Your existing data and images: on Render this is automatic on the first deploy if you uploaded the photos and
   the `data.json` export **before** step 1 (see `RENDER-GUIDE-ROMAN-URDU.md`, steps 2–5, and section 5 below).
5. Domain: service › Settings › **Custom Domains** › add `hdiamondjewellery.co.uk` and `www…`, then create the DNS
   records Render shows at your registrar. HTTPS certificates are automatic.

Migrations (and, on the first deploy only, the seed import) run in the pre-deploy step, before the new version
gets traffic (`migrate_safely` uses a database lock, so two instances
never migrate at the same time). If a migration fails, the new version does not go live; the old one keeps running
and the error is in the deploy log.

*Plans:* `render.yaml` uses the paid **starter** web plan. The database is your **Neon** PostgreSQL (not created by Render); check its restore window in Neon. Free plans
do not work here: the free web service has no pre-deploy step and sleeps when idle.

## 4B. Railway

**Already in the repository:** `railway.json`, `.python-version`, `gunicorn.conf.py`, `/readyz/` health check.

| Setting | Value (already in `railway.json`) |
|---|---|
| Builder | Railpack (installs `requirements.txt` with Python 3.12) |
| Build command | `python manage.py collectstatic --noinput` |
| Pre-deploy command (migrations) | `python manage.py migrate_safely` |
| Start command | `gunicorn config.wsgi:application -c gunicorn.conf.py` |
| Health check path | `/readyz/` (checks the database too) |

Steps:
1. https://railway.com/new › **Deploy from GitHub repo** › `hdiamond-website`.
2. In the project: **+ Create › Database › PostgreSQL**.
3. Click the web service › **Variables** › **Raw Editor**, paste and fill in:
   ```
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   DJANGO_SECRET_KEY=<new 50-character key from section 1>
   DJANGO_DEBUG=False
   DJANGO_ALLOWED_HOSTS=hdiamondjewellery.co.uk,www.hdiamondjewellery.co.uk
   MEDIA_STORAGE=s3
   AWS_STORAGE_BUCKET_NAME=hdiamond-media
   AWS_ACCESS_KEY_ID=<from section 3>
   AWS_SECRET_ACCESS_KEY=<from section 3>
   AWS_S3_ENDPOINT_URL=https://<ACCOUNT_ID>.r2.cloudflarestorage.com
   AWS_S3_REGION_NAME=auto
   ```
   (`${{Postgres.DATABASE_URL}}` is typed exactly like that; Railway fills in the real address.)
4. Service › Settings › Networking › **Generate Domain** (gives `xxx.up.railway.app`, allowed automatically).
5. Deploy. The pre-deploy step runs the migrations; Railway only switches traffic once `/readyz/` answers 200.
6. Move your data and images: **section 5** (use the Postgres service's **`DATABASE_PUBLIC_URL`** from your computer).
7. Domain: Settings › Networking › **Custom Domain** › add yours › create the CNAME record shown.

## 4C. Vercel

**Already in the repository:** `vercel.json` (function timeout 60 s), `.vercelignore`, `.python-version`.
Vercel detects Django from `manage.py`, reads `WSGI_APPLICATION = "config.wsgi.application"`, runs
`collectstatic` itself and serves `/static/` from its CDN.

| Setting | Value |
|---|---|
| Framework preset | Django (detected automatically — leave Build/Install/Output commands empty) |
| Entry point | `config/wsgi.py` (`application`) |
| Static files | collected by Vercel during the build, served by Vercel's CDN |
| Database | Neon (Vercel Marketplace) or any PostgreSQL with SSL |
| Migrations | automatic during the production build, after a database backup — see step 6 |

Steps:
1. https://vercel.com/new › import `hdiamond-website`. **Before** clicking Deploy, open *Environment Variables*.
2. Database: Vercel › **Storage › Create Database › Neon** (or create one at https://neon.tech). Copy the
   **pooled** connection string (host contains `-pooler`).
3. Add these Environment Variables (for **Production**; also **Preview** only if you use a separate preview database):
   ```
   DATABASE_URL=postgresql://...-pooler....neon.tech/neondb?sslmode=require
   DB_DISABLE_SERVER_SIDE_CURSORS=True
   DJANGO_SECRET_KEY=<new 50-character key>
   DJANGO_ALLOWED_HOSTS=hdiamondjewellery.co.uk,www.hdiamondjewellery.co.uk
   MEDIA_STORAGE=s3
   AWS_STORAGE_BUCKET_NAME=hdiamond-media
   AWS_ACCESS_KEY_ID=<from section 3>
   AWS_SECRET_ACCESS_KEY=<from section 3>
   AWS_S3_ENDPOINT_URL=https://<ACCOUNT_ID>.r2.cloudflarestorage.com
   AWS_S3_REGION_NAME=auto
   ```
   All of them must exist **before** the build: the build stops with a clear message if `DATABASE_URL` or the bucket
   values are missing (on purpose — otherwise the site would lose data).
4. **Create the tables before the first deploy** (step 6 commands), then click **Deploy**.
5. Open `https://<project>.vercel.app/healthz/` → `{"status": "ok"}`; `/readyz/` also checks the database.
6. Migrations run by themselves: `pyproject.toml` › `[tool.vercel.scripts]` calls `python manage.py vercel_release` in
   every **production** build. When migrations are waiting it first copies all tables into a private schema of the same
   database (`backup_<date>_<time>`), then runs `migrate_safely`. If anything fails the build stops and the old version
   stays online. Preview builds never touch the database. If you ever set your own Build Command in Vercel, it replaces
   this step: include `python manage.py vercel_release` in it. Old backups: `DROP SCHEMA backup_… CASCADE;` in the Neon
   SQL editor when you no longer need them.
   By hand (any time): `DATABASE_URL="postgresql://..." python manage.py migrate_safely`
7. Move your data and images: **section 5**. Domain: Project › Settings › **Domains** › add yours.

---

## 5. Move your existing data and images (once, right after the first deploy)

**Render (V10): automatic.** Upload the photos (step 4 below, with your local upgraded database) and the export
(`python manage.py import_seed_once --upload backups\<date_time>\data.json`) before the first deploy. The
pre-deploy step `import_seed_once` then imports it into the empty PostgreSQL database in one transaction, checks
every row and photo, and does nothing on later deploys. After it succeeds, remove the export with
`python manage.py import_seed_once --delete-seed` (with `DATABASE_URL` = the live database) or in the R2 dashboard.
Step-by-step: `RENDER-GUIDE-ROMAN-URDU.md`. The manual steps below are for Railway and Vercel.

Do this **before customers use the new site** (the import is for an empty, freshly migrated database).
Run everything in the project folder on your computer, with your virtual environment active
(`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on Mac/Linux).

**1. Export your local data (SQLite) — makes `backups\<date_time>\data.json`:**
```powershell
python manage.py backup_data
python manage.py count_records > counts-local.txt
```

**2. Point this terminal at the live database and bucket** (values from your platform and section 3;
Render: your Neon connection string; Railway: *DATABASE_PUBLIC_URL*; Vercel: Neon direct URL):
```powershell
$env:DATABASE_URL="postgresql://USER:PASSWORD@HOST:PORT/DBNAME?sslmode=require"
$env:MEDIA_STORAGE="s3"
$env:AWS_STORAGE_BUCKET_NAME="hdiamond-media"
$env:AWS_ACCESS_KEY_ID="..."
$env:AWS_SECRET_ACCESS_KEY="..."
$env:AWS_S3_ENDPOINT_URL="https://<ACCOUNT_ID>.r2.cloudflarestorage.com"
$env:AWS_S3_REGION_NAME="auto"
```
Mac/Linux: the same lines as `export NAME="value"`.

**3. Create the tables (if the platform hasn't yet), import, and compare:**
```powershell
python manage.py migrate_safely
python manage.py loaddata backups\<date_time>\data.json
python manage.py count_records > counts-live.txt
Compare-Object (Get-Content counts-local.txt) (Get-Content counts-live.txt)   # Mac/Linux: diff counts-local.txt counts-live.txt
```
The compare command must print **nothing** (no differences). (Tested: 265 records moved from SQLite to PostgreSQL, field-for-field identical.)

**4. Copy your images to the bucket — same file names, so no image path changes:**
```powershell
python manage.py upload_media_to_storage --dry-run     # shows what will be copied
python manage.py upload_media_to_storage               # copies; never overwrites or deletes anything
python manage.py upload_media_to_storage --verify      # "All N picture(s) used by the database are in storage."
```

**5. Close the terminal** (so these settings don't stay active), open the live site and check a few products.

**Starting with an empty database instead?** Run `python manage.py setup_site` once (same terminal set-up as
step 2): it loads your original website texts, layout and the products from your original HTML — never customers,
orders or reviews. Then create your login with `python manage.py createsuperuser` (you choose the password).

---

## 6. Environment variables — complete list

| Variable | Render | Railway | Vercel | Notes |
|---|---|---|---|---|
| `DJANGO_SECRET_KEY` | auto (blueprint) | **required** | **required** | 50 random characters |
| `DATABASE_URL` | auto (blueprint) | `${{Postgres.DATABASE_URL}}` | **required** (Neon) | PostgreSQL only |
| `DJANGO_ALLOWED_HOSTS` | your domains | your domains | your domains | platform address added automatically |
| `MEDIA_STORAGE` | `s3` | `s3` | `s3` | required on all three |
| `AWS_STORAGE_BUCKET_NAME` / `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | required | required | required | section 3 |
| `AWS_S3_ENDPOINT_URL` / `AWS_S3_REGION_NAME` | R2: endpoint / `auto` | same | same | empty endpoint = AWS |
| `DB_DISABLE_SERVER_SIDE_CURSORS` | — | — | `True` with Neon pooler | |
| `DJANGO_DEBUG` | `False` | `False` | not needed | always forced off on platforms |
| `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | optional | optional | optional | without them e-mails go to the log only |
| `DEFAULT_FROM_EMAIL`, `DJANGO_ADMINS`, `SERVER_EMAIL` | optional | optional | optional | `DJANGO_ADMINS` gets error e-mails |
| `AWS_S3_CUSTOM_DOMAIN`, `AWS_QUERYSTRING_AUTH` | optional | optional | optional | public image domain |
| `DJANGO_HSTS_SECONDS` | default 1 year | default 1 year | default 1 year | `0` to switch off |
| `GUNICORN_WORKERS`, `GUNICORN_TIMEOUT` | optional | optional | — | defaults 2 / 60 s |
| `LOG_LEVEL` | optional | optional | optional | default `INFO` |

Set automatically by the platforms (don't add them): `RENDER`, `RENDER_EXTERNAL_HOSTNAME`, `PORT`,
`RAILWAY_*`, `VERCEL`, `VERCEL_URL`. Every variable is explained in `.env.example`.

## 7. Platform limits — what to know

| | Render | Railway | Vercel |
|---|---|---|---|
| Runs as | Always-on server (Gunicorn) | Always-on server (Gunicorn) | Serverless function |
| Migrations | automatic on deploy | automatic (pre-deploy) | **manual**, from your computer (section 4C step 6) |
| Largest upload per save | no practical limit (15 MB per photo) | same | **4.5 MB per request** (see below) |
| First request after idle | instant (paid plan) | instant | can take a few seconds (cold start) |
| Commercial use | yes | yes | needs the **Pro** plan (Hobby is non-commercial only) |

**Vercel upload limit (platform rule, cannot be raised):** Vercel refuses any request larger than 4.5 MB. On Vercel
the dashboard and review forms therefore shrink large photos **in the browser** before sending (to at most
2400 px on the long side, high quality) — tested: three 8 MB photos were saved fine. If a save is still too big,
a message asks you to upload fewer photos at a time. On Render and Railway photos are uploaded unchanged.

Not affected on any platform: products, variations, galleries, cart, checkout, orders, invoices (PDF), reviews,
appointments, journal and the whole dashboard work the same everywhere.

## 8. Backups and restore

**Platform backups:** Render paid PostgreSQL keeps daily backups (Dashboard › database › Backups); Railway: Postgres
service › Backups (enable a schedule); Neon: point-in-time restore. Turn these on.

**Your own copy (recommended monthly and before big changes)** — in a terminal set up as in section 5 step 2:
```powershell
python manage.py backup_data --output D:\hdiamond-backups
```
This saves `data.json` (all data) and `media.zip` (every picture the database uses, downloaded from the bucket).
A native PostgreSQL dump as well (needs the PostgreSQL tools):
```powershell
pg_dump -Fc --no-owner "postgresql://USER:PASSWORD@HOST:PORT/DBNAME?sslmode=require" -f hdiamond-2026-12-09.pgdump
```

**Restore — always into a NEW, empty database, never over the live one:**
1. Create a new PostgreSQL database on the platform and copy its URL.
2. Either `pg_restore --no-owner --dbname "NEW_DATABASE_URL" hdiamond-2026-12-09.pgdump`
   or (with `DATABASE_URL` set to the new database) `python manage.py migrate_safely` then
   `python manage.py loaddata D:\hdiamond-backups\<date_time>\data.json`.
3. Check with `python manage.py count_records`, then change the site's `DATABASE_URL` to the new database and redeploy.
4. Images: unzip `media.zip` and run `python manage.py upload_media_to_storage --source <unzipped folder>`
   (copies only missing files; never overwrites).

Nothing in this project ever drops, resets or recreates a database, and deployments never create demo data or admin
accounts.

## 9. Updating the website later

1. Change and test on your computer (`python manage.py test`).
2. `git add . && git commit -m "what changed" && git push`.
3. Render and Railway deploy automatically (migrations included). Vercel too: it backs up the database and
   applies new migrations during the production build (section 4C step 6).
4. Check `https://<your-domain>/readyz/` → `{"status": "ok", "database": "ok"}`.
5. Something wrong? Render: *Manual Deploy › Rollback*; Railway: deployment › *Rollback*; Vercel: deployment ›
   *Promote to Production* on the previous one. Database data is never touched by a rollback.

## 10. Troubleshooting

| You see | Cause and fix |
|---|---|
| Build log: `DATABASE_URL is not set. SQLite cannot be used on …` | Add `DATABASE_URL` (section 4). |
| Build log: `Uploaded images would be deleted…` / `Vercel cannot keep uploaded images` | Add `MEDIA_STORAGE=s3` + the `AWS_*` values (section 3). |
| `DJANGO_SECRET_KEY must be set` / `is a placeholder` | Add a new 50-character key (section 1). |
| "Bad Request (400)" in the browser | Your domain is missing from `DJANGO_ALLOWED_HOSTS`. |
| "403 CSRF verification failed" | Open the site via `https://` and the exact domain in `DJANGO_ALLOWED_HOSTS`. |
| "We'll be back in a moment" page (503) | The database can't be reached. `/readyz/` shows `database: unavailable`; the full error is in the platform log. Check the database service and `DATABASE_URL`. The site recovers by itself when the database is back. |
| Images missing after the move | `python manage.py upload_media_to_storage --verify` lists missing files; run it without `--verify`. |
| `relation … does not exist` | Migrations not applied: `python manage.py migrate_safely` (Vercel: section 4C step 6). |
| Neon/Supabase: `prepared statement … does not exist` / cursor errors | Set `DB_DISABLE_SERVER_SIDE_CURSORS=True`. |
| Upload error on Vercel (413) | Photos too large for one request: upload fewer at a time. |

Logs: Render › service › Logs; Railway › deployment › Logs; Vercel › project › Logs. Every server error is logged
with its full details (and e-mailed to `DJANGO_ADMINS` when e-mail is set up); visitors never see technical details.

## 11. What still needs you (cannot be done from the code)

- Creating the GitHub, Cloudflare and platform accounts, and choosing paid plans.
- Entering the environment variables (secret key, database URL, bucket keys) — they must never be in the code.
- Pointing your domain's DNS records at the platform.
- SMTP details if the site should send real e-mails (order confirmations, password resets).
- Running section 5 once to move your current data and images.
- Changing your admin password after going live (section 1).

## Signing in as the owner

There is no admin sign-in form. Everything under `/dashboard/` and `/django-admin/` answers “Access denied” (403) unless
the owner is signed in. Sign in on the normal customer page, `/account/login/`; you are then taken to the dashboard.
Bookmark `/account/login/?next=/dashboard/`. The same 403 page appears when your session has ended: sign in again there.

## Online payments

1. Open Dashboard › Payments › Add. Enter the country your merchant account is really registered in, and the **test** keys.
2. Copy the webhook address from that page to your account at the provider.
3. Switch it on. In test mode only you see it at the checkout. Finish one test order.
4. Enter the live keys, tick "Live mode" and "My merchant account is approved", and save.

Keys belong only in the dashboard, not in environment variables or in GitHub. They are encrypted with
`DJANGO_SECRET_KEY`: after changing that value, enter the keys again. If Vercel's bot protection stops webhooks (the
provider reports 403 or 429), add a firewall rule in Vercel that lets `/payments/webhook/` through. Refunds are made at the
provider and then recorded on the order.

## Owner email recovery

First try the normal ways: signed in or knowing the password, use Dashboard › Settings › Owner email settings (the old
mailbox is not needed). Password forgotten but the mailbox works: “Forgot your password?” on the website's normal sign-in page (`/account/login/`).

Only when BOTH are lost, run this on a computer with the project, with the production `DATABASE_URL`, `DJANGO_SECRET_KEY`
and `EMAIL_*` settings in its environment (they are in your hosting account; never put them in a file you commit):

    python manage.py recover_owner_email new@address.com

It sends a code to the new address and asks for it. A wrong or expired code changes nothing. Afterwards every device is
signed out and the old password no longer works: choose a new one with “Forgot your password?”. `--account <username>`
names the superuser when no owner is recorded yet.

A second superuser made with `createsuperuser` is refused by the dashboard while an owner is recorded.
