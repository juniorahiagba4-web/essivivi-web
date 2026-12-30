# Architecture

## Vue d'ensemble

```mermaid
flowchart LR
  subgraph Clients
    M[App mobile Flutter<br/>CLIENT, LIVREUR]
    N[Navigateur<br/>GESTIONNAIRE, ADMIN]
  end
  subgraph Web["essivivi-web"]
    F[Next.js BFF<br/>cookies chiffrés]
    A[API Django ASGI<br/>DRF + Channels]
    W[Worker Celery]
    B[Celery Beat]
  end
  P[(PostgreSQL)]
  R[(Redis)]
  S[(Stockage S3)]
  O[OSRM]
  FCM[Firebase FCM]
  SMTP[SMTP]

  M -- "HTTPS JWT / WSS ticket" --> A
  N -- "HTTPS cookies" --> F
  F -- "HTTPS JWT (serveur)" --> A
  A --> P
  A --> R
  A --> S
  A -. distance .-> O
  W --> P
  W --> FCM
  W --> SMTP
  B --> R
  W --> R
```

## Backend

Applications Django (`backend/apps/`) :

| App | Rôle |
|---|---|
| `core` | Erreurs RFC 9457, pagination, middlewares (corrélation, en-têtes), journaux, santé |
| `accounts` | Utilisateur, profils, JWT, 2FA, appareils |
| `catalog` | Article, Produit, Emballage |
| `inventory` | Emplacement, Stock, MouvementStock (append-only), Alerte |
| `orders` | Commande, lignes, frais |
| `dispatch` | Parts (Affectation), refus, expiration |
| `deliveries` | Livraison, échanges d'emballages, comptes emballages, retrait |
| `payments` | Paiements, remboursements |
| `messaging` | Conversations, messages (WebSocket) |
| `notifications` | Push FCM, e-mail, Web |
| `discipline` | Sanctions |
| `settings_app` | Paramètres typés |
| `audit` | Journal d'audit (append-only) |
| `geo` | Distance, OSRM, cache |

Flux d'une requête :

```mermaid
sequenceDiagram
  participant C as Client
  participant MW as Middlewares
  participant V as Vue DRF
  participant S as Service
  participant DB as PostgreSQL
  C->>MW: requête (+ X-Request-ID)
  MW->>V: request_id lié aux journaux
  V->>V: authentification, permissions rôle + objet, validation
  V->>S: appel métier
  S->>DB: transaction.atomic + select_for_update
  S-->>S: on_commit → tâches Celery (notifications)
  V-->>C: JSON, ou application/problem+json
```

## Profils de configuration

`config/settings/` : `base` (commun), `dev` (raccourcis documentés), `test` (rapide,
sans Redis), `prod` (refuse de démarrer si mal configuré, HTTPS/HSTS).

## Domaine (complété au fil des phases)

```mermaid
erDiagram
  ARTICLE ||--o| PRODUIT : "est"
  ARTICLE ||--o| EMBALLAGE : "est"
  EMBALLAGE |o--o{ PRODUIT : "consigne"
  LIVREUR_PROFILE ||--o| EMPLACEMENT : "a"
  EMPLACEMENT ||--o{ STOCK : "contient"
  ARTICLE ||--o{ STOCK : "solde"
  STOCK ||--o{ ALERTE : "stock bas"
  ARTICLE ||--o{ MOUVEMENT_STOCK : "concerne"
  EMPLACEMENT |o--o{ MOUVEMENT_STOCK : "source ou destination"
  MOUVEMENT_STOCK |o--o| MOUVEMENT_STOCK : "corrige"
```

Une source ou une destination vide désigne l'extérieur (fournisseur, client). Le solde
(`Stock`) et le mouvement sont écrits dans la même transaction, sous verrou de ligne.
