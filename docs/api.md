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
| `IDENTIFIANTS_INVALIDES` | 401 | Message unique : compte inconnu, mauvais mot de passe, compte verrouillé ou inactif |
| `EMAIL_NON_VERIFIE` | 403 | Mot de passe correct mais adresse non vérifiée (saisir le code reçu) |
| `CODE_INVALIDE` | 400 | Code (e-mail, TOTP, secours) faux, expiré ou épuisé |
| `JETON_INVALIDE` | 401 / 400 | Jeton de rafraîchissement ou de challenge (401), lien e-mail (400) invalide ou expiré |
| `DEUX_FACTEURS_OBLIGATOIRE` | 403 | La 2FA ne peut pas être désactivée pour ce rôle |
| `DEUX_FACTEURS_DEJA_ACTIVE` | 409 | |
| `DEUX_FACTEURS_NON_ACTIVE` | 409 | |
| `OPERATION_INTERDITE` | 409 | Action refusée par une règle de gestion (soi-même, dernier admin, article ou livreur désactivé, mouvement non corrigeable…) |

La liste s'enrichit à chaque phase ; un code n'est jamais renommé.

## Authentification

En-tête `Authorization: Bearer <access>`. Jeton d'accès : 10 min ; jeton de
rafraîchissement : 7 jours, à usage unique (rotation). Session absolue : 30 jours.

| Route | Rôle |
|---|---|
| `POST auth/register/` | Inscription client (réponse 202 identique dans tous les cas) |
| `POST auth/email/verify/` · `auth/email/resend/` | Code à 6 chiffres (10 min, 5 essais) |
| `POST auth/login/` | `identifiant` = e-mail ou téléphone ; voir `statut` ci-dessous |
| `POST auth/login/2fa/` | `jeton_challenge` + code TOTP ou code de secours |
| `POST auth/2fa/setup/` · `auth/2fa/confirm/` | Activation de la 2FA au premier login du personnel |
| `POST auth/token/refresh/` | Rotation ; un jeton déjà utilisé révoque toute la session |
| `POST auth/logout/` | Révoque tous les jetons de l'utilisateur (tous appareils) |
| `POST auth/password/reset/` · `auth/password/reset/confirm/` | Lien à usage unique (30 min) |
| `POST auth/activate/` | Lien d'activation d'un compte créé par un admin (72 h) |
| `GET/PATCH me/` · `POST me/password/` · `me/2fa/*` | Profil et sécurité du compte connecté |
| `users/` (ADMIN) | Comptes : liste, création (livreur, gestionnaire, admin), rôle, (dés)activation, déverrouillage, réinitialisation 2FA |
| `GET audit/` (ADMIN) | Journal d'audit (filtres `action`, `auteur`, `entite`, `entite_id`, `depuis`, `jusqua`) |

Réponse de `auth/login/` (et des étapes 2FA) :

```mermaid
stateDiagram-v2
    [*] --> CONNECTE: client/livreur sans 2FA
    [*] --> DEUX_FACTEURS_REQUIS: 2FA active
    [*] --> DEUX_FACTEURS_A_ACTIVER: personnel sans 2FA
    DEUX_FACTEURS_REQUIS --> CONNECTE: auth/login/2fa/
    DEUX_FACTEURS_A_ACTIVER --> CONNECTE: auth/2fa/setup/ puis auth/2fa/confirm/ (+ 10 codes de secours)
```

`CONNECTE` contient `access` et `refresh` ; les autres statuts, un `jeton_challenge`
valable 5 minutes et 5 essais.

## Catalogue et stock

| Route | Accès | Rôle |
|---|---|---|
| `GET products/` · `packagings/` (filtres `actif`, `recherche`) | tous les comptes | Produits et emballages consignés ; clients et livreurs ne voient que les actifs |
| `POST` · `PATCH products/{id}/` · `packagings/{id}/` | personnel | Création, modification, désactivation (`actif: false`) ; pas de suppression |
| `GET locations/` | personnel, livreur (le sien) | Magasin et emplacements des livreurs |
| `GET stocks/` (filtres `emplacement`, `article`, `sous_seuil`) | personnel, livreur (le sien) | `quantite`, `reserve`, `libre`, `seuil` |
| `PUT stocks/threshold/` | personnel | Seuil d'alerte par article et emplacement (`null` : aucune alerte) |
| `GET stock-movements/` (filtres `article`, `emplacement`, `type`, `depuis`, `jusqua`) | personnel | Historique, non modifiable |
| `POST stock-movements/` | personnel | `ENTREE` (destination), `SORTIE` (source), `TRANSFERT` (les deux), `AJUSTEMENT` (source si manque, destination si surplus ; motif obligatoire) |
| `POST stock-movements/{id}/correct/` | personnel | Mouvement inverse avec motif, une seule fois ; mouvements manuels uniquement |
| `GET stock-alerts/` (filtres `active`, `emplacement`) | personnel, livreur (les siennes) | Alertes de stock bas |

**Idempotence** : les deux `POST` sur les mouvements acceptent un en-tête `Idempotency-Key`
(64 caractères au plus, unique par saisie). Un renvoi avec le même corps rend la première
réponse sans rien créer ; avec un autre corps, `IDEMPOTENCE_CONFLIT`.

`STOCK_INSUFFISANT` précise `article`, `emplacement`, `demande` et `libre`.

## Sondes

| Route | Usage |
|---|---|
| `GET /api/v1/health/live` | Processus vivant (aucune dépendance) |
| `GET /api/v1/health/ready` | Base et cache disponibles (503 sinon) |
