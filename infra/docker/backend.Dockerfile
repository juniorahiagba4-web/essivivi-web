# syntax=docker/dockerfile:1.12
# Image du backend Django (ASGI). Contexte de build : ./backend
ARG PYTHON_IMAGE=python:3.13.18-slim-trixie

# ---------------------------------------------------------------- dépendances
FROM ${PYTHON_IMAGE} AS base
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app

FROM base AS deps-prod
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project

FROM base AS deps-dev
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-install-project

# ---------------------------------------------------------------- développement
FROM base AS dev
RUN groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app --no-create-home app
COPY --from=deps-dev /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}" DJANGO_SETTINGS_MODULE=config.settings.dev
USER app
EXPOSE 8000
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# ---------------------------------------------------------------- production
FROM ${PYTHON_IMAGE} AS prod
# Correctifs de sécurité du système ; pip retiré (inutile à l'exécution : l'application
# tourne dans /opt/venv créé par uv) avec ses dépendances embarquées (urllib3, msgpack…).
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.13/ensurepip \
    && groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app --no-create-home app
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod
WORKDIR /app
COPY --from=deps-prod /opt/venv /opt/venv
# Le code appartient à root et reste en lecture seule pour l'utilisateur d'exécution.
COPY --chown=root:root . .
# Settings de test au build : aucune connexion n'est ouverte, l'URL n'est qu'un format valide.
RUN DATABASE_URL=postgres://build:build@localhost:5432/build \
    python manage.py collectstatic --noinput --settings=config.settings.test \
    && chmod -R a-w /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live', timeout=2).status == 200 else 1)"]
# Proxys de confiance : variable FORWARDED_ALLOW_IPS (IP du reverse proxy), jamais "*".
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "2", "--proxy-headers", "--no-server-header"]
