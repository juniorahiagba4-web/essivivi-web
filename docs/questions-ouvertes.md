# Questions ouvertes

Chaque question ambiguë du cahier des charges est consignée ici avec l'hypothèse
appliquée. Statuts : **validée** (par le porteur du projet, révisable),
**à valider**, **tranchée** (réponse définitive).

| # | Sujet | Hypothèse appliquée | Statut |
|---|---|---|---|
| Q1 | Consigne (RG02 / RG15) : quand facturer `montant_consigne` ? | Facturée à la commande uniquement pour les clients **sans** `CompteEmballage`. À la livraison, l'écart (dus − rendus) s'ajoute au compte du client s'il en a un ; sinon il est déjà couvert par la consigne facturée. | validée 2026-12-24 |
| Q2 | Qu'est-ce qu'« avoir un compte emballage » ? | Le compte est ouvert explicitement par un gestionnaire ou un admin ; pas d'ouverture automatique. | validée 2026-12-24 |
| Q3 | RG08 : « assez de stock libre » pour un livreur `EN_LIVRAISON` | Le livreur couvre au moins une ligne de la commande en entier. | validée 2026-12-24 |
| Q4 | Devenir des quantités d'une part `ECHOUEE` | Elles redeviennent « à affecter » ; la réservation est libérée ; la marchandise reste dans le stock du livreur ; le gestionnaire réaffecte. | validée 2026-12-24 |
| Q5 | Mouvement `RESERVATION` : « stock avant / après » | On enregistre à la fois quantité et réservé, avant et après. | validée 2026-12-24 |
| Q6 | Mobile money : intégration opérateur (T-Money, Flooz) ? | Non : déclaration avec référence, puis confirmation manuelle du gestionnaire (RG18). | validée 2026-12-24 |
| Q7 | Remboursement (RG20) | Modèle `Remboursement` distinct (`A_TRAITER`, `EFFECTUE`), journalisé dans l'audit. | validée 2026-12-24 |
| Q8 | Auteur des actions automatiques | Utilisateur technique `systeme`, inactif, sans connexion possible. | validée 2026-12-24 |
| Q9 | Longueur du code de confirmation (4 à 6) | 6 chiffres. | validée 2026-12-24 |
| Q10 | Admin Django en production | Désactivé par défaut (`DJANGO_ADMIN_ENABLED=false`). | validée 2026-12-24 |
| Q11 | MinIO en local : l'édition communautaire ne publie plus d'images Docker (dépôt `minio/minio` vide). | **SeaweedFS 4.59** (compatible S3, Apache 2.0, maintenu) à la place, via `django-storages` (S3). Le code ne dépend que de l'API S3 : changer de fournisseur ne touche que la config. Voir ADR 0005. | validée 2026-12-26 |
| Q12 | Node.js local 22.14 trop ancien (certaines dépendances exigent ≥ 22.18). | Cible **Node 26 LTS** (Active LTS) partout ; mise à jour du poste local demandée. | validée 2026-12-26 |
| Q13 | TypeScript 7 est sorti mais `typescript-eslint` ne le supporte pas encore. | **TypeScript 6.0.3** en attendant ; passage à TS 7 quand `typescript-eslint` le supporte. Voir ADR 0004. | validée 2026-12-26 |
| Q14 | Inscription : l'e-mail est-il obligatoire si l'on peut se connecter par téléphone ? | **Oui**, e-mail obligatoire pour tous (seul canal de vérification et de réinitialisation prévu, pas de SMS) ; téléphone facultatif, unique, normalisé E.164 (8 chiffres = numéro togolais). Connexion par l'un ou l'autre. | validée 2026-12-29 |
| Q15 | « Révocation de tous les jetons à la déconnexion » : tous les appareils ? | **Oui**, la déconnexion ferme toutes les sessions de l'utilisateur (lecture littérale, la plus prudente). | validée 2026-12-29 |
| Q16 | Création des comptes livreur et personnel | Par un **ADMIN** uniquement ; l'intéressé reçoit un lien d'activation (72 h) pour choisir son mot de passe, ce qui vérifie aussi son e-mail. Un client ne s'inscrit que lui-même. | validée 2026-12-29 |
| Q17 | Changement de rôle | Seulement entre GESTIONNAIRE et ADMIN (les profils client et livreur portent des données propres) ; jamais sur soi-même ; il reste toujours au moins un ADMIN actif. Pour changer de métier, créer un autre compte. | validée 2026-12-29 |
| Q18 | Statut initial d'un livreur créé | `HORS_SERVICE` jusqu'à sa première prise de service (pas de proposition de livraison avant). | validée 2026-12-29 |
| Q19 | Modification de l'e-mail par l'utilisateur | Non disponible en phase 1 (champ en lecture seule) : nécessite une nouvelle vérification ; à ajouter si besoin. | validée 2026-12-29 |
| Q20 | Chargement d'un livreur : faut-il qu'il confirme la quantité reçue ? | Non : le transfert est **immédiat** ; un écart se règle par une correction. | validée 2026-12-29 |
| Q21 | Correction manuelle (RG13) des mouvements nés d'une commande (réservation, libération, livraison, vides) | **Refusée** : elle désaccorderait le stock et la commande. Seuls entrée, sortie, transfert et ajustement se corrigent à la main ; à revoir en phase 5. | validée 2026-12-29 |
| Q22 | Livreur ou article désactivé qui a encore du stock | On peut **reprendre** le stock d'un livreur désactivé, pas lui en ajouter ; on peut **écouler** un article désactivé, pas en faire entrer. Une correction reste possible. | validée 2026-12-29 |
| Q23 | RG20 : l'annulation est-elle aussi bloquée quand la part est `PRETE` (retrait) ? | **Oui** : le client ne peut plus annuler une commande déjà préparée ; le gestionnaire le peut toujours. Complète RG20, qui ne cite que `EN_ROUTE`. | validée 2026-12-29 |
| Q24 | RG16 : alerte de stock bas sur un article ou chez un livreur désactivé | **Aucune alerte** : ce stock ne sera pas réapprovisionné. Les alertes ouvertes se ferment à la désactivation et sont réévaluées à la réactivation. | validée 2026-12-29 |
