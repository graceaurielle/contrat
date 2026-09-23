# Contract Te — Journal de progression

**Projet :** Application Frappe `contract_te` (Contract Lifecycle Management) — Cabinet AMOAMAN & ASSOCIÉS
**Site cible :** `compliance` (le même que [`due_diligence`](../due_diligence/PROGRESS.md))
**Intégration :** **à sens unique** depuis la Phase 16 — `contract_te` *lit* `due_diligence`, qui
reste en **LECTURE SEULE** (aucun fichier DD modifié) et dont l'absence est sans conséquence
**Dernière mise à jour :** 2026-08-22 (Phase 16 — sortie de la due diligence du cycle contractuel)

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
| 8 | Écrans d'exécution (validations, obligations, échéances, incidents) + atterrissage après `/vconnexion` | ✅ Terminé — *section détaillée non rédigée* |
| 9 | Bascule demande → contrat (`contract_lifecycle_engine`) | ✅ Terminé — *section détaillée non rédigée* |
| 10 | `CT Analyste`, « l'auteur soumet », qualification des données obligatoire | ✅ Terminé |
| 11 | Bibliothèque contractuelle (62 clauses, 27 modèles, `/contrats-bibliotheque`) | ✅ Terminé |
| 12 | Bascule du workflow sur le contrat (4 états côté demande, 14 côté contrat) | ✅ Terminé |
| 13 | Prise en charge : composer le contrat depuis la bibliothèque (`/contrat-preparer`) | ✅ Terminé |
| 14 | Les obligations naissent du contrat — cf. [`docs/04-PLAN-REFONTE.md`](docs/04-PLAN-REFONTE.md) § 14 | ⬜ À faire |
| 15 | PDF du contrat, espace client et retour de signature | ✅ Terminé |
| 16 | Sortie de la due diligence du cycle, éclairage en lecture, bibliothèque éditable, `CT Client` autonome | ✅ Terminé |

> **Dette documentaire assumée.** Les phases 8 et 9 sont livrées et commitées (`dc8f9a2`) mais ce
> journal s'arrêtait à la phase 7 : leurs sections détaillées manquent toujours ci-dessous. Le code
> et les docstrings font foi en attendant — `www/contrats_{validations,obligations,echeances,
> incidents}.py`, `integrations/due_diligence.install_landing_page_patch()` pour la phase 8 ;
> `contract_te/contract_lifecycle_engine.py` et `api.generer_contrat` pour la phase 9.

### À faire (backlog)
- [ ] Rédiger les sections **Phase 8** et **Phase 9** de ce journal (cf. encadré ci-dessus)
- [ ] Aucun compte portail ne porte `CT Juriste Senior` ni `CT Manager Juridique` : le cycle complet
      n'est donc pas testable de bout en bout sur `compliance` (seul `juriste@gmail.com` existe, avec
      `CT Contract Manager`). À créer avant la recette de la refonte.
- [ ] `montant_total_engagement` n'est calculé nulle part (écart pré-existant Phase 1) : rend la règle DD n°2 (≥ 50M) et le critère criticité « montant » dépendants d'une saisie manuelle. Criticité/risque utilisent un repli sur `montant_estime`. → définir la formule (× durée + reconductions) ou statuer sur une saisie manuelle.
- [ ] Mapping des **9 dimensions de risque** = v1 assumée (brief source absent du workspace) — à faire relire par le métier.
- [ ] Déclencheurs de risque non câblés : Avenant, Renouvellement, Évolution réglementaire, Recalcul planifié (scheduler).
- [ ] Filtrage des paliers d'alerte d'échéance par type (J-180 inutile pour une « Révision tarifaire »).
- [ ] SMTP sortant : les notifications email nécessitent un compte configuré (Tools > Email Account) ; la cloche (Notification Log) fonctionne sans.
- [ ] **Aucune clause ni aucun modèle de la bibliothèque n'est visé** : les 62 `Contract Clause` et
      les 27 `Contract Template` livrés en Phase 11 ont `validateur` vide. Le texte est une base de
      travail produite par l'outil, pas un conseil juridique — un juriste doit relire, renseigner le
      `validateur` et, le cas échéant, corriger avant tout usage réel. L'écran le dit clause par
      clause (badge « à faire viser ») et en tête de page.
- [x] ~~**Aucune entité juridique n'est paramétrée sur le site**~~ — tranché en Phase 15 : DocType
      Single **`Contract Settings`** (raison sociale, forme juridique, capital, RCCM, NIF, siège,
      logo, mentions de pied, signataire par défaut). Le PDF s'y sert en premier, se replie sur
      `Website Settings` puis sur `ENTREPRISE_PAR_DEFAUT`. **Reste à faire par le métier :** ouvrir
      *Contract Settings* et renseigner les vraies mentions légales — tant que c'est vide, les
      contrats sortent avec la seule raison sociale de repli et sans RCCM ni siège.
- [ ] Le tiers doit porter un **e-mail de contact** (`Tiers.contact_email`) pour que l'espace de
      signature s'ouvre : sans lui, le contrat passe quand même à la signature mais aucun accès
      client n'est créé (l'écran du contrat le dit). Aucun tiers du site n'en a aujourd'hui.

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

## Phase 10 — Rôle analyste, « l'auteur soumet », qualification des données

**Statut :** Terminé — première tranche de la refonte spécifiée dans [`docs/04-PLAN-REFONTE.md`](docs/04-PLAN-REFONTE.md).

### 10.1 — `CT Analyste`, distinct de `DD Analyste`
Question du métier : *quels rôles `due_diligence` et `contract_te` ont-ils en commun ?* Inventaire :
`contract_te` possède ses 4 rôles `CT *` et **réutilise 6 rôles DD** — `DD Manager Compliance`,
`DD Financier`, `DD RSSI`, `DD DPO`, `DD DG` (toutes de véritables étapes du circuit de validation)
et **`DD Analyste`, seul faux ami** : il n'avait aucune étape de circuit, juste un DocPerm de lecture
et une branche `dd_requise = 1` dans `permissions.contract_request_query`.

Cinquième rôle créé : **`CT Analyste`**, en **lecture transverse seule**.
- `fixtures/role.json` + filtre `Role` de `hooks.py` (les rôles DD ne sont jamais réexportés) ;
- DocPerm `read/report/export/print` sur les 8 DocTypes consultables (`Contract Request`, `Contract`,
  `Contract Approval`, `Contract Obligation`, `Contract Deadline`, `Contract Incident`,
  `Contract Risk Assessment`, `Tiers`) — le bloc `DD Analyste` de `Contract Request` est **remplacé**,
  pas doublé ;
- ajouté à `permissions._ROLES_PORTEFEUILLE` (il voit tout) ; la branche `DD Analyste` de
  `contract_request_query` est supprimée ;
- placé dans un nouveau `portal_common.CT_ROLES_LECTURE`, **délibérément hors de `CT_ROLES`** :
  `CT_ROLES` vaut habilitation d'écriture (il alimente `api._ROLES_CREATION` et le sélecteur
  « Responsable » de `responsables_ct()`). Un analyste ne crée pas de demande et ne peut pas se voir
  confier une obligation.
- `_NAV_PAR_ROLE["CT Analyste"] = _NAV_COMPLET - {"contrat-nouveau"}`.

> Une condition de requête élargit ce qu'on **voit**, elle n'autorise jamais à **écrire** — les deux
> couches (DocPerm + `permission_query_conditions`) disent ici la même chose, à dessein.

La notification « CT - Passage en Due Diligence », qui vise `DD Analyste`, est **conservée** : elle
relève bien du travail DD.

### 10.2 — C'est l'auteur de la demande qui la soumet
Une demande peut être créée par n'importe quel porteur de rôle CT (`create: 1` ajouté à
`CT Juriste Senior`, `CT Manager Juridique`, `CT Contract Manager`), et c'est **son auteur** qui la
soumet au juridique. `Workflow Transition.allowed` et `Workflow Document State.allow_edit` étant des
**Link uniques** (un seul rôle par ligne), la traduction native passe par la duplication de lignes :

| Élément | Lignes |
|---|---|
| `Workflow Transition` « Soumettre au juridique » | 4 lignes (une par rôle CT) + `"condition": "doc.owner == frappe.session.user"` + `allow_self_approval: 1` ; **+ 1 ligne `System Manager` sans condition** |
| `Workflow Document State` « Brouillon » | 4 lignes (une par `allow_edit`) |

Points vérifiés dans le source Frappe avant d'écrire :
- `frappe.session` **est** exposé aux conditions de transition (`model/workflow.get_workflow_safe_globals`), et `doc` y est un `frappe._dict` — `doc.owner` fonctionne ;
- `allow_self_approval: 1` est **obligatoire** : `has_approval_access()` refuse sinon l'action de l'auteur sur son propre document, ce qui est exactement le cas ici ;
- dupliquer un `Workflow Document State` est l'idiome supporté — `model/workflow.js:43-48` collecte **toutes** les lignes du même état, et `Workflow.validate_docstatus()` n'impose aucune unicité. Sans cela, un juriste ne pourrait pas éditer son propre brouillon au Desk ;
- `allow_edit` n'est **que** du JS Desk (`validate_workflow()` ne le consulte jamais) — ce n'est pas un verrou serveur, ne pas s'appuyer dessus pour de la sécurité ;
- `apply_workflow()` retient la **dernière** transition portant le nom d'action demandé : les 5 lignes étant sémantiquement identiques, le choix est indifférent.

La ligne `System Manager` sans condition est une **porte de déblocage administrative** : sans elle, un
brouillon dont l'auteur a quitté l'organisation resterait bloqué à vie (la condition s'applique aussi
à `Administrator`, que `get_transitions()` ne privilégie pas).

Effet de bord traité : un utilisateur cumulant deux rôles CT verrait le bouton en double sur le
portail → `api.transitions_disponibles()` dédoublonne par `(action, next_state)`.

### 10.3 — Qualification des données personnelles rendue obligatoire
`transferts_internationaux` **ou** `pays_hebergement` renseigné ⇒ `reglementations` **et**
`categories_donnees` obligatoires.

- `mandatory_depends_on: "eval:doc.transferts_internationaux || doc.pays_hebergement"` sur les deux champs (confort de saisie au Desk) ;
- **`_verrou_qualification_donnees()` dans `validate()`** — le seul contrôle qui fasse foi ;
- garde symétrique dans `www/contrat-nouveau.html` : astérisque `*` et rappel qui apparaissent dès que le déclencheur est coché/renseigné, plus un contrôle avant envoi.

> ⚠️ **`mandatory_depends_on` ne s'évalue que côté navigateur** — un `grep` dans `frappe/model/` ne
> trouve aucun code serveur qui le rejoue. Ce n'est donc pas une ceinture-et-bretelles : sans le
> verrou Python, ni le portail, ni l'API, ni un import ne seraient couverts.

Le verrou est joué **au seul `validate()`**, c'est-à-dire à `docstatus 0` : aucun des quatre champs
n'est `allow_on_submit`, ils sont figés dès la soumission. Le rejouer en
`before_update_after_submit()` gèlerait rétroactivement les demandes déjà soumises sans cette
qualification — `DEM-2026-00002` (pays = Ivory Coast, sans réglementations ni catégories) ne pourrait
plus avancer dans le workflow.

### Vérifications passées
- `bench --site compliance migrate` : exit 0 ; 5 rôles `CT *`, 5 transitions `Brouillon`, 4 états `Brouillon`, 8 DocPerm `CT Analyste` en lecture seule bien en base.
- Verrou de qualification, 5 cas (rollback en fin de test, série `DEM-` revenue à 2) : sans déclencheur → passe ; transferts seuls → refus ; pays seul → refus ; pays + réglementations seules → refus ciblé sur les catégories ; qualification complète → passe.
- Dédoublonnage : sur un brouillon, `get_transitions()` remonte 4 lignes, `transitions_disponibles()` en renvoie 1.
- Condition d'auteur : `juriste@gmail.com` (`CT Contract Manager`) ne voit **aucune** transition sur un brouillon appartenant à un autre.
- Rendu portail : `/contrats` et `/contrat-nouveau` en 200.

---

## Phase 11 — La bibliothèque contractuelle

**Statut :** Terminé — deuxième tranche de la refonte ([`docs/04-PLAN-REFONTE.md`](docs/04-PLAN-REFONTE.md) § 11).

Prérequis de la Phase 13 : à la prise en charge d'une demande, le juriste doit avoir quelque chose à
choisir. `Contract Template` existait depuis la Phase 1 et n'avait **jamais été alimenté** ; des 7
`Contract Clause` livrées, **aucune ne portait de `texte`** — c'étaient des coquilles servant de
cibles au moteur de règles.

### 11.1 — Le corpus : 62 clauses

| Catégorie | Clauses | | Catégorie | Clauses |
|---|---|---|---|---|
| Générale | 12 | | Cyber | 4 |
| Conformité | 9 | | PI | 4 |
| Financière | 8 | | Résiliation | 5 |
| Responsabilité | 8 | | Litiges | 5 |
| Données | 7 | | **Total** | **62** |

Chaque clause porte un `texte` (Text Editor, HTML) à **variables Jinja**, une
`description_fonctionnelle` qui dit *à quoi elle sert et ce que coûte son absence*, une
`negociabilite`, un `niveau_risque`, `version = 1.0` et `statut = Validée`.

Les **7 clauses préexistantes** (`DPA`, `TRANSFERT-INTL`, `GARANTIES-SECU`, `AUDIT-RENFORCE`,
`RESILIATION-RENFORCEE`, `CONFORMITE-RENFORCEE`, `CYBERSECURITE-RENFORCEE`) sont **reprises sans
changement de `code`** : leur `code` est leur `name` et `fixtures/contract_rule.json` les cite en
`cible` d'action « Insérer clause ». Titre, catégorie, négociabilité et description sont conservés
mot pour mot ; seuls leur `texte` et leur `niveau_risque` ont été ajoutés.

### 11.2 — Le vocabulaire : `contract_te/clause_variables.py`

17 variables, un seul endroit qui décide de ce qu'une clause peut nommer :

- `VARIABLES` : `nom -> (libellé affiché, valeur d'aperçu)` ;
- `contexte_exemple()` : valeurs fictives, pour l'aperçu de la bibliothèque ;
- `contexte_depuis_contrat(contract)` : valeurs réelles, lues sur le `Contract`, sa `Contract Request`
  et son `Tiers` — consommé en Phase 13 (matérialisation) et 15 (PDF) ;
- `rendre()` : une erreur de rendu retourne le **texte brut, variables apparentes**, jamais rien ;
- `variables_utilisees()` : ce qu'un texte attend réellement.

> **Règle de conception.** Toute variable doit se résoudre depuis un champ qui **existe**. On
> n'invente pas de champ : quand une donnée n'est pas au modèle (délai de paiement, lieu du siège),
> la clause l'écrit en toutes lettres. Un champ vide rend une **chaîne vide** et non « None » — une
> phrase à trou se voit à la relecture, un « None » en plein milieu d'un contrat passe inaperçu.

### 11.3 — Les 27 modèles

3 variantes × 9 `Contract Category`, chacune de **10 à 15** `Contract Template Clause` ordonnées
(`ordre` par pas de 10) :

| Variante | Profil | Effectif |
|---|---|---|
| **Simplifié** | Faible montant, courte durée, engagement limité | 10-11 clauses |
| **Standard** | Le cas courant, équilibré | 13-15 clauses |
| **Renforcé** | Données personnelles / criticité élevée : DPA, transferts, audit, cyber, résiliation accélérée | 14-15 clauses |

Un champ **`description`** (Small Text, « À quoi sert cette trame ») a été ajouté au DocType
`Contract Template` : sans lui, rien ne distinguait trois trames d'une même catégorie autrement que
par leur sommaire. `statut_reglementaire` porte la mention *trame non visée*.

`obligatoire = 1` sur une ligne de trame quand la clause est **non négociable**, qu'elle appartient au
**tronc commun** (les 9 articles qu'aucune trame n'omet : objet, durée, prix, paiement,
responsabilité, confidentialité, résiliation pour manquement, droit applicable, juridiction), ou
qu'elle **fait la variante** dans un modèle Renforcé.

Contrôles joués à la génération des fixtures, avant écriture : unicité des codes, catégorie
appartenant aux options du Select, **toute variable Jinja citée appartient au vocabulaire**, présence
des 7 codes figés, effectif de 10-15 par trame, et **jamais `LIT-JURIDICTION` avec `LIT-ARBITRAGE`**
dans une même trame (deux clauses attributives de compétence concurrentes rendraient la compétence
incertaine).

`hooks.py` : `Contract Template` déclaré **après** `Contract Clause` — chaque ligne de trame pointe
une clause par Link.

### 11.4 — L'écran `/contrats-bibliotheque`

Contrôleur `www/contrats_bibliotheque.py` (**underscore obligatoire**, cf. le piège documenté).
Trois onglets :

- **Modèles** — 27 cartes filtrables par catégorie, par variante et par recherche libre ; chacune
  affiche sa variante, son effectif, combien de clauses y sont obligatoires, à quoi elle sert, et un
  sommaire dépliable des articles ;
- **Clauses** — les 62 clauses rangées par famille, dépliables : rôle de la clause, **texte rendu avec
  le jeu de valeurs d'exemple**, et les données que le contrat renseignera automatiquement ;
- **Variables** — les 17 variables, ce qu'elles reprennent et leur valeur d'aperçu, avec la mention
  qu'une variable hors de ce tableau resterait affichée telle quelle dans le contrat.

Accès en **lecture seule** : la rédaction se fait au Desk, où les DocPerm la réservent aux juristes.
Ouvert à tous les rôles CT (demandeur métier compris) et aux superviseurs DD ; fermé aux valideurs DD,
dont l'accès au portail se limite à l'écran de validation. `read/report/export/print` ajoutés à
`CT Analyste` sur les deux DocTypes, `read/print` à `CT Demandeur Métier` sur `Contract Template`.

> ⚠️ **Ce corpus est une base de travail produite par l'outil, pas un conseil juridique.** Aucune
> clause, aucune trame n'a de `validateur`. L'écran le dit en tête de page et répète un badge
> « à faire viser » sur chaque clause et chaque modèle non visé. Entrée ouverte au backlog.

### Vérifications passées
- `bench --site compliance migrate` : exit 0.
- En base : 62 `Contract Clause`, **0 sans `texte`**, réparties comme au tableau ci-dessus ; 27
  `Contract Template` ; 27 sommaires de 10 à 15 lignes ; **0 ligne de trame orpheline** ; les 7 codes
  figés présents, négociabilité inchangée.
- `/contrats-bibliotheque` en 200 pour `juriste@gmail.com` et `Administrator` — 27 cartes et 62
  clauses dans le HTML, **aucun `None` littéral**, et les seules `{{ }}` non rendues sont les 17 de
  l'onglet Variables.
- URL directe fermée : `ddfinancier@gmail.com` (`DD Financier`) → 301 vers `/app`.
- Menu : « Bibliothèque » présent pour `CT Demandeur Métier`, `CT Analyste` et `DD Manager Compliance`,
  absent pour `DD Financier`.
- `contexte_depuis_contrat()` éprouvé sur `CTR-2026-00001` : les champs absents rendent bien une
  chaîne vide (« …jusqu'au . »), aucun « None ».

---

## Phase 12 — La bascule du workflow sur le contrat

**Statut :** Terminé — troisième tranche de la refonte ([`docs/04-PLAN-REFONTE.md`](docs/04-PLAN-REFONTE.md) § 12).

Le défaut de conception que les phases précédentes contournaient : **la demande portait tout le
parcours** — analyse, Due Diligence, rédaction, validation, signature — et le contrat ne naissait
qu'à la toute fin, en « En préparation ». On rédigeait donc, on validait et on signait un contrat qui
n'existait pas encore ; rien — ni clause, ni étape de validation, ni mission DD — ne pouvait s'y
rattacher, et l'utilisateur voyait sur `/demande?name=` un stepper qui allait jusqu'à « Signée »
alors que l'objet signé n'était pas la demande.

Désormais : **le contrat naît à la prise en charge** et devient l'objet de travail ; la demande
redevient ce qu'elle est, une fiche de besoin.

### 12.1 — La demande réduite à quatre états

`Contract Request Workflow` : `Brouillon` (0) → `Soumise au Juridique` (1) → `Prise en charge` (1,
terminal) ou `Rejetée` (1, terminal). Les six états qui décrivaient la suite du parcours
(« En cours d'analyse », « En Due Diligence », « En rédaction », « En validation », « À signer »,
« Signée », « Clôturée ») disparaissent.

La transition **« Prendre en charge »** (`CT Juriste Senior`) est celle qui **crée le contrat** :
`ContractRequest._maybe_generer_contrat` → `contract_lifecycle_engine.creer_contrat_depuis_demande`,
idempotent. Le contrat reprend objet, tiers, catégorie, montant estimé, dates souhaitées, **criticité
calculée et `dd_requise`**, le demandeur, et le juriste qui prend en charge ; jamais les clauses ni
les signataires, qui se composent ensuite.

La mécanique « c'est l'auteur qui soumet » de la Phase 10 est conservée intacte (5 lignes de
transition, `allow_self_approval: 1`, `doc.owner == frappe.session.user`).

### 12.2 — Le contrat porte les quatorze états

`Contract Lifecycle Workflow` passe de 7 à **14 états**, `En instruction` devenant l'état d'entrée et
`Rejeté` l'issue négative. La **bascule `docstatus` 0 → 1** intervient à l'entrée en « En
validation » : tant qu'on instruit et qu'on rédige, le contrat se modifie ; dès qu'on le fait
valider, le texte est figé. 20 transitions, réparties entre `CT Juriste Senior` (instruction,
rédaction), `CT Manager Juridique` (validation, suspension, résiliation), `CT Contract Manager`
(signature, exécution, renouvellement) et `System Manager` (archivage).

Ont suivi le cycle sur le `Contract` : le **verrou Due Diligence** (`_verrou_due_diligence`, joué en
`validate()` *et* `before_update_after_submit()`), le **verrou de circuit** avant transmission à la
signature, le **déclenchement de la DD**, et la **génération du circuit de validation**.

### 12.3 — Ce qui reste sur la demande, et pourquoi

La **criticité continue d'être calculée sur la demande** — elle seule porte les critères métier
(urgence, impact opérationnel, criticité métier, données personnelles) — puis est **reportée sur le
contrat**, où le circuit se dimensionne. Même chose pour le moteur de règles :
`rule_engine.evaluate_condition` interroge `contract_request.meta.has_field(...)`, d'où les champs
`dd_*` conservés en écho sur `Contract Request`.

Les moteurs qui *lisent* la qualification lisent maintenant le contrat en premier et ne retombent sur
la demande qu'à défaut (`risk_engine.dd_get`, `Contract._contexte_regles`,
`approval_circuit._qualification`) : **un contrat sans demande d'origine reste calculable**. Les
`Contract Approval` et `Contract Derogation` sont re-clés sur `contrat` (`reqd`), l'unicité des
dérogations actives devenant per-contrat.

### 12.4 — Les écrans suivent le déplacement

| Écran | Avant | Après |
|---|---|---|
| `/demande?name=` | Écran de travail, stepper jusqu'à « Signée », toutes les actions | **Fiche de besoin en lecture** — plus qu'une soumission ou un rejet, et un renvoi « le dossier se poursuit sur le contrat CTR-… » |
| `/contrat?name=` | Fiche de consultation d'un contrat déjà signé | **Écran de travail principal** — actions de workflow, composition, clauses imposées par les règles, circuit et **décisions des valideurs** |
| `/contrats-demandes` | Liste filtrable | **File d'attente du juridique** — bandeau d'attente, soumises en tête puis par criticité décroissante, colonne « Contrat », **prise en charge en un clic** qui redirige vers le contrat créé |
| `/contrats-validations` | Étapes clés sur la demande | Étapes clés sur le **contrat** (objet, statut et lien pris sur lui) |

Les **10 `Notification`** livrées en fixtures sont réécrites : 3 sur `Contract Request` (soumission,
prise en charge, rejet) et 7 sur `Contract` (informations complémentaires, Due Diligence, rédaction,
signature, signé, résilié, expiré), tous les liens pointant vers les routes du portail. Pas de
notification native sur `Rejeté` : `approval_circuit._notifier_demandeur_rejet` le fait déjà **avec
l'argumentaire du refus**.

### 12.5 — La reprise des données (`patches/phase_12_bascule_workflow_contrat.py`)

Les documents en base étaient dans des états qui n'existent plus. Le patch les ramène dans le nouveau
modèle sans rien perdre : toute demande engagée au-delà de la soumission passe en « Prise en charge »,
son contrat est créé s'il manquait et reprend l'état où elle en était, les `Contract Approval` et
`Contract Derogation` orphelins sont rattachés au contrat, la qualification (criticité, `dd_requise`,
demandeur, juriste) est reportée sur les contrats antérieurs.

Deux points non évidents :

- **Le patch supprime d'abord les deux anciens `Workflow`.** Tant qu'ils sont en base, créer un
  contrat en « En instruction » lève `WorkflowPermissionError` : sur une insertion,
  `frappe.model.workflow.validate_workflow` compare l'état cible au **premier état du workflow
  actif** (« En préparation »), et refuse. Les `Workflow Action` en attente partent avec eux — ce
  sont des invitations à franchir des transitions qui n'existent plus.
- **Le patch réinstalle lui-même les workflows** (`import_doc` sur `workflow_state.json`,
  `workflow_action_master.json`, `workflow.json`, dans l'ordre des dépendances) au lieu de s'en
  remettre à `sync_fixtures`. Celle-ci s'exécute bien après les patches (`post_schema_updates`, cf.
  `frappe/migrate.py`), mais s'en contenter laisserait le site **sans aucun workflow** entre les
  deux, sans rattrapage si le patch est rejoué seul — ce qui est exactement arrivé pendant la mise au
  point.

La suppression des notifications obsolètes est gardée par `document_type == "Contract Request"` :
deux d'entre elles gardent leur nom et changent de DocType, et sans ce filtre une réexécution
emporterait les nouvelles.

### Vérifications passées
- `bench --site compliance migrate` : exit 0 ; patch joué (`Success: Done in 4.325s`).
- Reprise des données conforme au § 12.5, étendue au dossier créé depuis :

  | Document | État obtenu | `docstatus` |
  |---|---|---|
  | `DEM-2026-00001` (ex-Clôturée) | `Prise en charge` → `CTR-2026-00001` | 1 |
  | `DEM-2026-00002` | `Soumise au Juridique` (inchangée) | 1 |
  | `DEM-2026-00003` (ex-En validation) | `Prise en charge` → `CTR-2026-00002` | 1 |
  | `CTR-2026-00001` (ex-En préparation) | `En instruction`, criticité `Faible`, juriste `juriste@gmail.com` | 0 |
  | `CTR-2026-00002` | `En validation`, circuit repris | 1 |
  | `APPR-2026-00001` / `APPR-2026-00002` | rattachées à `CTR-2026-00001` / `CTR-2026-00002` | — |

- **8 pages portail en 200** : `/contrats-demandes`, `/contrats-validations`, `/contrats`,
  `/contrats-liste`, `/demande?name=` (00002 et 00003), `/contrat?name=` (00001 et 00002).
- **Transitions vérifiées en base** : `CTR-2026-00001` (En instruction, `dd_requise` = 0) ouvre bien
  « Demander des informations complémentaires », « Passer en rédaction » et « Rejeter le contrat » —
  et **pas** « Déclencher la Due Diligence », la condition jouant ; `DEM-2026-00002` ouvre
  « Prendre en charge » et « Rejeter la demande » ; `DEM-2026-00003`, terminale, n'ouvre rien.
- 3 `Workflow` présents, 10 `Notification` `CT -*` (3 sur `Contract Request`, 7 sur `Contract`), et
  les **18 `Workflow State`** des fixtures `contract_te` tous en base (aucun manquant ; le site en
  compte 50 au total, `due_diligence` et les états devenus inertes compris).

### Points à arbitrer (remontés, non tranchés)

1. **Un compte manque pour finir un dossier.** Aucun utilisateur ne porte `CT Manager Juridique` :
   `CTR-2026-00002`, en « En validation », n'offre **aucune transition** à `juriste@gmail.com` et ne
   peut pas atteindre la signature. Il faut attribuer le rôle à quelqu'un.
2. **Le circuit « Faible » s'auto-valide.** Pour une criticité Faible, l'unique étape est tenue par
   `CT Juriste Senior` — le rôle qui rédige et transmet. Le même utilisateur valide donc son propre
   travail. Est-ce voulu (fluidité assumée sur les dossiers mineurs) ou faut-il un second regard ?
3. **`CTR-2026-00001` porte un circuit déjà validé.** Le § 12.5 le ramène en « En instruction » tout
   en conservant `APPR-2026-00001` au statut `Validé`. S'il revient en « En validation »,
   `_maybe_build_circuit` passe son tour (le circuit existe) et `circuit_is_complete` répond vrai
   immédiatement : le contrat pourrait filer à la signature sans tour de validation réel. Faut-il
   purger ce circuit ?
4. **Défaut de site pré-existant, hors Phase 12.** `DD Request` porte à la fois le `workflow_state`
   standard et un ancien Custom Field `DD Request-workflow_state` (créé le 2026-06-05). Un
   `sync_fixtures` lancé seul échoue donc sur `UniqueFieldnameError` ; `bench migrate` n'est pas
   affecté. Le correctif — supprimer le Custom Field périmé — est de la **donnée de site**, pas un
   fichier `due_diligence`, mais il touche son périmètre : laissé en l'état dans l'attente d'une
   décision.

---

## Phase 13 — Prise en charge : composer le contrat depuis la bibliothèque

**Statut :** Terminé — quatrième tranche de la refonte ([`docs/04-PLAN-REFONTE.md`](docs/04-PLAN-REFONTE.md) § 13).

La Phase 11 avait posé la bibliothèque (62 clauses, 27 trames) et la Phase 12 avait fait naître le
contrat à la prise en charge — mais rien ne reliait les deux : **le contrat naissait vide**, et il
fallait aller repêcher chaque clause depuis l'écran de complétion. Les quatre contrats du site le
montraient, tous à 0 clause. Prendre une demande en charge, c'est décider de quoi le contrat sera
fait : l'écran le demande désormais **avant** de créer.

### 13.1 — `composition_engine.py`, le moteur

Nouveau module `contract_te/contract_te/composition_engine.py` :

| Fonction | Rôle |
|---|---|
| `catalogue_clauses(codes_utiles)` | Le corpus proposable (statuts `Validée` / `En validation` / `Brouillon`), forcé à contenir les clauses déjà au contrat même devenues obsolètes |
| `trames_pour_categorie(categorie)` | Toutes les trames, celles de la catégorie d'abord, les autres reléguées (`hors_categorie`) plutôt que masquées, chacune avec ses lignes |
| `clauses_imposees_par_les_regles(demande)` | Ce que les `Contract Rule` imposeront — lu **avant** que le contrat existe, pour l'annoncer à l'écran |
| `composer(contrat, selection, modele)` | Écrit le corps du contrat |
| `selection_depuis_trame(modele)` | La sélection par défaut d'une trame |
| `enregistrer_comme_trame(nom, categorie, selection)` | Range une composition sur mesure dans la bibliothèque, en `Brouillon` |

Ce que `composer` **fige** : le `texte_final` de chaque clause, variables résolues via
`clause_variables.rendre(...)`, et sa `version_clause`. Une clause du corpus qui évolue plus tard ne
réécrit pas un contrat déjà composé — c'est tout l'intérêt d'instancier plutôt que de pointer.

Ce qu'il **préserve** d'une composition à l'autre :

- une clause déjà présente et reconduite garde sa ligne — donc son texte négocié, son statut de
  négociation et sa version figée. Recomposer ne réécrit pas ce qui a été discuté ;
- une clause **négociée** que la nouvelle sélection abandonne n'est **jamais supprimée** : un texte
  négocié est un travail, pas un brouillon. Elle est reléguée en fin de contrat et retournée dans
  `conservees` pour que l'écran le dise.

L'ordre des articles est l'`idx` natif de la table enfant (ordre d'`append`) — aucun champ `ordre` à
créer. L'`origine` est **déduite côté serveur** (`Auto` si la clause vient de la trame appliquée,
`Manuelle` sinon) : c'est un fait vérifiable, pas une déclaration de l'écran.

### 13.2 — L'écran `/contrat-preparer`

`www/contrat-preparer.html` + `www/contrat_preparer.py`, deux portes d'entrée pour un seul écran :

- `?demande=DEM-…` — la demande est `Soumise au Juridique` : valider **prend en charge ET compose**
  le contrat qui en naît ;
- `?contrat=CTR-…` — le contrat existe et n'est pas encore transmis pour validation : on (re)compose
  son corps. C'est par là que se rattrapent les contrats nés vides avant cette phase.

Trois sections : **1 · sur quelle trame partir** (« Partir de zéro » offerte à égalité — la
bibliothèque est une aide, pas un passage obligé — puis les trames de la catégorie, puis « voir les
autres catégories ») ; **2 · le corps du contrat**, liste ordonnée avec ↑ / ↓ / ✕, bascule
« obligatoire », badges verrouillés « imposée » et « négociée », et le catalogue complet dépliable
avec recherche ; **3 · garder cette composition comme modèle**, qui range la composition telle
qu'elle est au contrat dans la bibliothèque, en `Brouillon`.

L'aside rappelle le besoin, les clauses que les règles imposeront, et le contrat concerné.

Les points d'entrée sont repris partout où la prise en charge s'offrait : `/contrats-demandes` (le
bouton devient un lien vers l'écran), `/demande?name=` (la transition « Prendre en charge » et le
rattrapage), et `/contrat?name=` (« Revoir la composition » / « Composer depuis un modèle »).

### 13.3 — Les deux points d'entrée serveur

| Endpoint | Ce qu'il fait |
|---|---|
| `api.prendre_en_charge({demande, modele?, clauses?, nouveau_modele?})` | Applique la transition « Prendre en charge » (c'est **elle** qui crée le contrat, cf. `ContractRequest._maybe_generer_contrat`) **puis** compose, dans la même transaction |
| `api.composer_contrat({contrat, modele?, clauses?, nouveau_modele?})` | Recompose un contrat encore en instruction / rédaction (contrôle d'état de la complétion) |

L'ordre importe : la composition ne s'injecte pas dans le hook de création — un seul chemin fait
naître le contrat, et rien n'est dupliqué (ni la règle de transition, qu'`apply_workflow` rejoue, ni
l'idempotence, tenue par `contract_lifecycle_engine`). `prendre_en_charge` est **rejouable** sur une
demande déjà prise en charge : la transition est alors sautée et le contrat existant recomposé.

Les clauses imposées par les règles passent par le mécanisme existant du contrat
(`append_clauses_imposees_depuis_regles`) : cette couche ne rejoue aucune condition.

Nouveau champ **`Contract.modele_source`** (Link `Contract Template`, lecture seule) : de quelle
trame le contrat a été composé, vide s'il l'a été clause à clause.

### Vérifications passées
- `bench --site compliance migrate` : exit 0.
- `prendre_en_charge(DEM-2026-00002, modele="Licence logicielle - Renforcé")` → `CTR-2026-00005`,
  « En instruction », `modele_source` renseigné, **15 `Contract Clause Instance`** toutes en
  `origine = Auto`, `texte_final` rendu (« Le présent contrat a pour objet : cable. »), demande
  passée en « Prise en charge ».
- Recomposition avec `nouveau_modele` → trame créée en `Brouillon` dans la bonne catégorie, lignes
  ordonnées 1..n avec leurs `obligatoire`.
- Protection des négociations : recomposer sans une clause `Négociée` la retourne dans `conservees`,
  ligne et texte négocié intacts.
- Les deux routes rendues en **200** pour `juriste@gmail.com` (`?demande=` et `?contrat=`), les
  trois sections présentes dans le HTML.
- Tous les essais joués en console close par `frappe.db.rollback()` — aucune donnée du site touchée.

---

## Phase 15 — Le document contractuel, l'espace client et le retour de signature

**Statut :** Terminé — cinquième tranche de la refonte ([`docs/04-PLAN-REFONTE.md`](docs/04-PLAN-REFONTE.md) § 15).

L'état « En attente de signature » existait depuis la Phase 2, mais il ne s'y passait **rien** :
pas de document, pas de destinataire, pas de retour. Le contrat changeait d'étiquette et tout le
reste se jouait hors plateforme. Cette phase referme la boucle — le PDF est produit et figé à la
transmission, le cocontractant reçoit un espace pour le lire et y déposer l'exemplaire signé, et le
dépôt notifie le Contract Manager qui confirme la signature.

### 15.1 — L'identité de l'entreprise : `Contract Settings`

Le site n'a pas d'ERPNext, donc pas de `Company`, et `Website Settings.app_name` vaut « Frappe » :
un PDF de contrat ne pouvait donc nommer personne. Nouveau DocType **Single `Contract Settings`** —
raison sociale, forme juridique, capital, RCCM, NIF, siège, ville, pays, téléphone, e-mail, site,
logo, mentions de pied, signataire par défaut, lieu de signature.

`document_engine.identite_entreprise()` lit ce Single **en premier**, se replie sur `Website
Settings` (en ignorant « Frappe ») puis sur la constante `ENTREPRISE_PAR_DEFAUT`. Aucune identité
n'est écrite en dur dans un gabarit : changer de raison sociale ne doit toucher aucun fichier.

Le `Tiers` a reçu en symétrie un bloc **Contact signataire** (`contact_nom`, `contact_fonction`,
`contact_email`, `contact_telephone`) : c'est de là que sortent le « représentée par… » du contrat
et l'adresse à qui l'espace de signature s'ouvre.

### 15.2 — Le PDF : `document_engine.py` + `templates/pdf/contrat.html`

| Fonction | Rôle |
|---|---|
| `identite_entreprise()` | Le bloc « nous », par cascade de replis |
| `contexte_document(contrat)` | Les deux parties, le récapitulatif, les articles **numérotés**, les signataires |
| `rendre_html(contrat)` | Le gabarit rendu — sert au PDF **et** à l'aperçu écran |
| `generer_pdf(contrat, forcer=False)` | Produit le PDF, l'attache en fichier **privé**, écrit `document_pdf` et l'empreinte SHA-256 dans `hash_document` |
| `fichier_pdf(contrat_name)` | Le `File` attaché, ou `None` |
| `empreinte_du_pdf(contrat_name)` | `{attendue, obtenue, conforme}` — le document sur disque est-il celui qui a été transmis |

**On fige, on ne régénère pas.** `generer_pdf` est idempotent : si le PDF existe, il est rendu tel
quel. Ce qui a été envoyé au cocontractant ne doit pas changer sous ses yeux parce qu'un juriste a
retouché une clause entre-temps. La régénération existe, mais elle est **explicite et tracée** —
l'empreinte change (`api.regenerer_pdf`).

**Divergence assumée avec le plan (§ 15.1), qui prévoyait un Print Format** : le document est un
fichier de gabarit rendu par `frappe.render_template` puis converti par `frappe.utils.pdf.get_pdf`.
Une mise en page de plusieurs centaines de lignes tient mal dans le champ `html` d'une fixture, et
le rendu Print Format traîne avec lui l'en-tête de lettre et les styles d'impression du Desk, dont
un contrat n'a que faire. Le gabarit évite flexbox et grid : wkhtmltopdf (Qt WebKit) ne les connaît
pas — d'où les tableaux de mise en page et les `page-break-inside: avoid` sur les articles.

Le PDF porte : l'identité de l'entreprise et son logo, le titre et l'objet, la référence, le bloc
« Entre les soussignés » (les deux parties avec leurs mentions légales), le récapitulatif
(montant, durée, prise d'effet, échéance), les **articles numérotés** dans l'ordre de composition
avec leur texte figé, puis les cadres de signature et le pied de page.

### 15.3 — La transmission : `signature_engine.ouvrir_signature`

Accrochée au **cycle de sauvegarde** du contrat (`Contract._maybe_ouvrir_signature`, appelé depuis
`on_update` et `on_update_after_submit`) et non à l'endpoint du portail : la transition se joue
aussi depuis le Desk, le document doit exister quel que soit le chemin.

À l'entrée en « En attente de signature », trois choses, **chacune isolée** :

1. le PDF est produit et figé ;
2. un compte **`CT Client`** (Website User, `desk_access = 0`) est ouvert au contact du tiers et
   rattaché à ce contrat (`Contract.client_utilisateur`) ;
3. le cocontractant est prévenu (e-mail *best-effort* + lien direct).

Un tiers sans e-mail de contact n'empêche pas le PDF d'exister ; un moteur PDF indisponible
n'empêche pas le contrat d'avancer. Les échecs sont journalisés, affichés sur l'écran du contrat, et
rattrapables d'un bouton. `ouvrir_signature` est idempotente : rejouée, elle ne reproduit rien et ne
renotifie pas (garde sur `date_transmission_signature`).

**Aucun compte SMTP n'étant configuré sur le site**, le lien de première connexion est aussi
**retourné à l'écran** : le Contract Manager le transmet lui-même au client.

### 15.4 — Le cloisonnement du cocontractant

Nouveau rôle **`CT Client`**, délibérément distinct de `DD Client` : un cocontractant purement
contractuel n'a aucune raison d'hériter d'un accès due diligence.

L'accès se donne **contrat par contrat** (`Contract.client_utilisateur`), pas tiers par tiers : le
contact d'une entreprise n'a pas à découvrir tout ce qui a été signé avec elle avant lui. La règle
est écrite **une fois**, dans `signature_engine.contrats_du_client`, et rejouée par
`permissions.contract_query` — testée en dernier, pour qu'un salarié portant à la fois un rôle
interne et `CT Client` garde le périmètre le plus large.

### 15.5 — Les deux écrans du client

| Route | Ce qu'elle montre |
|---|---|
| `/signature-accueil` | Ce qu'il a à signer, et ce qui est déjà conclu — rien d'autre du portefeuille |
| `/signature-contrat?name=` | L'aperçu du contrat, le téléchargement, le dépôt de l'exemplaire signé |

Sans la barre latérale du portail équipe (le client n'a pas de portefeuille à parcourir) : un
bandeau portant l'identité de l'entreprise qui transmet, et le contrat. L'aperçu est rendu par **le
gabarit même qui produit le PDF** — un seul gabarit, donc aucune divergence entre ce qu'on lit à
l'écran et ce qu'on signe.

Le dépôt accepte PDF / JPG / PNG, 10 Mo au plus, et refuse quatre choses : le mauvais format, le
fichier illisible (PDF tronqué), un contrat hors de son périmètre, et **le contrat transmis
redéposé tel quel** — l'empreinte figée le dit sans ambiguïté, et un contrat réputé signé qui ne
l'est pas est la pire des issues. Le fichier déposé est **privé**.

Atterrissage : `role_home_page` envoie `CT Client` sur `/signature-accueil`, et le portail équipe
l'y renvoie s'il tombe sur une page qui n'est pas la sienne (un Website User sur `/app` n'aurait
qu'un refus d'accès). Un visiteur non connecté est redirigé vers `/vconnexion` **avec retour sur la
page demandée**, query comprise — le lien reçu par e-mail pointe sur un contrat précis.

### 15.6 — Le versant interne

`/contrat?name=` porte une carte **Document contractuel** en trois blocs — ce qui part (le PDF, sa
date de figeage, son empreinte), à qui (le compte client, ou l'absence d'e-mail de contact du tiers,
dite explicitement), ce qui revient (l'exemplaire signé, déposé par qui et quand) — et deux boutons
pour reprendre la main quand l'automatisme a échoué.

| Endpoint | Qui | Ce qu'il fait |
|---|---|---|
| `api.regenerer_pdf({contrat})` | Contract Manager, Juriste Senior, Manager Juridique | Reproduit le PDF et son empreinte |
| `api.ouvrir_acces_client({contrat})` | idem | (Ré)ouvre l'espace client, **retourne le lien** de première connexion |
| `api.deposer_contrat_signe({contrat, nom_fichier, contenu})` | le client sur **son** contrat, + les rôles ci-dessus | Reçoit l'exemplaire signé (base64) et notifie |

Le contrôle de périmètre est refait **dans l'endpoint**, pas seulement dans la page : une page n'est
pas une garde.

### Nouveaux champs `Contract`
`document_pdf`, `date_transmission_signature`, `client_utilisateur`, `document_signe`,
`date_depot_signature`, `depose_par` — tous `allow_on_submit` (le contrat est soumis à cet
instant), tous écrits par `db_set(..., update_modified=False)`. `hash_document` (Phase 1, jamais
alimenté) reçoit enfin son empreinte SHA-256.

### Vérifications passées
- `bench --site compliance migrate` : exit 0.
- **PDF** : 66 473 octets produits sur `CTR-2026-00002`, en-tête `%PDF-`, identité et tiers présents
  dans le HTML rendu, empreinte SHA-256 **conforme** au fichier sur disque.
- **Transmission** : compte `CT Client` créé, `client_utilisateur` renseigné, lien de première
  connexion retourné, `contrats_du_client` → `['CTR-2026-00002']`, condition SQL de permission
  correcte. Rejouée : `date_transmission_signature` inchangée (idempotence).
- **Dépôt** : fichier privé attaché, `document_signe` / `date_depot_signature` / `depose_par`
  écrits, notification au Contract Manager.
- **Refus** : extension interdite, PDF illisible, contrat hors périmètre (`PermissionError`),
  et redépôt du contrat non signé — les quatre messages en français.
- **HTTP** (session réelle, `Host: compliance`) : `/signature-accueil` **200**,
  `/signature-contrat?name=CTR-2026-00002` **200** (aperçu, téléchargement, zone de dépôt),
  `/signature-contrat` sur un contrat hors périmètre → **301** vers l'accueil, visiteur non connecté
  → **301** vers `/vconnexion?redirect-to=…` (query encodée), client sur `/contrats-liste` → **301**
  vers son espace, `/contrat?name=` côté juriste **200** avec la carte Document contractuel.
- Données de test (compte client, PDF, session, champs du contrat) **supprimées après essai** :
  `CTR-2026-00002` est revenu à « En validation », sans document ni compte rattaché.

---

## Recette de bout en bout — 2026-08-22

Un dossier complet joué du dépôt de la demande jusqu'au contrat signé et renvoyé, avec les **vrais
comptes du site** et de **vraies sessions HTTP** — aucun raccourci, chaque étape passée par les
points d'entrée du portail (`contract_te.api.*`), jamais par une écriture directe en base.

**Le dossier :** `DEM-2026-00007` → `CTR-2026-00006` — « Licence logicielle — plateforme de gestion
documentaire », tiers `ange`, 18 000 000 XOF sur 36 mois.

| # | Acteur | Écran / point d'entrée | Résultat |
|---|--------|------------------------|----------|
| 1 | `ddanalyste@gmail.com` (CT Demandeur Métier) | `/demande-nouvelle` → `creer_demande` | `DEM-2026-00007` en Brouillon ; criticité **30 pts → Modérée** ; DD **non** requise |
| 2 | idem | `/demande?name=` → `avancer_demande` | « Soumise au Juridique » ; plus aucune action pour le demandeur |
| 3 | `juriste@gmail.com` (CT Juriste Senior) | `/composition?demande=` → `prendre_en_charge` | `CTR-2026-00006` né **avec ses 14 clauses** (trame « Licence logicielle - Standard ») |
| 4 | idem | `/contrat?name=` → `avancer_contrat` | « En rédaction » |
| 5 | idem | `completer_contrat` | dates, montant, deux signataires |
| 6 | idem | `avancer_contrat` | « En validation » (docstatus 1) ; circuit **Modérée** généré : Juriste Senior puis Manager Juridique |
| 7 | `juriste@gmail.com` puis `jrtys@gmail.com` | `/validations` → `rendre_decision` | deux avis « Valider » ; `circuit_complet = True` |
| 8 | `jrtys@gmail.com` (CT Manager Juridique) | `avancer_contrat` | « En attente de signature » → **PDF figé** (84 541 o), empreinte SHA-256 conforme, rôle `CT Client` posé sur `ange@gmail.com`, `client_utilisateur` renseigné |
| 9 | — | `_notifier_client` | e-mail **capturé** (aucun compte SMTP sortant sur le site) : objet « Contrat à signer — … », lien `/signature-contrat?name=CTR-2026-00006` |
| 10 | `ange@gmail.com` (CT Client) | `/signature-accueil` **200** | carte « À signer » avec montant, prise d'effet, échéance, date de transmission |
| 11 | idem | `/signature-contrat?name=` **200** | aperçu intégral (parties, 14 articles, cadres de signature), téléchargement, zone de dépôt |
| 12 | idem | `GET /private/files/CTR-2026-00006-contrat.pdf` | **200**, 84 541 octets, `application/pdf` |
| 13 | idem | `POST /api/method/…deposer_contrat_signe` (session réelle) | exemplaire signé attaché en privé ; `document_signe`, `date_depot_signature`, `depose_par` écrits |
| 14 | — | `_notifier_retour` | cloches à `dri@gmail.com` (Contract Manager) **et** au juriste assigné |
| 15 | `dri@gmail.com` (CT Contract Manager) | `avancer_contrat` | « **Signé** » ; le contrat bascule dans « Contrats conclus » côté client |

**Cloisonnement vérifié dans la même session client :** un contrat qui n'est pas le sien
(`CTR-2026-00005`) → **301** vers son accueil ; une page de l'équipe (`/contrats-liste`) → **301**
vers son accueil ; le PDF privé demandé sans session → **403**. `contrats_du_client()` renvoie
`['CTR-2026-00006']` sur les 6 contrats du site.

### Ce que la recette a mis au jour

- **Corrigé — les notifications ignoraient leur condition.** Les dix `Notification` de
  `fixtures/notification.json` n'avaient pas de `condition_type` : Frappe ne teste `condition` que
  si `condition_type == "Python"`, si bien que **chaque** sauvegarde d'un contrat déclenchait les
  sept alertes (« Contrat résilié », « Contrat expiré »… sur un contrat en attente de signature).
  `condition_type: "Python"` ajouté aux dix fixtures ; après `migrate`, la transition « Marquer
  comme signé » ne produit plus qu'une seule alerte, la bonne.
- **À arbitrer — `date_signature` reste vide.** « Marquer comme signé » ne pose aucune date : la
  carte « Contrats conclus » du client n'affiche donc pas de « Signé le … ». Faut-il horodater
  automatiquement à la confirmation du Contract Manager, ou continuer d'exiger la saisie de la date
  portée sur le papier ? (décision métier, non tranchée)
- **`Contract Settings` toujours vide** : le PDF sort avec le repli « AMOAMAN & ASSOCIÉS » et le logo
  du site, sans RCCM, siège ni mentions de pied. À renseigner une fois pour toutes.
- **Montants affichés à l'anglaise** (`CFA 18,000,000.00`) : `fmt_money` suit le format numérique des
  System Settings du site, à régler côté paramétrage.
- Sans compte SMTP, `frappe.sendmail` empile un message rouge dans `_server_messages` même quand
  l'appelant l'absorbe. Le dépôt côté client aboutit malgré tout et la page affiche bien le succès ;
  le message disparaîtra dès qu'un compte sortant sera configuré.

**Données conservées** : le dossier `DEM-2026-00007` / `CTR-2026-00006` est laissé en place pour
être parcouru dans le navigateur. Le tiers `ange` a reçu son contact signataire
(`Ange Kouassi`, `ange@gmail.com`), et ce compte — déjà `DD Client` — porte désormais aussi
`CT Client`. Seule la session de test a été supprimée.

---

## Phase 16 — Le contrat n'instruit plus de due diligence ; la bibliothèque s'enrichit depuis le portail

**Objet.** Six demandes tranchées d'un bloc : le 500 de la fiche contrat, la sortie de la due
diligence du cycle contractuel, la dissociabilité effective des deux apps, l'écriture dans la
bibliothèque depuis le portail, la séparation `CT Client` / `DD Client`, et le référentiel des
cocontractants du portail contractuel.

### 16.1 — Le 500 sur `/contrat?name=…`

`contrat.html` appelait `frappe.utils.get_fullname(...)` dans un template website : le bac à sable
Jinja de Frappe (`safe_exec.get_safe_globals`) expose `frappe.get_fullname` **au premier niveau**,
mais son `frappe.utils` n'est qu'un extrait (`SAFE_DATA_UTILS`) où `get_fullname` n'existe pas —
d'où un `TypeError: 'NoneType' object is not callable`. Le nom est désormais résolu côté contrôleur
(`contrat.py` → `doc_depose_par_nom`) et le template n'affiche qu'une chaîne. `formatdate` et
`format_datetime`, eux, sont bien dans l'extrait : ils restent utilisables en template.

### 16.2 — Plus d'étape de due diligence dans le contrat *(écart assumé au cahier de charge §5.3)*

> « on ne fait pas d'analyse due diligence dans le contrat. »

Ont été retirés — et non désactivés :

| Retiré | Où |
|---|---|
| État `En Due Diligence` | `workflow.json`, `workflow_state.json`, `contract.json` (options de `statut`), `www/contrat.py` (`_ORDRE_STATUT`, `_ETAT_DD`) |
| Transitions « Déclencher la Due Diligence » et « Due Diligence clôturée — passer en rédaction » | `workflow.json`, `workflow_action_master.json` |
| Condition `not doc.dd_requise` sur « Passer en rédaction » | `workflow.json` |
| Champ `dd_requise` | `contract.json`, `contract_request.json`, `contract_lifecycle_engine._CHAMPS_REPORTES`, `contrats_demandes.py`, les écrans |
| `_maybe_creer_mission_dd()` et `_verrou_due_diligence()` | `contract/contract.py` (le contrôleur n'importe même plus `integrations.due_diligence`) |
| `_recalculer_dd_requise()` | `contract_request/contract_request.py` |
| 3 Contract Rule « Déclencher DD » (montant ≥ 50M, tiers nouveau, durée > 5 ans) | `contract_rule.json` — 5 règles → 2 |
| Notification « CT - Passage en Due Diligence » | `notification.json` — 10 → 9 |

Le chemin reste complet : `En instruction —Passer en rédaction→ En rédaction` existait déjà.

**Ce qui est conservé, en lecture seule :** quand un dossier est *explicitement* rattaché au contrat
(`dd_request`), la fiche affiche une carte « Dossier de due diligence rattaché » (décision, score
résiduel, catégorie, réserves, date de clôture) portant la mention « Information de conformité,
reportée pour mémoire : elle ne conditionne aucune étape du contrat. » Les sections `sb_ctr_dd` et
`sb_dd_sync` du Desk sont passées en `depends_on: eval:doc.dd_request`.

**Patch `phase_16_retrait_etape_dd`** — les fixtures ne suppriment jamais un enregistrement retiré
du fichier : le patch rapatrie les contrats restés dans l'état supprimé (`En Due Diligence` →
`En instruction`, 1 contrat sur `compliance`), purge états / transitions / actions / règles /
notification, et le fait **au niveau base** (`frappe.db.delete`, `frappe.db.set_value`) : passer par
`Workflow.save()` revalide *tous* les liens enfants du workflow, or ce site traîne des
`Workflow Action Master` manquants hérités d'une synchronisation de fixtures interrompue.

### 16.3 — L'éclairage : la due diligence se signale ailleurs

> « si pour ce client il y a une due diligence terminée, quelle que soit sa criticité et son type,
> cela doit être notifié pas dans le contrat mais quelque part. »

Deux canaux, tous deux dans `integrations/due_diligence.py` (passerelle unique, désormais à sens
unique : contract_te **lit** due_diligence) :

- **À l'écran** — `dd_cloturees_pour_tiers(tiers)` alimente la carte « Éclairage due diligence » de
  `/demande?name=…` : tous les dossiers clôturés du cocontractant, quels que soient leur type et
  leur criticité, avec décision, score, catégorie, réserves et date. Rapprochement par la Custom
  Field `DD Request.tiers` quand la colonne existe, sinon par `tiers_nom == Tiers.raison_sociale`.
- **En notification** — `maybe_notifier_eclairage()`, branché sur `on_update` /
  `on_update_after_submit` de la Contract Request : à l'entrée en « Soumise au Juridique » (et à
  cette entrée seulement, comparaison avec `get_doc_before_save()`), cloche + e-mail aux
  `CT Juriste Senior` et `CT Manager Juridique`.

`resume_eclairage(tiers)` retient la décision **la plus défavorable** (`NO GO` < `GO sous réserve` <
`GO`) : un GO ancien ne doit pas masquer un NO GO récent.

### 16.4 — Les deux apps réellement dissociables

Tout le module d'intégration est gardé par `is_available()` et rend une liste vide / `None` quand
`due_diligence` n'est pas installée. Aucun écran, aucun workflow, aucune règle du contrat ne dépend
plus d'un dossier de conformité : `contract_te` seule est fonctionnelle de bout en bout.

### 16.5 — Écrire dans la bibliothèque depuis le portail

`/contrats-bibliotheque` reçoit trois formulaires repliés (`<details class="ct-creer">`) — **modèle**,
**clause**, **variable** — visibles pour les seuls `CT Juriste Senior`, `CT Manager Juridique`,
`CT Contract Manager` (et System Manager), via `api.peut_editer_bibliotheque()`. Le drapeau ne fait
que cacher les boutons : `creer_clause`, `creer_trame` et `creer_variable` revérifient
l'habilitation côté serveur (`frappe.PermissionError`). Tout ce qui est créé naît en **Brouillon**,
version `1.0`, sans `validateur` — le badge « à faire viser » reste la règle.

**Nouveau DocType `Contract Clause Variable`.** Jusqu'ici le vocabulaire des clauses était figé dans
`clause_variables.VARIABLES`. Une variable déclarée porte un `libelle`, un `exemple` et une source :
`Valeur fixe`, ou un champ de `Contrat` / `Demande` / `Tiers`. Le contrôleur refuse un nom non
jinjaïsable (`^[a-z][a-z0-9_]*$`), une collision avec une variable native, et un `champ` inexistant
sur le DocType visé (vérifié contre `frappe.get_meta`). `clause_variables.vocabulaire()` fond natif
et déclaré (natif prioritaire) derrière un cache invalidé par `on_update` / `on_trash` ;
`_valeurs_personnalisees()` relit les documents complets en base — les `_dict` du contexte ne
portent que les champs natifs. La table des variables de l'écran gagne une colonne « Origine »
(Native / Ajoutée).

### 16.6 — `CT Client` séparé de `DD Client`

- `hooks.role_home_page = {"CT Client": "signature-accueil"}` : un cocontractant purement
  contractuel atterrit directement sur son espace de signature.
- Le correctif d'atterrissage (`install_landing_page_patch`) enveloppe
  `due_diligence.www.vconnexion.default_landing_page` **sans modifier due_diligence** et ne remplace
  que le repli `/app` : un `DD Client` garde `/ctableau-de-bord`, un rôle d'équipe garde
  `/vtableau-de-bord`.
- Un compte qui cumule les deux rôles atterrit donc sur le portail client due_diligence — et c'est
  `website.inject_contract_nav` qui y ajoute l'onglet « Contrats » (`NAV_ITEM_SIGNATURE`), seul
  chemin vers ses contrats à signer.

Vérifié : `_atterrissage_contractuel("ange@gmail.com")` → `/signature-accueil` ;
`…("juriste@gmail.com")` → `/contrats` ; et `ange`, porteur des deux rôles, reste dirigé vers
`/ctableau-de-bord` où l'onglet contrat apparaît.

### 16.7 — `/contrat-nouveau` : le tiers se cherche parmi les clients **CT**

Le sélecteur de cocontractant s'appuyait sur les comptes `DD Client` — une dépendance inacceptable
dès lors que les apps sont dissociables. Nouveau module `contract_te/clients.py` : le référentiel des
cocontractants du portail contractuel, c'est-à-dire les porteurs de `CT Client`, comptes que
`signature_engine.assurer_compte_client` ouvre lui-même à chaque transmission à la signature.
`clients_non_materialises()` ne propose que ceux qu'aucun `Tiers` ne porte encore ;
`api.importer_tiers_client` matérialise le `Tiers` à la sélection, à partir du seul e-mail transmis
par le navigateur.

### 16.8 — La transmission au cocontractant ne passe plus par un e-mail

> « que ça apparaisse directement dans leur espace client sans envoi de mail ; quand la personne se
> connectera, elle verra. »

`_notifier_client()` est supprimé de `signature_engine` : plus une seule ligne de ce module n'appelle
`frappe.sendmail`. La transmission n'est plus un courrier, c'est une **mise à disposition** — dès que
`client_utilisateur` est renseigné, le contrat entre dans le périmètre de `contrats_du_client()` et
s'affiche sur `/signature-accueil`.

**Le seul point qui ne peut pas se passer d'un canal externe**, c'est le **premier** accès : un compte
neuf n'a pas de mot de passe. `assurer_compte_client` produit toujours son lien
(`reset_password(send_email=False)`) et le **retourne à l'écran du contrat** ; c'était jusqu'ici un
pis-aller (« aucun SMTP configuré »), c'est désormais le mécanisme assumé. Nouveau
`compte_jamais_connecte(email)` : l'écran du contrat affiche « ce compte ne s'est jamais connecté :
transmettez-lui son lien » ou, à l'inverse, « le contrat est dans son espace depuis le … ; il le verra
à sa prochaine connexion ». Le bouton passe de « Renvoyer le lien d'accès » à « Lien de première
connexion » — il n'a jamais rien renvoyé, il affichait.

`Tiers.contact_email` **reste requis**, mais son rôle change : ce n'est plus une adresse d'expédition,
c'est l'**identifiant de connexion**. Sans elle, pas d'identité, donc pas d'espace — les messages
d'erreur le disent désormais ainsi.

Les notifications **internes** ne sont pas touchées : retour du contrat signé au Contract Manager,
éclairage DD aux juristes, échéances et obligations. Vérifié dans `fixtures/notification.json` :
aucune des 9 notifications natives ne vise le cocontractant.

### 16.9 — Le portail se mordait la queue : un client connu, un tiers sans e-mail

Constat de recette sur `CTR-2026-00007` : l'écran du contrat affichait « Le tiers « laurie anne » n'a
pas d'e-mail de contact », et le cocontractant, connecté, ne voyait **rien** dans son espace.

La cause n'était pas la suppression de l'e-mail (16.8) mais `api.importer_tiers_client` : le tiers
matérialisé depuis le sélecteur de `/contrat-nouveau` ne recevait **que** la raison sociale. Le
portail perdait donc en chemin la seule chose qui identifie le client — son adresse — et refusait
ensuite l'accès à quelqu'un qu'il connaissait précisément par cette adresse. L'import écrit
désormais `contact_email` et `contact_nom` ; sur un tiers déjà présent, il **comble le creux sans
jamais écraser** une adresse déjà saisie.

Second défaut, plus sournois depuis qu'aucun e-mail ne part : `ouvrir_signature` horodatait
`date_transmission_signature` **même quand l'accès client avait échoué**. Le contrat affichait « En
attente de signature », le garde de `_maybe_ouvrir_signature` considérait la transmission faite, et
plus aucune sauvegarde ne la rejouait — un contrat définitivement invisible pour son destinataire.
La date ne se pose plus que si `client_utilisateur` a réellement été écrit ; la transmission se
rejoue d'elle-même à la sauvegarde suivante, une fois la fiche du tiers corrigée. Un PDF manquant,
lui, ne bloque toujours rien : il se régénère depuis l'écran.

Patch `phase_16_email_tiers_client` : complète les tiers homonymes d'un compte `CT Client` restés
sans adresse, puis rejoue la mise à disposition des contrats à la signature dépourvus de
`client_utilisateur`. Sur `compliance` : 1 tiers complété (« laurie anne » → `laurie@amoaman.ci`),
1 transmission rejouée (`CTR-2026-00007`).

### 16.10 — L'espace de signature n'était pas dans la maison

Constat de recette : connecté à son espace client, le cocontractant clique l'onglet « Contrats » de
sa barre latérale et **atterrit sur une page sans barre latérale**. L'écran était juste, mais il
donnait l'impression d'avoir quitté le site — et surtout il lui retirait sa navigation : plus de
tableau de bord, plus de dossiers, plus de suivi, seulement un lien de retour perdu en bas de page.

L'espace client naissait en Phase 15 avec un bandeau supérieur à lui, au motif qu'un cocontractant
n'a pas de portefeuille à parcourir. Le raisonnement valait pour un cocontractant *pur* ; il tombait
dès que la même personne est aussi cliente due diligence — ce qui est le cas courant, puisque c'est
le portail DD qui l'accueille et qui porte l'onglet « Contrats ».

`/signature-accueil` et `/signature-contrat` passent donc sur **le châssis commun** (`vdb-layout` +
`v_sidebar` + `vdb-content`), comme tous les autres écrans du site. Et la barre latérale qu'ils
affichent est **celle de l'utilisateur** : un client DD garde ses quatre onglets, l'onglet
« Contrats » s'y ajoutant simplement et devenant actif (`_nav_client_due_diligence`) ; un
cocontractant purement contractuel, lui, reçoit ses seuls écrans et le libellé « Espace signature ».
L'identité de l'entreprise qui transmet, que portait le bandeau, reste dite en toutes lettres dans
le texte d'accueil et dans la carte « Une question ? ».

Au passage, côté équipe : le lien de retour du détail d'un contrat disait « Retour au tableau de
bord » et renvoyait sur `/contrats`. Il renvoie désormais à **`/contrats-liste`**, d'où l'on vient
réellement — c'est d'ailleurs déjà l'onglet que `contrat.py` marque actif (`active_page =
"contrats-liste"`), et le droit d'accès des deux pages est le même, donc aucun profil ne peut se
retrouver renvoyé vers un écran qui lui serait fermé.

### Vérifications de la phase

`bench --site compliance migrate` : succès (patch joué, « 1 contrat ramené de *En Due Diligence* à
*En instruction* », fixtures et customizations synchronisées).

| Vérification | Résultat |
|---|---|
| Rendu de `/contrat?name=CTR-2026-00006` (juriste senior) | **200** — « Déposé le 22/08/2026 12:08 par ange » |
| Rendu des 6 `/contrat`, 7 `/demande`, `/contrats`, `/contrats-demandes`, `/contrat-nouveau`, `/contrats-bibliotheque` | **200** |
| `/signature-accueil` comme `ange@gmail.com` | **200** |
| Base après patch | plus d'état ni d'action `En Due Diligence` ; « Passer en rédaction » sans condition ; 2 Contract Rule ; 0 action « Déclencher DD » |
| `dd_cloturees_pour_tiers` (test avec rollback) | dossier `GO`, catégorie `Faible`, score 30 ; `resume_eclairage` → `{'nb': 1, 'decision': 'GO'}` |
| `peut_editer_bibliotheque` | **OUI** juriste senior / manager juridique / contract manager ; **non** CT Analyste, CT Demandeur, CT Client, rôles DD |
| `sendmail` dans `signature_engine` | **absent** — `frappe.sendmail` intercepté pendant un rejeu complet de `ouvrir_signature` : **0 envoi** |
| Ouverture d'un compte client neuf (test avec rollback) | compte créé, rôle `CT Client` posé, `client_utilisateur` écrit, lien `/update-password?key=…` retourné, `compte_jamais_connecte` **True**, **0 e-mail** ; le contrat apparaît aussitôt dans `contrats_du_client()` |
| Écran du contrat, branche « compte neuf » (test avec rollback) | affiche « ne s'est jamais connecté » + bouton « Lien de première connexion » |
| Écran du contrat, branche « client déjà connu » | affiche « Le contrat est dans son espace … il le verra à sa prochaine connexion » |
| Import d'un client connu en Tiers (test avec rollback) | `contact_email` et `contact_nom` écrits ; creux comblé au ré-import ; adresse existante **préservée** |
| Garde de transmission (test avec rollback) | tiers sans adresse → `client` None **et `date_transmission_signature` non posée** ; adresse corrigée → rejeu, accès ouvert, date posée |
| Patch `phase_16_email_tiers_client` au migrate | 1 tiers complété, 1 transmission rejouée ; relancé, ne trouve plus rien à réparer |
| `/signature-accueil` comme `laurie@amoaman.ci` | **200** — `CTR-2026-00007` « test moi » listé « En attente de votre signature » |
| `/signature-contrat?name=CTR-2026-00007` comme `laurie@amoaman.ci` | **200** |
| Écran du contrat `CTR-2026-00007` (juriste) | plus d'alerte « pas d'e-mail de contact » ; « Le contrat est dans son espace depuis le 23/08/2026 13:50 » |
| Châssis de l'espace client (`/signature-accueil`, `/signature-contrat` comme `laurie@amoaman.ci`) | **200** — barre latérale rendue, ancien bandeau `ctc-bar` absent, contenu dans `.vdb-content` |
| Barre latérale du cocontractant | client DD+CT : ses 4 onglets DD + « Contrats » **actif**, sous-titre « Client » ; cocontractant seul : « Mes contrats à signer », sous-titre « Espace signature » |
| Création clause + trame + variable puis rendu (test avec rollback) | `{{ lieu_juridiction }}` rendu « Tribunal de commerce d'Abidjan » sur `CTR-2026-00006` ; nom invalide, collision native et champ inexistant tous refusés ; création refusée à `CT Analyste` |

### À arbitrer

- **Écart au cahier de charge §5.3.** Le chapitre prévoit une étape de due diligence *dans* le cycle
  contractuel, déclenchée par seuils (montant, tiers nouveau, durée) et bloquant la rédaction. La
  demande métier la supprime au profit d'un éclairage informatif. L'écart est assumé et tracé dans
  [`docs/02-CONFORMITE-CAHIER-DE-CHARGE.md`](docs/02-CONFORMITE-CAHIER-DE-CHARGE.md) — à confirmer.
- Les variables déclarées par les juristes ne sont pas versionnées : modifier une variable change le
  rendu de toutes les clauses qui la citent, y compris sur des contrats déjà rédigés (le texte est
  figé au PDF, pas l'aperçu). À trancher si le corpus grossit.

---

## Phase 17 — Qui demande, qui modifie, ce que dit le client, et d'où viennent les modèles

**Objet.** Quatre demandes, sur quatre plans différents : à qui appartient la demande, qui peut
rouvrir un contrat gelé, comment le cocontractant répond autrement qu'en signant, et comment faire
entrer dans la bibliothèque les contrats-types qui existent déjà.

### 17.1 — La demande appartient au métier, et à lui seul

> « toutes personne possedant CT Demandeur Métier peut faire une demande et seule ceux ayant ce rôle »

Le besoin naît du métier. Un juriste qui dépose une demande qu'il devra ensuite instruire est à la
fois le demandeur et l'arbitre de son propre dossier — c'est l'arbitrage retenu ici.

`_ROLES_CREATION` mélangeait deux questions différentes et a été scindé :

| Constante | Ce qu'elle gouverne | Membres |
|---|---|---|
| `api.ROLES_DEMANDE` | qui **dépose** une demande contractuelle | `CT Demandeur Métier` (+ `Administrator`, `System Manager`) |
| `api._ROLES_SIGNALEMENT` | qui déclare un incident, crée un tiers, est désigné responsable | tous les `CT_ROLES` |

Sans cette scission, restreindre la demande aurait silencieusement retiré aux juristes la
déclaration d'incident et la création de tiers — deux gestes sans rapport.

La règle est refermée sur **cinq plans**, pour qu'aucun ne contredise l'autre :

| Plan | Fichier |
|---|---|
| API | `api.creer_demande` → `_assert_demandeur()` |
| Page | `www/contrat_nouveau.py` → `allowed_roles=ROLES_DEMANDE` |
| Navigation | `portal_common._NAV_PAR_ROLE` : `contrat-nouveau` retiré aux trois rôles juridiques |
| DocPerm | `contract_request.json` : `create` retiré à `CT Juriste Senior`, `CT Manager Juridique`, `CT Contract Manager` |
| Workflow | `workflow.json` : « Soumettre au juridique » ne garde que `CT Demandeur Métier` (avec `doc.owner == frappe.session.user`) et `System Manager` |

Les boutons « + Nouvelle demande » de `/contrats-demandes` sont masqués (`peut_creer_demande`)
plutôt que laissés à afficher une porte qui se ferme au clic.

### 17.2 — Le contract manager et le manager juridique peuvent rouvrir le dossier

> « possibilité de modifier le contrat au CT Contract Manager et au CT Manager Juridique
> (modifier tout même la demande, sauf la catégorie de contrat) »

**Le gel n'a pas été supprimé, il est devenu dépendant du rôle** (`api.contrat_modifiable`) :

| Statut du contrat | Qui peut modifier |
|---|---|
| En instruction / Informations complémentaires demandées / En rédaction | tous les rédacteurs (inchangé) |
| En validation, En attente de signature, Signé, En cours d'exécution, En renouvellement | `CT Contract Manager`, `CT Manager Juridique` seuls |
| Résilié, Expiré, Archivé, Rejeté (`_STATUTS_CLOS`) | **personne** |

Toute modification hors gel laisse un `Comment` daté sur le contrat
(`api._tracer_modification_hors_gel`) et l'écran l'annonce en bandeau jaune avant le geste : rouvrir
un contrat en cours de validation n'est pas un geste ordinaire, il ne doit pas en avoir l'apparence.

**Reprise de la demande** (`api.modifier_demande`, `/contrat-nouveau?demande=DEM-…`). Le formulaire
de dépôt et celui de reprise sont **le même écran** : ce qu'on dépose et ce qu'on corrige ont
exactement les mêmes champs, et les tenir dans deux pages, c'est s'engager à les faire diverger.

- 26 champs de `Contract Request` passent en `allow_on_submit` ; seuls `demandeur` et
  `categorie_contrat` restent figés — la catégorie est le socle du dossier (elle a déterminé la
  trame, les règles appliquées et le circuit de validation), la changer après coup rendrait tout le
  dossier incohérent sans que rien ne le signale ;
- `_verrou_qualification_donnees` aurait pu être contourné en soumettant puis en retirant les
  réglementations : `before_update_after_submit` ne le rejoue donc que si la qualification a
  **réellement** changé (`_qualification_modifiee()`, comparaison manuelle des deux tables enfants —
  `has_value_changed` compare les tables par identité d'objet et répond toujours « oui ») ;
- la criticité est recalculée ; elle n'est reportée sur le contrat que s'il est encore en rédaction,
  sinon un `Comment` le signale — le circuit de validation a été bâti sur l'ancienne criticité, c'est
  à un humain de décider s'il faut le refaire.

### 17.3 — Le cocontractant répond autrement qu'en signant

> « le client lorsqu'il reçoit le contrat peut faire des remarques et commentaires et nous les
> envoyer d'abord ; à cela le contrat peut être modifié et on regénérera un nouveau qui apparaîtra
> à la place de l'ancien »

Le parcours de la Phase 15 n'offrait au client qu'une issue : signer. Or un contrat transmis n'est
pas un contrat accepté. Faute de canal, la réponse partait par e-mail hors plateforme et le dossier
n'en gardait rien.

- **Nouveau DocType enfant `Contract Remarque`** (`Contract.remarques`) : `date_remarque`, `auteur`,
  `partie`, `remarque`, `version_document`, `statut` (Ouverte / Prise en compte / Écartée),
  `reponse`, `repondu_par`, `date_reponse`.
- **Pas de nouvel état de workflow, pas de second champ de statut sur le contrat** : une remarque
  est une conversation, pas une étape du cycle de vie. L'état vit dans chaque ligne.
- `version_document` fige l'empreinte du PDF commenté. Comparée au `hash_document` courant, elle
  donne `obsolete` : c'est ce qui permet de dire qu'une remarque a déjà été traitée par une
  régénération, au lieu de laisser deviner.
- Côté client (`/signature-contrat`) : carte « Vos remarques », dépôt libre tant que le contrat
  attend la signature, réponse de l'équipe affichée en regard. Le client peut commenter **et**
  signer, ou commenter et attendre la nouvelle version — les deux gestes restent indépendants.
- Côté équipe (`/contrat`) : carte « Remarques du cocontractant » près du document qu'elles
  commentent, suite donnée remarque par remarque (`api.repondre_remarque`, réservée aux
  `ROLES_MODIFICATION_ETENDUE` + `CT Juriste Senior`), notification aux contract managers, managers
  juridiques et au juriste assigné à chaque dépôt.
- **Le remplacement « à la place de l'ancien » ne demandait aucun code neuf** :
  `document_engine.generer_pdf(ctr, forcer=True)` insère un nouveau `File` et repointe
  `document_pdf` / `hash_document` ; `fichier_pdf()` rend le plus récent. Le client voit la nouvelle
  version, les anciennes restent attachées pour l'audit.

### 17.4 — Un modèle créé depuis un contrat-type PDF ou Word

> « dans la bibliothèque contractuelle en plus de créer un modèle, peux-tu faire en sorte de créer
> un modèle à partir d'un document pdf ou word ? »

La composition clause par clause suppose que le corpus existe déjà. Or on part de l'inverse : le
service juridique a ses contrats-types en Word ou en PDF, et ce sont **eux** qu'il faut faire entrer.

`contract_te/contract_te/document_import.py` — lecture, découpage, propositions. **Aucune écriture.**

| Étape | Ce qui se passe |
|---|---|
| Lecture | `.docx` via `python-docx` (les styles « Titre/Heading » font autorité), `.pdf` via `pypdf` |
| Nettoyage PDF | pagination, filets, et lignes présentes sur ≥ 60 % des pages (en-têtes et pieds récurrents — sans quoi chaque saut de page ouvrirait un article fantôme) |
| Découpage | `ARTICLE 7 — …`, `7.1 …`, `PRÉAMBULE / TITRE / CHAPITRE / ANNEXE`, et le rattrapage par la casse (ligne courte, tout en capitales, sans point final) |
| Recollage | les lignes coupées par la mise en page sont recollées quand elles ne terminent pas une phrase |
| Titrage | `ARTICLE 7 — RESPONSABILITÉ` → clause « Responsabilité » : le numéro appartient au document source, pas au corpus |
| Rangement | famille de clauses proposée par mots-clés (Données, Cyber, PI, Résiliation, Litiges, Financière, Responsabilité, Conformité) |
| Doublons | une clause du corpus au titre équivalent (accents et numérotation ignorés) est signalée pour rattachement |

Le parcours est en **deux temps, volontairement** : `api.analyser_document_modele` propose sans rien
écrire, `api.importer_modele_document` ne crée que ce que le juriste a relu, retitré et coché à
l'écran. Aucun appel unique n'est offert — une bibliothèque juridique remplie par une machine sans
relecture humaine n'engage plus personne. La trame naît en `Brouillon` et sans visa, comme celles
composées à la main ; le document source est attaché à la trame (`File` privé), sans quoi plus
personne ne peut dire d'où vient le texte.

**Deux limites, dites à l'utilisateur plutôt que masquées :**

- le `.doc` (Word 97-2003) est un binaire propriétaire qu'aucune bibliothèque installée ici ne lit —
  ni LibreOffice ni pandoc ne sont présents sur ce serveur. Message : réenregistrer en `.docx` ou
  imprimer en PDF ;
- un **PDF scanné** n'a pas de couche texte et aucun OCR n'est installé. L'analyse le détecte et le
  dit, au lieu de rendre un modèle vide.

### Vérifications

Workflow réduit à `CT Demandeur Métier` + `System Manager` ; `DocPerm create Contract Request` =
`['CT Demandeur Métier', 'System Manager']` ; champs encore figés après soumission =
`['categorie_contrat', 'demandeur']` ; `modifier_demande` refusée au demandeur pur et au juriste
senior, acceptée au CM et au MJ, refusée sur changement de catégorie ; `_assert_completion` hors gel
pour CM/MJ sur un contrat « En validation », refusée au juriste senior, refusée à tous sur un
contrat « Expiré ». Remarques : dépôt refusé au non-cocontractant, vide, et > 4000 caractères ;
suite donnée refusée au demandeur pur, sur statut inconnu et sur `idx` inconnu ; obsolescence
vérifiée après changement de `hash_document`. Import : `.doc`, extension inconnue, fichier vide,
> 15 Mo, PDF illisible, `.docx` illisible et PDF sans texte tous refusés avec un message actionnable ;
`.docx` de 9 articles et PDF de 30 articles sur 4 pages découpés sans faux article ni en-tête
infiltré ; import réel avec rattachement d'une clause existante (`DON-DONNEES-PERSO`), source
attachée, trame en brouillon.

### Écarts assumés, à confirmer

- **Un contrat clos (`Résilié`, `Expiré`, `Archivé`, `Rejeté`) reste fermé, même au contract manager
  et au manager juridique.** « Modifier tout » a été lu comme « à tout stade **vivant** du dossier » :
  rouvrir un contrat expiré n'est pas une modification, c'est un avenant ou une reconduction.
- **`demandeur` n'est pas modifiable**, même en reprise : c'est l'auteur du besoin, pas un attribut
  du dossier.
- **Arbitrage D1 toujours en attente** (cf. Phase 16.2, cahier de charge §5.3).

---

## Correctif — `/contrat-nouveau` : le clic ne retenait pas le tiers

> « quand j'essaye de sélectionner un client déjà [enregistré] ça ne marche pas, je le vois mais le
> sélectionner est impossible »

**Ce qui n'allait pas.** Le cocontractant se choisissait dans un `<select>` natif doublé d'un champ
de recherche, et c'est ce doublage qui cassait le geste : à chaque frappe, `rendreTiers()` vidait le
sélecteur (`innerHTML = ''`), y réinsérait les mêmes nœuds `<option>` puis recalculait son attribut
`size`. Un clic dont le *mousedown* tombe sur une option détachée entre-temps ne produit jamais de
*change* — l'utilisateur voit bien la ligne, la vise, et rien ne se retient. Le passage de `size` à
une valeur supérieure à 1 transformait en outre le menu déroulant en liste déroulée au milieu du
formulaire, sans que rien ne rappelle le choix courant une fois la ligne masquée par le filtre.

**Ce qui a été fait.** Le sélecteur natif disparaît au profit d'un choix explicite :

| Avant | Après |
|---|---|
| `<select id="f-tiers">` reconstruit à chaque frappe | `<input type="hidden" id="f-tiers">` — seul porteur du choix, jamais reconstruit |
| Options détachées / réinsérées | `<ul id="ct-tiers-list">` d'items `<li>` figés, simplement masqués (`hidden`) par le filtre |
| `size` bricolé entre 1 et 6 | liste toujours visible, hauteur bornée à 210 px, défilement interne |
| Aucun rappel du tiers retenu | item marqué + ligne « Tiers retenu : X » avec une croix pour l'effacer |
| Souris seulement | ↑/↓ et Entrée depuis le champ de recherche |
| « Aucun résultat » indiscernable d'une liste vide | message dédié `#ct-tiers-aucun` |

Le contrat avec le reste de l'écran est inchangé : `val('f-tiers')` lit toujours le même `id`, la
soumission n'a pas bougé, et l'import d'un cocontractant connu (`cli::e-mail` →
`api.importer_tiers_client`) suit le même chemin — l'item change simplement de `data-value` et perd
son badge au retour du serveur.

**Deux défauts trouvés au passage et corrigés :**

1. Le garde-fou de soumission testait encore le préfixe **`dd::`**, hérité d'avant la Phase 16 (le
   tiers se cherchait alors parmi les comptes `DD Client`). Depuis, le préfixe est `cli::` : le
   garde-fou ne protégeait plus rien et laissait partir `cli::adresse@…` dans un champ `Link`, refusé
   par le serveur sans que l'écran sache dire pourquoi.
2. `.ct-combo-item` et `.ct-choix` sont en `display: flex` — un style d'auteur, qui l'emporte sur la
   règle `[hidden] { display: none }` de la feuille du navigateur. Masquer un item filtré n'aurait
   rien masqué du tout sans la règle explicite ajoutée à la feuille de la page.

**Vérifications passées** (page réelle rendue pour `juriste@gmail.com`, puis pilotée dans Chrome
headless) : clic direct sur un item ; clic après filtrage ; clic sur le badge interne d'un
cocontractant connu (délégation d'événement) ; import `cli::` et bascule de l'item en tiers
ordinaire ; navigation ↑/↓ + Entrée ; effacement ; filtre sans résultat ; création inline d'un tiers
(insertion triée, sélection, fermeture du sous-formulaire) ; charge utile de `creer_demande` portant
bien le tiers ; reprise `/contrat-nouveau?demande=DEM-2026-00011` (tiers `ange` pré-sélectionné et
rappelé). Côté serveur : `clients.fiche_client` et `api.importer_tiers_client` donnent le même
résultat pour `Administrator`, `juriste@`, `ddanalyste@` et `dri@` — aucune lecture de `User` /
`Has Role` n'est filtrée par les permissions.

### Suite — le sélecteur s'efface, les dates se bornent, la durée se déduit

> « quand je sélectionne un client la barre de recherche est toujours là… ce que je veux, quand je
> sélectionne, ça s'en va direct, et au lieu de mettre le résultat en bas, le mettre dans Tiers, où
> la barre de recherche apparaît » ; « la date de fin souhaitée doit être toujours supérieure à la
> date de début souhaitée… quel que soit celui qui est rentré avant l'autre » ; « la durée doit
> être calculée automatiquement à partir des dates entrées »

**Tiers : deux états qui s'excluent.** Le champ « Tiers » montre soit le sélecteur (recherche,
« + Nouveau tiers », liste), soit le tiers retenu — un encadré au style d'un champ rempli, avec une
croix pour changer d'avis. Choisir un item (clic, Entrée, import `cli::`, création inline) efface le
sélecteur ; la croix le fait revenir, recherche vidée et focalisée. Le rendu serveur pose déjà le bon
état en reprise (`{% if valeurs.tiers %}hidden{% endif %}` sur `#ct-tiers-picker`, l'inverse sur
`#ct-tiers-choix`) pour éviter un saut à l'affichage. Si le tiers d'une demande a disparu du
référentiel depuis le dépôt, la valeur brute reste lisible : `Tiers` est nommé par sa raison sociale.

**Dates : bornes croisées.** `f-fin.min` = début + 1 jour, `f-debut.max` = fin − 1 jour, recalculés
à chaque saisie de l'une ou l'autre — le sélecteur natif n'offre donc plus les jours interdits, dans
les deux sens. Comme le navigateur laisse *taper* une date hors bornes, l'incohérence est aussi
signalée (bordure rouge, message sous les deux dates) et bloque la soumission. « Postérieure » se lit
strictement : la fin ne peut pas tomber le jour du début.

**Durée : déduite dès que les deux dates sont là.** `duree_mois` se calcule au plus près (mois
entiers, plus un si le reliquat dépasse la moitié du mois entamé : 10/02 → 26/08 = 7, 10/02 → 10/08
= 6, 31/01 → 28/02 = 1). **Second ajustement demandé** (« grise le champ durée depuis le début et
enlève l'indication ») : le champ est grisé d'emblée (`readonly`, sorti de la tabulation), sans
mention explicative, et n'a plus qu'une source — les deux dates. Une seule date, aucune, ou des
dates incohérentes : il reste vide plutôt que d'afficher un chiffre orphelin. Conséquence assumée :
depuis ce formulaire, une demande sans date de fin n'a plus de durée, et le contrat qui en naît n'a
pas de date d'expiration calculée (`contract_lifecycle_engine` tombe sur `add_months(début, durée)`
seulement quand la durée existe — chemin inchangé, toujours servi par l'API et le Desk).

**Le serveur fait foi** — `ContractRequest._verrou_calendrier`, joué au `validate()` et, après
soumission, seulement si les dates ou la durée changent (même prudence que pour la qualification,
Phase 17) : fin ≤ début → `frappe.throw` « La date de fin souhaitée doit être postérieure à la date
de début souhaitée » ; deux dates → `duree_mois` recalculée, quelle que soit la valeur envoyée. Le
calcul (`duree_en_mois`, module `contract_request.py`) est le même que `dureeMois` dans le
template : `relativedelta` et le JS clampent le jour de la même façon (31 janvier + 1 mois = fin
février), vérifié sur douze paires de dates, dont bissextiles.

**Vérifications passées.** Chrome headless sur la page rendue : état initial ; clic → sélecteur
masqué, nom affiché ; croix → sélecteur revenu, recherche vidée et focalisée, liste entière ; filtre
+ ↑ + Entrée ; `min`/`max` posés et levés ; fin < début et fin = début refusés à l'écran et à la
soumission ; durée 7 / 6 / 1 / 12 ; durée vidée (et toujours grisée) quand une date s'efface ; charge utile complète ;
reprise `DEM-2026-00011` (tiers `ange` rappelé dès le rendu, durée 2 verrouillée, bornes posées) ;
création inline puis rappel. Serveur, en transaction annulée : `insert()` refuse fin < début et fin
= début, déduit 7 malgré `duree_mois=99` envoyé, conserve 18 quand une seule date est donnée ;
`api.creer_demande` en tant que `juriste@` refuse fin < début.

---

## Correctif — `/contrat` : « Composer le contrat » sait aussi retrancher

**Demande** : « dans Composer le contrat je ne peux qu'ajouter, mais je souhaite également
retrancher certaines clauses cochées ».

**Constat.** La liste s'appelait « Clauses à ajouter » et le disait honnêtement : une clause déjà
au contrat était cochée *et désactivée*, et `api.completer_contrat` ne faisait qu'ajouter — par
prudence, pour ne pas effacer une négociation engagée. La protection était au mauvais endroit :
elle interdisait tout retrait au lieu de protéger ce qui mérite de l'être.

**Fait.**
- La liste devient « Clauses du contrat » et vaut vue complète du corps : cocher ajoute, décocher
  retranche, ce qui est coché à l'enregistrement est ce qui reste (même logique que les
  signataires). Une clause présente est cochée et libre, étiquetée « Au contrat » ; une clause
  imposée par une règle est étiquetée « Imposée par une règle » (pré-cochée si elle manque, comme
  sur `/contrat-preparer`, où elle se décoche aussi) ; une clause **« Négociée »** reste cochée et
  verrouillée, « Texte négocié — conservée ».
- `api.completer_contrat` ne recopie plus les lignes lui-même : il passe la sélection à
  `composition_engine.composer` (`save=False`), seul à savoir ce qu'une recomposition préserve —
  texte figé, version et statut de négociation d'une clause conservée ; clauses « Négociée »
  abandonnées par la sélection gardées en fin de contrat. Au passage, une clause ajoutée depuis
  cet écran reçoit maintenant son `texte_final` (variables résolues), ce que l'ancien code
  oubliait. L'ordre des articles est celui du contrat pour ce qui reste, les nouveautés à la suite ;
  sans clé `clauses` dans l'appel, le corps n'est pas touché.
- `www/contrat.py` : le catalogue affiche toute clause présente sur le contrat même hors statut
  « Validée » — une ligne absente de la liste serait sinon retirée sans avoir été décochée.

**Deuxième erreur remontée, aussitôt après** : « Not allowed to change Clauses after submission
from 16 to 15 ». Ce n'est pas le retrait qui fautait, c'est le **gel de Frappe** : le contrat était
soumis (docstatus 1, « En attente de signature »), et les champs que « Composer le contrat »
modifie — `clauses`, `signataires`, `date_signature`, `date_prise_effet`, `date_expiration`,
`montant_engage`, `modele_source`, ainsi que tous les champs de `Contract Clause Instance` et
`Contract Signataire` — n'avaient jamais été passés `allow_on_submit`. La dérogation de la Phase 17
(modification hors gel par le CM / le MJ) avait été vérifiée au niveau de `_assert_completion`,
jamais jusqu'à la sauvegarde : elle ne pouvait pas fonctionner. Ces champs sont désormais
`allow_on_submit` ; la protection n'en est pas affaiblie, elle est là où elle a toujours dû être —
`api.contrat_modifiable` (rôle × statut) et la trace au dossier —, le drapeau Frappe ne faisait que
la doubler aveuglément. DocTypes rechargés sur le site (`bench reload-doc`).

**Vérifié** (script serveur sur CTR-2026-00005, rollback) : catalogue complet ; clause marquée
« Négociée » verrouillée ; retrait d'une clause + ajout d'une autre, ordre conservé, texte/statut de
négociation des clauses gardées intacts, `texte_final` de la nouvelle rempli ; clause négociée
décochée quand même conservée ; appel sans `clauses` → corps intact. Headless Chrome : après
décochage de GEN-DUREE, la charge utile envoyée contient les 13 autres clauses. Sur CTR-2026-00011
(soumis, « En attente de signature ») : retrait d'une clause + montant par un contract manager
accepté, `Comment` « hors de la fenêtre de rédaction » déposé ; même appel par un juriste senior pur
refusé (« Contrat figé »).

## Correctif — expiration automatique, plus de bouton « Constater l'expiration »

**Demande.** Retirer le bouton « Constater l'expiration » ; quand le contrat arrive à sa date de fin
et que personne ne le reconduit, le passer en « Expiré » automatiquement.

**Fait.**
- `fixtures/workflow.json` : les deux transitions « Constater l'expiration » (depuis « En cours
  d'exécution » et « En renouvellement ») sont supprimées ; l'action est retirée de
  `workflow_action_master.json` et de la liste des fixtures dans `hooks.py`. Plus aucune transition
  ne mène à « Expiré » : le bouton disparaît du portail (`api.transitions_disponibles`) comme du
  Desk. « Expiré » → « Archiver » (System Manager) est conservé.
- `contract_lifecycle_engine.expirer_contrats_echus()` (nouveau, `scheduler_events["daily"]`) :
  tout contrat « En cours d'exécution » ou « En renouvellement » dont `date_expiration < aujourd'hui`
  passe en « Expiré ». Le dernier jour du contrat compte : expiration le lendemain. « Signé » et
  « Suspendu » ne sont pas touchés (ce sont les deux états d'où l'ancien bouton partait).
- Le changement d'état s'écrit en base (`frappe.db.set_value`) et non par `doc.save()` :
  `validate_workflow` rejette tout changement d'état sans transition, et il n'y en a plus vers
  « Expiré » par construction. Ce que `save()` aurait produit est rejoué à la main : un
  `Comment` Info « Contrat expiré automatiquement : date d'expiration (…) dépassée sans
  reconduction » dans le fil du document, et l'envoi explicite de la Notification fixture
  « CT - Contrat expiré » (Value Change, qui ne se déclenche d'elle-même que sur un save) aux
  Contract Managers.
- Site : `fixtures/workflow.json` réimporté seul (`import_doc`) — 17 transitions, aucune vers
  « Expiré » ; Workflow Action Master « Constater l'expiration » supprimé (aucun autre workflow ne
  l'utilisait) ; `sync_jobs()` a enregistré le Scheduled Job Type quotidien.

**Vérifié** (script, rollback) : CM sur un contrat en exécution → seule action « Mettre en
renouvellement » ; date d'expiration = J ou J+1 → rien ; = J−1 → « Expiré », commentaire de trace,
2 Notification Log « contrat expiré » (un par CM), second passage sans effet ; contrat expiré → CM
aucune action, Administrator « Archiver » ; « En renouvellement » échu → expiré, « Signé » /
« Suspendu » échus → intacts ; `/contrat` rend « Expiré » sans bouton.

**Points d'attention.**
- Le scheduler est **désactivé** sur le site `compliance` (`bench --site compliance scheduler
  status`) : la tâche ne tournera qu'après `bench --site compliance enable-scheduler`. La tâche
  quotidienne des échéances (Phase 6) est dans le même cas.
- « Reconduire » (En renouvellement → En cours d'exécution) ne touche pas `date_expiration`. Si le
  Contract Manager ne saisit pas la nouvelle date de fin (bloc « Informations » de `/contrat`), le
  contrat reconduit sera expiré la nuit suivante.
- `sync_fixtures("contract_te")` complet échoue sur le site : le Custom Field `DD Request-…` fait
  remonter « Fieldname workflow_state appears multiple times » (état du site, antérieur à ce
  correctif) ; d'où l'import du seul `workflow.json`.

## Correctif — `/contrats-incidents` : « L'incident n'a pas pu être déclaré »

**Constat.** `api.declarer_incident` appelait `_assert_createur()`, helper renommé à la Phase 17
(`_assert_demandeur` / `_assert_signaleur`) sans que cet appel soit suivi → `NameError` côté
serveur, rendu par la page sous son message par défaut (pas de `_server_messages`).

**Fait.** L'appel devient `_assert_signaleur()` : tous les rôles CT peuvent déclarer un incident,
conformément à la docstring et à `peut_declarer_incident`. Aucune autre référence à
`_assert_createur` / `_ROLES_CREATION` ; `pyflakes` ne signale plus de nom indéfini dans
`api.py`, `www/*.py` ni les moteurs.

**Vérifié** (script, rollback) : `juriste@gmail.com` → `{'name': 'INC-…'}` ; Guest → PermissionError
« Vous n'êtes pas autorisé à effectuer ce signalement. »

## Correctif — `/contrat` : plus de bandeau jaune « Ce contrat a quitté la rédaction »

À la demande de l'utilisateur, le bandeau `ct-hors-gel` de la carte « Composer le contrat » est
retiré (`www/contrat.html`, classe CSS supprimée). Hors rédaction, la carte s'affiche sans note ;
en rédaction, la note « Modifiable jusqu'à la transmission pour validation… » reste. Le mécanisme
(Phase 17) est inchangé : `api.contrat_modifiable` + trace `Comment` à chaque modification hors gel.
Vérifié par rendu : CTR-2026-00011 (En cours d'exécution) sans bandeau ni note, CTR-2026-00005
(En instruction) avec la note.

## Évolution — `/contrats-bibliotheque` : le modèle se rédige avec ses clauses manquantes et ses obligations

Demande : « quand je clique sur Créer un modèle de contrat, je veux pouvoir en plus, dans Clauses à inclure, créer mes clauses ainsi que des obligations ».

### Ce qui a changé

- **Clause manquante rédigée sans quitter le formulaire.** Dans « Clauses à inclure », un sous-volet « Rédiger une clause manquante et l'inclure » (`tc-*`) appelle `contract_te.api.creer_clause` (même règles qu'au corpus : Brouillon, à faire viser par un juriste senior) puis insère la ligne **en tête de la liste, déjà cochée**, sans rechargement. La clause est aussitôt proposée comme clause d'origine des obligations.
- **Obligations du modèle.** Nouveau bloc « Obligations du modèle » (`to-*`) : libellé, partie, clause d'origine (parmi les clauses cochées), fréquence, criticité, délai en jours après la prise d'effet (30 par défaut), preuves attendues. Liste côté client, retrait possible, envoyée avec `creer_trame` sous la clé `obligations`.
- **Nouveau DocType enfant `Contract Template Obligation`** (table `obligations` de `Contract Template`, section « Obligations du modèle », visible aussi au Desk). Champs : `libelle`, `partie`, `clause_source`, `frequence`, `criticite`, `delai_jours`, `preuves_attendues`, `consequences_non_respect`.
- **`api.creer_trame`** valide chaque obligation (`_obligations_trame`) : libellé obligatoire, partie/fréquence/criticité dans les listes `*_OBLIGATION`, clause d'origine obligatoirement parmi les clauses du modèle, délai non négatif.
- **Génération à l'activation.** `contract.generer_obligations_modele(contrat)` crée une `Contract Obligation` (« À faire ») par ligne du modèle `modele_source`, datée *prise d'effet (ou signature, ou aujourd'hui) + délai*. Appelée depuis `on_update_after_submit` quand le statut devient « En cours d'exécution » (`_maybe_generer_obligations_modele`). Idempotente par libellé — relancer l'activation ne duplique rien. Erreur consignée par `frappe.log_error`, jamais bloquante pour la transition.
- La carte de chaque modèle affiche la pastille « N obligation(s) » et la liste « Obligations créées à l'activation » dans son sommaire.

### Vérifications

- Serveur (`t_tpl_oblig.py`, rollback) : clause inline via `creer_clause` ; `creer_trame` avec 2 obligations dont une adossée à la clause inline ; 3 refus (libellé vide, criticité inconnue, clause hors modèle) ; génération sur un contrat « Signé » avec prise d'effet 2026-10-01 → échéances 2026-10-16 (J+15) et 2026-12-30 (J+90) ; idempotence ; transition réelle « Activer le contrat » par `api.avancer_contrat` (dri@gmail.com) → obligations créées par le hook.
- Navigateur (Chrome headless piloté en CDP, `cdp.py`) : cocher une clause, rédiger « NOUV-CLAUSE » → en tête et cochée, proposée dans `to-clause` ; 2 obligations ajoutées, 1 retirée ; envoi `creer_trame` avec `clauses=[NOUV-CLAUSE, …]` et `obligations=[{libelle, partie, clause_source: NOUV-CLAUSE, frequence, criticite: Élevée, delai_jours: 15, …}]` ; message « Modèle créé ».
- Site : DocTypes rechargés (`reload-doc`), cache vidé. Rien n'est commité.

### Points d'attention

- `--virtual-time-budget` et `--timeout` de Chrome headless ne conviennent pas à cette page (l'un pend, l'autre vide le DOM avant les timers) : passer par CDP (`websockets` est dans l'env).
- Les obligations d'un modèle ne sont générées que pour les contrats **composés depuis ce modèle** (`modele_source` renseigné) et uniquement au passage en exécution ; les contrats déjà en exécution ne sont pas rattrapés.

## Évolution — retour au cocontractant de l'exemplaire signé des deux parties

Demande : « lorsque le client nous renvoie le contrat signé, nous aussi on doit lui renvoyer le contrat signé (ainsi il y aura les deux signatures chez lui et chez nous) ».

### Ce qui a changé

- **Trois champs sur `Contract`** (section Document contractuel, `allow_on_submit`) : `document_contresigne` (Attach « Contrat signé des deux parties (retour au cocontractant) »), `date_contresignature`, `contresigne_par`.
- **`signature_engine`** : `ETATS_CONTRESIGNATURE = (En attente de signature, Signé, En cours d'exécution)` ; `peut_contresigner(contrat)` (exemplaire du cocontractant reçu **et** état vivant) ; `deposer_document_contresigne(contrat, nom_fichier, contenu)` — mêmes contrôles que le dépôt client (extension, 10 Mo, refus du PDF transmis non signé), plus refus du fichier **identique à celui déposé par le cocontractant** (empreinte SHA-256 du File attaché, `_empreinte_fichier`) ; File privé attaché au contrat ; Comment « Exemplaire signé des deux parties retourné au cocontractant ». Les contrôles communs sont factorisés (`_verifier_fichier`, `_attacher`) — `deposer_document_signe` les utilise aussi, comportement inchangé.
- **`api.deposer_contrat_contresigne`** : rôles internes du document uniquement (`_contrat_pour_document`) — le cocontractant ne peut pas contresigner.
- **`/contrat`** : 4ᵉ bloc « Retour signé des deux parties » (état : à faire / retourné le … par …), bandeau d'alerte quand l'exemplaire du client est reçu mais pas encore retourné, bouton « Retourner l'exemplaire signé des deux parties » (sélecteur de fichier → envoi base64, rechargement) ; « Remplacer l'exemplaire retourné » ensuite. La notification au Contract Manager au dépôt client dit désormais de contresigner et retourner.
- **Espace client** : `/signature-contrat` — bandeau « Le contrat signé par les deux parties vous a été retourné… » et carte « Votre contrat signé des deux parties » avec téléchargement, en tête de colonne ; `/signature-accueil` — pastille « Contrat signé des deux parties disponible » + bouton « Télécharger » (à signer comme dans l'historique).
- Toujours **aucun e-mail** au cocontractant (décision P15) : mise à disposition dans son espace.

### Vérifications (`t_contresign.py`, rollback)

Pas de retour possible avant réception (refus explicite) ; dépôt client ; client refusé sur le retour ; CM : refus du fichier identique au dépôt client, refus `.exe`, retour accepté → champs + File privé + Comment ; `/contrat` (CM), `/signature-contrat` et `/signature-accueil` (client) rendent les nouveaux blocs ; le client lit le File privé ; retour encore possible en « Signé », plus en « Archivé ». DocType rechargé, cache vidé, rien de commité.

### Points d'attention

- Le retour n'est **pas bloquant** pour « Marquer comme signé » ni « Activer le contrat » : c'est un rappel visible (bloc + bandeau + notification). Le rendre obligatoire = un contrôle dans `Contract.validate` sur le passage en « Signé ».
- Frappe refuse tout PDF illisible par pypdf (contrôle anti-JavaScript) : les tests utilisent des PNG.
- CTR-2026-00006 (Signé, exemplaire client reçu en août) affiche désormais « À faire : contresignez… ».

## Évolution — le demandeur métier ne voit plus que ses demandes (2026-09-23)

Demande : « un ct demandeur n'a pas accès aux onglets incidents, obligations et bibliothèque ; les
infos de son tableau de bord sont restreintes… mais s'il est combiné à un autre profil, là il voit ce
que ça montrait avant » ; « un ct demandeur ne doit pas voir dans son tableau de bord une information
qui ne lui est pas relatée, ne doit voir que ses demandes et même dans l'onglet demandes ».

### Ce qui a changé

- **`portal_common`** : `ROLE_DEMANDEUR`, `ROLES_VUE_ETENDUE`, `est_demandeur_seul()` (rôle demandeur **et aucun** autre rôle du portail) et `filtre_mes_demandes()` (`or_filters` sur `demandeur`/`owner`, `[]` pour les autres profils). `_NAV_PAR_ROLE["CT Demandeur Métier"]` tombe à `{contrats, contrats-demandes, contrat-nouveau}` — `roles_pour_page()` en dérivant le contrôle d'accès, `/contrats-obligations`, `/contrats-incidents`, `/contrats-bibliotheque` et `/contrats-liste` redirigent aussi en URL directe.
- **La restriction porte sur l'isolement du rôle, pas sur le rôle** : `nav_pour_roles()` fait déjà l'union des rôles, un demandeur qui est aussi juriste (ou CM, analyste, superviseur DD) retrouve tout sans règle supplémentaire.
- **`/contrats`** : branche `_tableau_demandeur()` — 4 KPI (Mes demandes · En cours d'instruction · Demandes acceptées · Demandes rejetées) + ses 6 demandes en cours. Les chiffres du portefeuille ne sont pas masqués, ils ne sont **pas calculés**. Gabarit : `vue_transverse` gouverne la carte « risque » et « Contrats récents » ; `ct-row-solo` rend la rangée pleine largeur quand il n'y reste qu'une carte.
- **`/contrats-demandes`** : `or_filters=filtre_mes_demandes()`, titre « Mes demandes », décompte de file à 0 (c'est une charge de travail, pas la sienne), et la requête des contrats liés se limite à ses demandes.
- **`/demande?name=`** : une fiche qui n'est ni `demandeur` ni `owner` **redirige** vers `/contrats-demandes` — pas de message d'erreur, qui confirmerait l'existence du dossier.

### Vérifications (`t_roles.py` 29/29, `t_perim.py` 14/14, rollback)

Détection du demandeur pur et du profil cumulé ; 3 onglets contre l'union complète ; les 4 routes refusées en URL directe ; rendu des tableaux de bord (absence/présence de « risque », « Contrats récents », « Incidents ouverts ») ; deux demandeurs distincts → A voit la sienne et pas celle de B, le juriste voit les deux ; fiche étrangère refusée, fiche propre accessible.

### Points d'attention

- Le demandeur est souvent `responsable` d'une obligation : sans l'onglet, il ne la lit plus dans le portail (la notification part toujours). Rouvrir l'onglet filtré sur `responsable = user` reste possible.
- `permissions.contract_request_query` / `contract_query` restreignaient déjà le Desk et les listes ; le correctif comble le portail, qui interrogeait en `ignore_permissions=True`.

## Évolution — « Tiers nouveau » devient un constat (2026-09-23)

Demande : « tiers nouveau doit être coché automatiquement si un client vient d'être créé et qu'il n'a jamais eu de contrat (je préfère que ça soit caché puis que ça apparaisse) ».

### Ce qui a changé

- **`api.historique_tiers(tiers, sauf_demande=None)`** → `{tiers, contrats, nouveau}` : compte les `Contract` du tiers. Le critère est le **contrat**, pas la demande. `sauf_demande` écarte le contrat né de la demande en cours de reprise (sans quoi elle se rendrait « ancienne » toute seule) ; filtrage en Python, un `contract_request != X` écartant aussi les contrats sans demande d'origine (`NULL` en SQL).
- **`api._tiers_nouveau()`** appliqué dans `creer_demande` **et** `modifier_demande` : la valeur enregistrée est celle du constat, quoi qu'envoie le navigateur. `tiers_nouveau` sort de `_CHAMPS_CASES_DEMANDE`. Sans tiers désigné, la déclaration du formulaire subsiste — il n'y a rien à constater, et la case n'est pas affichée.
- **`api.statut_tiers(data)`** (whitelisted, réservé à qui peut déposer ou reprendre une demande).
- **`/contrat-nouveau`** : la case n'existe plus au chargement ; elle apparaît au choix du tiers, `disabled`, cochée avec « Aucun contrat n'a encore été établi avec ce tiers… » ou décochée avec « N contrats ont déjà été établis… ». Retirer le tiers la refait disparaître. Un cocontractant `cli::…` pas encore matérialisé ne déclenche pas l'interrogation ; `choisirTiers()` la relance après `importer_tiers_client`. Garde anti-réponse-périmée (le choix peut changer pendant l'aller-retour) et mémo `tiersInterroge` (`marquerTiers()` est appelée à chaque rendu du sélecteur).

### Vérifications (`t_perim.py` + scénario navigateur CDP, rollback)

Serveur : tiers sans contrat → `nouveau` ; tiers avec contrats → non ; `sauf_demande` retranche bien 1 ; une demande déclarant « décoché » sur un tiers neuf est enregistrée à 1, et l'inverse à 0 ; `statut_tiers` refusé à `CT Analyste`. Navigateur : caché au chargement → visible/coché sur tiers neuf (1 appel, payload correct) → caché après retrait → visible/décoché « 3 contrats… » ; la valeur soumise suit la case.

### Points d'attention

- La case est un **affichage** : `disabled`. Si le métier veut pouvoir forcer la valeur, il faut rouvrir la saisie *et* retirer le recalcul serveur — pas l'un sans l'autre.
- Un tiers « nouveau » le reste tant qu'aucun `Contract` n'existe : une demande soumise ou rejetée ne compte pas, c'est voulu.

## Évolution — le brouillon n'appartient qu'à son auteur (2026-09-23)

Demande : « le ct juriste et tout autre profil en dehors du ct demandeur ne doivent pas voir de demande en étape brouillon tant que ce n'est pas eux qui l'ont créée ».

### Ce qui a changé

- **`permissions.demande_visible(demande, user)` / `filtrer_demandes()` / `_clause_brouillon()`** : une demande en `Brouillon` n'est lisible que par son `demandeur` ou son `owner`. La règle ne porte sur **aucun rôle** — elle porte sur la paternité, donc elle vaut aussi pour les profils qui n'existent pas encore. `brouillons_cloisonnes()` n'excepte que l'administration technique.
- **`permissions.contract_request_query`** : la clause est ajoutée aux **trois** branches, y compris celle du portefeuille (`_ROLES_PORTEFEUILLE`), qui retournait `""`. La branche du demandeur métier ne la reçoit pas : elle est déjà plus étroite.
- **`/contrats-demandes` et `/contrats`** interrogent en `ignore_permissions` (file de travail, pas liste Frappe) : ils appliquent `filtrer_demandes()` eux-mêmes. `contrats_demandes.py` et `contrats.py` remontent désormais `demandeur` et `owner` dans leurs `fields` — sans eux le filtre aurait caché au demandeur son propre brouillon.
- **`/demande?name=` et `/contrat-nouveau?demande=`** : redirection silencieuse sur un brouillon d'autrui, comme pour le cloisonnement du demandeur — un « accès refusé » sur `DEM-2026-00042` confirmerait que le dossier existe.
- **`Informations complémentaires demandées`** entre dans `_ETATS` de la file et reçoit son badge (`ct-e-infos`).

### Vérifications (`t_infos.py`, 22/22, rollback)

Juriste : brouillon d'autrui absent de `frappe.get_list`, absent de la file du portail, `/demande` redirige ; la demande soumise reste visible. Auteur : son brouillon reste dans sa liste et dans la file. Admin : voit tout. `t_perim.py` (16/16) a été mis à jour — il affirmait l'inverse (« le juriste voit tout ») ; il vérifie maintenant les deux temps, avant et après soumission.

### Points d'attention

- `coalesce(workflow_state, '')` est indispensable dans la clause SQL : `workflow_state != 'Brouillon'` est **faux** sur `NULL`, et un document sans état doit valoir « brouillon ».
- `frappe.get_all` ignore les permissions par construction : seul `frappe.get_list` passe par `contract_request_query`. Tout nouvel écran qui liste des demandes en `get_all` doit appeler `filtrer_demandes()`.

## Évolution — renvoyer la demande au métier pour complément (2026-09-23)

Demande : « je ne vois pas la partie renvoi d'information complémentaire quand je me suis connecté avec le profil juriste (dri2@gmail.com), je vois juste prendre en charge ».

### Ce qui a changé

- **`Contract Request Workflow`** (fixtures) : état `Informations complémentaires demandées` (doc_status 1, style Warning) + 5 transitions — le renvoi par `CT Juriste Senior`, la resoumission par le demandeur sur **sa** demande (`doc.owner == frappe.session.user`) et par `System Manager`, et la prise en charge / le rejet depuis ce même état, pour qu'un dossier n'attende pas indéfiniment un demandeur qui ne répond plus. L'action réutilise le `Workflow Action Master` du contrat : même geste, même libellé.
- **`api.avancer_demande`** accepte `motif`, **obligatoire** pour cette action, consigné en `Comment` préfixé **après** la transition (un motif écrit avant laisserait la trace d'un renvoi refusé). `api.dernier_motif_infos()` le relit.
- **`api.peut_repondre_infos(cr)`** + **`peut_modifier_demande(user=None, cr=None)`** : le gel de la fiche s'entrouvre pour le seul demandeur et seulement pendant le renvoi. `modifier_demande` charge la demande **avant** de juger du droit. `www/contrat_nouveau.py` élargit `allowed_roles` au vu du document.
- **`/demande`** : bandeau d'attente + motif daté et signé, stepper maintenu sur « Soumise au Juridique » (parenthèse, pas recul — même parti pris que `contrat.py`), et saisie du motif en deux temps (le bouton ouvre la zone, un second clic envoie).
- Notification `CT - Demande — informations complémentaires` vers le `demandeur`.

### Vérifications (`t_infos.py`, 22/22, rollback)

Le juriste voit les trois actions ; sans motif l'appel est refusé ; après renvoi l'état et le motif sont bons ; le demandeur peut modifier sa demande et la resoumettre, voit le motif sur la fiche et ouvre le formulaire de reprise ; le juriste, lui, ne gagne pas le droit de modifier la fiche ; la prise en charge reste possible depuis l'état de complément.

### Points d'attention

- `bench execute frappe.utils.fixtures.sync_fixtures` échoue sur ce site (`DD Request: Fieldname workflow_state appears multiple times`, antérieur et sans rapport) : le `Workflow` a été resynchronisé par script ciblé (`scratchpad/sync_wf.py`). À rejouer de la même façon sur un autre site tant que ce défaut DD n'est pas corrigé.
- La brèche du gel est jugée **sur le document**, jamais sur le rôle : un demandeur qui n'est pas l'auteur, ou dont la demande est repartie au juridique, n'écrit rien.

## Notes techniques transverses

- **Frappe-natif d'abord** : workflows natifs, fixtures, hooks, print/website — jamais réinventer un mécanisme du framework.
- **Tout texte visible utilisateur est en français.**
- **`due_diligence` en LECTURE SEULE** : import unique via `integrations/due_diligence.py` ; extensions via Custom Field fixtures.
- **Les deux apps sont dissociables** : tout appel à `due_diligence` passe par `is_available()` et
  se replie silencieusement (liste vide / `None`). Aucun workflow, écran ou règle de `contract_te`
  ne dépend d'un dossier de conformité — la due diligence n'est qu'un **éclairage**.
- **Jamais d'`eval()`** sur les conditions Contract Rule (dispatch explicite dans `rule_engine.py`).
- **Vérification d'une page portail** : `frappe.website.serve.get_response_content(<route>)` renvoie
  un 404 en console même pour une route qui marche (le harnais n'a ni requête ni session). La méthode
  qui fonctionne : créer une session réelle (`frappe.utils.set_request(...)` **puis**
  `frappe.sessions.Session(...)`, sinon `RuntimeError: object is not bound`), committer, puis
  `curl -H "Host: compliance" -b "sid=…" http://localhost:8000/<route>`.
- **Script en console** : `echo "exec(open('/chemin/script.py').read())" | bench --site … console` —
  un script piqué ligne à ligne dans le REPL perd son indentation et ses imports de module ne sont
  pas visibles dans les fonctions. Une seule instruction `exec` évite les deux pièges.
- Le repo `apps/contract_te` a son propre git. Phases 1-9 commitées en `dc8f9a2` ; les phases 10 à 17, ainsi que les correctifs/évolutions listés ci-dessus (au 2026-09-23), restent **non commitées** tant que non demandé.
- **Hooks qui n'existent pas côté serveur** : `before_workflow_action` (navigateur uniquement) et l'évaluation de `mandatory_depends_on` (navigateur uniquement). Toute règle métier doit vivre dans le cycle de sauvegarde.
- **Un workflow actif contraint jusqu'aux insertions** : sur une création, `validate_workflow` compare l'état cible au **premier état** du workflow, pas à rien. Un patch qui crée des documents dans des états d'un *nouveau* modèle doit donc retirer l'ancien workflow d'abord — et le réinstaller lui-même (`import_doc` sur les fixtures) plutôt que d'attendre `sync_fixtures`, qui ne s'exécute qu'après tous les patches.
- **`validate()` n'est pas rejoué après `docstatus = 1`** : ce qui doit s'appliquer aux transitions post-soumission va dans `before_update_after_submit()`. Corollaire : n'y mettre que ce qui ne gèlera pas les documents existants.
- **`Notification` : `condition` n'est lue que si `condition_type` vaut `Python`.** Le champ a été
  ajouté par Frappe après coup et n'a pas de valeur par défaut à l'import de fixtures : une
  notification sans `condition_type` se déclenche à **chaque** changement de valeur, condition
  ignorée. Toute fixture `Notification` doit porter `condition_type` explicitement.
- **Le bac à sable Jinja n'expose pas tout `frappe.utils`.** Dans un template website,
  `frappe.utils` est réduit à `SAFE_DATA_UTILS` : `formatdate` et `format_datetime` sont là,
  `get_fullname` **non** (il n'existe qu'en `frappe.get_fullname`, au premier niveau). Un appel à un
  attribut absent ne lève pas `AttributeError` mais rend `None`, puis `TypeError: 'NoneType' object
  is not callable` — d'où des 500 qui pointent une ligne de template parfaitement lisible. Règle :
  résoudre dans le contrôleur `.py`, ne passer que des chaînes au template.
- **`Workflow.save()` revalide TOUS les liens de ses tables enfants.** Sur un site où un
  `Workflow Action Master` manque (synchronisation de fixtures interrompue), toucher un workflow par
  l'ORM lève `LinkValidationError` sur des lignes qu'on ne modifie pas. Un patch qui retire un état
  ou une transition doit opérer en base (`frappe.db.delete`, `frappe.db.set_value`).
- **Un fixture allégé ne supprime rien.** Retirer un enregistrement du JSON le laisse en base :
  chaque suppression fonctionnelle exige son patch de nettoyage.
- **`frappe.set_user()` réinitialise `frappe.local.form_dict`.** Pour tester le rendu d'une page
  portail en script : construire la requête (`EnvironBuilder`), puis `set_user()`, **puis seulement**
  affecter `frappe.local.form_dict`, sinon la page ne voit aucun paramètre et redirige.
- **`bench console` découpe un `def` collé sur plusieurs lignes** (une ligne vide ferme le bloc).
  Pour un script d'essai : `cd sites && ../env/bin/python script.py` avec
  `frappe.init(site=…, sites_path=".")` puis `frappe.connect()`.
- **Ne jamais reconstruire un `<select>` sous la souris.** Vider puis réinsérer ses `<option>` à
  chaque frappe d'un champ de recherche annule le clic en cours : le *mousedown* porte sur un nœud
  qui n'est plus dans le document au relâchement, aucun `change` n'est émis, et l'écran paraît
  simplement refuser la sélection. Un choix filtrable se fait avec une liste d'éléments qu'on masque
  et démasque, et un champ caché pour porter la valeur.
- **`[hidden]` perd contre n'importe quel `display` d'auteur.** `[hidden] { display: none }` vient de
  la feuille du navigateur ; une règle d'auteur, fût-elle de spécificité égale, l'emporte toujours.
  Toute classe qui pose un `display` (`flex`, `grid`, `inline-block`…) doit poser sa propre règle
  `…[hidden] { display: none; }`, sinon masquer un élément n'a aucun effet.
- **Vérifier un écran sans démarrer le bench** : rendre la page en script
  (`frappe.website.serve.get_response`), l'écrire sur disque, y injecter un script de scénario qui
  écrit son résultat dans `document.title`, puis
  `google-chrome --headless --dump-dom "file://…"`. Les appels réseau se remplacent par un
  `window.fetch` de substitution. C'est ce qui a permis de valider le sélecteur de tiers sans serveur.
- **`--virtual-time-budget` et `--timeout` de Chrome headless ne sont pas fiables sur une page
  chargée** : l'un peut rester bloqué indéfiniment, l'autre vider le DOM avant que les `setTimeout`
  du scénario n'aient joué. Piloter Chrome par le **protocole CDP** (`websockets`, présent dans
  l'env) — lancer `--remote-debugging-port`, `Page.navigate`, puis relire `document.title` par
  `Runtime.evaluate` en boucle jusqu'à ce qu'il change — est le seul mode qui a marché pour valider le
  scénario de la bibliothèque (script `cdp.py` du scratchpad). Ne jamais `pkill -f "headless=new"` :
  ça tue aussi la commande bash en cours, pas seulement Chrome.
