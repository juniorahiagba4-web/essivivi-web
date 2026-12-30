# Phase 2 — Catalogue et stock : plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Catalogue administrable et stock jamais négatif, tracé mouvement par mouvement, avec alertes de stock bas.

**Architecture:** `apps/catalog` porte les articles ; `apps/inventory` porte emplacements, soldes, mouvements et alertes. Tout changement de solde passe par `enregistrer_mouvement()`, qui verrouille, vérifie, écrit le mouvement et évalue l'alerte dans une seule transaction. Les vues DRF restent fines.

**Tech Stack:** Python 3.13, Django 5.2, DRF 3.18, PostgreSQL 18, pytest, Hypothesis. Aucune dépendance nouvelle.

**Spec:** [2026-12-29-phase-2-catalogue-stock-design.md](../specs/2026-12-29-phase-2-catalogue-stock-design.md), règles dans [regles-metier.md](../../regles-metier.md)

## Global Constraints

- Branche `feat/phase-2-catalogue-stock`, créée depuis `feat/phase-1-comptes`.
- Logique dans `services.py` ; aucune écriture de `Stock.quantite` ou `Stock.reserve` ailleurs que dans `inventory/services.py`.
- Montants en entiers FCFA ; heures en UTC ; domaine en français, routes en anglais.
- Sérialiseurs : `fields` explicites. Erreurs : `ErreurMetier` avec un `CodeErreur` existant.
- Chaque test de règle porte `rgxx` dans son nom. Couverture : 85 % globale, 100 % sur `inventory`.
- `mypy --strict` et `ruff` propres ; commits conventionnels.
- Commandes lancées depuis `backend/` : `uv run pytest <chemin>`.

## Review Focus

1. Double envoi d'une entrée de stock (réseau lent) : un seul mouvement → tâche 1 et tâche 7.
2. Quantité énorme (dépassement d'entier PostgreSQL) : 400, jamais 500 → tâche 7.
3. Livreur désactivé qui détient du stock : on peut reprendre son stock, pas lui en ajouter → tâche 4.
4. Article désactivé encore en stock : on peut l'écouler, plus en faire entrer → tâche 4.
5. Seuil réglé sur un article jamais stocké à cet endroit : la ligne à 0 est créée et l'alerte s'ouvre → tâche 6.

---

### Task 1: Idempotence générique

**Files:** Create `apps/core/models.py`, `apps/core/idempotence.py`, `apps/core/migrations/` ; Test `apps/core/tests/test_idempotence.py`

**Interfaces — Produces:**
- Modèle `CleIdempotence(user FK CASCADE, cle CharField(64), empreinte CharField(64), statut_http, corps JSONField, cree_le)`, unique `(user, cle)`.
- `executer_idempotent(request: Request, action: Callable[[], Response]) -> Response`

- [ ] **Step 1: Tests** (base réelle, `action` factice qui compte ses appels)
  - `test_sans_en_tete_l_action_est_toujours_executee` : 2 appels → compteur 2.
  - `test_meme_cle_meme_corps_rejoue_la_reponse` : compteur 1, même statut et même corps.
  - `test_meme_cle_autre_corps_est_refuse` : `ErreurMetier`, `code == IDEMPOTENCE_CONFLIT`, `status_http == 422`.
  - `test_une_action_en_echec_libere_la_cle` : l'action lève, puis réussit → compteur 2, statut 201.
  - `test_la_cle_est_propre_a_chaque_utilisateur` : deux utilisateurs, même clé → compteur 2.
  - `test_cle_trop_longue_refusee` : 65 caractères → `ValidationError`.
- [ ] **Step 2:** `uv run pytest apps/core/tests/test_idempotence.py` → échec d'import.
- [ ] **Step 3: Implémenter.** Empreinte = SHA-256 de méthode + chemin + JSON trié du corps. Dans un `atomic()`, insérer la clé avant d'exécuter l'action : une requête concurrente attend sur la contrainte unique, puis relit la réponse enregistrée. Le corps est stocké après passage par `JSONRenderer`.
- [ ] **Step 4:** même commande → tout passe.
- [ ] **Step 5:** `git commit -m "feat(core): idempotence générique des créations"`

### Task 2: Catalogue

**Files:** Create `apps/catalog/{__init__,apps,models,services,admin}.py`, `apps/catalog/migrations/`, `apps/catalog/api/{__init__,serializers,views,urls}.py`, `apps/catalog/tests/{__init__,factories,test_modeles,test_api}.py` ; Modify `config/settings/base.py`, `config/urls.py`, `apps/audit/models.py`

**Interfaces — Produces:**
- `TypeArticle` : `PRODUIT`, `EMBALLAGE`.
- `Article(nom CharField(120), type, actif=True, cree_le)` ; unique `(type, Lower(nom))`.
- `Emballage(Article)` : `montant_consigne PositiveIntegerField`.
- `Produit(Article)` : `prix PositiveIntegerField` (> 0), `emballage FK Emballage PROTECT null`, `emballages_par_unite PositiveSmallIntegerField null` ; contrainte : les deux nuls, ou emballage renseigné et nombre ≥ 1. Héritage multi-tables ; `type` est fixé par la sous-classe.
- `creer_produit(auteur, donnees, requete=None) -> Produit`, `modifier_produit(auteur, produit, donnees, requete=None) -> Produit`, et `creer_emballage` / `modifier_emballage` de même forme.
- `ProduitFactory(**kw) -> Produit`, `EmballageFactory(**kw) -> Emballage` (fonctions typées, comme `accounts`).
- `ActionAudit.ARTICLE_CREE`, `ActionAudit.ARTICLE_MODIFIE`.
- Routes `/api/v1/products/`, `/api/v1/packagings/` : GET, POST, PATCH ; filtre `actif`, recherche `recherche` sur le nom.

- [ ] **Step 1: Tests des modèles** : `IntegrityError` pour un prix à 0, un emballage sans nombre, un nombre sans emballage, et deux produits « Eau 1 L » / « eau 1 l ».
- [ ] **Step 2: Tests d'API**
  - `test_gestionnaire_cree_un_produit` : 201, prix entier rendu, une entrée d'audit `ARTICLE_CREE`.
  - `test_client_et_livreur_ne_voient_que_les_actifs` : liste sans l'inactif ; détail de l'inactif → 404.
  - `test_client_et_livreur_ne_peuvent_pas_ecrire` : POST et PATCH → 403.
  - `test_anonyme_refuse` : 401.
  - `test_suppression_impossible` : DELETE → 405, même pour l'admin.
  - `test_nom_en_double_refuse` : 400, `champ == "nom"`.
  - `test_modification_journalise_les_champs_changes` : `details == {"champs": ["prix"]}`.
  - `test_liste_a_nombre_de_requetes_constant` : même compte avec 1 et 10 produits consignés.
- [ ] **Step 3:** `uv run pytest apps/catalog` → échec d'import.
- [ ] **Step 4: Implémenter** modèles, migration, services, API et admin en lecture seule (`LectureSeuleAdmin`).
- [ ] **Step 5:** `uv run pytest apps/catalog` → tout passe ; `uv run python manage.py makemigrations --check --dry-run --settings=config.settings.test` → « No changes detected ».
- [ ] **Step 6:** `git commit -m "feat(catalog): produits et emballages consignés"`

### Task 3: Emplacements, soldes et mouvements (modèles)

**Files:** Create `apps/inventory/{__init__,apps,models,admin,services}.py`, `apps/inventory/migrations/{0001_initial,0002_mouvement_ajout_seul,0003_emplacements_initiaux}.py`, `apps/inventory/tests/{__init__,factories,test_modeles}.py` ; Modify `apps/accounts/services.py` (`creer_compte`), `config/settings/base.py`

**Interfaces — Produces:**
- `Emplacement(type MAGASIN|LIVREUR, nom, livreur OneToOne LivreurProfile PROTECT null)` ; un seul `MAGASIN` ; `livreur` renseigné si et seulement si le type est `LIVREUR`.
- `Stock(emplacement, article, quantite=0, reserve=0, seuil null)`, propriété `libre` ; unique `(emplacement, article)` ; contrainte `reserve <= quantite`.
- `TypeMouvement` : les neuf types de la spec.
- `MouvementStock(article, type, quantite > 0, source null, destination null, {source,destination}_{quantite,reserve}_{avant,apres} null, auteur, horodatage, motif CharField(255) blank, corrige OneToOne self null)` ; au moins un côté renseigné, source ≠ destination.
- `MouvementImmuable(Exception)`.
- `magasin() -> Emplacement`, `emplacement_de(livreur: LivreurProfile) -> Emplacement` (`get_or_create`, comme `utilisateur_systeme()`).

- [ ] **Step 1: Tests**
  - `test_rg12_la_base_refuse_un_stock_negatif`, `test_rg12_la_base_refuse_un_reserve_superieur_a_la_quantite` : `IntegrityError`.
  - `test_rg13_mouvement_immuable_par_le_modele`, `…_par_le_queryset`, `…_par_la_base` (UPDATE et DELETE en SQL direct), sur le modèle de `apps/audit/tests`.
  - `test_un_seul_magasin` : `IntegrityError`.
  - `test_creer_un_compte_livreur_cree_son_emplacement` : via `creer_compte`.
  - `test_creer_un_gestionnaire_ne_cree_pas_d_emplacement`.
- [ ] **Step 2:** `uv run pytest apps/inventory` → échec d'import.
- [ ] **Step 3: Implémenter.** Le trigger reprend `audit/migrations/0002`. La migration 0003 crée le magasin et un emplacement par livreur existant. `creer_compte` appelle `emplacement_de()` dans sa transaction.
- [ ] **Step 4:** `uv run pytest apps/inventory apps/accounts` → tout passe.
- [ ] **Step 5:** `git commit -m "feat(inventory): emplacements, soldes et mouvements en ajout seul"`

### Task 4: `enregistrer_mouvement`

**Files:** Modify `apps/inventory/services.py`, `apps/inventory/tests/factories.py` ; Test `apps/inventory/tests/test_mouvements.py`

**Interfaces — Produces:**
```python
def enregistrer_mouvement(
    *, type_mouvement: TypeMouvement, article: Article, quantite: int, auteur: User,
    source: Emplacement | None = None, destination: Emplacement | None = None, motif: str = "",
) -> MouvementStock
```
- `approvisionner(article, quantite, emplacement=None) -> Stock` (fabrique de test, passe par le service).

- [ ] **Step 1: Tests**
  - `test_rg14_effet_de_chaque_type` paramétré ; départ quantité 10, réservé 4, mouvement de 3 : SORTIE → (7, 4), RESERVATION → (10, 7), LIBERATION → (10, 1), LIVRAISON → (7, 1), ENTREE → (13, 4), AJUSTEMENT vers → (13, 4), AJUSTEMENT depuis → (7, 4), TRANSFERT → source (7, 4) et destination (3, 0).
  - `test_rg14_avant_apres_auteur_et_heure_enregistres` : les huit valeurs d'un transfert.
  - `test_rg12_sortie_au_dela_du_libre_refusee` : quantité 10, réservé 4, sortie de 7 → `StockInsuffisant`, solde inchangé, aucun mouvement.
  - `test_rg12_liberation_au_dela_du_reserve_refusee`, `test_rg05_reservation_au_dela_du_libre_refusee`.
  - `test_combinaison_source_destination_invalide` : ENTREE avec source, SORTIE sans source, TRANSFERT vers soi-même, AJUSTEMENT avec deux côtés ou aucun → `ValidationError`.
  - `test_quantite_nulle_ou_negative_refusee`, `test_ajustement_sans_motif_refuse` (motif `"   "` compris).
  - `test_vides_reserves_aux_emballages` : RECUPERATION_VIDES d'un produit → `ValidationError`.
  - `test_correction_refusee_hors_corriger_mouvement` : type CORRECTION → `ValidationError`.
  - `test_livreur_desactive_ne_recoit_plus_de_stock` : `OPERATION_INTERDITE` (409) ; le transfert depuis lui réussit.
  - `test_article_desactive_n_entre_plus` : ENTREE → `OPERATION_INTERDITE` ; SORTIE réussit.
- [ ] **Step 2:** lancer → échec.
- [ ] **Step 3: Implémenter.** Une table associe chaque type à ses variations (quantité, réservé) par côté. Ordre : valider ; créer les soldes manquants par `bulk_create(ignore_conflicts=True)` ; verrouiller par `select_for_update().order_by("pk")` ; calculer ; refuser si quantité < 0, réservé < 0 ou réservé > quantité ; écrire. `StockInsuffisant` porte les extensions `article`, `emplacement`, `demande`, `libre`.
- [ ] **Step 4:** `uv run pytest apps/inventory/tests/test_mouvements.py` → tout passe.
- [ ] **Step 5:** `git commit -m "feat(inventory): service unique de mouvement de stock (RG12, RG14)"`

### Task 5: Corrections

**Files:** Modify `apps/inventory/services.py` ; Test `apps/inventory/tests/test_corrections.py`

**Interfaces — Produces:** `corriger_mouvement(auteur: User, mouvement: MouvementStock, motif: str) -> MouvementStock`

- [ ] **Step 1: Tests**
  - `test_rg13_correction_retablit_les_soldes` paramétré sur ENTREE, SORTIE, TRANSFERT et AJUSTEMENT : soldes identiques à l'état initial, source et destination inversées, `corrige` renseigné, original intact.
  - `test_rg13_correction_sans_motif_refusee` : `ValidationError`.
  - `test_rg13_double_correction_refusee`, `test_rg13_correction_d_une_correction_refusee` : `OPERATION_INTERDITE`.
  - `test_rg12_correction_rendant_le_stock_negatif_refusee` : entrée de 10, sortie de 8, correction de l'entrée → `StockInsuffisant`.
  - `test_mouvement_de_commande_non_corrigeable` : RESERVATION, LIBERATION, LIVRAISON et RECUPERATION_VIDES → `OPERATION_INTERDITE` (sinon stock et commande divergeraient ; à rouvrir en phase 5).
- [ ] **Step 2:** lancer → échec.
- [ ] **Step 3: Implémenter** en réutilisant l'écriture verrouillée de la tâche 4. La double correction est vérifiée après verrouillage des soldes. Elle n'est pas bloquée par la désactivation d'un article ou d'un livreur.
- [ ] **Step 4:** lancer → tout passe.
- [ ] **Step 5:** `git commit -m "feat(inventory): correction par mouvement inverse (RG13)"`

### Task 6: Alertes de stock bas

**Files:** Modify `apps/inventory/{models,services}.py`, `apps/audit/models.py`, migration `0004` ; Test `apps/inventory/tests/test_alertes.py`

**Interfaces — Produces:**
- `Alerte(stock FK, type STOCK_BAS, libre_au_declenchement, seuil_au_declenchement, creee_le, resolue_le null)` ; unique partielle `(stock, type)` où `resolue_le` est nul.
- `definir_seuil(auteur, emplacement, article, seuil: int | None, requete=None) -> Stock` ; `ActionAudit.SEUIL_MODIFIE`.

- [ ] **Step 1: Tests** (seuil 5)
  - `test_rg16_alerte_creee_sous_le_seuil` : libre 5 → aucune ; libre 4 → une.
  - `test_rg16_une_seule_alerte_active` : deux sorties sous le seuil → une alerte.
  - `test_rg16_resolue_quand_le_stock_remonte` : libre 5 → `resolue_le` renseigné ; nouvelle baisse → seconde alerte.
  - `test_rg16_une_reservation_declenche_l_alerte` : quantité 10, réservation de 6.
  - `test_rg16_transfert_evalue_les_deux_emplacements`.
  - `test_rg16_changement_de_seuil_reevalue` : seuil relevé → créée ; seuil retiré → résolue.
  - `test_rg16_seuil_sur_article_jamais_stocke` : solde (0, 0) créé et alerte ouverte.
  - `test_rg16_sans_seuil_pas_d_alerte`.
  - `test_seuil_journalise` : audit `{"avant": null, "apres": 5}` présent dans les détails.
- [ ] **Step 2:** lancer → échec.
- [ ] **Step 3: Implémenter** `_evaluer_alerte(stock)`, appelée sous verrou par chaque mouvement et par `definir_seuil`. Aucune notification : phase 6.
- [ ] **Step 4:** `uv run pytest apps/inventory` → tout passe.
- [ ] **Step 5:** `git commit -m "feat(inventory): alertes de stock bas (RG16)"`

### Task 7: API du stock

**Files:** Create `apps/inventory/selectors.py`, `apps/inventory/api/{__init__,serializers,views,urls}.py`, `apps/inventory/tests/{test_api,test_idor}.py` ; Modify `config/urls.py`, `config/settings/base.py` (`ENUM_NAME_OVERRIDES` si le schéma avertit)

**Interfaces:**
- Consumes: `executer_idempotent`, `enregistrer_mouvement`, `corriger_mouvement`, `definir_seuil`.
- Produces: `emplacements_visibles(user)`, `stocks_visibles(user)`, `alertes_visibles(user)` (tout pour le staff, le sien pour un livreur, rien pour les autres), et les routes :

| Route | Méthodes | Rôles |
|---|---|---|
| `/locations/` | GET | staff, livreur |
| `/stocks/` | GET (filtres `emplacement`, `article`, `sous_seuil`) | staff, livreur |
| `/stocks/threshold/` | PUT `{emplacement, article, seuil}` | staff |
| `/stock-movements/` | GET (filtres `article`, `emplacement`, `type`, `depuis`, `jusqua`), POST | staff |
| `/stock-movements/{id}/correct/` | POST `{motif}` | staff |
| `/stock-alerts/` | GET (filtre `active`) | staff, livreur |

- [ ] **Step 1: Tests d'API**
  - `test_saisie_des_mouvements_manuels` paramétré : ENTREE, SORTIE, TRANSFERT, AJUSTEMENT → 201.
  - `test_types_de_commande_refuses_par_l_api` : les cinq autres types → 400.
  - `test_quantite_hors_bornes_refusee` : 0, −1, 1 000 001 et 10**12 → 400.
  - `test_rg12_stock_insuffisant_409` : `code == "STOCK_INSUFFISANT"`.
  - `test_double_envoi_ne_cree_qu_un_mouvement` : même `Idempotency-Key`, deux 201 identiques, un seul mouvement ; idem pour une correction.
  - `test_mouvement_ni_modifiable_ni_supprimable` : PATCH, PUT et DELETE → 405.
  - `test_auteur_impose_par_le_serveur` : un champ `auteur` envoyé est ignoré.
  - `test_filtres` et `test_listes_a_nombre_de_requetes_constant` (4 listes, 1 puis 10 lignes).
- [ ] **Step 2: Tests anti-IDOR**
  - `test_livreur_ne_voit_que_son_stock_ses_alertes_et_son_emplacement`.
  - `test_livreur_ne_contourne_pas_par_filtre` : `?emplacement=<autre>` → liste vide.
  - `test_livreur_refuse_en_ecriture_et_sur_les_mouvements` : 403.
  - `test_client_refuse_partout` : 403 ; `test_anonyme_refuse_partout` : 401.
- [ ] **Step 3:** lancer → échec 404.
- [ ] **Step 4: Implémenter.** Quantité : `min_value=1, max_value=1_000_000`. Seuil : `min_value=0, max_value=1_000_000`, nul accepté.
- [ ] **Step 5:** `uv run pytest apps/inventory` → tout passe ; `uv run python manage.py spectacular --validate --fail-on-warn --file ../openapi.yaml --settings=config.settings.test` → sans avertissement.
- [ ] **Step 6:** `git commit -m "feat(inventory): API des stocks, mouvements et alertes"`

### Task 8: Concurrence et invariants

**Files:** Create `tests/test_concurrence_stock.py`, `tests/test_invariants_stock.py`

- [ ] **Step 1: Concurrence** (`django_db(transaction=True)`, marqueur `concurrency`, threads avec une connexion chacun, fermée à la fin)
  - `test_rg12_sorties_concurrentes` : stock 10, 8 threads sortent 3 → 3 succès, 5 `StockInsuffisant`, solde 1.
  - `test_transferts_croises_sans_interblocage` : A→B et B→A, 20 fois chacun → aucune erreur, total conservé.
  - `test_premiere_entree_concurrente` : 5 entrées de 1 sur un article jamais stocké → un solde, quantité 5.
  - `test_rg13_double_correction_concurrente` : 2 threads → 1 succès.
  - `test_rg16_une_seule_alerte_en_concurrence` : 5 sorties sous le seuil → 1 alerte active.
- [ ] **Step 2: Invariants Hypothesis** `test_rg12_rg14_invariants` : suite aléatoire d'au plus 30 opérations sur 2 emplacements, exemple isolé par un `atomic()` annulé. Après chaque opération, acceptée ou refusée : 0 ≤ réservé ≤ quantité ; le solde égale la somme des variations des mouvements ; « après » d'un mouvement égale « avant » du suivant ; alerte active si et seulement si libre < seuil.
- [ ] **Step 3:** `uv run pytest tests -k stock` → tout passe. Ces tests vérifient du code existant : prouver qu'ils détectent un défaut en retirant temporairement `select_for_update` (échec attendu), puis le remettre.
- [ ] **Step 4:** `git commit -m "test(inventory): concurrence et invariants de stock"`

### Task 9: Documentation et vérification finale

**Files:** Modify `CLAUDE.md`, `docs/api.md`, `docs/architecture.md`, `docs/securite.md`, `docs/questions-ouvertes.md`

- [ ] **Step 1: Documenter** les routes, le diagramme de domaine, les conventions `inventory`, et l'état de la phase. Questions ouvertes : Q20 transfert immédiat (validée 2026-12-29) ; Q21 mouvements de commande non corrigeables à la main (à valider) ; Q22 livreur ou article désactivé (à valider) ; Q23 RG20, `EN_ROUTE` seul ou aussi `PRETE` (à valider avant la phase 5).
- [ ] **Step 2:** `./scripts/dev.ps1 check` → lint, typage et tests au vert ; `uv run pytest --cov` → `apps/inventory` à 100 %.
- [ ] **Step 3:** `git commit -m "docs: phase 2 (catalogue, stock, alertes)"`
