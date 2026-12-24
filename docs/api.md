# API

- Base : `/api/v1/`. Schéma OpenAPI 3 : `make schema` (fichier `openapi.yaml`),
  publié par la CI comme artefact. Swagger (`/api/v1/docs/`) : admins, hors production.
- JSON uniquement. Pagination `?page=&page_size=` (20 par défaut, 100 maximum).
- Heures en ISO 8601 UTC. Montants en entiers FCFA.
- Chaque réponse porte un en-tête `X-Request-ID` (réutilisé s'il est fourni par le client
  au format `[A-Za-z0-9-]{8,64}`).

## Erreurs (RFC 9457)

Type de contenu `application/problem+json` :

```json
{
  "type": "urn:essivivi:probleme:stock-insuffisant",
  "title": "Stock insuffisant",
  "status": 409,
  "detail": "Stock libre insuffisant pour « Eau minérale 1,5 L ».",
  "instance": "/api/v1/orders/…/accept",
  "code": "STOCK_INSUFFISANT",
  "request_id": "4b0f…"
}
```

Erreur de validation : `code = "VALIDATION"` et
`errors = [{"champ": "lignes[0].quantite", "message": "…", "code": "min_value"}]`.

### Codes stables

| Code | HTTP | Sens |
|---|---|---|
| `VALIDATION` | 400 | Données invalides (voir `errors`) |
| `REQUETE_MALFORMEE` | 400 | Corps illisible |
| `NON_AUTHENTIFIE` | 401 | Authentification absente ou invalide |
| `ACCES_REFUSE` | 403 | Droits insuffisants |
| `RESSOURCE_INTROUVABLE` | 404 | Ressource absente ou non visible pour l'appelant |
| `METHODE_NON_AUTORISEE` | 405 | |
| `NON_ACCEPTABLE` | 406 | |
| `TYPE_MEDIA_NON_SUPPORTE` | 415 | |
| `TROP_DE_REQUETES` | 429 | Voir l'en-tête `Retry-After` |
| `SERVICE_INDISPONIBLE` | 503 | |
| `ERREUR_INTERNE` | 500 | Communiquer le `request_id` au support |
| `TRANSITION_INTERDITE` | 409 | Changement de statut non permis |
| `IDEMPOTENCE_CONFLIT` | 422 | `Idempotency-Key` réutilisée avec un autre corps |
| `STOCK_INSUFFISANT` | 409 | |
| `REFUS_MAX_ATTEINT` | 409 | RG09 |

La liste s'enrichit à chaque phase ; un code n'est jamais renommé.

## Sondes

| Route | Usage |
|---|---|
| `GET /api/v1/health/live` | Processus vivant (aucune dépendance) |
| `GET /api/v1/health/ready` | Base et cache disponibles (503 sinon) |
