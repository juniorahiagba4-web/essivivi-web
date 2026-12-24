# ADR 0003 — Erreurs au format RFC 9457 avec codes métier stables

- Statut : accepté
- Date : 2026-12-24

## Décision

Toutes les erreurs sortent en `application/problem+json` :
`type` (`urn:essivivi:probleme:<code-en-kebab>`), `title`, `status`, `detail`,
`instance`, `code` (ex. `STOCK_INSUFFISANT`), `request_id`, et `errors`
(`[{champ, message, code}]`) pour les erreurs de validation.

Les codes sont un contrat : jamais renommés, jamais réutilisés pour un autre sens.
Une erreur inattendue renvoie `ERREUR_INTERNE` sans aucun détail interne ; le
`request_id` permet de retrouver la trace dans les journaux.

## Conséquences

Le mobile et le front affichent des messages selon `code`, pas selon `detail`.
