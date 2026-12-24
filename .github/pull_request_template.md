## Objet

<!-- Ce que change cette PR et pourquoi. Lien vers l'issue : Closes #… -->

## Règles métier concernées

<!-- Ex. RG04, RG12. Chaque règle touchée a un test qui porte son numéro. -->

## Vérifications

- [ ] `make check` passe en local (lint, typage, tests)
- [ ] Tests ajoutés ou mis à jour (dont anti-IDOR pour toute nouvelle ressource)
- [ ] Aucune logique métier dans les vues : tout passe par `services.py`
- [ ] Permissions par rôle **et** par objet sur chaque nouvelle vue
- [ ] Aucun secret, `.env` ou donnée personnelle dans le code, les tests ou les journaux
- [ ] Migrations créées et réversibles (ou irréversibilité justifiée)
- [ ] Schéma OpenAPI régénéré si l'API change
- [ ] `CLAUDE.md`, `docs/` et `docs/securite.md` à jour si nécessaire

## Notes pour la revue

<!-- Choix discutables, points d'attention, captures d'écran pour le front. -->
