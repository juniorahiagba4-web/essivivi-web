# CLAUDE.md — essivivi-web

> À relire au début de chaque session. Tenir à jour à la fin de chaque phase.

## Projet

Plateforme de distribution de boissons et d'eau d'ESSIVIVI-Sarl (Lomé, Togo).
Ce dépôt contient l'**API Django** (backend unique du Web et du mobile Flutter
`essivivi-mobile`) et le **front Next.js** de gestion (rôles `GESTIONNAIRE` et `ADMIN`).

État : **phase 2 (catalogue et stock) terminée**. Prochaine : phase 3 (commandes).

| Phase | Contenu | État |
|---|---|---|
| 0 | Socle, outillage, CI, Docker | ✅ |
| 1 | Comptes, JWT, 2FA, permissions, audit | ✅ |
| 2 | Catalogue, stock, mouvements, alertes (RG12–14, RG16) | ✅ |
| 3 | Commandes, frais, distance (RG01–03, RG07, RG17) | ⏳ |
| 4 | Répartition, refus, expiration, sanctions (RG04–11) | |
| 5 | Livraison, retrait, paiements (RG15, RG18–25) | |
| 6 | Temps réel, notifications | |
| 7 | Front-end | |
| 8 | Durcissement, E2E, docs finales | |

## Arborescence

```
backend/   config/ (settings/{base,dev,test,prod}.py, urls, asgi, celery, routing)
           apps/<app>/ (models, services, selectors, state, api/, tasks, tests/)
           tests/      (transverses : settings, concurrence, invariants, N+1)
frontend/  src/app (App Router), src/lib, src/components, src/features
infra/     docker/ (Dockerfiles), scripts/ (osrm, sauvegarde)
docs/      architecture, api, securite (matrice ASVS), deploiement, questions-ouvertes, adr/
scripts/   dev.ps1 (équivalent Windows du Makefile), init-db-locale.ps1
```

## Commandes

| Action | Linux / CI | Windows (cette machine) |
|---|---|---|
| Tout vérifier (CI) | `make check` | `./scripts/dev.ps1 check` |
| Tests backend | `make test-back` | `./scripts/dev.ps1 test-back` |
| Tests front | `make test-front` | `./scripts/dev.ps1 test-front` |
| Lint / format | `make lint` / `make format` | idem avec `dev.ps1` |
| Typage | `make typecheck` | idem |
| Schéma OpenAPI | `make schema` | idem |
| Audits sécurité | `make audit` | idem |
| Pile Docker | `make up` / `make down` | Docker requis |

Un test précis : `cd backend && uv run pytest apps/core/tests/test_routes.py -k sonde`.

## Environnement local (Windows 10, 8 Go)

- PostgreSQL 18 **natif** (service Windows, port 5432) ; rôle créé par
  `scripts/init-db-locale.ps1` depuis `DATABASE_URL` du `.env`.
- **Pas de Redis ni de Docker en local** à ce jour : les tests n'en ont pas besoin
  (cache locmem, Celery eager, channel layer en mémoire). Docker reste nécessaire
  pour `make up`, l'E2E et Trivy ; la CI GitHub les exécute.
- Après un `Set-Content` PowerShell 5.1 : vérifier l'absence de BOM et d'accents corrompus
  (préférer les outils d'édition ou Python avec `encoding="utf-8"`).
- Node local 22.14 < Node 26 exigé : installer avec `npm install --engine-strict=false`
  tant que Node n'est pas mis à jour (la CI utilise Node 26.15.1).

## Versions épinglées (décidées en phase 0)

Python 3.13 · **Django 5.2 LTS** (pas 6.x, non LTS) · DRF 3.18 · django-stubs 5.2.9 +
djangorestframework-stubs 3.16.9 (dernières compatibles 5.2) · PostgreSQL 18.7 ·
Redis 8.6 · Node 26 LTS · Next.js 16.5 · React 19.3 · **TypeScript 6.0**
(TS 7 pas encore supporté par typescript-eslint) · uv 0.14 (CI, Docker, poste local) ·
simplejwt 5.5.1 · django-otp 1.8.1 (phase 1).
Verrous : `backend/uv.lock`, `frontend/package-lock.json` (`save-exact`).

## Conventions backend

- **Toute la logique métier dans `services.py`** (transactions incluses). Vues DRF
  fines : valider, appeler le service, sérialiser. Lectures complexes dans `selectors.py`.
- **Stock** : uniquement via `inventory.services.enregistrer_mouvement()`
  (atomic + `select_for_update` dans l'ordre des PK). Jamais de `Stock.save()` direct.
  Emplacements : `magasin()`, `emplacement_de(profil_livreur)`. Correction :
  `corriger_mouvement()` ; seuil : `definir_seuil()`. Lectures filtrées par utilisateur dans
  `inventory/selectors.py`. Plusieurs articles dans une transaction : les traiter dans
  l'ordre des PK d'article (interblocages).
- **Catalogue** : `Produit` et `Emballage` héritent d'`Article` ; le stock référence `Article`.
- **Statuts** : machines à états explicites (`state.py`), une fonction par transition,
  `TransitionInterdite` sinon. Statut de commande **calculé** par un service unique.
- **Effets de bord** (notifications, messages système) : `transaction.on_commit()` + Celery.
- **Erreurs** : lever une sous-classe de `apps.core.errors.ErreurMetier` avec un
  `CodeErreur` stable. Le gestionnaire produit du RFC 9457 (`application/problem+json`).
  Ne jamais renommer un code d'erreur.
- **Montants** : entiers FCFA (`PositiveIntegerField`/`BigIntegerField`), jamais de float.
  Coordonnées : `DecimalField(9, 6)`. Heures en UTC, affichage Africa/Lome.
- **Sérialiseurs** : `fields` explicites (jamais `__all__`), champs sensibles `read_only`.
  Le client n'envoie que des identifiants et des quantités ; tout montant est recalculé.
- **Permissions** : par rôle ET par objet sur chaque vue ; filtrer dans `get_queryset()`.
  Chaque ressource a des tests anti-IDOR (`test_idor.py`).
- **Idempotence** : `Idempotency-Key` sur les créations venant du mobile et les saisies de
  stock, via `apps.core.idempotence.executer_idempotent(request, action)`.
- Nommage : domaine en **français** (modèles, services, codes d'erreur) ; routes d'API en
  anglais (`/api/v1/orders/`), comme spécifié.
- Logs : `apps.core.logging.get_logger(__name__)` ; ne jamais journaliser de secret ni
  de donnée personnelle (le processeur masque en filet de sécurité, pas en garantie).
- Pagination : 20 par défaut, **100 maximum**.
- **Comptes** (`apps/accounts`, ADR 0007) : rôles `CLIENT | LIVREUR | GESTIONNAIRE | ADMIN |
  SYSTEME` dans `User.role` (source unique). Permissions DRF : `EstClient`, `EstLivreur`,
  `EstGestionnaire` (gestionnaire **ou** admin), `EstAdmin` (`apps.accounts.permissions`).
  Toute révocation passe par `jetons.revoquer_tous_les_jetons()` ; tout auteur
  automatique est `services.utilisateur_systeme()`.
- **Audit** : `apps.audit.services.journaliser(ActionAudit.X, auteur=…, entite=…,
  entite_id=…, details=…, requete=…)` pour toute action sensible. `details` : jamais de
  secret ni de donnée personnelle. Nouvelle action = nouvelle valeur de `ActionAudit`.
- Routes anonymes sensibles : hériter de `_VueAuthAnonyme` (throttling IP + compte, durée
  minimale de réponse, mêmes réponses que le compte existe ou non).

## Conventions de tests

- Chaque règle métier RGxx a au moins un test dont le nom contient `rgxx`
  (ex. `test_rg12_stock_jamais_negatif`).
- PostgreSQL réel obligatoire (contraintes, triggers, verrous). Concurrence :
  `@pytest.mark.django_db(transaction=True)` + marqueur `concurrency`.
- Couverture ≥ 85 % globale ; 100 % sur `inventory`, `dispatch`, `deliveries`, `payments`.
- Hypothesis pour les invariants de stock.
- Fabriques : `apps.accounts.tests.factories` (`ClientFactory`, `LivreurFactory`,
  `GestionnaireFactory`, `AdminFactory`, `activer_totp`, `code_totp`). Fixture `client_de(user)`
  = client API authentifié (2FA faite). E-mails : `django_capture_on_commit_callbacks(execute=True)`
  puis `mail.outbox`. Stock : `ProduitFactory`, `EmballageFactory` (`apps.catalog.tests.factories`),
  `approvisionner`, `emplacement_livreur`, `solde` (`apps.inventory.tests.factories`). Le cache est vidé entre chaque test.

## Conventions front

- TypeScript strict (+ `noUncheckedIndexedAccess`). Types d'API **générés**
  (`openapi-typescript`), jamais écrits à la main.
- BFF : le navigateur ne voit jamais de JWT (cookies chiffrés HttpOnly, SameSite=Strict).
- Next 16 : la protection des routes se fait dans `src/proxy.ts` (ex-`middleware.ts`).
  Lire `node_modules/next/dist/docs/` avant d'utiliser une API Next (changements majeurs).
- Interface en français, WCAG 2.1 AA, états chargement/erreur/vide partout.
- Aucune police ni ressource externe (CSP stricte).

## Git

- Conventional Commits, commits atomiques : `feat(orders): …`, `fix(inventory): …`,
  `chore(ci): …`, `docs: …`, `test(dispatch): …`.
- `main` protégée : PR + CI verte. Jamais de `.env`, secret ou clé commités (gitleaks).

## Règles métier clés (résumé ; texte complet dans `docs/regles-metier.md`)

- **RG03** acceptation si stock libre total couvre chaque ligne (+ paiement confirmé si prépaiement exigé).
- **RG04** somme des parts actives ≤ quantité commandée, par produit.
- **RG06** statut commande calculé depuis les parts (service unique).
- **RG09** refus : motif obligatoire, max 3/jour/livreur, expirations comprises (jour Africa/Lome).
- **RG12/13** stock jamais négatif (contrainte + code) ; mouvements append-only (trigger PG).
- **RG17** frais = max(frais_minimum, arrondi(distance_km × prix_km)), OSRM sinon vol d'oiseau × 1,3.
- **RG20** annulation client tant qu'aucune part n'est EN_ROUTE ou PRETE.
- Code de confirmation : 6 chiffres (`secrets`), haché, 3 essais.

Hypothèses validées : voir `docs/questions-ouvertes.md` (toujours révisables).
Q14 à Q19 (phase 1), Q21 à Q23 (phase 2) : **à valider** par le porteur du projet.

## Raccourcis autorisés uniquement en `dev`

`DEBUG=True`, e-mails console/Mailpit, logs console lisibles, documentation OpenAPI
(admins seulement), HTTP sans TLS sur localhost. Le profil `test` utilise MD5 pour la
vitesse (un test vérifie qu'Argon2 reste le hacheur principal ailleurs).
