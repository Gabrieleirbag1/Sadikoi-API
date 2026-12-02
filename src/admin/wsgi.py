"""Entry point for Gunicorn in the admin container (src/admin/Dockerfile).

`python src/admin` stays the way to run it locally: it refuses any interface other than localhost.
In the container, Gunicorn listens on 0.0.0.0 and docker-compose.yml publishes the port on one host
address only (ADMIN_BIND_IP: the LAN/VPN address), never on the public interface.
Run with exactly ONE worker: the login rate limiter lives in this process's memory.
"""
from admin import create_admin_app

app = create_admin_app()
