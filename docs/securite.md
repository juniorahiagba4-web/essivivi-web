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
| Admin Django sur URL non devinable, désactivable, rôle ADMIN + 2FA | V14.1, V4.3.1, API8 | `config/urls.py`, `validation.py`, `apps/accounts/admin_site.py` | `test_admin_uniquement_sur_url_non_devinable`, `test_admin_django_exige_role_admin_et_2fa`, `test_admin_django_redirige_un_admin_sans_2fa` | ✅ |
| Argon2 en hacheur principal | V2.4.1 | `settings/base.py` | `test_argon2_est_le_hacheur_principal_hors_tests` | ✅ |
| Validateurs de mot de passe (12 car., mots courants, similarité, complexité ou phrase ≥ 20 car.) | V2.1.1, V2.1.7 | `settings/base.py`, `apps/accounts/validators.py` | `test_inscription_refuse_les_mots_de_passe_faibles`, `test_complexite_du_mot_de_passe` | ✅ |
| Erreurs sans fuite d'information interne | V7.4.1, A05 | `apps/core/exceptions.py` | `test_erreur_inattendue_ne_divulgue_rien` | ✅ |
| Identifiant de corrélation sûr (anti-injection de logs) | V7.1, A09 | `apps/core/middleware.py` | `test_request_id_entrant_malforme_remplace` | ✅ |
| Journaux sans secret ni donnée personnelle | V7.1.1–7.1.2, A09 | `apps/core/logging.py` | `apps/core/tests/test_logging.py` | ✅ |
| CSP stricte, `frame-ancestors 'none'`, nosniff, Referrer-Policy, Permissions-Policy | V14.4, A05 | `SecurityHeadersMiddleware`, `next.config.ts` | `test_entetes_de_securite_sur_l_api` | 🟡 (CSP nonce front en phase 7) |
| Réponses d'API non mises en cache | V8.2.1 | `SecurityHeadersMiddleware` | idem | ✅ |
| HTTPS, HSTS preload, cookies Secure/HttpOnly/`__Host-` | V9.1, V3.4 | `settings/prod.py` | ⏳ test de settings prod (phase 8) | 🟡 |
| CORS en liste blanche stricte | V14.5.3, API8 | `settings/base.py` | `test_cors_refuse_une_origine_inconnue` | ✅ |
| Pagination plafonnée (100) | API4 | `apps/core/pagination.py` | `test_taille_plafonnee_a_100` | ✅ |
| Throttling anonyme / authentifié, auth par IP **et** par compte | V2.2.1, V11.1, API4 | `settings/base.py`, `apps/accounts/throttling.py` | `test_limitation_par_ip`, `test_limitation_par_compte_quelle_que_soit_l_ip` | ✅ |
| Délai maximal des requêtes SQL | API4 | `settings/base.py` (`statement_timeout`) | — | ✅ |
| Documentation OpenAPI hors prod, admins avec 2FA seulement | API9 | `apps/core/permissions.py`, `config/urls.py` | `test_documentation_*` | ✅ |
| Conteneurs non root, images épinglées, healthchecks | V14.2, A06 | `infra/docker/*.Dockerfile` | CI `images.yml` (contrôle de l'utilisateur) | ✅ |
| Ports de dev liés à 127.0.0.1, Redis avec mot de passe | V14.1 | `docker-compose.yml` | CI `compose` | ✅ |
| Détection de secrets | V14.3, A07 | `.pre-commit-config.yaml` (gitleaks) | CI `security.yml` | ✅ |
| Audit des dépendances et SAST | V14.2, A06 | CI : pip-audit, npm audit, bandit, CodeQL, Trivy | workflows | ✅ |
| Actions CI épinglées par SHA, permissions minimales | A08 | `.github/workflows/*` | revue | ✅ |
| JWT : accès 10 min, rafraîchissement 7 j, rotation + liste noire sous verrou | V3.3, V3.5, API2 | `apps/accounts/jetons.py`, `SIMPLE_JWT` | `test_jeton_d_acces_valable_10_minutes`, `test_rafraichissement_valable_7_jours`, `test_rotation_du_jeton_de_rafraichissement` | ✅ |
| Réutilisation d'un jeton tourné = révocation de toute la session | V3.5.3, API2 | `jetons.rafraichir_jetons` | `test_reutilisation_d_un_jeton_tourne_revoque_toute_la_session` | ✅ |
| Révocation immédiate (déconnexion, mot de passe, désactivation, rôle, 2FA réinitialisée) | V3.3.1, V3.3.3 | `revoquer_tous_les_jetons`, claim `ver` vérifié à chaque requête | `test_deconnexion_revoque_immediatement_tous_les_jetons`, `test_changement_de_*_revoque_*`, `test_desactivation_revoque_les_jetons` | ✅ |
| Durée absolue de session (30 j) | V3.3.2 | claim `auth_time`, `SESSION_DUREE_ABSOLUE` | `test_session_absolue_de_30_jours` | ✅ |
| 2FA TOTP obligatoire pour le personnel (activation au 1er login), codes TOTP non rejouables | V2.8, API2 | `services.connecter`, `AuthentificationJWT` (claim `mfa`), django-otp | `test_staff_sans_2fa_doit_l_activer_avant_tout_jeton`, `test_activation_2fa_au_premier_login_staff`, `test_jeton_staff_sans_second_facteur_refuse`, `test_code_totp_non_rejouable` | ✅ |
| 10 codes de secours hachés, usage unique | V2.6 | `CodeSecours`, `services._generer_codes_secours` | `test_code_de_secours_a_usage_unique`, `test_regeneration_des_codes_de_secours` | ✅ |
| Jeton de challenge 2FA : signé, 5 min, 5 essais, usage unique | V2.8.4, V2.2.1 | `jetons.creer_challenge` / `lire_challenge` | `test_challenge_*` | ✅ |
| Anti-énumération : mêmes réponses, hachage factice, durée minimale | V2.2.1, V3.2, API2 | `services` (`_hachage_factice`), `DureeMinimaleMixin` | `test_pas_d_enumeration_*`, `test_compte_inconnu_subit_le_meme_cout_de_hachage`, `test_duree_de_reponse_minimale`, `test_*_meme_reponse*` | ✅ |
| Verrouillage progressif (5 échecs → 1 min, doublé, plafond 1 h) + alerte e-mail | V2.2.1 | `services._enregistrer_echec` | `test_verrouillage_progressif_apres_5_echecs`, `test_verrouillage_plafonne_a_une_heure` | ✅ |
| Vérification d'e-mail : 6 chiffres, 10 min, 5 essais, haché | V2.5, V2.7 | `services.verifier_email`, `CodeVerificationEmail` | `test_verification_email_*` | ✅ |
| Réinitialisation : jeton aléatoire haché, 30 min, usage unique, dans le fragment de l'URL | V2.5.1–2.5.6 | `services.utiliser_jeton`, `emails._lien` | `test_reinitialisation_avec_jeton_valide`, `test_jeton_expire_apres_30_minutes`, `test_nouvelle_demande_invalide_l_ancien_jeton` | ✅ |
| Notification des événements sensibles (mot de passe modifié, verrouillage) | V2.2.3 | `apps/accounts/emails.py` | `test_changement_journalise_et_notifie`, `test_verrouillage_progressif_apres_5_echecs` | ✅ |
| Codes et liens jamais dans les journaux Celery | V7.1.1 | `emails._planifier` (`argsrepr`) | revue | ✅ |
| Permissions par rôle sur chaque vue (comptes, audit) | V4.1, API5 | `apps/accounts/permissions.py` | `test_routes_admin_refusees_aux_autres_roles`, `test_matrice_des_permissions_par_role` | ✅ |
| Anti-IDOR (comptes) | V4.2.1, API1 | `/me/` sans identifiant, `users/` réservé ADMIN | `test_un_client_ne_lit_que_son_propre_profil` | 🟡 (autres ressources : phases 3–6) |
| Permissions et anti-IDOR (catalogue, stock) | V4.1, V4.2.1, API1, API5 | `apps/inventory/selectors.py`, vues `catalog` et `inventory` | `apps/inventory/tests/test_idor.py`, `test_client_et_livreur_ne_*` | ✅ |
| Mouvements de stock append-only (modèle, queryset, trigger PostgreSQL) | V7.3.3, A08 | `apps/inventory/` (migration `0002`) | `test_rg13_mouvement_immuable_*` | ✅ |
| Stock cohérent en concurrence (verrous, contraintes) | V11.1.6, A04 | `inventory/services.py` | `tests/test_concurrence_stock.py`, `tests/test_invariants_stock.py` | ✅ |
| Rejeu de requête sans doublon | V11.1, API6 | `apps/core/idempotence.py` | `test_idempotence.py`, `test_double_envoi_ne_cree_qu_un_mouvement` | ✅ |
| Assignation de masse interdite (comptes) | V5.1.2, API3 | sérialiseurs à champs explicites, `read_only_fields` | `test_inscription_ignore_les_champs_sensibles_envoyes`, `test_me_champs_sensibles_non_modifiables` | 🟡 (montants : phases 3–5) |
| Dernier administrateur protégé, actions sur soi-même interdites | V4.1.3 | `services._proteger_dernier_admin`, `_interdire_soi_meme` | `test_le_dernier_administrateur_actif_est_protege`, `test_actions_interdites_sur_son_propre_compte` | ✅ |
| Minimisation : purge des secrets expirés | V8.3.8 | `apps/accounts/tasks.py` (Celery Beat, quotidien) | `test_purge_des_secrets_expires` | ✅ |
| Assignation de masse interdite, montants recalculés | V5.1, API3, API6 | ⏳ phases 3–5 | | ⏳ |
| Pièces jointes : type réel, 5 Mo, ré-encodage, URL signées | V12, A04 | ⏳ phase 6 | | ⏳ |
| WebSocket : origine, ticket, autorisation, débit | V13.5 | ⏳ phase 6 | | ⏳ |
| Appels externes : délais, nouvelles tentatives, disjoncteur | V13, API10 | ⏳ phases 3, 6 | | ⏳ |
| BFF : cookies chiffrés, CSRF, aucun JWT dans le navigateur | V3.4, V13.2 | ⏳ phase 7 | | ⏳ |
| Journal d'audit append-only (modèle, queryset, trigger PostgreSQL, admin en lecture seule) | V7.2, V7.3.3, A09 | `apps/audit/` (migration `0002`) | `apps/audit/tests/test_journal.py` | ✅ |

## Risques résiduels connus (phase 1)

- **Secrets TOTP en clair en base** (comportement de django-otp). Atténuation : accès à la
  base restreint, sauvegardes chiffrées (voir `deploiement.md`). Chiffrement applicatif
  envisagé en phase 8.
- **Verrouillage de compte exploitable pour gêner un utilisateur** (déni de service ciblé).
  Atténuation : durée plafonnée à 1 h, throttling par IP, déverrouillage par un admin
  (`POST /users/{id}/unlock/`), e-mail d'alerte au titulaire.
- **Mots de passe compromis** : contrôle hors ligne (liste de Django, 20 000 entrées) ;
  pas d'appel à un service externe (Have I Been Pwned) pour ne divulguer aucune donnée.
