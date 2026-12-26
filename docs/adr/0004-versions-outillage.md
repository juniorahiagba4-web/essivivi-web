# ADR 0004 — Versions de référence (décembre 2026)

- Statut : accepté
- Date : 2026-12-24

## Décision

| Composant | Version | Raison |
|---|---|---|
| Django | 5.2 LTS | Seule LTS en cours (6.0/6.1 ne sont pas LTS ; prochaine LTS 6.2 en avril 2027). Dependabot ignore les montées mineures/majeures. |
| django-stubs / DRF-stubs | 5.2.9 / 3.16.9 | Dernières versions compatibles Django 5.2 (les suivantes exigent Django 6). |
| Python | 3.13 | Supporté par Django 5.2 et par toutes les dépendances. |
| PostgreSQL / Redis | 18.7 / 8.6 | PostgreSQL 19.0 est sorti, mais on reste sur 18 (même version que les postes de dev, pas de version x.0) ; montée planifiée, migration par `pg_upgrade` ou dump/restauration. |
| Node.js | 26 LTS | Active LTS ; plusieurs dépendances exigent ≥ 22.18. |
| Next.js / React | 16.5 / 19.3 | Dernières stables. |
| TypeScript | 6.0 | TS 7 exige un double alias npm car `typescript-eslint` ne le supporte pas encore (`<6.1`). On passera à TS 7 quand ce sera natif. |
| uv | 0.14 | CI et Docker. |

Toutes les GitHub Actions sont épinglées par SHA de commit (chaîne d'approvisionnement),
mises à jour par Dependabot.

## Conséquences

Revoir cet ADR à la sortie de Django 6.2 LTS.
