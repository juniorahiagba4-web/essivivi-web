# ADR 0001 — Monorepo Web (API Django + front Next.js)

- Statut : accepté
- Date : 2026-12-24

## Contexte

L'API sert deux clients : le front de gestion (ce dépôt) et l'application mobile
Flutter (dépôt `essivivi-mobile`). Le front consomme des types générés depuis le
schéma OpenAPI de l'API.

## Décision

Un seul dépôt `essivivi-web` contient `backend/` et `frontend/`. Le schéma OpenAPI
est produit par la CI (artefact `openapi.yaml`) et sert de contrat au dépôt mobile.

## Conséquences

- Un changement d'API et son adaptation front tiennent dans une seule PR.
- La CI est découpée par dossier (jobs `backend`, `frontend`).
- Le mobile reste découplé : il suit le contrat publié, pas le code.
