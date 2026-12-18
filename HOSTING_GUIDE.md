# Hosting guide: putting H Diamond Jewellery on your own domain

This project is a standard Django 5.2 application. It runs on any **Linux** server or platform that supports
Python web apps (VPS, cloud servers, PythonAnywhere, Render, Railway…). Ordinary "PHP shared hosting" without
Python support **cannot** run it. Check that your plan says "Python / Django / WSGI supported".

Nothing in the code depends on your own computer: there are no Windows paths and no `localhost` addresses.
All secrets live in `.env`.

---

## 1. Requirements
| What | Version |
|---|---|
| Linux (Ubuntu 22.04/24.04 or Debian 12 recommended) | any modern release |
| Python | 3.12 (pinned in `.python-version`; 3.13 also tested) |
| PostgreSQL | 13 or newer (tested with 16) |
| Nginx | any recent version (on a VPS) |
| Disk | 1 GB + your photos |

Everything Python needs is in `requirements.txt`, with exact versions. That includes Django, Pillow (images),
WhiteNoise (static files), Gunicorn (the live web server) and psycopg (PostgreSQL).

---

## 2. Upload the project
Upload the project folder to the server, for example to `/srv/hdiamond/app`. **Don't upload** your local `.env`,
`db.sqlite3`, `staticfiles/` or `__pycache__/` (the ZIP never contains them).
```bash
sudo adduser --system --group hdiamond
sudo mkdir -p /srv/hdiamond && sudo chown hdiamond:www-data /srv/hdiamond
cd /srv/hdiamond
python3 -m venv venv
source venv/bin/activate                  # activate the virtual environment
pip install --upgrade pip
pip install -r app/requirements.txt
```

## 3. Production database (PostgreSQL)
```bash
sudo -u postgres psql
CREATE USER hdiamond WITH PASSWORD 'choose-a-strong-password';
CREATE DATABASE hdiamond OWNER hdiamond;
\q
```
Many hosts give you a ready database and a single connection line instead. Use it as `DATABASE_URL` (next step).

## 4. Environment variables (`.env`)
```bash
cd /srv/hdiamond/app
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(50))"     # paste the result as DJANGO_SECRET_KEY
nano .env
```
Set at least:
```
DJANGO_SECRET_KEY=<the long random value>
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=hdiamondjewellery.co.uk,www.hdiamondjewellery.co.uk
DJANGO_CSRF_TRUSTED_ORIGINS=https://hdiamondjewellery.co.uk,https://www.hdiamondjewellery.co.uk
DATABASE_URL=postgres://hdiamond:choose-a-strong-password@localhost:5432/hdiamond
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend   (+ EMAIL_HOST, EMAIL_PORT, EMAIL_USE_TLS, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD)
```
Instead of `DATABASE_URL` you can use `DATABASE_ENGINE=postgresql` with `DB_NAME`, `DB_USER`, `DB_PASSWORD`,
`DB_HOST` and `DB_PORT`. Keep `.env` private: `chmod 600 .env`. Never commit it or send it by email.

With `DJANGO_DEBUG=False` these switch on by themselves: HTTPS redirect, secure cookies, protection against
clickjacking and content sniffing, and friendly error pages. Behind Nginx keep `DJANGO_BEHIND_PROXY=True`.

## 5. Database tables, first admin, static files
```bash
source /srv/hdiamond/venv/bin/activate
cd /srv/hdiamond/app
python manage.py migrate                    # creates / upgrades the tables (never deletes your data)
python manage.py setup_site                 # first time only: your original website content and products
python manage.py createsuperuser            # your dashboard login
python manage.py collectstatic --noinput    # copies CSS/JS/images to staticfiles/
python manage.py check --deploy             # production checks
```
`check --deploy` mentions HSTS until you set `DJANGO_HSTS_SECONDS` (step 9). That's expected.

## 6. Media (uploaded photos)
- **Static files** (your CSS, JavaScript and original design images) are in `static/`. `collectstatic` copies them
  to `staticfiles/`, where Nginx or WhiteNoise serves them.
- **Media files** (product, variation, gallery, review and banner photos uploaded in the dashboard) are saved in
  `media/` (`MEDIA_ROOT`) and served at `/media/` (`MEDIA_URL`).
- Coming from your own computer? Copy your local `media/` folder to `/srv/hdiamond/app/media/`. Uploads never move
  by themselves.
- Make it writable by the app: `sudo chown -R hdiamond:www-data media && sudo chmod -R 775 media`.
- Your original website images (`static/images/`) appear on the website automatically (README section 7).
- Prefer a bucket? Set `MEDIA_STORAGE=s3` and the `AWS_*` variables exactly as in DEPLOYMENT_GUIDE.md, then run
  `python manage.py upload_media_to_storage`. Nginx's `/media/` block is then no longer used.
- Vercel / Render / Railway: see **DEPLOYMENT_GUIDE.md** (their disks are temporary, so a bucket is required).

## 7. Gunicorn (the application server)
Never use `runserver` on a live site. Gunicorn's settings are in `gunicorn.conf.py`.
```bash
sudo cp deploy/gunicorn.service /etc/systemd/system/hdiamond.service   # check the paths and user inside
sudo systemctl daemon-reload
sudo systemctl enable --now hdiamond
sudo systemctl status hdiamond
```
Platforms without Nginx (Render, Railway…) use this start command instead:
`gunicorn config.wsgi:application --config gunicorn.conf.py --bind 0.0.0.0:$PORT`. Static files then come from
WhiteNoise; keep `media/` on a persistent disk.

## 8. Nginx and your domain
1. At your domain registrar, point the **A record** of `@` and `www` to your server's IP address.
2. Install the site configuration:
   ```bash
   sudo cp deploy/nginx.conf /etc/nginx/sites-available/hdiamond   # change the domain and paths inside
   sudo ln -s /etc/nginx/sites-available/hdiamond /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   ```
   It serves `/static/` and `/media/` directly and passes everything else to Gunicorn. It allows uploads of up to
   160 MB per save (10 photos of up to 15 MB each).

## 9. HTTPS
```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d hdiamondjewellery.co.uk -d www.hdiamondjewellery.co.uk
```
Certbot renews the certificate automatically. Once every page opens with `https://`, set
`DJANGO_HSTS_SECONDS=31536000` in `.env` and restart: `sudo systemctl restart hdiamond`.

## 10. PythonAnywhere (no Nginx needed)
- **Web app:** in the Web tab choose *Manual configuration*, then *Python 3.12*.
- **Virtualenv:** `/home/<you>/.virtualenvs/hdiamond`.
- **WSGI file:** `config.wsgi` (load `.env` from the project folder; `settings.py` already does this).
- **Static files mapping:** `/static/` → `/home/<you>/app/staticfiles`.
- **Media files mapping:** `/media/` → `/home/<you>/app/media`.
- **Database:** paid plans can use PostgreSQL. On free plans, SQLite works for a small shop.

## 11. Backups and restoring
| What | Command |
|---|---|
| Everything (data + photos) | `python manage.py backup_data` → `backups/<date>/data.json`, `media.zip` |
| PostgreSQL database | `pg_dump -Fc hdiamond > hdiamond-$(date +%F).dump` |
| Photos only | `tar czf media-$(date +%F).tar.gz media/` |
| Nightly, automatic | `deploy/backup.sh` from cron (keeps 30 days) |

**Restore**
```bash
pg_restore --clean --no-owner -d hdiamond hdiamond-2026-12-01.dump     # PostgreSQL dump
#   or:  python manage.py migrate && python manage.py loaddata backups/<date>/data.json
tar xzf media-2026-12-01.tar.gz                                          # photos
```
Keep backups off the server too, and keep them private, because they contain customer data.

## 12. Updating the website safely (never delete the database)
```bash
cd /srv/hdiamond/app
python manage.py backup_data && pg_dump -Fc hdiamond > before-update.dump   # 1. back up
# 2. upload the new files (keep .env, media/ and staticfiles/)
source ../venv/bin/activate
pip install -r requirements.txt                                             # 3. libraries
python manage.py migrate                                                    # 4. only ADDS tables/columns
python manage.py setup_site                                                 # 5. adds new default settings once
python manage.py collectstatic --noinput                                    # 6. new CSS/JS
sudo systemctl restart hdiamond                                             # 7. restart
```

## 13. Common problems
| You see | Fix |
|---|---|
| `Bad Request (400)` | Add the domain to `DJANGO_ALLOWED_HOSTS`. |
| `CSRF verification failed` on forms | Add `https://yourdomain` to `DJANGO_CSRF_TRUSTED_ORIGINS`. |
| Page without styles | Run `collectstatic` and check Nginx's `/static/` path. |
| Uploaded photos don't show | Check Nginx's `/media/` path and that `media/` is writable by the app user. |
| `413 Request Entity Too Large` when saving photos | Raise `client_max_body_size` in Nginx. |
| `502 Bad Gateway` | Gunicorn isn't running: `sudo journalctl -u hdiamond -n 50`. |
| `DJANGO_SECRET_KEY must be set` | `.env` is missing or not readable by the app user. |
| `password authentication failed` | Wrong database user or password in `DATABASE_URL` / `DB_*`. |
| Endless redirect to https | Keep `DJANGO_BEHIND_PROXY=True` and the `X-Forwarded-Proto` line in Nginx. |
| Emails not arriving | Set the SMTP `EMAIL_*` values; the default only prints emails in the log. |

## 14. Security checklist before going live
- `DJANGO_DEBUG=False` and a long random `DJANGO_SECRET_KEY` in `.env` (never in the code, never in a ZIP or Git).
- `.env` readable only by the app user: `chmod 600 .env`.
- A strong admin password; create the admin with `python manage.py createsuperuser` on the server.
- Database password only in `.env`; PostgreSQL not open to the internet (listen on localhost only).
- After HTTPS works everywhere: `DJANGO_HSTS_SECONDS=31536000` (and `DJANGO_HSTS_INCLUDE_SUBDOMAINS=True` only if
  every subdomain is on HTTPS too).
- Run `python manage.py check --deploy`. With HSTS on, the only remaining notice is "HSTS preload", which is optional.

## 15. Testing after going live
1. Open the homepage, a product page and the bag; all photos and styles load (no 404s in the browser console).
2. Sign in to `/dashboard/`, edit a product, upload a photo, save. The photo shows on the shop.
3. Place a test order with "Cash on delivery"/bank transfer, check it appears in the dashboard, then cancel it.
4. Send yourself a password reset email to confirm email works.
5. Run `python manage.py backup_data` once and confirm the backup file is created.
