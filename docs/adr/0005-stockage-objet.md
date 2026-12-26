# ADR 0005 — Stockage objet compatible S3 : SeaweedFS en local

- Statut : accepté (question Q11 validée le 2026-12-26)
- Date : 2026-12-24

## Contexte

Le cahier des charges prévoit MinIO en local. Depuis fin 2025, l'édition communautaire
de MinIO ne publie plus d'images Docker ni de binaires : une image figée ne recevrait
plus de correctifs de sécurité.

## Décision

Utiliser **SeaweedFS** (Apache 2.0, maintenu, API S3) en développement. Le backend
n'utilise que l'API S3 via `django-storages` : en production, n'importe quel fournisseur
S3 (AWS, Scaleway, OVH, Garage, MinIO sous licence…) convient sans changer le code.

## Conséquences

- Les identifiants S3 sont injectés par variables d'environnement (aucun fichier commité).
- Branchement effectif et tests en phase 6 (pièces jointes de la messagerie).
