# Phase 2 — Catalogue, stock, mouvements, alertes : conception

- Statut : validée par le porteur du projet le 2026-12-29
- Règles couvertes : RG12, RG13, RG14, RG16 ; bases de RG05 et RG15
  (texte : [regles-metier.md](../../regles-metier.md))

## Intention

Connaître à tout moment le stock réel et réservé du magasin et de chaque livreur, avec
un historique infalsifiable. Les phases 3 à 5 (commandes, répartition, livraison)
s'appuient dessus sans jamais écrire le stock elles-mêmes.

**Objectifs** : catalogue administrable ; stock jamais négatif, même en concurrence ;
traçabilité complète ; alertes de stock bas.

**Hors périmètre** : photos d'articles, achats fournisseurs, routes d'API de réservation,
de livraison et de vides (phases 3 à 5), lien vers l'affectation (phase 4), envoi des
notifications (phase 6), écrans Web (phase 7).

**À éviter absolument** : un second chemin d'écriture du stock ; un historique modifiable.

## Approches

1. **Retenue : une ligne par mouvement (source, destination) et une table de soldes** mise à
   jour dans la même transaction. Conforme à la lettre de RG14, contrainte RG12 vérifiable
   par PostgreSQL.
2. Partie double (deux lignes par transfert) : les deux lignes peuvent diverger.
3. Stock recalculé depuis l'historique : lent, RG12 difficile à garantir en concurrence.

## Catalogue (`apps/catalog`)

- `Article` : type `PRODUIT` ou `EMBALLAGE`, nom, actif. Désactivé, jamais supprimé.
- `Produit` : prix en FCFA entiers ; emballage consigné facultatif et nombre d'emballages
  par unité, renseignés ensemble ou pas du tout (base de RG15).
- `Emballage` : montant de consigne en FCFA entiers.
- Les vides ont leur propre stock, distinct des produits pleins.

## Stock (`apps/inventory`)

- `Emplacement` : `MAGASIN` (un seul) ou `LIVREUR` (un par livreur, créé avec son compte ;
  une migration de données couvre les comptes existants).
- `Stock` : unique par (emplacement, article) ; quantité, réservé, seuil facultatif.
  Contraintes : quantité ≥ 0, réservé ≥ 0, réservé ≤ quantité. Libre = quantité − réservé.
- `MouvementStock` : article, quantité > 0, type, source, destination, quantité et réservé
  avant et après de chaque côté (Q5), auteur, heure, motif, mouvement corrigé.
  Ajout seul : modèle, queryset et trigger PostgreSQL (comme le journal d'audit).

| Type | Source | Destination | Effet |
|---|---|---|---|
| `ENTREE` | — | emplacement | quantité + |
| `SORTIE` | emplacement | — | quantité − |
| `TRANSFERT` | emplacement | autre emplacement | quantité − / + |
| `RESERVATION` | emplacement | — | réservé + |
| `LIBERATION` | emplacement | — | réservé − |
| `LIVRAISON` | emplacement | — | quantité − et réservé − |
| `RECUPERATION_VIDES` | — | emplacement | quantité + (emballage seulement) |
| `AJUSTEMENT` | l'un ou l'autre | l'un ou l'autre | quantité + ou −, motif obligatoire |
| `CORRECTION` | selon l'original | selon l'original | inverse exact, motif obligatoire |

- `SORTIE`, `TRANSFERT` et `AJUSTEMENT` négatif ne prennent que du stock **libre**.
- Un transfert est **immédiat** : pas de confirmation du livreur (décision du 2026-12-29).
- Un mouvement est corrigé au plus une fois ; une correction ne se corrige pas. Une
  correction qui rendrait un stock négatif est refusée (`STOCK_INSUFFISANT`, 409).
- Point d'entrée unique : `inventory.services.enregistrer_mouvement()`, atomique, verrous
  `select_for_update` dans l'ordre des clés primaires.

## Alertes (RG16)

- Évaluées après chaque mouvement et après un changement de seuil, dans la transaction.
- Ouverte si libre < seuil, résolue si libre ≥ seuil ; sans seuil, pas d'alerte (une alerte
  ouverte est résolue si le seuil est retiré).
- Une seule active par stock, garantie par une contrainte unique partielle.

## API et accès

| Ressource | GESTIONNAIRE, ADMIN | LIVREUR | CLIENT |
|---|---|---|---|
| Catalogue | lecture et écriture | articles actifs | articles actifs |
| Emplacements, stocks | tout, réglage du seuil | les siens | aucun accès |
| Mouvements | lecture, saisie d'`ENTREE`, `SORTIE`, `TRANSFERT`, `AJUSTEMENT`, correction | aucun accès | aucun accès |
| Alertes | toutes | les siennes | aucun accès |

La saisie d'un mouvement accepte `Idempotency-Key`. Les changements de catalogue et de
seuil sont écrits dans l'audit ; les mouvements sont leur propre trace.

## Vérification

Tests nommés par règle (`rg12`, `rg13`, `rg14`, `rg16`), invariants Hypothesis, concurrence
sur PostgreSQL réel, anti-IDOR, nombre de requêtes constant sur les listes, couverture de
100 % sur `inventory`.

## Laissé au réalisateur

Noms des routes, découpage des fichiers, filtres des listes.
