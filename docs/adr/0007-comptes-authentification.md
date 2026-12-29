# ADR 0007 — Comptes et authentification

- Statut : accepté
- Date : 2026-12-28

## Contexte

L'API sert deux publics : le mobile (clients, livreurs) et le Web via le BFF (gestionnaires,
administrateurs). Le cahier des charges impose des JWT courts avec rotation et révocation,
une 2FA TOTP obligatoire pour le personnel, et l'absence d'énumération des comptes.

## Décision

1. **Modèle `User` personnalisé** (UUID, connexion par e-mail ou téléphone E.164), sans
   `PermissionsMixin` : l'autorisation repose sur `role`, jamais sur les permissions Django.
   L'admin Django n'est ouvert qu'au rôle ADMIN (`is_staff` calculé).
2. **Un profil par rôle** (`ClientProfile`, `LivreurProfile`, `StaffProfile`). Le rôle du
   personnel n'est stocké qu'une fois, dans `User.role` ; `StaffProfile.role` le lit. Deux
   colonnes auraient pu diverger, et aucune contrainte SQL ne peut les relier.
3. **simplejwt pour le format, logique maison pour le cycle de vie** (`apps/accounts/jetons.py`) :
   - rafraîchissement sous verrou de ligne (`select_for_update`), pas de double usage ;
   - réutilisation d'un jeton tourné = vol présumé, révocation de toute la session ;
   - claim `ver` comparé à `User.version_jetons` à chaque requête : révocation immédiate
     des jetons d'accès, sans liste noire d'accès ;
   - claim `mfa` : un jeton staff sans second facteur est refusé ;
   - claim `auth_time` : durée absolue de session de 30 jours ;
   - clé de signature `JWT_SIGNING_KEY` distincte de `SECRET_KEY`.
4. **2FA par django-otp (TOTP)**. Les codes de secours sont un modèle maison stocké haché
   (le `StaticDevice` de django-otp les garde en clair). Entre le mot de passe et le second
   facteur, un **jeton de challenge** signé (5 min, 5 essais, usage unique) remplace toute
   session côté serveur.
5. **Secrets courts** (codes e-mail, liens, codes de secours) stockés en **HMAC-SHA256** :
   leur entropie ou leur nombre d'essais borné rend Argon2 inutile, et l'empreinte permet
   une recherche directe en base. Les mots de passe restent en Argon2.
6. **Anti-énumération** à trois niveaux : réponses identiques, hachage factice quand le
   compte n'existe pas, durée minimale de réponse (`AUTH_DUREE_MINIMALE_S`) ; e-mails
   envoyés après commit par Celery.
7. **Journal d'audit en ajout seul**, garanti par le modèle, le queryset et un trigger
   PostgreSQL.

## Conséquences

- Une requête authentifiée lit l'utilisateur en base (vérification de `ver`, `is_active`) :
  coût accepté pour une révocation immédiate.
- Changer `JWT_SIGNING_KEY` déconnecte tout le monde (procédure de rotation d'urgence).
- Les secrets TOTP restent en clair en base (django-otp) : risque résiduel documenté dans
  `docs/securite.md`.
- La déconnexion ferme les sessions de tous les appareils (Q15).
