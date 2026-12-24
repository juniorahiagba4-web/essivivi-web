# ADR 0006 — Front Next.js en BFF : aucun JWT dans le navigateur

- Statut : accepté
- Date : 2026-12-24

## Décision

- Les Route Handlers et Server Actions de Next.js appellent l'API Django. Les jetons
  sont stockés dans des cookies `HttpOnly; Secure; SameSite=Strict; Path=/`,
  chiffrés (JWE A256GCM) côté serveur. Le rafraîchissement est fait côté serveur.
- Un relais `app/api/bff/[...path]` transmet les appels du navigateur vers Django
  selon une **liste blanche** de chemins.
- CSRF : vérification de l'`Origin` + jeton double soumission sur toutes les mutations.
- WebSocket : ticket à usage unique (30 s) délivré par le BFF ; jamais de JWT dans l'URL.
- Next 16 : protection des routes par rôle et CSP avec nonce dans `src/proxy.ts`.

## Conséquences

Un XSS ne permet pas de voler un jeton réutilisable hors du navigateur. Le mobile,
lui, utilise directement les JWT (stockage sécurisé de l'OS).
