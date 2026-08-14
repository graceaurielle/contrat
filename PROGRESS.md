# Contract Te — Journal de progression

**Projet :** Application Frappe `contract_te` (Contract Lifecycle Management) — Cabinet AMOAMAN & ASSOCIÉS
**Site cible :** `compliance` (le même que [`due_diligence`](../due_diligence/PROGRESS.md))
**Intégration :** bidirectionnelle avec `due_diligence`, qui reste en **LECTURE SEULE** (aucun fichier DD modifié)
**Dernière mise à jour :** 2026-08-13

---

## État des phases

| Phase | Titre | Statut |
|-------|-------|--------|
| 1 | Modèle de données (DocTypes, référentiels, moteur de règles) | ✅ Terminé |
| 2 | Rôles, workflows natifs, circuit de validation dynamique, notifications | ✅ Terminé |
| 3 | Intégration bidirectionnelle `due_diligence` | ✅ Terminé |
| 4 | Moteur de criticité (scoring /100) | ✅ Terminé |
| 5 | Moteur de risques contractuel (9 dimensions) | ✅ Terminé |
| 6 | Moteur d'échéances & obligations (scheduler) | ✅ Terminé |
| 7 | Portail web (`www/`) + intégration au portail `due_diligence` | ✅ Terminé |

### À faire (backlog)
- [ ] **Commit** de l'ensemble des phases 1-7 (volontairement non commité jusqu'ici, sur demande)
- [ ] `montant_total_engagement` n'est calculé nulle part (écart pré-existant Phase 1) : rend la règle DD n°2 (≥ 50M) et le critère criticité « montant » dépendants d'une saisie manuelle. Criticité/risque utilisent un repli sur `montant_estime`. → définir la formule (× durée + reconductions) ou statuer sur une saisie manuelle.
- [ ] Mapping des **9 dimensions de risque** = v1 assumée (brief source absent du workspace) — à faire relire par le métier.
- [ ] Déclencheurs de risque non câblés : Avenant, Renouvellement, Évolution réglementaire, Recalcul planifié (scheduler).
- [ ] Filtrage des paliers d'alerte d'échéance par type (J-180 inutile pour une « Révision tarifaire »).
- [ ] SMTP sortant : les notifications email nécessitent un compte configuré (Tools > Email Account) ; la cloche (Notification Log) fonctionne sans.

---

## Phase 1 — Modèle de données

**Statut :** Terminé

### DocTypes principaux
- `Contract Request` (DEM-, `is_submittable=1`) — demande contractuelle, cœur du cycle amont
- `Contract` (CTR-, `is_submittable=1`) — contrat signé, cycle de vie aval
- `Tiers` — référentiel des cocontractants (lié à `Supplier` ERPNext si présent, sans dépendance dure)
- `Contract Rule` + `Contract Rule Condition` + `Contract Rule Action` — moteur de règles paramétrable
- `Contract Approval` — étape du circuit de validation (matérialisée dynamiquement)
- `Contract Clause`, `Contract Clause Instance`, `Contract Imposed Clause` — bibliothèque et instances de clauses
- `Contract Deadline`, `Contract Obligation`, `Contract Incident` — suivi post-signature
- `Contract Criticality Rule/Settings`, `Contract Risk Config/Assessment/History` — moteurs (Phases 4-5)
- Référentiels : `Contract Category`, `Contract Data Category`, `Contract Regulation`, `Contract Qualification Field`, `Contract Incident Type`, `Contract DD Mapping`

### Moteur de règles (`rule_engine.py`)
- Dispatch **explicite** par opérateur (`=`, `≠`, `>`, `<`, `≥`, `≤`, `contient`, `dans`) — **jamais d'`eval()`** sur des conditions saisies par un juriste
- Conditions d'une règle évaluées en ET ; règles ordonnées par `priorite`
- 5 Contract Rule d'exemple en fixtures (déclenchement DD, insertion de clauses, imposition de validations)

### `bench migrate`
- Migration exécutée et validée — tables créées + fixtures de référentiels chargées

---

## Phase 2 — Rôles, workflows & circuit de validation

**Statut :** Terminé

### Rôles applicatifs `contract_te`
`CT Demandeur Métier`, `CT Juriste Senior`, `CT Manager Juridique`, `CT Contract Manager`
(les rôles `due_diligence` sont **réutilisés** pour le circuit, jamais recréés — voir WORKFLOW.md).

### Workflows natifs Frappe
- **Contract Request Workflow** (champ `workflow_state`) — 11 états, de Brouillon à Clôturée/Rejetée
- **Contract Lifecycle Workflow** (champ `statut`) — cycle de vie du contrat signé

### Circuit de validation **dynamique** (`approval_circuit.py`)
- Le circuit n'est PAS figé : il **découle** de la catégorie de criticité **et** des Contract Rule « Imposer validation »
- Matérialisé en documents `Contract Approval` (un par étape) générés à l'entrée en « En validation », parcourus séquentiellement
- Décisions horodatées et signées : Valider / Valider sous réserves / Refuser ; un refus bascule la demande en « Rejetée »

### Permissions & notifications
- `permission_query_conditions` sur Contract Request / Contract / Contract Approval
- Notifications par les mêmes canaux que `due_diligence` : `Notification Log` (cloche) + `publish_realtime` + email best-effort

---

## Phase 3 — Intégration bidirectionnelle due_diligence

**Statut :** Terminé

### Principe (CLAUDE.md : `due_diligence` en LECTURE SEULE)
`contract_te` n'importe `due_diligence` **que** via l'adaptateur isolé unique
`contract_te/integrations/due_diligence.py`. Toute extension de DD passe par des **Custom Field en fixtures** déclarés dans `contract_te` — aucun fichier DD n'est modifié.

### Sens 1 — `contract_te` → `due_diligence` (déclenchement, §5.3)
- `should_trigger_dd` / `create_dd_mission` : crée une `DD Request` à l'entrée en « En Due Diligence », idempotent (ne recrée jamais si `dd_request` est déjà renseigné)
- Aucun critère de déclenchement codé en dur : tout vient des actions « Déclencher DD » des Contract Rule

### Sens 2 — `due_diligence` → `contract_te` (retour du résultat, §5.4)
- `on_dd_updated` (hook `doc_events` sur DD Request) → `sync_dd_result` : reporte score/décision, applique les clauses renforcées paramétrées, relance le moteur de risques
- Verrou de progression : une demande avec DD requise non clôturée ne progresse pas ; un NO GO bloque, sauf **dérogation** motivée et tracée (`Contract Derogation`) validée par la Direction Générale

### DocTypes / champs ajoutés
- `Contract DD Mapping`, `Contract Derogation`, `Contract Imposed Clause`, `Contract Clause`
- Custom Fields sur `DD Request` (fixtures `contract_te`) : `contrat_lie`, `source_module`, `tiers`, `contexte_contractuel`…

### Bugs corrigés (pièges Frappe non évidents)
- **Bug #1 — `validate()` non rejoué après soumission** : `run_before_save_methods()` n'appelle `validate()` que pour `save`/`submit`, **jamais** `update_after_submit`. Une Contract Request passe `docstatus=1` dès sa 1ʳᵉ transition → tout verrou métier sur les transitions post-soumission doit être posé dans `before_update_after_submit()`, pas seulement `validate()`.
- **Bug #2 — `flt()` ne lève jamais d'exception** : `frappe.utils.flt()` coerce toute chaîne non numérique à `0.0`, ce qui faisait comparer `0.0 == 0.0` (égal à tort) dans `_op_egal`. Corrigé en utilisant `float()` natif (qui échoue sur du texte) dans `_to_number_if_possible`. Audit rétroactif : **0 donnée réelle affectée** sur le site.

---

## Phase 4 — Moteur de criticité

**Statut :** Terminé

### Objectif (ch. 2, Acteur 2)
Scoring cumulatif **sur 100** de la demande, à partir d'un **barème paramétrable en fixtures**, alimentant `score_criticite` / `categorie_criticite` (Faible/Modérée/Élevée/Critique) — déjà consommés par le circuit de validation (Phase 2).

### Composants (`criticality_engine.py`)
- Dispatch **par `code`** (jamais d'`eval`), critères **typés** : `montant_eleve` (25), `donnees_sensibles` (20), `hebergement_hors_uemoa` (10), `fournisseur_strategique` (15), `fournisseur_unique` (10), `impact_critique` (20), `cumul_rgpd_aml_cyber` (15)
- `Contract Criticality Rule` (fixtures) : le barème (points + paramètre réglables)
- `Contract Criticality Settings` (Single) : seuils **25/50/75** + table `pays_uemoa` (8 pays UEMOA)
- `Contract UEMOA Country` (table enfant)

### Champs ajoutés
- `Tiers.statut_unique` (« Fournisseur unique »)
- `Contract Data Category.sensible` (art. 9/10 RGPD : Personnelles sensibles, Santé, Biométriques, Judiciaires)
- Sur `Contract Request` : `criticite_surchargee`, `categorie_criticite_manuelle`, `criticite_justification`, `detail_criticite` (JSON explicable)

### Câblage
`validate()` **et** `before_update_after_submit()` — criticité fraîche **avant** la génération du circuit à « En validation » (même piège Frappe que le Bug #1).

### Décisions d'arbitrage
- **Montant** : lecture de `montant_total_engagement` avec **repli sur `montant_estime`** (le champ engagement n'étant pas calculé), sans inventer de formule de reconduction
- **Sensibles** : périmètre art. 9/10 RGPD (ajustable via la case `sensible`)

### Tests — 21/21 ✅ + 1 test d'intégration (criticité posée au save)

---

## Phase 5 — Moteur de risques contractuel

**Statut :** Terminé

### Objectif (chapitre 9)
Évalue en continu le **Contract signé** (distinct de la criticité, qui qualifie la demande avant signature) : **9 dimensions pondérées** (somme = 100), score global, niveau (5 crans), tendance, explicabilité JSON.

### Composants (`risk_engine.py`)
- `compute(contract)` (pure) → (score global pondéré, niveau, dimensions + facteurs)
- `evaluer(contract, declencheur)` → crée une `Contract Risk Assessment` (EVR-), reporte score/niveau sur le Contract via `db_set`, insère une ligne d'historique (child-doc direct) → agnostique au docstatus
- `Contract Risk Config` (Single) : 9 poids (Juridique 20 · Financier 15 · Opérationnel 15 · Cyber 15 · RGPD 10 · AML 10 · ESG 5 · Réputationnel 5 · Fournisseur 5) + **seuils niveau 20/40/60/80** + seuil de hausse rapide (15)
- Les 4 champs risque du `Contract` passés `allow_on_submit`

### Déclencheurs câblés
- **Création** (`Contract.after_insert`)
- **Incident** (`Contract Incident.after_insert`)
- **Mise à jour DD** (`_relancer_moteur_risques` : retrouve le Contract lié à la demande ; skip si aucun contrat n'existe encore)
- Enveloppe `_safe_evaluer` : une erreur de scoring ne bloque jamais l'événement porteur

### Tendance
Δ vs évaluation précédente → Stable / En diminution / En augmentation rapide / Sous surveillance renforcée (si niveau Critique)

### Tests — 21/21 ✅ (dimensions, score pondéré, report Contract, historique, déclencheurs, tendance, seuils)

---

## Phase 6 — Moteur d'échéances & obligations

**Statut :** Terminé

### Composants (`deadline_engine.py`) + tâche quotidienne (`scheduler_events["daily"] = run_daily`)

**Échéances (`Contract Deadline`)**
- Alertes aux paliers **J-180 / 120 / 90 / 60 / 30** (cadence imposée par les marqueurs `alerte_jXXX`), idempotentes et anti-spam (notifie le palier le plus proche franchi, coche tous les paliers franchis)
- Date dépassée → statut « Échue »

**Obligations (`Contract Obligation`)**
- `date_execution` passée + statut ouvert → « En retard » + notification du `responsable`
- **Récurrence** : occurrence suivante générée à l'exécution (`on_update`, +mois selon `frequence`), idempotente

**Auto-génération** des échéances depuis les dates du Contract (idempotent) :
- « Fin de contrat » à `date_expiration`
- « Dénonciation tacite » à `date_expiration − preavis_jours` si renouvellement tacite

**Notifications** : réutilisent `approval_circuit._cloche` / `_active_users_of_role` (aucune duplication).

### Tests — 13/13 ✅ (auto-génération, paliers, idempotence, retard, récurrence, échue)

---

## Phase 7 — Portail web + intégration due_diligence

**Statut :** Terminé

### Appli web (`www/`, 6 pages)
| Route | Contrôleur | Rôle |
|---|---|---|
| `/contrats` | `contrats.py` | Tableau de bord (6 KPIs, répartition risque, récents) |
| `/contrat?name=` | `contrat.py` | Détail contrat (stepper cycle de vie, risque 9 dim, échéances, obligations, clauses) |
| `/demande?name=` | `demande.py` | Détail demande (avancement workflow + circuit de validation, criticité, DD, clauses imposées) |
| `/contrat-nouveau` | `contrat_nouveau.py` | Création d'une demande (formulaire → endpoint whitelisted) + recherche / reprise d'un tiers connu des DD / création d'un tiers en ligne |
| `/contrats-liste` | `contrats_liste.py` | Liste des contrats (filtrable) |
| `/contrats-demandes` | `contrats_demandes.py` | Liste des demandes (filtrable) |

### Intégration au portail `due_diligence` (sans modifier DD)
- **Aller** via le hook Frappe `update_website_context` (`contract_te/website.py`) : quand `contract_te` est installée, l'entrée « **Passer aux contrats** » est injectée dans le `nav_items` de toute page portail → apparaît dans la sidebar de `due_diligence`. Si `contract_te` est absente, DD fonctionne exactement comme avant.
- **Retour** via `portal_common._nav_retour_due_diligence()` : l'entrée « **Revenir aux due diligences** » (→ `/vtableau-de-bord` équipe ou `/ctableau-de-bord` client) est ajoutée à la sidebar du portail contractuel, **uniquement** si `due_diligence` est importable et si l'utilisateur a un rôle qui lui ouvre le portail DD. Les deux liens de passerelle sont donc dissociables — voir WORKFLOW.md pour le tableau des conditions et la réserve sur le design system partagé.
- **Design system partagé** : les pages réutilisent les includes DD (`v_base_style`, `v_sidebar`, `v_table_style`) et la page de connexion `/vconnexion` (`contract_te/portal_common.py`)
- **Écriture** confinée à `contract_te/api.py` (whitelisted, garde de rôle explicite + CSRF) :
  - `creer_demande` — le demandeur est toujours l'utilisateur connecté (jamais usurpable via le payload)
  - `creer_tiers` — création du tiers (= le client / cocontractant) **depuis le formulaire de demande**, réservée aux profils habilités à créer une demande (`peut_creer_tiers()`, les rôles DD de pilotage restent en lecture). Contrôles : raison sociale obligatoire, doublon refusé avec un message explicite (le DocType est nommé `field:raison_sociale`), forme juridique et pays validés contre le référentiel
  - `importer_tiers_dd` — reprise d'un **client déjà connu des due diligences** dans le référentiel `Tiers` (idempotent, même garde de rôle). Le navigateur n'envoie que l'e-mail : le nom est relu côté serveur via `integrations/due_diligence.fiche_client_dd()`

#### Clients connus des due diligences (lecture seule)
`due_diligence` **n'a aucun référentiel de tiers** : les champs `tiers_*` d'une `DD Request` décrivent la contrepartie *examinée* par ce dossier, pas le client. Le client est un **utilisateur porteur du rôle `DD Client`** (`DD Request.client_user`), désigné partout côté DD par son **nom** (`User.full_name`, cf. `due_diligence/www/cidentification.py`). Un référentiel `Tiers` vide peut donc coexister avec des due diligences en cours — c'est ce qui donnait l'impression que la liste déroulante « ne marchait pas ». `integrations/due_diligence.py` expose ces clients en lecture (`clients_connus()`, `clients_dd_non_materialises()`, `fiche_client_dd()`, toutes vides si DD n'est pas installée) ; le formulaire les propose avec la mention « client des due diligences » et ne crée l'enregistrement `Tiers` — raison sociale = le nom du client — qu'à la sélection. Aucun champ `tiers_*` de `DD Request` n'est recopié : il décrirait une autre entité.

### Desk : espace de travail « Contract Te »
Le module n'avait **aucun `Workspace`** — le Desk n'exposait donc quasiment aucun DocType. Deux fichiers standard, même convention que `due_diligence` :

| Fichier | Rôle |
|---|---|
| `contract_te/contract_te/workspace/contract_te/contract_te.json` | page `/app/contract-te` : 5 raccourcis + 29 entrées réparties en 6 cartes |
| `contract_te/workspace_sidebar/contract_te.json` | entrée « Contract Te » de la barre latérale du Desk |

Cartes : **Cycle contractuel** (Contract Request, Contract, Contract Amendment, Tiers) · **Validation et suivi** (Approval, Obligation, Deadline, Incident) · **Risques et dérogations** (Risk Assessment, Derogation) · **Bibliothèque contractuelle** (Template, Clause, Clause Version) · **Référentiels** (Category, Data Category, Regulation, Incident Type, Qualification Field) · **Paramétrage des moteurs** (Criticality Settings/Rule, Risk Config, Rule, DD Mapping). Les 23 DocTypes non-table du module sont couverts.

**Permissions ouvertes en même temps** — trois DocTypes n'avaient que `System Manager`, ce qui rendait leur usage impossible aux rôles CT :
- `Tiers` : lecture/écriture/création pour CT Contract Manager, CT Manager Juridique, CT Juriste Senior ; lecture pour CT Demandeur Métier. Sans cela le champ `Contract.tiers` (Link) restait vide pour eux dans le Desk — le portail web ne le voyait pas, il écrit en `ignore_permissions`.
- `Contract Clause` et `Contract Template` : création/écriture pour CT Manager Juridique et CT Juriste Senior (la bibliothèque appartient au juridique), lecture pour CT Contract Manager (nécessaire pour alimenter `Contract.clauses`).
- `Contract Rule` reste volontairement réservé à `System Manager` : c'est du paramétrage moteur, pas un objet métier.

### Bugs corrigés
- **`Workflow State` / `Workflow Action Master` jamais livrés** — le Desk affichait `Not found — Workflow State Soumise au Juridique not found` sur toute fiche `Contract Request`. `Workflow Document State.state` et `Workflow Transition.action` sont des **Link** : déclarer un état dans un `Workflow` ne crée pas l'enregistrement cible. Il manquait **16 `Workflow State` sur 18** et **20 `Workflow Action Master` sur 20**. Deux fixtures ajoutées (`fixtures/workflow_state.json`, `fixtures/workflow_action_master.json`), déclarées dans `hooks.py` **avant** `Workflow` — l'ordre compte, les fixtures sont traitées séquentiellement. `Brouillon` et `Suspendu` sont partagés avec `due_diligence` : leur définition est **reproduite à l'identique** pour que resynchroniser l'une ou l'autre app soit un no-op, tout en gardant les deux apps dissociables.
- **Verrou de signature inopérant** — `ContractRequest.before_workflow_action()` n'était **jamais appelé** : Frappe ne déclenche ce hook que côté navigateur (`script_manager.trigger`, cf. `frappe/public/js/frappe/form/workflow.js`), il n'existe pas côté serveur. La règle « pas de transmission à la signature tant que le circuit n'est pas complet » ne s'appliquait donc nulle part. Remplacé par `_verrou_circuit_validation()`, joué dans `validate()` et `before_update_after_submit()` — donc sur toutes les voies d'accès. Ne se déclenche qu'à l'**entrée** dans l'état (comparaison avec `get_doc_before_save()`), pour ne pas rejeter les sauvegardes ultérieures.
- **Contrôleurs de page à tiret non importés** : un fichier `.py` avec un tiret n'est pas un module Python importable → le `get_context` ne s'exécute pas (page 200 mais contexte vide, listes/dropdowns vides). Convention Frappe : **HTML en tiret (route) / contrôleur `.py` en underscore** (`contrat-nouveau.html` + `contrat_nouveau.py`), comme `due_diligence` (`ctableau-de-bord.html` + `ctableau_de_bord.py`).

---

## Notes techniques transverses

- **Frappe-natif d'abord** : workflows natifs, fixtures, hooks, print/website — jamais réinventer un mécanisme du framework.
- **Tout texte visible utilisateur est en français.**
- **`due_diligence` en LECTURE SEULE** : import unique via `integrations/due_diligence.py` ; extensions via Custom Field fixtures.
- **Jamais d'`eval()`** sur les conditions Contract Rule (dispatch explicite dans `rule_engine.py`).
- Vérification portail en console : `exec("""...""")` + `frappe.website.serve.get_response(<route>)` (contourner l'indentation ligne-à-ligne du REPL pipé).
- Le repo `apps/contract_te` a son propre git ; le travail des phases 1-7 reste **non commité** tant que non demandé.
