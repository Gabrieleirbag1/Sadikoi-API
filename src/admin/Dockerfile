# Admin interface (Flask-Admin), built from the root of the repository (it needs the API modules in src/):
#   docker build -f src/admin/Dockerfile -t sadikoi-admin .
# Normally built and started by docker-compose.yml through server_sadikoi.sh.
FROM python:3.14-alpine
ARG DEBUG=false
ARG INFO=true
ENV DEBUG=$DEBUG \
    INFO=$INFO \
    PYTHONUNBUFFERED=1
WORKDIR /app
# Dependencies first: changing the code doesn't reinstall them.
COPY requirements.txt requirements-admin.txt /app/
RUN --mount=type=cache,target=/root/.cache/pip \
    pip3 install -r requirements-admin.txt
COPY . /app
EXPOSE 8090
ENTRYPOINT ["python3"]
CMD ["-m", "gunicorn", "-w", "1", "--threads", "4", "-b", "0.0.0.0:8090", "--chdir", "src", "admin.wsgi:app"]
