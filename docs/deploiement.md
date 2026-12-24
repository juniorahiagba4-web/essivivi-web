# Déploiement

> Version initiale (phase 0). Complétée en phase 8 (procédure complète, restauration testée).

## Images

- `infra/docker/backend.Dockerfile`, cible `prod` : uvicorn ASGI, utilisateur `app`
  (uid 10001), code en lecture seule, healthcheck `/api/v1/health/live`.
- `infra/docker/frontend.Dockerfile`, cible `prod` : Next.js `standalone`, utilisateur
  `node`, healthcheck HTTP.

En production, lancer les conteneurs avec `read_only: true`, un `tmpfs` sur `/tmp`
(et `/app/.next/cache` pour le front), `cap_drop: [ALL]` et
`security_opt: [no-new-privileges:true]`.

## Variables obligatoires en production

Voir `.env.example`. Le profil `config.settings.prod` refuse de démarrer si
`DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_URL`, `REDIS_URL`,
`CORS_ALLOWED_ORIGINS` ou `CSRF_TRUSTED_ORIGINS` manquent, si `DJANGO_DEBUG` est vrai,
si la clé est faible ou si une origine n'est pas en `https://`.
`FORWARDED_ALLOW_IPS` doit contenir l'IP du reverse proxy (jamais `*`).

## Ordre de mise en production

1. Sauvegarde de la base (voir ci-dessous).
2. `python manage.py migrate` (conteneur ponctuel, même image).
3. Déploiement de `backend`, `worker`, `beat` (une seule instance de beat), puis `frontend`.
4. Vérification de `/api/v1/health/ready`.

## Sauvegardes PostgreSQL

Planifier quotidiennement (cron ou tâche de l'hébergeur) :

```sh
pg_dump --format=custom --no-owner --file="essivivi-$(date -u +%Y%m%dT%H%M%SZ).dump" "$DATABASE_URL"
```

- Chiffrer la sauvegarde avant de la sortir du serveur et la stocker hors site.
- Rétention : 7 quotidiennes, 4 hebdomadaires, 12 mensuelles.
- **Tester la restauration chaque mois** sur une base jetable :
  `pg_restore --clean --if-exists --no-owner -d "$RESTORE_URL" fichier.dump`, puis
  `python manage.py check --deploy` et un contrôle de cohérence des stocks (phase 8).
