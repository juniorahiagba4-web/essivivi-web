# Sécurité : matrice des exigences

Référentiels : OWASP ASVS 4.0.3 niveau 2 (V…), OWASP API Security Top 10 2023 (API…),
OWASP Top 10 2021 (A…). Chaque ligne relie une exigence au code et au test qui la couvre.
Complétée à chaque phase ; revue intégrale en phase 8.

Légende : ✅ couvert et testé · 🟡 partiel · ⏳ phase prévue

| Exigence | Réf. | Code | Test | État |
|---|---|---|---|---|
| Démarrage refusé en prod si `DEBUG` ou variable critique manquante | V14.1, A05 | `config/settings/validation.py`, `config/settings/prod.py` | `tests/test_settings_production.py` | ✅ |
| Secret fort, distinct par environnement | V6.4, V14.1 | `validation.py` (longueur, préfixes interdits) | `test_configuration_dangereuse_refusee` | ✅ |
| `ALLOWED_HOSTS` sans joker, origines https en prod | V14.5, A05 | `validation.py` | idem | ✅ |
| Admin Django sur URL non devinable, désactivable | V14.1, API8 | `config/urls.py`, `validation.py` | `test_admin_uniquement_sur_url_non_devinable` | 🟡 (rôle ADMIN + 2FA en phase 1) |
| Argon2 en hacheur principal | V2.4.1 | `settings/base.py` | `test_argon2_est_le_hacheur_principal_hors_tests` | ✅ |
| Validateurs de mot de passe (12 car., mots courants) | V2.1 | `settings/base.py` | ⏳ phase 1 | 🟡 |
| Erreurs sans fuite d'information interne | V7.4.1, A05 | `apps/core/exceptions.py` | `test_erreur_inattendue_ne_divulgue_rien` | ✅ |
| Identifiant de corrélation sûr (anti-injection de logs) | V7.1, A09 | `apps/core/middleware.py` | `test_request_id_entrant_malforme_remplace` | ✅ |
| Journaux sans secret ni donnée personnelle | V7.1.1–7.1.2, A09 | `apps/core/logging.py` | `apps/core/tests/test_logging.py` | ✅ |
| CSP stricte, `frame-ancestors 'none'`, nosniff, Referrer-Policy, Permissions-Policy | V14.4, A05 | `SecurityHeadersMiddleware`, `next.config.ts` | `test_entetes_de_securite_sur_l_api` | 🟡 (CSP nonce front en phase 7) |
| Réponses d'API non mises en cache | V8.2.1 | `SecurityHeadersMiddleware` | idem | ✅ |
| HTTPS, HSTS preload, cookies Secure/HttpOnly/`__Host-` | V9.1, V3.4 | `settings/prod.py` | ⏳ test de settings prod (phase 8) | 🟡 |
| CORS en liste blanche stricte | V14.5.3, API8 | `settings/base.py` | `test_cors_refuse_une_origine_inconnue` | ✅ |
| Pagination plafonnée (100) | API4 | `apps/core/pagination.py` | `test_taille_plafonnee_a_100` | ✅ |
| Throttling anonyme / authentifié | V11.1, API4 | `settings/base.py` | ⏳ phase 1 (par compte et par IP) | 🟡 |
| Délai maximal des requêtes SQL | API4 | `settings/base.py` (`statement_timeout`) | — | ✅ |
| Documentation OpenAPI hors prod, admins seulement | API9 | `apps/core/permissions.py` | `test_documentation_*` | ✅ |
| Conteneurs non root, images épinglées, healthchecks | V14.2, A06 | `infra/docker/*.Dockerfile` | CI `images.yml` (contrôle de l'utilisateur) | ✅ |
| Ports de dev liés à 127.0.0.1, Redis avec mot de passe | V14.1 | `docker-compose.yml` | CI `compose` | ✅ |
| Détection de secrets | V14.3, A07 | `.pre-commit-config.yaml` (gitleaks) | CI `security.yml` | ✅ |
| Audit des dépendances et SAST | V14.2, A06 | CI : pip-audit, npm audit, bandit, CodeQL, Trivy | workflows | ✅ |
| Actions CI épinglées par SHA, permissions minimales | A08 | `.github/workflows/*` | revue | ✅ |
| Authentification JWT, rotation, liste noire, révocation | V3, API2 | ⏳ phase 1 | | ⏳ |
| 2FA TOTP obligatoire pour le personnel | V2.8, API2 | ⏳ phase 1 | | ⏳ |
| Anti-énumération, temps constant, verrouillage progressif | V2.2, API2 | ⏳ phase 1 | | ⏳ |
| Permissions rôle + objet, anti-IDOR | V4.1–4.2, API1, API5 | ⏳ phases 1–6 | | ⏳ |
| Assignation de masse interdite, montants recalculés | V5.1, API3, API6 | ⏳ phases 3–5 | | ⏳ |
| Pièces jointes : type réel, 5 Mo, ré-encodage, URL signées | V12, A04 | ⏳ phase 6 | | ⏳ |
| WebSocket : origine, ticket, autorisation, débit | V13.5 | ⏳ phase 6 | | ⏳ |
| Appels externes : délais, nouvelles tentatives, disjoncteur | V13, API10 | ⏳ phases 3, 6 | | ⏳ |
| BFF : cookies chiffrés, CSRF, aucun JWT dans le navigateur | V3.4, V13.2 | ⏳ phase 7 | | ⏳ |
| Journal d'audit append-only | V7.2, A09 | ⏳ phase 1 | | ⏳ |
