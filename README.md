# essivivi-web

API Django et interface de gestion Next.js de la plateforme de distribution
d'**ESSIVIVI-Sarl** (Lomé, Togo). L'API sert aussi l'application mobile Flutter
(`essivivi-mobile`), qui s'appuie sur le schéma OpenAPI publié par la CI.

## Démarrage en 5 minutes (Docker)

Prérequis : Docker (avec Compose v2), `make`.

```sh
cp .env.example .env          # puis remplacer chaque valeur « change-me »
make up                       # postgres, redis, s3, mailpit, backend, worker, beat, frontend
docker compose exec backend python manage.py migrate
```

| Service | URL |
|---|---|
| Front de gestion | http://localhost:3000 |
| API | http://localhost:8000/api/v1/health/live |
| E-mails de dev (Mailpit) | http://localhost:8025 |

Distance routière (optionnel) : `make osrm-prepare` puis
`docker compose --profile osrm up -d osrm`.

## Développement sans Docker

Prérequis : Python 3.13 et [uv](https://docs.astral.sh/uv/), Node.js 26, PostgreSQL 18.

```sh
cp .env.example .env                       # adapter DATABASE_URL
make install                               # dépendances verrouillées + hooks pre-commit
make migrate
make check                                 # lint, typage, tests (comme la CI)
cd backend && uv run python manage.py runserver
cd frontend && npm run dev
```

Sous Windows sans `make` : `./scripts/dev.ps1 <cible>` (mêmes cibles).
Création du rôle PostgreSQL local : `./scripts/init-db-locale.ps1`.

## Documentation

- [CLAUDE.md](CLAUDE.md) : architecture, commandes, conventions, règles clés
- [docs/architecture.md](docs/architecture.md) : vue d'ensemble et diagrammes
- [docs/api.md](docs/api.md) : conventions de l'API et format des erreurs
- [docs/securite.md](docs/securite.md) : matrice des exigences de sécurité
- [docs/deploiement.md](docs/deploiement.md) : déploiement, sauvegardes
- [docs/adr/](docs/adr/) : décisions d'architecture
- [docs/questions-ouvertes.md](docs/questions-ouvertes.md) : hypothèses métier
- [SECURITY.md](SECURITY.md) : signaler une vulnérabilité
