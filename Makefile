# Tâches courantes. Sous Windows sans make : ./scripts/dev.ps1 <cible>
.DEFAULT_GOAL := help
SHELL := /bin/sh
BACK := cd backend &&
FRONT := cd frontend &&

.PHONY: help up down logs build migrate makemigrations seed shell \
        install lint format typecheck test test-back test-front coverage \
        schema types audit precommit osrm-prepare check

help: ## Liste les cibles
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

# ------------------------------------------------------------------ Docker
up: ## Démarre toute la pile de dev (Docker)
	docker compose up -d --build
down: ## Arrête la pile
	docker compose down
logs: ## Suit les journaux
	docker compose logs -f --tail=100
build: ## Construit les images de production
	docker build -f infra/docker/backend.Dockerfile --target prod -t essivivi-backend backend
	docker build -f infra/docker/frontend.Dockerfile --target prod -t essivivi-frontend frontend
osrm-prepare: ## Prépare les données OSRM du Togo
	sh infra/scripts/osrm-prepare.sh

# ------------------------------------------------------------------ Local
install: ## Installe les dépendances (verrouillées) et les hooks pre-commit
	$(BACK) uv sync --frozen
	$(FRONT) npm ci
	$(BACK) uv run pre-commit install --config ../.pre-commit-config.yaml
migrate: ## Applique les migrations
	$(BACK) uv run python manage.py migrate
makemigrations: ## Crée les migrations
	$(BACK) uv run python manage.py makemigrations
seed: ## Charge les données de démonstration
	$(BACK) uv run python manage.py seed_demo
shell: ## Shell Django
	$(BACK) uv run python manage.py shell

lint: ## Lint backend + front
	$(BACK) uv run ruff check . && uv run ruff format --check .
	$(FRONT) npm run lint && npm run format:check
format: ## Formate le code
	$(BACK) uv run ruff format . && uv run ruff check --fix .
	$(FRONT) npm run format
typecheck: ## Typage strict
	$(BACK) uv run mypy .
	$(FRONT) npm run typecheck
test-back: ## Tests backend avec couverture
	$(BACK) uv run pytest --cov --cov-report=term-missing
test-front: ## Tests front
	$(FRONT) npm test
test: test-back test-front ## Tous les tests
check: lint typecheck test ## Tout ce que la CI vérifie

schema: ## Exporte le schéma OpenAPI (contrat du mobile)
	$(BACK) uv run python manage.py spectacular --validate --fail-on-warn --file ../openapi.yaml
types: schema ## Génère les types TypeScript depuis le schéma (phase 7)
	$(FRONT) npx openapi-typescript ../openapi.yaml -o src/lib/api/schema.d.ts
audit: ## Audits de dépendances et analyse statique de sécurité
	$(BACK) uv export --frozen --no-hashes --format requirements-txt > /tmp/req.txt && uv run pip-audit -r /tmp/req.txt
	$(BACK) uv run bandit -c pyproject.toml -r apps config
	$(FRONT) npm audit --audit-level=high
precommit: ## Lance tous les hooks pre-commit
	$(BACK) uv run pre-commit run --all-files --config ../.pre-commit-config.yaml
