"""Gunicorn settings (production web server on Linux: Render, Railway, your own server).

Start with:  gunicorn config.wsgi:application -c gunicorn.conf.py
Every value can be changed with an environment variable, without editing this file.
"""
import multiprocessing
import os

_port = os.getenv("PORT")  # set by Render and Railway
# Platforms: listen on every interface of the given port. Own server: only locally, Nginx forwards to it.
bind = os.getenv("GUNICORN_BIND") or (f"0.0.0.0:{_port}" if _port else "127.0.0.1:8000")

# Small platform instances have 512 MB RAM: 2 workers by default there; more on a server with several CPUs.
_default_workers = 2 if _port else min(multiprocessing.cpu_count() * 2 + 1, 5)
workers = int(os.getenv("GUNICORN_WORKERS") or os.getenv("WEB_CONCURRENCY") or _default_workers)
threads = int(os.getenv("GUNICORN_THREADS", "2"))
timeout = int(os.getenv("GUNICORN_TIMEOUT", "60"))           # image uploads can take a while
graceful_timeout = int(os.getenv("GUNICORN_GRACEFUL_TIMEOUT", "30"))
keepalive = 5
# Restart each worker now and then, so a slow memory leak can never take the site down.
max_requests = int(os.getenv("GUNICORN_MAX_REQUESTS", "1000"))
max_requests_jitter = 100
worker_tmp_dir = "/dev/shm" if os.path.isdir("/dev/shm") else None

accesslog = os.getenv("GUNICORN_ACCESS_LOG", "-")            # "-" = the platform's log / systemd journal
errorlog = os.getenv("GUNICORN_ERROR_LOG", "-")
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
capture_output = True
# Platforms put their own proxy in front (address not known in advance); own server: only Nginx on 127.0.0.1.
forwarded_allow_ips = os.getenv("GUNICORN_FORWARDED_ALLOW_IPS", "*" if _port else "127.0.0.1")
