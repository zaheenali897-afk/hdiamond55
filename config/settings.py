# """
# Settings for the H Diamond Jewellery project.

# Secrets and machine-specific values are read from the .env file
# (see .env.example) so nothing sensitive is hard-coded here.
# On Vercel, set the same values in Project -> Settings -> Environment Variables.
# """
# import os
# import sys
# from pathlib import Path
# from urllib.parse import urlparse

# from django.core.exceptions import ImproperlyConfigured
# from dotenv import load_dotenv

# BASE_DIR = Path(__file__).resolve().parent.parent
# load_dotenv(BASE_DIR / ".env")


# def env_bool(name, default=False):
#     return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


# def env_list(name, default=""):
#     return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


# # ---------------------------------------------------------------------------
# # Hosting platform detection (each platform sets these variables itself)
# # ---------------------------------------------------------------------------
# IS_VERCEL = bool(os.getenv("VERCEL"))                      # Vercel sets VERCEL=1 (build + runtime)
# IS_RENDER = bool(os.getenv("RENDER"))                      # Render sets RENDER=true
# IS_RAILWAY = bool(os.getenv("RAILWAY_ENVIRONMENT_NAME") or os.getenv("RAILWAY_ENVIRONMENT")
#                   or os.getenv("RAILWAY_PROJECT_ID"))       # Railway sets these
# IS_PLATFORM = IS_VERCEL or IS_RENDER or IS_RAILWAY
# PLATFORM_NAME = "vercel" if IS_VERCEL else "render" if IS_RENDER else "railway" if IS_RAILWAY else "server"

# # ---------------------------------------------------------------------------
# # Core
# # ---------------------------------------------------------------------------
# DEBUG = env_bool("DJANGO_DEBUG", False)
# if IS_PLATFORM and DEBUG:
#     # DEBUG on a public host leaks settings and code in error pages. Never allowed on Vercel/Render/Railway.
#     DEBUG = False
#     print("WARNING: DJANGO_DEBUG=True was ignored because this is a hosting platform (DEBUG is forced off).",
#           file=sys.stderr)

# SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "").strip()
# if not SECRET_KEY:
#     if DEBUG:
#         # Only acceptable for local development. Set DJANGO_SECRET_KEY in .env.
#         SECRET_KEY = "dev-only-insecure-key-change-me"
#     else:
#         raise ImproperlyConfigured(
#             "DJANGO_SECRET_KEY must be set (in .env locally, or in your hosting platform's environment "
#             "variables) when DEBUG is off. Generate one with:  "
#             "python -c \"import secrets; print(secrets.token_urlsafe(50))\""
#         )
# elif not DEBUG and (len(SECRET_KEY) < 40 or SECRET_KEY.startswith(("replace-with", "dev-only", "change-me"))):
#     raise ImproperlyConfigured("DJANGO_SECRET_KEY is a placeholder or too short (use 50 random characters).")

# ALLOWED_HOSTS = env_list(
#     "hdiamond.devs.surf",
#     "www.hdiamond.devs.surf",
# )
# CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "")

# # The platform's own address is always allowed, so a first deploy works before you add a custom domain.
# _platform_hosts = []
# if IS_VERCEL:
#     _platform_hosts += [".vercel.app", os.getenv("VERCEL_URL", ""), os.getenv("VERCEL_BRANCH_URL", ""),
#                         os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "")]
# if IS_RENDER:
#     _platform_hosts += [os.getenv("RENDER_EXTERNAL_HOSTNAME", "")]
# if IS_RAILWAY:
#     _platform_hosts += [os.getenv("RAILWAY_PUBLIC_DOMAIN", ""), os.getenv("RAILWAY_STATIC_URL", "")]
# for _host in _platform_hosts:
#     _host = _host.strip().removeprefix("https://").removeprefix("http://").rstrip("/")
#     if _host and _host not in ALLOWED_HOSTS:
#         ALLOWED_HOSTS.append(_host)

# # Every public host you serve also needs to be a trusted HTTPS origin for forms (login, checkout, dashboard).
# # Added automatically so a forgotten DJANGO_CSRF_TRUSTED_ORIGINS does not break every form with "403 CSRF".
# for _host in ALLOWED_HOSTS:
#     if _host in {"*", "localhost", "127.0.0.1", "[::1]"} or not _host:
#         continue
#     _origin = f"https://*{_host}" if _host.startswith(".") else f"https://{_host}"
#     if _origin not in CSRF_TRUSTED_ORIGINS:
#         CSRF_TRUSTED_ORIGINS.append(_origin)

# INSTALLED_APPS = [
#     "django.contrib.admin",
#     "django.contrib.auth",
#     "django.contrib.contenttypes",
#     "django.contrib.sessions",
#     "django.contrib.messages",
#     "django.contrib.staticfiles",
#     "django.contrib.humanize",
#     "django.forms",
#     # Project apps
#     "apps.products",
#     "apps.website",
#     "apps.customers",
#     "apps.cart",
#     "apps.orders",
#     "apps.wishlist",
#     "apps.appointments",
#     "apps.blog",
#     "apps.dashboard",
# ]

# MIDDLEWARE = [
#     # Answers /healthz/ and /readyz/ before host checks and HTTPS redirects (platform health checks use
#     # internal addresses over plain HTTP). See apps/website/health.py.
#     "apps.website.health.HealthCheckMiddleware",
#     "django.middleware.security.SecurityMiddleware",
#     "whitenoise.middleware.WhiteNoiseMiddleware",  # serves /static/ efficiently in production
#     "django.contrib.sessions.middleware.SessionMiddleware",
#     "django.middleware.common.CommonMiddleware",
#     "django.middleware.csrf.CsrfViewMiddleware",
#     "django.contrib.auth.middleware.AuthenticationMiddleware",
#     "django.contrib.messages.middleware.MessageMiddleware",
#     "django.middleware.clickjacking.XFrameOptionsMiddleware",
#     # Database outage -> logged + a friendly "back in a moment" page (HTTP 503) instead of a crash page.
#     "apps.website.health.DatabaseUnavailableMiddleware",
# ]
# # Pictures copied to static/images/ appear automatically. Meant for your own computer: it writes to the
# # database during page loads, so it is off on hosting platforms (use `python manage.py setup_site
# # --attach-images` there instead). AUTO_ATTACH_ORIGINAL_IMAGES=True/False overrides the default.
# AUTO_ATTACH_ORIGINAL_IMAGES = env_bool("AUTO_ATTACH_ORIGINAL_IMAGES", not IS_PLATFORM) and not IS_VERCEL
# if AUTO_ATTACH_ORIGINAL_IMAGES:
#     MIDDLEWARE.append("apps.website.middleware.OriginalImagesMiddleware")

# ROOT_URLCONF = "config.urls"

# TEMPLATES = [
#     {
#         "BACKEND": "django.template.backends.django.DjangoTemplates",
#         "DIRS": [BASE_DIR / "templates"],
#         "APP_DIRS": True,
#         "OPTIONS": {
#             "context_processors": [
#                 "django.template.context_processors.request",
#                 "django.contrib.auth.context_processors.auth",
#                 "django.contrib.messages.context_processors.messages",
#                 "apps.website.context_processors.site",
#                 "apps.website.context_processors.hosting",
#                 "apps.dashboard.context_processors.dashboard_counts",
#             ],
#         },
#     },
# ]

# WSGI_APPLICATION = "config.wsgi.application"
# FORM_RENDERER = "django.forms.renderers.TemplatesSetting"

# # ---------------------------------------------------------------------------
# # Database
# # ---------------------------------------------------------------------------
# # Local development: SQLite (db.sqlite3), nothing to set up.
# # Production (Vercel, Render, Railway, any server): PostgreSQL through DATABASE_URL, e.g.
# #   postgresql://user:password@host:5432/dbname?sslmode=require
# # DATABASE_URL takes priority over DATABASE_ENGINE / DB_* when set.
# # SQLite is refused on hosting platforms: their disks are wiped on every deploy, so data would be lost.
# _database_url = os.getenv("DATABASE_URL", "").strip()
# _db_engine = os.getenv("DATABASE_ENGINE", "sqlite").strip().lower()
# _conn_max_age = 0 if IS_VERCEL else int(os.getenv("DB_CONN_MAX_AGE", "60"))  # serverless: no idle connections

# if _database_url:
#     import dj_database_url

#     if urlparse(_database_url).scheme not in {"postgres", "postgresql", "pgsql"}:
#         raise ImproperlyConfigured("DATABASE_URL must start with postgres:// or postgresql:// "
#                                    "(PostgreSQL is the production database).")
#     _db = dj_database_url.parse(_database_url, conn_max_age=_conn_max_age, conn_health_checks=_conn_max_age > 0)
#     _db["ENGINE"] = "django.db.backends.postgresql"
# elif _db_engine == "postgresql":
#     _db = {
#         "ENGINE": "django.db.backends.postgresql",
#         "NAME": os.getenv("DB_NAME", ""),
#         "USER": os.getenv("DB_USER", ""),
#         "PASSWORD": os.getenv("DB_PASSWORD", ""),
#         "HOST": os.getenv("DB_HOST", "localhost"),
#         "PORT": os.getenv("DB_PORT", "5432"),
#         "CONN_MAX_AGE": _conn_max_age,
#         "CONN_HEALTH_CHECKS": _conn_max_age > 0,
#         "OPTIONS": {},
#     }
# else:
#     _db = None

# if _db is not None:
#     _options = _db.setdefault("OPTIONS", {})
#     # Neon (neon.tech) PostgreSQL. Its "-pooler" host is a transaction-mode PgBouncer, where the session-level lock
#     # of migrate_safely and long transactions do not work reliably. A shop this size is well within Neon's direct
#     # connection limit, so by default the direct host is used (same database, same password: Neon's direct host is
#     # the pooled host without "-pooler"). Set NEON_USE_POOLER=True to keep the pooler for the website.
#     _host = str(_db.get("HOST") or "")
#     _is_neon = _host.endswith(".neon.tech")
#     if _is_neon and "-pooler." in _host:
#         if env_bool("NEON_USE_POOLER", False):
#             _db["CONN_MAX_AGE"] = 0
#             os.environ.setdefault("DB_DISABLE_SERVER_SIDE_CURSORS", "True")
#         else:
#             _db["HOST"] = _host.replace("-pooler.", ".", 1)
#     # Explicit DB_SSLMODE wins; otherwise ?sslmode= in the URL; otherwise "require" on Vercel and for Neon.
#     _sslmode = (os.getenv("DB_SSLMODE", "").strip() or _options.get("sslmode")
#                 or ("require" if IS_VERCEL or _is_neon else ""))
#     if _sslmode:
#         _options["sslmode"] = _sslmode
#     # Fail fast (10 s) instead of hanging a worker when the database is unreachable.
#     _options.setdefault("connect_timeout", int(os.getenv("DB_CONNECT_TIMEOUT", "10")))
#     # Needed behind a transaction-pooling PgBouncer (Neon "-pooler" hosts, Supabase port 6543).
#     _db["DISABLE_SERVER_SIDE_CURSORS"] = env_bool("DB_DISABLE_SERVER_SIDE_CURSORS", False)
#     DATABASES = {"default": _db}
# else:
#     if IS_PLATFORM:
#         raise ImproperlyConfigured(
#             f"DATABASE_URL is not set. SQLite cannot be used on {PLATFORM_NAME.title()} (its disk is temporary, "
#             "all data would be lost). Add a PostgreSQL database and set DATABASE_URL in the platform's "
#             "environment variables (see DEPLOYMENT_GUIDE.md)."
#         )
#     DATABASES = {
#         "default": {
#             "ENGINE": "django.db.backends.sqlite3",
#             "NAME": os.getenv("SQLITE_PATH") or BASE_DIR / "db.sqlite3",
#         }
#     }

# AUTH_PASSWORD_VALIDATORS = [
#     {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
#     {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
#     {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
#     {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
# ]

# LANGUAGE_CODE = "en-gb"
# TIME_ZONE = "Europe/London"
# USE_I18N = True
# USE_TZ = True

# # ---------------------------------------------------------------------------
# # Static & media files
# # ---------------------------------------------------------------------------
# STATIC_URL = "static/"
# STATICFILES_DIRS = [BASE_DIR / "static"]
# STATIC_ROOT = BASE_DIR / "staticfiles"
# if DEBUG:
#     _static_backend = "config.storage.DevVersionedStaticFilesStorage"
# elif IS_VERCEL:
#     # Vercel runs collectstatic itself and serves STATIC_ROOT from its CDN; it supports the plain storage.
#     _static_backend = "django.contrib.staticfiles.storage.StaticFilesStorage"
# else:
#     # Compressed, cache-busted files served by WhiteNoise (run `collectstatic` at build time).
#     _static_backend = "config.storage.ForgivingManifestStaticFilesStorage"

# # ---- Uploaded media (product photos, galleries, variation photos, review photos, homepage/banner images) ----
# # MEDIA_STORAGE=local : files in MEDIA_ROOT (your own computer, or a server/volume with a permanent disk)
# # MEDIA_STORAGE=s3    : any S3-compatible bucket — Cloudflare R2, AWS S3, Backblaze B2, DigitalOcean Spaces,
# #                       Supabase Storage, Wasabi, MinIO. Files survive every redeploy/restart.
# # Default: s3 when AWS_STORAGE_BUCKET_NAME is set, otherwise local.
# MEDIA_STORAGE = os.getenv("MEDIA_STORAGE", "s3" if os.getenv("AWS_STORAGE_BUCKET_NAME") else "local").strip().lower()
# if os.getenv("HD_TEST_MEDIA_ROOT"):  # set only by config/test_runner.py: tests never touch real media
#     MEDIA_STORAGE = "local"
#     os.environ["MEDIA_ROOT"] = os.environ["HD_TEST_MEDIA_ROOT"]
# if MEDIA_STORAGE not in {"local", "s3"}:
#     raise ImproperlyConfigured("MEDIA_STORAGE must be 'local' or 's3'.")
# MEDIA_URL = "media/"
# MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT") or BASE_DIR / "media")
# # Let Django itself serve local media when DEBUG is off (only for a permanent disk such as a Railway volume
# # or Render disk; on a VPS let Nginx serve /media/ instead).
# SERVE_MEDIA = DEBUG or (MEDIA_STORAGE == "local" and env_bool("SERVE_MEDIA", False))

# if MEDIA_STORAGE == "s3":
#     for _required in ("AWS_STORAGE_BUCKET_NAME", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
#         if not os.getenv(_required, "").strip():
#             raise ImproperlyConfigured(f"MEDIA_STORAGE=s3 needs {_required} (see DEPLOYMENT_GUIDE.md, 'Media').")
#     AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID").strip()
#     AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY").strip()
#     AWS_STORAGE_BUCKET_NAME = os.getenv("AWS_STORAGE_BUCKET_NAME").strip()
#     AWS_S3_ENDPOINT_URL = os.getenv("AWS_S3_ENDPOINT_URL", "").strip() or None  # R2/B2/Spaces/MinIO; empty = AWS
#     if not AWS_S3_ENDPOINT_URL and os.getenv("AWS_S3_REGION_NAME", "").strip().lower() == "auto":
#         raise ImproperlyConfigured("AWS_S3_REGION_NAME=auto is for Cloudflare R2, which also needs AWS_S3_ENDPOINT_URL "
#                                    "(https://<ACCOUNT_ID>.r2.cloudflarestorage.com).")
#     AWS_S3_REGION_NAME = os.getenv("AWS_S3_REGION_NAME", "").strip() or None    # "auto" for Cloudflare R2
#     AWS_S3_CUSTOM_DOMAIN = os.getenv("AWS_S3_CUSTOM_DOMAIN", "").strip() or None  # public domain/CDN, no https://
#     AWS_LOCATION = os.getenv("AWS_LOCATION", "media").strip().strip("/")       # folder inside the bucket
#     AWS_S3_ADDRESSING_STYLE = os.getenv("AWS_S3_ADDRESSING_STYLE", "").strip() or None  # "path" for MinIO
#     AWS_S3_SIGNATURE_VERSION = "s3v4"
#     # Never replace an existing file that has the same name: Django picks a new name instead (like on disk).
#     AWS_S3_FILE_OVERWRITE = False
#     AWS_DEFAULT_ACL = None
#     # Private bucket (default): links are signed and expire after AWS_QUERYSTRING_EXPIRE seconds; each page
#     # gets fresh links. Public bucket/custom domain: set AWS_QUERYSTRING_AUTH=False for plain, cacheable links.
#     AWS_QUERYSTRING_AUTH = env_bool("AWS_QUERYSTRING_AUTH", AWS_S3_CUSTOM_DOMAIN is None)
#     AWS_QUERYSTRING_EXPIRE = int(os.getenv("AWS_QUERYSTRING_EXPIRE", str(60 * 60 * 24)))
#     AWS_S3_OBJECT_PARAMETERS = {"CacheControl": os.getenv("AWS_CACHE_CONTROL", "public, max-age=86400")}
#     if AWS_S3_ENDPOINT_URL:
#         # Non-AWS providers (R2, B2, Spaces, MinIO...): only send/verify checksums when the API requires them.
#         # Newer boto3 versions add extra checksum headers by default that some of these providers reject.
#         os.environ.setdefault("AWS_REQUEST_CHECKSUM_CALCULATION", "when_required")
#         os.environ.setdefault("AWS_RESPONSE_CHECKSUM_VALIDATION", "when_required")
#     _media_backend = "storages.backends.s3.S3Storage"
# else:
#     if IS_VERCEL:
#         raise ImproperlyConfigured(
#             "Vercel cannot keep uploaded images (its disk is read-only and temporary). Set MEDIA_STORAGE=s3 and "
#             "the AWS_* variables for an S3-compatible bucket such as Cloudflare R2 (see DEPLOYMENT_GUIDE.md).")
#     if IS_PLATFORM and not env_bool("ALLOW_LOCAL_MEDIA", False):
#         raise ImproperlyConfigured(
#             f"Uploaded images would be deleted on every {PLATFORM_NAME.title()} deploy/restart. Set MEDIA_STORAGE=s3 "
#             "with the AWS_* variables (recommended), or attach a persistent disk/volume and set "
#             "ALLOW_LOCAL_MEDIA=True, MEDIA_ROOT=<disk path> and SERVE_MEDIA=True (see DEPLOYMENT_GUIDE.md).")
#     _media_backend = "django.core.files.storage.FileSystemStorage"

# STORAGES = {
#     "default": {"BACKEND": _media_backend},
#     "staticfiles": {"BACKEND": _static_backend},
# }

# # Largest request the host accepts (bytes). Vercel Functions refuse request bodies over 4.5 MB, so on Vercel
# # the browser shrinks large photos before uploading (static/js/upload-limit.js). 0 = no limit (Render/Railway).
# UPLOAD_REQUEST_LIMIT = int(os.getenv("UPLOAD_REQUEST_LIMIT", str(4_400_000 if IS_VERCEL else 0)))

# # Folder for your ORIGINAL website image files (same file names as in your original HTML). Pictures copied
# # here appear in their original places automatically (see apps/website/image_sync.py). No collectstatic needed.
# ORIGINAL_IMAGES_DIR = Path(os.getenv("ORIGINAL_IMAGES_DIR", str(BASE_DIR / "static" / "images")))

# # Upload limits (bytes). Product images larger than this are rejected by the form.
# MAX_IMAGE_UPLOAD_SIZE = int(os.getenv("MAX_IMAGE_UPLOAD_SIZE", 15 * 1024 * 1024))
# if MAX_IMAGE_UPLOAD_SIZE == 5 * 1024 * 1024:
#     # 5 MB was the old default copied into many .env files; it refuses normal studio/phone photos.
#     MAX_IMAGE_UPLOAD_SIZE = 15 * 1024 * 1024
# DATA_UPLOAD_MAX_NUMBER_FILES = 50
# # The product editor sends about 20 fields per variation (and one per attribute value / photo). Django's default
# # limit of 1,000 fields stops saving a product with more than ~45 variations ("TooManyFieldsSent").
# # 20,000 covers the 200-variations-per-generate limit many times over while still blocking abusive requests.
# DATA_UPLOAD_MAX_NUMBER_FIELDS = int(os.getenv("DATA_UPLOAD_MAX_NUMBER_FIELDS", 20000))

# DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# # ---------------------------------------------------------------------------
# # Auth, cart, email
# # ---------------------------------------------------------------------------
# LOGIN_URL = "customers:login"
# LOGIN_REDIRECT_URL = "customers:account"
# LOGOUT_REDIRECT_URL = "home"
# CART_SESSION_KEY = "cart"
# EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
# EMAIL_HOST = os.getenv("EMAIL_HOST", "localhost")
# EMAIL_PORT = int(os.getenv("EMAIL_PORT", "25"))
# EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
# EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
# EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
# DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "H Diamond Jewellery <info@hdiamondjewellery.co.uk>")

# CURRENCY_SYMBOL = "£"

# ADMINS = [("Site admin", a) for a in env_list("DJANGO_ADMINS", "")]
# SERVER_EMAIL = os.getenv("SERVER_EMAIL", DEFAULT_FROM_EMAIL)
# PASSWORD_RESET_TIMEOUT = 60 * 60 * 24  # reset links work for 24 hours

# # ---------------------------------------------------------------------------
# # Security (production). All switched on automatically when DEBUG is off.
# # ---------------------------------------------------------------------------
# X_FRAME_OPTIONS = "DENY"
# SECURE_CONTENT_TYPE_NOSNIFF = True
# SECURE_REFERRER_POLICY = "same-origin"
# SESSION_COOKIE_HTTPONLY = True
# if not DEBUG:
#     SESSION_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", True)
#     CSRF_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", True)
#     SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
#     # Behind nginx / Vercel / a load balancer that terminates HTTPS:
#     if IS_PLATFORM or env_bool("DJANGO_BEHIND_PROXY", True):
#         SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
#     # HSTS tells browsers to always use HTTPS. Vercel/Render/Railway always serve HTTPS, so it is on there by
#     # default (1 year); on your own server set it once HTTPS works everywhere.
#     SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SECONDS", "31536000" if IS_PLATFORM else "0"))
#     SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_HSTS_INCLUDE_SUBDOMAINS", False)
#     SECURE_HSTS_PRELOAD = False

# # ---------------------------------------------------------------------------
# # Logging: console always; a rotating file when LOG_DIR is set (not on Vercel).
# # The admin-email handler is only used when DJANGO_ADMINS is set.
# # ---------------------------------------------------------------------------
# LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
# _request_handlers = ["console"]
# LOGGING = {
#     "version": 1,
#     "disable_existing_loggers": False,
#     "formatters": {"standard": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
#     "handlers": {
#         "console": {"class": "logging.StreamHandler", "formatter": "standard"},
#     },
#     "root": {"handlers": ["console"], "level": LOG_LEVEL},
#     "loggers": {
#         "django.request": {"handlers": _request_handlers[:], "level": "WARNING", "propagate": False},
#         "django.security": {"handlers": _request_handlers[:], "level": "WARNING", "propagate": False},
#     },
# }
# if ADMINS:
#     LOGGING["handlers"]["mail_admins"] = {
#         "class": "django.utils.log.AdminEmailHandler", "level": "ERROR", "include_html": False,
#     }
#     for _name in ("django.request", "django.security"):
#         LOGGING["loggers"][_name]["handlers"].append("mail_admins")
# if os.getenv("LOG_DIR") and not IS_VERCEL:
#     LOGGING["handlers"]["file"] = {
#         "class": "logging.handlers.RotatingFileHandler", "formatter": "standard",
#         "filename": str(Path(os.getenv("LOG_DIR")) / "hdiamond.log"), "maxBytes": 5 * 1024 * 1024, "backupCount": 5,
#     }
#     LOGGING["root"]["handlers"].append("file")
#     for _name in ("django.request", "django.security"):
#         LOGGING["loggers"][_name]["handlers"].append("file")

# # Tests never touch media/ or the media bucket (see config/test_runner.py).
# TEST_RUNNER = "config.test_runner.SafeTestRunner"



"""
Settings for the H Diamond Jewellery project.

Secrets and machine-specific values are read from the .env file
(see .env.example) so nothing sensitive is hard-coded here.
On Vercel, set the same values in Project -> Settings -> Environment Variables.
"""
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


# ---------------------------------------------------------------------------
# Hosting platform detection (each platform sets these variables itself)
# ---------------------------------------------------------------------------
IS_VERCEL = bool(os.getenv("VERCEL"))                      # Vercel sets VERCEL=1 (build + runtime)
IS_RENDER = bool(os.getenv("RENDER"))                      # Render sets RENDER=true
