#!/usr/bin/env bash
# H Diamond Jewellery - one-click start (Mac / Linux).  Run:  bash start-mac-linux.sh
set -e
cd "$(dirname "$0")"
# Prefer Python 3.12 (the version the live site uses), then 3.13, then any Python 3.
PY=$(command -v python3.12 || command -v python3.13 || command -v python3 || command -v python)
[ -z "$PY" ] && { echo "Install Python 3.10+ from https://www.python.org/downloads/"; exit 1; }
[ -x .venv/bin/python ] || "$PY" -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip --quiet
python -m pip install -r requirements.txt --quiet
if [ ! -f .env ]; then
  python -c "import secrets,pathlib; t=pathlib.Path('.env.example').read_text(); pathlib.Path('.env').write_text(t.replace('replace-with-a-long-random-string', secrets.token_urlsafe(50)))"
fi
# New folder? Offers to bring the database and photos of your old project folder (next to this one).
python manage.py bring_old_data --auto

python manage.py migrate --noinput
python manage.py setup_site            # loads original website texts and the products from your original HTML once; never creates customers/orders/reviews
python manage.py ensure_admin          # asks YOU to create the admin login the first time
echo ""
echo "  Website:          http://127.0.0.1:8000/"
echo "  Admin (sign in):  http://127.0.0.1:8000/account/login/"
echo "  Login:            the admin username/password you created"
( sleep 2; (open http://127.0.0.1:8000/account/login/ 2>/dev/null || xdg-open http://127.0.0.1:8000/account/login/ 2>/dev/null || true) ) &
python manage.py runserver 127.0.0.1:8000
