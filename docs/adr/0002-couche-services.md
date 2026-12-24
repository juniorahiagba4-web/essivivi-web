# ADR 0002 — Couche de services, machines à états et service unique de stock

- Statut : accepté
- Date : 2026-12-24

## Contexte

Les règles métier (RG01–RG25) sont nombreuses, transactionnelles et concurrentes
(plusieurs gestionnaires, livreurs et tâches planifiées agissent sur les mêmes stocks).

## Décision

- Toute la logique métier vit dans `apps/<app>/services.py` ; les vues DRF ne font que
  valider, appeler un service et sérialiser. Les lectures complexes vont dans `selectors.py`.
- Les statuts évoluent par des fonctions de transition explicites (`state.py`) qui
  refusent les transitions interdites (`TransitionInterdite`, 409). Pas de dépendance
  externe de type django-fsm : la table des transitions reste lisible et testée.
- Le statut d'une commande est calculé depuis ses parts par un service unique.
- Toute écriture de stock passe par `inventory.services.enregistrer_mouvement()`,
  qui verrouille les lignes `Stock` (`select_for_update`) dans l'ordre des clés
  primaires pour éviter les interblocages.
- Les effets de bord partent après validation (`transaction.on_commit` + Celery).

## Conséquences

- Les règles sont testables sans HTTP ; les tests d'API se concentrent sur les permissions.
- Un `Stock.save()` hors service est une erreur de revue.
