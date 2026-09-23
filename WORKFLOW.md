# Contract Te — Workflow & Rôles

**Projet :** Application Frappe `contract_te` (Contract Lifecycle Management) — Cabinet AMOAMAN & ASSOCIÉS
**Dernière mise à jour :** 2026-09-23 (correctifs post-Phase 17 : expiration automatique, obligations
du modèle, retour contresigné, **cloisonnement du demandeur métier**, **« tiers nouveau » constaté**,
**brouillons privés**, **renvoi de la demande pour complément** — non commités)

> Ce document décrit l'état **actuel** du code. La refonte décidée avec le métier — la demande
> s'arrête à sa prise en charge par le juridique, tout le reste du cycle passe sur le `Contract` —
> est spécifiée dans [`docs/04-PLAN-REFONTE.md`](docs/04-PLAN-REFONTE.md) et **livrée en Phase 12** :
> tout ce qui suit décrit le modèle d'après bascule.

---

## Rôles du système

### Rôles applicatifs `contract_te`
| Rôle Frappe | Qui | Accès desk |
|---|---|---|
| `CT Demandeur Métier` | Direction/service métier qui initie la demande | Oui |
| `CT Juriste Senior` | Juriste qui instruit et rédige | Oui |
| `CT Manager Juridique` | Responsable juridique (validation hiérarchique) | Oui |
| `CT Contract Manager` | Gestionnaire du cycle de vie (signature, exécution) | Oui |
| `CT Analyste` | Analyste contractuel — **lecture transverse seule** | Oui |
| `CT Client` | Le **cocontractant** : lit et signe le contrat qui lui est transmis | Non |

> `CT Analyste` (Phase 10) n'est **pas** `DD Analyste` : l'analyste des due diligences et l'analyste
> contractuel sont deux personnes. Le précédent existait déjà — `DD Juridique` n'a jamais été
> réutilisé, on a créé `CT Juriste Senior`. `CT Analyste` voit tout le portefeuille
> (`permissions._ROLES_PORTEFEUILLE`) mais n'écrit rien : DocPerm `read/report/export/print` seuls,
> hors de `CT_ROLES` (donc ni création de demande, ni désignation comme responsable d'obligation),
> et absent de tout `Workflow Transition.allowed` — aucun bouton d'action ne s'affiche pour lui.

### Qui peut quoi (Phase 17)

| Geste | Rôles | Où c'est refermé |
|---|---|---|
| Déposer une demande contractuelle | `CT Demandeur Métier` seul | `api.ROLES_DEMANDE` + DocPerm `create` + `Workflow Transition` + nav + page |
| Déclarer un incident, créer un tiers, être responsable d'obligation | tous les `CT_ROLES` | `api._ROLES_SIGNALEMENT` |
| Reprendre la demande après soumission (sauf `categorie_contrat` et `demandeur`) | `CT Contract Manager`, `CT Manager Juridique` | `api.ROLES_MODIFICATION_ETENDUE` → `api.modifier_demande` |
| Composer / modifier le contrat en rédaction | tous les rédacteurs | `api.peut_completer_contrat` |
| Modifier le contrat **hors gel** (En validation → En renouvellement) | `CT Contract Manager`, `CT Manager Juridique` | `api.contrat_modifiable` — trace un `Comment` daté |
| Modifier un contrat clos (`Résilié`, `Expiré`, `Archivé`, `Rejeté`) | **personne** | `api._STATUTS_CLOS` |
| Déposer une remarque sur le contrat transmis | le cocontractant (`CT Client`) sur **son** contrat | `api.deposer_remarque` + `signature_engine.contrats_du_client` |
| Donner suite à une remarque | `CT Contract Manager`, `CT Manager Juridique`, `CT Juriste Senior` | `api._ROLES_REPONSE_REMARQUE` |
| Enrichir la bibliothèque (clause, trame, variable, **import PDF/Word**, obligations du modèle) | juristes + contract manager | `api._ROLES_BIBLIOTHEQUE` |
| Agir sur le document contractuel (régénérer le PDF, rouvrir l'accès client, **retourner l'exemplaire contresigné**) | `CT Contract Manager`, `CT Juriste Senior`, `CT Manager Juridique` | `api._ROLES_DOCUMENT` / `api.peut_agir_sur_document` |
| Voir le **portefeuille** (tous les contrats, toutes les demandes, le suivi d'exécution) | tous SAUF le demandeur métier « pur » | `permissions._ROLES_PORTEFEUILLE` + `portal_common._NAV_PAR_ROLE` + `portal_common.est_demandeur_seul` |
| Lire une demande **en brouillon** | son auteur seul (+ l'administration technique) | `permissions.demande_visible` / `_clause_brouillon` (correctif 2026-09-23) |
| **Renvoyer** une demande soumise au métier pour complément | `CT Juriste Senior` | `Workflow Transition` + `api.ACTION_DEMANDE_INFOS` (correctif 2026-09-23) |
| Compléter sa demande **après** soumission | le demandeur, et seulement pendant le renvoi | `api.peut_repondre_infos` → `api.peut_modifier_demande(cr=…)` |

### Rôles `due_diligence` **réutilisés** (jamais recréés)
Le circuit de validation dynamique s'appuie sur des rôles DD existants — cf. [`due_diligence/WORKFLOW.md`](../due_diligence/WORKFLOW.md).

| Rôle | Rôle dans le circuit contractuel |
|---|---|
| `DD Manager Compliance` | Validation Compliance |
| `DD Financier` | Validation financière |
| `DD RSSI` | Revue cybersécurité (si données/SI) |
| `DD DPO` | Validation imposée par règle (ex. SaaS + transferts) |
| `DD DG` | Validation Direction Générale (criticité Critique) ; autorisation des dérogations |
| `System Manager` | Administration (archivage, accès complet) |

---

## Deux workflows natifs

`contract_te` distingue **l'expression du besoin** (la demande, qui s'arrête à sa prise en charge)
du **dossier contractuel** (le contrat, qui porte tout le reste : instruction, rédaction,
validation, signature, exécution).

| Workflow | DocType | Champ d'état | Portée |
|---|---|---|---|
| **Contract Request Workflow** | `Contract Request` | `workflow_state` | 4 états — du brouillon à la prise en charge |
| **Contract Lifecycle Workflow** | `Contract` | `statut` | 14 états — de l'instruction à l'archivage |

> **Bascule de la Phase 12.** Avant, la demande portait tout le parcours et le contrat ne naissait
> qu'à la fin, en « En préparation » : on rédigeait, on validait et on signait un contrat qui
> n'existait pas encore, et rien — ni clause, ni validation, ni mission DD — ne pouvait s'y
> rattacher. Désormais **le contrat naît à la prise en charge** et devient l'objet de travail ; la
> demande redevient ce qu'elle est, une fiche de besoin en lecture.

---

## 1. Contract Request Workflow (la demande)

Quatre états. La demande exprime un besoin, le fait qualifier, et s'arrête là : ce qu'il en advient
se lit sur le contrat.

### États
| # | État | `docstatus` | Signification |
|---|---|---|---|
| 1 | **Brouillon** | 0 | Saisie en cours, non soumise |
| 2 | **Soumise au Juridique** | 1 | Envoyée, en attente de prise en charge |
| 3 | **Prise en charge** | 1 | Le juridique a ouvert le contrat — **état terminal** |
| — | **Rejetée** | 1 | Le juridique n'ouvrira pas de contrat — **état terminal** |

### Transitions
```
[l'AUTEUR de la demande, quel que soit son rôle CT — + System Manager sans condition]
    Brouillon ──Soumettre au juridique──► Soumise au Juridique

[CT Juriste Senior]
    Soumise au Juridique ──Prendre en charge──► Prise en charge   (⚑ crée le Contract)
    Soumise au Juridique ──Rejeter la demande──► Rejetée
```

> **« C'est l'auteur qui soumet » (Phase 10).** Une demande peut être créée par n'importe quel
> porteur de rôle CT, pas seulement par le demandeur métier ; c'est **son auteur** qui la soumet au
> juridique. Traduction en workflow natif : la transition « Soumettre au juridique » est **dupliquée
> en une ligne par rôle CT** (`Workflow Transition.allowed` est un Link unique), chacune portant la
> condition `doc.owner == frappe.session.user` — le rôle ouvre le bouton, la condition le réserve à
> l'auteur. `allow_self_approval: 1` est **obligatoire** ici : sans lui, `has_approval_access()`
> refuse justement l'action de l'auteur sur son propre document. L'état `Brouillon` est de même
> dupliqué en quatre lignes `Workflow Document State` (une par `allow_edit`), faute de quoi un
> juriste ne pourrait pas éditer son propre brouillon au Desk. Une **cinquième** transition, ouverte
> à `System Manager` **sans condition**, garde une porte de déblocage administrative : sinon un
> brouillon dont l'auteur a quitté l'organisation resterait bloqué à vie.
>
> Les rôles CT cumulés feraient apparaître le bouton en double sur le portail :
> `api.transitions_disponibles()` dédoublonne par `(action, next_state)`.

**La prise en charge crée le contrat** : `ContractRequest._maybe_generer_contrat` →
`contract_lifecycle_engine.creer_contrat_depuis_demande` (idempotent). Le contrat reprend l'objet, le
tiers, la catégorie, le montant estimé, les dates souhaitées, **la criticité calculée** ; jamais les clauses ni les signataires, qui se composent ensuite. Le juriste qui prend
en charge devient le `juriste_assigne` du dossier.

### Verrous métier
- **Qualification des données personnelles** (Phase 10) : dès que `transferts_internationaux` **ou**
  `pays_hebergement` est renseigné, `reglementations` **et** `categories_donnees` deviennent
  obligatoires (`ContractRequest._verrou_qualification_donnees`, joué dans `validate()`).
  > ⚠️ `mandatory_depends_on` est posé sur les deux champs mais **ne s'évalue que côté navigateur** —
  > rien dans `frappe/model/` ne le rejoue au serveur. Ce n'est donc pas une redondance : le verrou
  > Python est le **seul** qui couvre le portail, l'API et les imports. Il n'est volontairement
  > **pas** rejoué en `before_update_after_submit` : les quatre champs ne sont pas `allow_on_submit`,
  > ils sont figés dès la soumission, et le rejouer gèlerait les demandes déjà soumises sans cette
  > qualification (cf. `DEM-2026-00002`), qui ne pourraient plus avancer.
- **Plus aucun autre verrou ici.** Le circuit de validation a suivi le cycle sur le contrat (§3) :
  c'est lui qu'il empêche d'avancer. La due diligence, elle, n'est plus un verrou du tout (Phase 16).
- **Éclairage de conformité** : à l'entrée en « Soumise au Juridique »,
  `integrations.due_diligence.maybe_notifier_eclairage()` prévient les juristes si le cocontractant
  a déjà un dossier de due diligence clôturé. C'est une **information**, jamais une condition ; sans
  l'app `due_diligence`, rien ne se produit.

---

## 2. Circuit de validation **dynamique** (à l'état « En validation » du contrat)

Le circuit n'est **pas** une suite d'états figés : il **découle** de la criticité **et** des Contract
Rule « Imposer validation ». Il est matérialisé par des documents `Contract Approval` (un par étape,
champ `ordre`), générés une seule fois à l'entrée du **contrat** en « En validation »
(`Contract._maybe_build_circuit` → `approval_circuit.build_circuit`, idempotent) et parcourus
séquentiellement.

> Depuis la Phase 12 chaque `Contract Approval` est **clé sur `contrat`** (`reqd`), `contract_request`
> n'étant plus qu'un rappel de la demande d'origine. Ce qu'on valide est un texte contractuel rédigé,
> pas un besoin exprimé : c'est le contrat que le valideur ouvre, et c'est lui que son refus rejette.

### Étapes de base par catégorie de criticité
La criticité est **calculée sur la demande** (elle seule porte les critères) puis **reportée sur le
contrat** à la prise en charge : le circuit se dimensionne sur `Contract.categorie_criticite`.

| Criticité | Étapes (dans l'ordre) |
|---|---|
| **Faible** | CT Juriste Senior *(Validation juridique)* |
| **Modérée** | + CT Manager Juridique *(Validation hiérarchique juridique)* |
| **Élevée** | + DD Manager Compliance *(Validation Compliance)* + DD Financier *(Validation financière)* |
| **Critique** | + DD DG *(Validation Direction Générale)* |

- **Étape cybersécurité** : `DD RSSI` *(Revue cybersécurité)* insérée juste avant la DG pour un circuit **Critique** impliquant des données personnelles ou des SI.
- **Étapes imposées par règle** : toute Contract Rule « Imposer validation » ajoute son rôle (ex. la règle *SaaS + transferts hors UEMOA* impose `DD DPO` et `DD RSSI`). Déduplication par rôle en conservant l'ordre.
- Les critères des règles vivent sur la demande : `approval_circuit._qualification(contrat)` la relit
  (via `Contract._contexte_regles`, qui superpose en mémoire le résultat DD porté par le contrat).
  Un contrat **sans demande d'origine** garde son circuit de criticité — rien ne casse.

### Décisions du valideur
`Valider` / `Valider sous réserves` / `Refuser` — horodatées et signées (`decideur`).
- Une décision favorable active l'étape suivante (`En attente` → `En cours`) et notifie son rôle.
- Un **refus** fait passer toutes les étapes restantes en « Ignoré » et bascule le **contrat** en **Rejeté**.
- Quand toutes les étapes obligatoires sont favorables → le contrat peut être transmis à la signature.

### Statuts d'une étape (`Contract Approval.statut`)
`En attente` → `En cours` → `Validé` / `Validé sous réserves` / `Refusé` / `Ignoré`

---

## 3. Contract Lifecycle Workflow (le dossier contractuel)

Quatorze états : le contrat existe dès la prise en charge de la demande et porte le dossier jusqu'à
l'archivage. La **bascule `docstatus` 0 → 1** intervient à l'entrée en « En validation » — tant qu'on
instruit et qu'on rédige, le contrat se modifie ; à partir du moment où on le fait valider, le texte
est figé.

### États
| État | `docstatus` | Signification |
|---|---|---|
| **En instruction** | 0 | État d'entrée : le juriste analyse le besoin |
| **Informations complémentaires demandées** | 0 | Retour au demandeur pour compléments |
| **En rédaction** | 0 | Composition du contrat (dates, montant, signataires, clauses) |
| **En validation** | 1 | Circuit de validation généré et en cours |
| **En attente de signature** | 1 | Circuit favorable, transmis à la signature |
| **Signé** | 1 | Contrat signé par les parties |
| **En cours d'exécution** | 1 | Contrat actif |
| **Suspendu** | 1 | Exécution mise en pause (peut reprendre) |
| **En renouvellement** | 1 | Période de renouvellement en cours |
| **Résilié** | 1 | Contrat résilié (terminal avant archivage) |
| **Expiré** | 1 | Contrat arrivé à terme (terminal avant archivage) |
| **Archivé** | 1 | Clôture définitive |
| **Rejeté** | 1 | Abandonné en instruction, ou refusé par le circuit — **terminal** |

### Transitions
```
[CT Juriste Senior]
    En instruction ──Demander des informations complémentaires──► Informations complémentaires demandées
    Informations complémentaires demandées ──Informations reçues — reprendre l'instruction──► En instruction
    En instruction ──Passer en rédaction──► En rédaction                      (sans condition)
    En instruction ──Rejeter le contrat──► Rejeté
    En rédaction ──Transmettre pour validation──► En validation               (⚑ génère le circuit, docstatus 1)

[CT Manager Juridique]
    En validation ──Transmettre à la signature──► En attente de signature     (bloqué tant que le circuit n'est pas favorable)
    En validation ──Rejeter le contrat──► Rejeté

[CT Contract Manager]
    En attente de signature ──Marquer comme signé──► Signé
    Signé ──Activer le contrat──► En cours d'exécution
    En cours d'exécution ──Mettre en renouvellement──► En renouvellement
    En renouvellement ──Reconduire──► En cours d'exécution
    Suspendu ──Reprendre──► En cours d'exécution

[Automatique — cf. « Expiration automatique » ci-dessous, aucune action utilisateur]
    En cours d'exécution ──(date_expiration dépassée)──► Expiré
    En renouvellement ──(date_expiration dépassée)──► Expiré

[CT Manager Juridique]
    En cours d'exécution ──Suspendre──► Suspendu
    En cours d'exécution ──Résilier──► Résilié
    En renouvellement ──Résilier──► Résilié

[System Manager]
    Résilié ──Archiver──► Archivé
    Expiré ──Archiver──► Archivé
```

### Expiration automatique (correctif 2026-09-21)

Il n'y a plus de bouton « Constater l'expiration » : un contrat **« En cours d'exécution »** ou
**« En renouvellement »** dont `date_expiration` est dépassée sans que personne ne l'ait reconduit
passe seul en **« Expiré »**, via `contract_lifecycle_engine.expirer_contrats_echus`
(`scheduler_events["daily"]`).

Le passage ne peut **pas** se faire par un `save()` ordinaire : `frappe.model.workflow.validate_workflow`
(rejoué à chaque sauvegarde, y compris `update_after_submit`) refuse tout changement de
`workflow_state` sans transition correspondante — et il n'en existe plus vers « Expiré » pour ces deux
états. Le moteur écrit donc directement `frappe.db.set_value("Contract", name, "statut", "Expiré")`
et rejoue à la main les effets qu'une transition aurait déclenchés : un `Comment` de trace au dossier
(« Contrat expiré automatiquement : date d'expiration dépassée sans reconduction ») et l'envoi
explicite de la Notification fixture « CT - Contrat expiré ». Idempotent (ne retraite pas un contrat
déjà « Expiré »).

> ⚠️ Le scheduler est **désactivé sur `compliance`** — `bench --site compliance enable-scheduler`
> reste à la décision du métier. Et « Reconduire » (`En renouvellement → En cours d'exécution`) ne met
> pas à jour `date_expiration` : un contrat reconduit sans nouvelle échéance saisie repasserait donc
> aussitôt en file d'expiration.

### Verrous métier (tous dans le cycle de sauvegarde du `Contract`)
- **Transmission à la signature** : bloquée tant que **toutes** les étapes obligatoires du circuit ne
  sont pas favorables (`Contract._verrou_circuit_validation`). Le contrôle ne se joue qu'à *l'entrée*
  dans l'état : une fois la signature demandée, les sauvegardes ultérieures ne sont pas rejetées.
- **Composition figée** : `api._assert_completion` refuse toute modification du corps du contrat
  au-delà de « En rédaction » (`_STATUTS_REDACTION`) — sans quoi le circuit validerait un texte qui
  continue de bouger derrière lui.
  > ⚠️ `validate()` **n'est pas rejoué après `docstatus = 1`** : tout verrou qui doit couvrir les
  > transitions post-soumission vit dans `before_update_after_submit()`. Et jamais dans
  > `before_workflow_action()`, **hook uniquement client** — il ne serait exécuté ni au Desk ni au
  > portail ni par l'API.

---

## Moteurs automatiques greffés sur le cycle de vie

| Moteur | Déclenchement | Effet |
|---|---|---|
| **Criticité** (`criticality_engine.py`) | `validate` / `before_update_after_submit` de **Contract Request** | Calcule `score_criticite` / `categorie_criticite` sur la demande — seule à porter les critères — puis **reportés sur le contrat** à la prise en charge |
| **Règles** (`rule_engine.py`) | Qualification de la demande | Clauses imposées, validations imposées, alertes ; les conditions se lisent sur la **demande**, augmentée en mémoire des champs `dd_*` du contrat quand un dossier lui est explicitement rattaché (`Contract._contexte_regles`) |
| **Ouverture du contrat** (`contract_lifecycle_engine.py`) | Transition **« Prendre en charge »** de la demande | Crée le `Contract` en « En instruction » (idempotent) et lui reporte objet, tiers, montant, dates, criticité, demandeur et juriste |
| **Composition du corps** (`composition_engine.py`) | `api.prendre_en_charge` / `api.composer_contrat`, juste après l'ouverture | Instancie les clauses de la trame choisie en `Contract Clause Instance` — texte figé variables résolues, `version_clause` figée — puis ajoute les clauses imposées par les règles. Ne supprime jamais une clause `Négociée` |
| **Éclairage DD** (`integrations/due_diligence.py`) | Entrée de la **demande** en « Soumise au Juridique » | Cloche + e-mail aux juristes si le cocontractant a un dossier de due diligence **clôturé** (toute criticité, tout type). Purement informatif ; silencieux si `due_diligence` est absente |
| **Retour DD** | `on_dd_updated` (hook sur DD Request) | Uniquement pour un dossier **explicitement rattaché** (`Contract.dd_request`) : reporte décision/score sur le contrat pour mémoire, applique les clauses renforcées prévues par les règles, relance le risque |
| **Circuit de validation** (`approval_circuit.py`) | Entrée du **contrat** en « En validation » | Génère les `Contract Approval` (clés sur `contrat`) et notifie la première étape |
| **Document + signature** (`document_engine.py`, `signature_engine.py`) | Entrée du **contrat** en « En attente de signature » (`Contract._maybe_ouvrir_signature`) | Produit et **fige** le PDF (identité de l'entreprise, deux parties, articles numérotés), écrit son empreinte SHA-256, ouvre un compte `CT Client` au contact du tiers et rattache le contrat à ce compte — **aucun e-mail au cocontractant** (Phase 16), le contrat apparaît dans son espace. Idempotent, chaque étape isolée : un tiers sans e-mail n'empêche pas le PDF d'exister. `date_transmission_signature` ne s'horodate **que si l'accès client a été réellement ouvert** — sinon rien n'a été mis à disposition et la transmission se rejoue à la sauvegarde suivante, une fois la fiche du tiers corrigée |
| **Risque** (`risk_engine.py`) | Contract `after_insert` (Création), `Contract Incident` `after_insert` (Incident), Mise à jour DD | Crée une `Contract Risk Assessment`, met à jour score/niveau/historique du Contract |
| **Échéances & obligations** (`deadline_engine.py`) | `scheduler_events["daily"]` + Contract `after_insert`/`on_update` | Alertes J-180…30, retards d'obligations, récurrence, auto-génération des échéances |
| **Obligations du modèle** (`contract.generer_obligations_modele`) | Entrée du **contrat** en « En cours d'exécution » (`Contract._maybe_generer_obligations_modele`), si `modele_source` est renseigné | Crée une `Contract Obligation` « À faire » par ligne de `Contract Template.obligations`, datée *prise d'effet (ou signature, ou aujourd'hui) + délai*. Idempotent par (contrat, libellé) |
| **Expiration automatique** (`contract_lifecycle_engine.expirer_contrats_echus`) | `scheduler_events["daily"]` | Bascule en « Expiré » (via `db.set_value`, hors workflow) tout contrat « En cours d'exécution »/« En renouvellement » dont `date_expiration` est dépassée ; trace un `Comment` et envoie la Notification « CT - Contrat expiré » — cf. « Expiration automatique » plus haut |

> Les moteurs qui *lisent* la qualification (risque, circuit, échéances) interrogent désormais le
> **contrat** en premier et ne retombent sur la demande qu'à défaut (`risk_engine.dd_get`,
> `Contract._contexte_regles`) : un contrat sans demande d'origine reste calculable.

---

## Portail web (`www/`)

Réutilise le design system et la connexion `/vconnexion` du portail `due_diligence` (voir PROGRESS.md — Phase 7).

| Route | Contrôleur (`.py` en underscore) | Rôle |
|---|---|---|
| `/contrats` | `contrats.py` | Tableau de bord contractuel — **vue réduite à ses propres demandes** pour le demandeur métier « pur » (correctif 2026-09-23) |
| `/contrat?name=` | `contrat.py` | **Écran de travail du dossier** : avancement du cycle de vie **+ actions de workflow**, composition du contrat, circuit de validation et décisions, risque 9 dimensions, échéances/obligations/clauses |
| `/demande?name=` | `demande.py` | **Fiche de besoin, en lecture** : ce qui a été demandé, la criticité calculée, et le renvoi vers le contrat qui porte la suite. Porte le bandeau et le motif du **renvoi pour complément** (correctif 2026-09-23) |
| `/contrats-demandes` | `contrats_demandes.py` | **File d'attente du juridique** : les demandes soumises en tête, prise en charge en un clic. Pour le demandeur métier « pur », devient « Mes demandes » et ne montre que les siennes (correctif 2026-09-23) |
| `/contrat-nouveau` | `contrat_nouveau.py` | Création d'une demande (→ `contract_te.api.creer_demande`) — réservée à `CT Demandeur Métier` (Phase 17) ; « Tiers nouveau » y est **constaté** et non saisi (correctif 2026-09-23) |
| `/contrat-nouveau?demande=` | `contrat_nouveau.py` | **Reprise** de la demande après soumission (→ `contract_te.api.modifier_demande`) — `CT Contract Manager` et `CT Manager Juridique` ; même écran, catégorie de contrat verrouillée (Phase 17) |
| `/contrat-preparer?demande=` ou `?contrat=` | `contrat_preparer.py` | **Prise en charge / composition** : choisir la trame de la bibliothèque, adapter le corps du contrat clause à clause, enregistrer une composition sur mesure comme nouveau modèle |
| `/contrats-bibliotheque` | `contrats_bibliotheque.py` | Bibliothèque contractuelle : 27 modèles, 62 clauses, vocabulaire de variables. **En écriture** pour les juristes et le contract manager (Phase 16), y compris **par import d'un contrat-type PDF/Word** (Phase 17) |
| `/contrats-liste` | `contrats_liste.py` | Liste filtrable des contrats |
| `/contrats-validations` | `contrats_validations.py` | Étapes de circuit à décider (valideurs) |
| `/contrats-obligations` | `contrats_obligations.py` | Suivi des obligations |
| `/contrats-echeances` | `contrats_echeances.py` | Suivi des échéances |
| `/contrats-incidents` | `contrats_incidents.py` | Déclaration et suivi des incidents |
| `/signature-accueil` | `signature_accueil.py` | **Espace du cocontractant** : ce qu'il a à signer, ce qui est conclu |
| `/signature-contrat?name=` | `signature_contrat.py` | **Lire, remarquer, télécharger, déposer signé** — aperçu rendu par le gabarit même qui produit le PDF ; dépôt de remarques et réponses de l'équipe (Phase 17) ; téléchargement de l'exemplaire signé des deux parties une fois retourné (correctif 2026-09-21) |

> **Convention Frappe** : le fichier HTML porte la route (avec tirets), le contrôleur `.py` **doit** être en underscore, sinon Frappe ne l'importe pas et le `get_context` ne s'exécute pas.

### Le brouillon n'appartient qu'à son auteur (correctif 2026-09-23)

Une demande en **Brouillon** n'est pas une demande : c'est un besoin en cours d'écriture, que son
auteur n'a encore adressé à personne. Elle figurait pourtant dans la file du juridique et dans le
tableau de bord transverse, où elle se lisait comme un dossier à instruire — alors que le juriste
n'avait rien reçu.

La règle ne porte sur **aucun rôle** : elle porte sur la paternité du document, ce qui la rend
valable pour tout profil, y compris ceux qui n'existent pas encore. Seule l'administration
technique (`Administrator`, `System Manager`) y échappe, pour pouvoir diagnostiquer un document
quel que soit son état.

| Où | Ce qui la fait respecter |
|---|---|
| Listes et rapports du Desk | `permissions.contract_request_query` → `_clause_brouillon` (ajoutée aux **trois** branches, y compris celle du portefeuille) |
| `/contrats-demandes`, `/contrats` | `permissions.filtrer_demandes` — ces pages interrogent en `ignore_permissions` (file de travail, pas liste Frappe) et ne bénéficient donc pas de la clause SQL |
| `/demande?name=`, `/contrat-nouveau?demande=` | `permissions.demande_visible` → redirection silencieuse (dire « accès refusé » confirmerait que le document existe) |

> `coalesce(workflow_state, '') != 'Brouillon'` et non `workflow_state != 'Brouillon'` : en SQL, une
> comparaison avec `NULL` n'est jamais vraie, et un document sans état doit valoir « brouillon » —
> se tromper dans ce sens-là ne divulgue rien.

### Renvoyer la demande au métier pour complément (correctif 2026-09-23)

Le juriste qui instruit n'avait que deux issues : prendre en charge, ou rejeter. Une demande
incomplète se faisait donc rejeter faute de mieux. L'aller-retour existait déjà **côté contrat**
(`Contract Lifecycle Workflow`) ; c'est le même geste, un cran plus tôt — mêmes libellés d'état et
d'action, pour que le dossier se lise pareil des deux côtés.

`Contract Request Workflow` (fixtures/workflow.json) :

| Depuis | Action | Vers | Qui |
|---|---|---|---|
| Soumise au Juridique | Demander des informations complémentaires | Informations complémentaires demandées | `CT Juriste Senior` |
| Informations complémentaires demandées | Soumettre au juridique | Soumise au Juridique | le **demandeur**, sur sa demande (`doc.owner == frappe.session.user`) |
| Informations complémentaires demandées | Prendre en charge / Rejeter la demande | Prise en charge / Rejetée | `CT Juriste Senior` |

Les deux états sont en `doc_status: 1` : c'est une parenthèse dans l'instruction, pas un retour en
arrière, et le stepper de `/demande` reste positionné sur « Soumise au Juridique ». Les deux
dernières transitions sont là pour qu'un dossier n'attende pas indéfiniment un demandeur qui ne
répond plus.

- **Le motif est obligatoire** : `api.avancer_demande` refuse l'action sans lui — renvoyer une
  demande sans dire ce qui manque n'est pas une instruction, c'est un aller-retour de plus. Il est
  consigné en `Comment` préfixé (`api.PREFIXE_MOTIF_INFOS`) et non dans un champ : il y en a un par
  aller-retour et ils s'empilent, là où un champ n'aurait gardé que le dernier. `api.dernier_motif_infos`
  le relit pour la fiche.
- **Le gel de la fiche s'entrouvre** pour le seul demandeur, et seulement pendant le renvoi :
  `api.peut_repondre_infos` juge sur le document (auteur + état), `peut_modifier_demande(cr=…)` s'y
  adosse, et `www/contrat_nouveau.py` élargit `allowed_roles` en conséquence. La brèche se referme
  d'elle-même dès que la demande repart au juridique. On ne peut pas réclamer un complément à
  quelqu'un et lui refuser d'écrire.
- La notification `CT - Demande — informations complémentaires` prévient le demandeur.

### Périmètre du demandeur métier (correctif 2026-09-23)

Le demandeur métier voyait le portail des juristes : tout le portefeuille dans son tableau de bord,
toutes les demandes dans l'onglet « Demandes », et les onglets « Obligations », « Incidents » et
« Bibliothèque ». Un service métier n'a pourtant à connaître ni les contrats des autres services, ni
le suivi d'exécution du juridique, ni le référentiel de rédaction — devenu éditable depuis la
Phase 16, ce qui achève de le sortir de son champ.

**Le rôle seul ne suffit pas à décider.** Cumuler les profils est courant (un juriste exprime aussi
des besoins pour son service). La restriction porte donc sur l'**isolement** du rôle, pas sur le rôle :
`portal_common.est_demandeur_seul()` est vrai quand l'utilisateur porte `CT Demandeur Métier` et
**aucun** rôle de `portal_common.ROLES_VUE_ETENDUE`. Un demandeur qui est aussi juriste, contract
manager, analyste ou superviseur DD retrouve exactement ce qu'il voyait avant — par son autre rôle.

| Ce qu'il voit | Demandeur « pur » | Profil cumulé |
|---|---|---|
| Onglets | Tableau de bord, Demandes, Nouvelle demande | union de ses rôles (inchangé) |
| Tableau de bord | Mes demandes · En cours d'instruction · Demandes acceptées · Demandes rejetées, puis ses 6 demandes en cours | KPI transverses, répartition du risque, contrats récents |
| Onglet « Demandes » | ses demandes seules, titre « Mes demandes », pas de décompte de file | toute la file, décompte « en attente de prise en charge » |
| Fiche `/demande?name=` | les siennes ; une autre **redirige** vers `/contrats-demandes` | toutes |

Trois endroits portent la règle, et chacun couvre ce que les autres ne peuvent pas :

- **`portal_common._NAV_PAR_ROLE`** ferme les onglets. Comme `roles_pour_page()` en dérive le
  contrôle d'accès, une page absente du menu est aussi refusée en URL directe : `/contrats-obligations`,
  `/contrats-incidents`, `/contrats-bibliotheque` et `/contrats-liste` redirigent. L'union par rôle
  (`nav_pour_roles`) rouvre le tout au profil cumulé, sans règle supplémentaire ;
- **les contrôleurs de page** restreignent le périmètre des données. `contrats._tableau_demandeur()`
  ne calcule pas les chiffres du portefeuille — il ne les masque pas, il ne les demande pas. Masquer
  une carte dans le gabarit aurait suffi à l'écran, mais le chiffre aurait continué d'être calculé
  sur tout le portefeuille et serait reparti dans le HTML au premier oubli de garde ;
- **`demande.py`** vérifie l'appartenance de la fiche ouverte. Redirection et non message d'erreur :
  répondre « accès refusé » sur `DEM-2026-00042` confirmerait que ce dossier existe.

`portal_common.filtre_mes_demandes()` produit les `or_filters` (`demandeur` **ou** `owner`) partagés
par le tableau de bord et la file, et renvoie `[]` — donc aucune restriction — pour tout autre profil.
Même paire de champs que `permissions.contract_request_query`, pour que le portail et le Desk ne
divergent jamais : `demandeur` dit qui a exprimé le besoin, `owner` qui a saisi la fiche.

> **Ce qui a été accepté en contrepartie.** Le demandeur est souvent `responsable` d'une obligation ;
> sans l'onglet « Obligations », il ne la lit plus dans le portail. C'est un choix assumé — la
> notification qui la lui assigne, elle, continue de partir. Rouvrir l'onglet en le filtrant sur
> `responsable = user` reste possible si le besoin se confirme.

### Bibliothèque contractuelle (`/contrats-bibliotheque`, Phase 11)

Un modèle de contrat n'est pas un bloc de texte : c'est un **assemblage ordonné de `Contract Clause`**
(`Contract Template Clause` : `clause`, `ordre`, `obligatoire`), chaque clause portant son propre
`texte` et sa `negociabilite`. Livré en fixtures : **62 clauses** en 9 familles et **27 trames**
(3 variantes — Simplifié / Standard / Renforcé — × 9 `Contract Category`), de 10 à 15 clauses chacune.

Les textes sont écrits à **variables Jinja** dont `contract_te/clause_variables.py` tient le
vocabulaire natif (17 entrées) : `contexte_exemple()` sert l'aperçu de l'écran, et
`contexte_depuis_contrat()` — lu sur le `Contract`, sa `Contract Request` et son `Tiers` — servira la
matérialisation des clauses (Phase 13) puis le PDF (Phase 15). Une variable qui ne s'y trouve pas
resterait affichée telle quelle dans le contrat ; un champ vide rend une chaîne vide, jamais « None ».

Les 7 clauses renforcées historiques (`DPA`, `TRANSFERT-INTL`, `GARANTIES-SECU`, `AUDIT-RENFORCE`,
`RESILIATION-RENFORCEE`, `CONFORMITE-RENFORCEE`, `CYBERSECURITE-RENFORCEE`) gardent leur `code` —
c'est leur `name`, et `fixtures/contract_rule.json` les cite en `cible` d'action « Insérer clause ».
Elles n'avaient aucun `texte` avant la Phase 11.

> ⚠️ **Base de travail, pas conseil juridique.** Aucune clause ni trame n'a de `validateur` : l'écran
> le dit en tête de page et par un badge « à faire viser ». Un juriste doit relire avant tout usage
> réel.

### Enrichir la bibliothèque depuis le portail (Phase 16)

Trois formulaires repliés en tête d'écran — **modèle**, **clause**, **variable** — visibles pour les
seuls `CT Juriste Senior`, `CT Manager Juridique`, `CT Contract Manager` (et `System Manager`) :
`api.peut_editer_bibliotheque()` gouverne l'affichage, et `api.creer_clause` / `creer_trame` /
`creer_variable` **revérifient l'habilitation côté serveur** — le drapeau ne fait que cacher les
boutons. Tout ce qui est créé naît en **Brouillon**, version `1.0`, `validateur` vide : le badge
« à faire viser » reste la règle, y compris pour ce qu'un juriste écrit lui-même.

**`Contract Clause Variable`** ouvre le vocabulaire, jusque-là figé dans `clause_variables.VARIABLES`.
Une variable déclarée porte un `libelle`, un `exemple` et une **source** : `Valeur fixe`, ou un champ
de `Contrat` / `Demande` / `Tiers` (`DOCTYPE_PAR_SOURCE`). Le contrôleur refuse un nom non
jinjaïsable (`^[a-z][a-z0-9_]*$`), une **collision avec une variable native** et un `champ`
inexistant sur le DocType visé (contrôlé sur `frappe.get_meta`). `clause_variables.vocabulaire()`
fond natif et déclaré — **le natif l'emporte** — derrière un cache invalidé par `on_update` /
`on_trash` ; `_valeurs_personnalisees()` relit les documents complets en base, car les `_dict` du
contexte de rendu ne portent que les champs natifs. L'écran distingue les deux origines
(colonne « Origine » : Native / Ajoutée).

> ⚠️ **Une variable n'est pas versionnée.** La modifier change l'aperçu de toutes les clauses qui la
> citent. Les contrats déjà rédigés ne bougent pas — leur texte est figé à l'instanciation
> (`Contract Clause Instance`) puis au PDF — mais la bibliothèque, elle, se relit.

Écran en **lecture seule** — la rédaction se fait au Desk, où les DocPerm de `Contract Clause` et
`Contract Template` la réservent à `CT Juriste Senior` et `CT Manager Juridique`.

**Rédiger une clause manquante en composant un modèle (correctif 2026-09-21).** Le formulaire « Créer
un modèle de contrat » n'obligeait pas à quitter l'écran pour couvrir un manque : un sous-formulaire
replié dans « Clauses à inclure » appelle `api.creer_clause` (mêmes règles qu'au corpus : Brouillon,
« à faire viser ») puis insère la ligne créée **en tête de la liste, déjà cochée**, sans rechargement.

**Obligations du modèle.** Le même formulaire porte un bloc « Obligations du modèle » (libellé,
partie, clause d'origine — parmi les clauses cochées —, fréquence, criticité, délai en jours après la
prise d'effet, preuves attendues), envoyé à `api.creer_trame` sous la clé `obligations` et validé
côté serveur (`_obligations_trame` : libellé obligatoire, partie/fréquence/criticité dans les listes
autorisées, clause d'origine obligatoirement parmi les clauses du modèle, délai non négatif). Stocké
dans le nouveau DocType enfant `Contract Template Obligation` (table `Contract Template.obligations`,
visible aussi au Desk) et matérialisé en `Contract Obligation` à l'activation d'un contrat composé
depuis ce modèle (cf. « Obligations du modèle » dans le tableau des moteurs automatiques).

### Avancement du workflow depuis le portail

Tout le cycle est utilisable sans ouvrir le Desk, mais **chaque écran ne fait avancer que ce dont il
est responsable** :

| Écran | Ce qu'il fait avancer | Point d'entrée |
|---|---|---|
| `/contrats-demandes` | Rien directement : « Prendre en charge » **emmène sur `/contrat-preparer?demande=`**, où le contrat se compose avant de naître | — |
| `/contrat-preparer` | La **prise en charge**, composition comprise : transition de la demande **puis** écriture du corps du contrat, dans la même transaction | `api.prendre_en_charge`, `api.composer_contrat` |
| `/demande?name=` | La **soumission au juridique** par l'auteur, le **renvoi pour complément** et le rejet par le juriste. Rien d'autre : une fois prise en charge, la fiche affiche un renvoi « le dossier se poursuit sur le contrat CTR-… » | `api.avancer_demande` |
| `/contrat?name=` | **Tout le reste** : instruction, rédaction, transmission pour validation, signature, exécution — et les décisions du circuit. Porte aussi la carte **Document contractuel** (PDF figé, accès client, exemplaire signé, retour contresigné) | `api.avancer_contrat`, `api.rendre_decision`, `api.regenerer_pdf`, `api.ouvrir_acces_client`, `api.deposer_contrat_contresigne` |
| `/signature-contrat?name=` | Le **retour du client** : dépôt de l'exemplaire signé, qui notifie le Contract Manager. Ce n'est pas lui qui joue « Marquer comme signé » — le Contract Manager vérifie d'abord. Reçoit ensuite, dans l'autre sens, l'exemplaire signé des deux parties | `api.deposer_contrat_signe` |

| Couche | Rôle |
|---|---|
| `api.transitions_disponibles(cr)` | délègue à `frappe.model.workflow.get_transitions` — filtrage par état courant, par rôle (`Workflow Transition.allowed`) et par condition. Sert **indifféremment** une `Contract Request` ou un `Contract`, les deux workflows étant natifs. Renvoie `[]` plutôt que de casser la page si le workflow est inactif. |
| `api.avancer_demande(data)` | `{name, action}` → `apply_workflow` sur la demande. Renvoie en plus `contrat` quand la transition vient d'en ouvrir un, ce qui permet au portail de rediriger vers l'écran de travail. **Pas d'`ignore_permissions`** : contrairement à la création, l'avancement doit respecter les DocPerm (notamment le `if_owner` du Demandeur métier). |
| `api.avancer_contrat(data)` | `{name, action}` → `apply_workflow` sur le contrat. Même contrat de retour, avec `statut`. |
| barres « Actions » (`demande.html`, `contrat.html`) | un bouton par transition ouverte ; masquées d'elles-mêmes sur un état terminal ou pour un simple lecteur. Les `frappe.throw` métier sont relus depuis `_server_messages` et affichés tels quels (« Validation incomplète », « Composition figée »). |

Aucune règle n'est réimplémentée côté portail : `apply_workflow` rejoue `get_transitions()` côté serveur et refuse toute action non ouverte au rôle de l'appelant. Les verrous métier s'appliquent d'eux-mêmes puisqu'ils vivent dans le cycle de sauvegarde du document.

> **`api.generer_contrat` subsiste en rattrapage.** La prise en charge crée le contrat d'elle-même ;
> ce point d'entrée ne s'affiche (bouton « Générer le contrat » sur `/demande`) que pour une demande
> prise en charge restée sans contrat — cas d'une reprise de données ou d'un incident. Il reste
> idempotent : si le contrat existe, il est renvoyé, jamais dupliqué.

### Champ « Tiers (client / cocontractant) » du formulaire de demande
Trois sources, dans une seule liste déroulante filtrable :

1. les enregistrements du référentiel `Tiers` ;
2. les **cocontractants déjà connus du portail contractuel**, c'est-à-dire les porteurs du rôle `CT Client` — comptes que `signature_engine.assurer_compte_client` ouvre lui-même à chaque transmission à la signature. Le référentiel est donc constitué par `contract_te` seule (`contract_te/clients.py`, `clients_non_materialises()` : uniquement ceux qu'aucun `Tiers` ne porte encore), et **matérialisé en `Tiers` à la sélection** via `contract_te.api.importer_tiers_client` — le navigateur n'envoie que l'e-mail, le nom est relu côté serveur. L'import **reporte l'adresse sur la fiche du tiers** (`contact_email`, `contact_nom`) : c'est elle qui, à la transmission, identifie le compte à qui ouvrir l'espace de signature — l'oublier ferait refuser l'accès à un cocontractant que le portail connaît pourtant par cette adresse. Sur un `Tiers` déjà présent, l'import comble le creux sans jamais écraser une adresse déjà saisie.
   > **Phase 16 — ce n'est plus `DD Client`.** La liste s'appuyait sur les clients des due diligences : une dépendance intenable dès lors que les deux apps doivent s'installer séparément. Un « client » du portail contractuel est désormais un client **contractuel**, point ;
3. la création à la volée (« + Nouveau tiers » → `contract_te.api.creer_tiers`).

### « Tiers nouveau » : un constat, pas une déclaration (correctif 2026-09-23)

La case « Tiers nouveau (jamais contractualisé) » était cochée à la main par le demandeur. Elle pèse
pourtant sur la criticité du dossier (`risk_engine` : facteur « Tiers nouveau (pas d'historique) »),
et c'est une question à laquelle la base répond mieux qu'un humain : soit ce tiers a déjà un contrat
chez nous, soit il n'en a pas.

- **`api.historique_tiers(tiers, sauf_demande=None)`** renvoie `{tiers, contrats, nouveau}`. Ce qui
  compte est le **contrat**, pas la demande : une demande en cours d'instruction, ou rejetée, ne fait
  de personne un partenaire connu. `sauf_demande` écarte le contrat né de la demande en cours de
  reprise — sans lui, une demande déjà prise en charge se rendrait « ancienne » toute seule, à cause
  du contrat qu'elle vient elle-même de produire. Le filtrage est fait en Python et non en SQL : un
  `contract_request != X` écarterait aussi les contrats sans demande d'origine (`NULL` n'est jamais
  différent de quoi que ce soit en SQL), or ceux-là prouvent bien une relation antérieure ;
- **`api._tiers_nouveau()`** est appliqué à l'enregistrement, dans `creer_demande` **et**
  `modifier_demande` : la valeur retenue est celle du constat, quoi qu'envoie le navigateur. Le champ
  est donc sorti de `_CHAMPS_CASES_DEMANDE`. Seul cas où la déclaration subsiste : aucun tiers
  désigné — il n'y a alors rien à constater, et la case n'est de toute façon pas affichée ;
- **`api.statut_tiers(data)`** (whitelisted, réservé à qui peut déposer ou reprendre une demande —
  le nombre de contrats passés d'un tiers est une information de portefeuille) sert l'affichage.

À l'écran (`/contrat-nouveau`), la case **n'existe pas tant qu'aucun tiers n'est désigné**, puis
apparaît avec sa réponse : cochée et *« Aucun contrat n'a encore été établi avec ce tiers… »*, ou
décochée et *« N contrats ont déjà été établis avec ce tiers. »*. Elle est `disabled` — c'est un
affichage, pas une saisie. Retirer le tiers la refait disparaître. Un cocontractant pas encore
matérialisé au référentiel (valeur `cli::…`) ne déclenche rien : l'interrogation attend que
`importer_tiers_client` ait rendu un vrai `Tiers`.

La case reste, comme avant, un **drapeau** sur la demande : elle ne crée aucun `Tiers`.

### Espace du cocontractant et retour de signature (Phase 15)

Ce qui se passe quand le contrat entre en **« En attente de signature »** :

```
En validation ──Transmettre à la signature──► En attente de signature
                                                       │
                    Contract._maybe_ouvrir_signature ───┤ (cycle de sauvegarde : Desk ET portail)
                                                        │
              1. PDF produit et FIGÉ (document_engine)  │   → Contract.document_pdf + hash_document
              2. compte CT Client ouvert au contact du  │   → Contract.client_utilisateur
                 tiers, rattaché À CE CONTRAT           │
              3. AUCUN envoi : le contrat est dans son  │   → date_transmission_signature
                 espace, visible à sa connexion         │
                                                        ▼
                                          /signature-accueil  →  /signature-contrat?name=
                                                        │
                                    dépôt de l'exemplaire signé (PDF / JPG / PNG, 10 Mo)
                                                        │
                                                        ▼
                              Contract Manager notifié (cloche) → vérifie → « Marquer comme signé »
                                                        │
                        contresigne et RETOURNE l'exemplaire signé des deux parties (correctif 2026-09-21)
                                                        │
                                                        ▼
                              /signature-contrat  →  le cocontractant télécharge son exemplaire définitif
```

Le client **ne fait pas avancer le workflow** : il dépose, le Contract Manager vérifie et signe
l'état. Un dépôt ne vaut pas signature reconnue.

**Retour de notre exemplaire signé (correctif 2026-09-21).** Une fois l'exemplaire du cocontractant
reçu, l'écran `/contrat` propose de le contresigner et de **retourner** au cocontractant le document
portant les deux signatures (`Contract.document_contresigne`, `signature_engine.deposer_document_contresigne`,
`api.deposer_contrat_contresigne` — réservé aux rôles internes du document). Mêmes contrôles que le
dépôt du client (extension, 10 Mo), plus un refus si le fichier déposé est identique à celui reçu du
cocontractant (comparaison SHA-256) : le retour doit porter la signature en plus, sinon il n'apporte
rien. Comme à la transmission, **aucun e-mail** : l'exemplaire se pose dans l'espace du cocontractant
(`/signature-contrat`, `/signature-accueil`), à côté du projet qu'il avait reçu. Possible tant que le
contrat est « En attente de signature », « Signé » ou « En cours d'exécution » ; **non bloquant** pour
« Marquer comme signé » ni « Activer le contrat » — c'est un rappel visible (bandeau + notification),
pas un verrou de workflow.

**Cloisonnement.** L'accès se donne **contrat par contrat** (`Contract.client_utilisateur`), pas
tiers par tiers : le contact d'une entreprise n'a pas à découvrir ce qui a été signé avec elle avant
lui. Règle écrite une fois dans `signature_engine.contrats_du_client`, rejouée par
`permissions.contract_query` — testée **en dernier**, pour qu'un salarié portant à la fois un rôle
interne et `CT Client` garde le périmètre le plus large.

**Le document est figé, pas régénéré.** Ce qui a été envoyé ne change pas sous les yeux du client
parce qu'une clause a été retouchée. La régénération existe mais elle est explicite et tracée —
`api.regenerer_pdf` change l'empreinte SHA-256.

### Remarques du cocontractant (Phase 17)

Un contrat transmis n'est pas un contrat accepté. Le client peut répondre autrement qu'en signant :

```
/signature-contrat  ──dépôt d'une remarque──►  Contract.remarques (Contract Remarque)
      (CT Client)                                      │  version_document = hash_document courant
                                                       ▼
                        cloche : CT Contract Manager + CT Manager Juridique + juriste assigné
                                                       │
                                    /contrat  ──suite donnée remarque par remarque──►
                                     Ouverte │ Prise en compte │ Écartée  (+ réponse au client)
                                                       │
                    le contrat est corrigé ──api.regenerer_pdf──► nouveau PDF, nouveau hash
                                                       │
                        les remarques portant sur l'ancienne version deviennent « obsolete »
                        et le client voit la nouvelle version à la place de l'ancienne
```

- **Pas de nouvel état de workflow ni de second statut sur le contrat** : une remarque est une
  conversation, pas une étape du cycle de vie. L'état vit dans chaque ligne (`Contract Remarque`).
- **`version_document`** fige l'empreinte du PDF commenté ; comparée au `hash_document` courant elle
  donne `obsolete` — la seule façon de dire qu'une remarque a déjà été traitée par une régénération.
- Le remplacement « à la place de l'ancien » est **natif** : `generer_pdf(forcer=True)` insère un
  nouveau `File` et repointe `document_pdf` / `hash_document`, `fichier_pdf()` rend le plus récent.
  Les anciens fichiers restent attachés pour l'audit.
- Le dépôt reste ouvert tant que le contrat est **« En attente de signature »** (au-delà, c'est un
  avenant) ; commenter et signer restent deux gestes indépendants.

### Créer un modèle depuis un contrat-type PDF ou Word (Phase 17)

`contract_te/contract_te/document_import.py` lit `.pdf` (`pypdf`) et `.docx` (`python-docx`),
nettoie la mise en page (pagination, filets, en-têtes et pieds présents sur ≥ 60 % des pages),
découpe en articles (`ARTICLE n`, `n.n`, `PRÉAMBULE / TITRE / CHAPITRE / ANNEXE`, rattrapage par la
casse), recolle les lignes coupées, retitre (`ARTICLE 7 — RESPONSABILITÉ` → clause
« Responsabilité »), propose une famille par mots-clés et signale les clauses du corpus au titre
équivalent.

**Deux temps, volontairement** : `api.analyser_document_modele` propose sans **rien** écrire ;
`api.importer_modele_document` ne crée que ce que le juriste a relu, retitré et coché. La trame naît
en `Brouillon` sans visa ; le document source est attaché à la trame (`File` privé). Une clause
rattachée à une clause existante n'est pas dupliquée — c'est ce qui permet d'importer un deuxième
contrat-type partageant des articles avec le premier.

> **Limites dites à l'écran** : le `.doc` (Word 97-2003) n'est lisible par aucune bibliothèque
> installée ici (ni LibreOffice ni pandoc sur ce serveur) → réenregistrer en `.docx` ou imprimer en
> PDF ; un **PDF scanné** n'a pas de couche texte et aucun OCR n'est installé → l'analyse le détecte
> et le refuse explicitement, plutôt que de rendre un modèle vide.

**Identité de l'entreprise** : DocType Single **`Contract Settings`** (raison sociale, forme
juridique, capital, RCCM, NIF, siège, logo, mentions de pied, signataire par défaut), avec repli sur
`Website Settings` puis sur `ENTREPRISE_PAR_DEFAUT`. Côté cocontractant, le bloc **Contact
signataire** du `Tiers` (`contact_nom`, `contact_fonction`, `contact_email`, `contact_telephone`) :
**sans `contact_email`, aucun accès client n'est créé** — le contrat passe quand même à la
signature, et l'écran du contrat le dit.

**Aucun e-mail n'est envoyé au cocontractant (Phase 16).** La transmission n'est pas un courrier,
c'est une **mise à disposition** : dès que `client_utilisateur` est renseigné, le contrat entre dans
le périmètre de `contrats_du_client()` et s'affiche sur `/signature-accueil`. Le client le trouve à
sa prochaine connexion.

> **La seule chose qui ne peut pas se passer d'un canal externe**, c'est le **premier** accès : un
> compte neuf n'a pas de mot de passe. `assurer_compte_client` produit alors un lien de première
> connexion (`reset_password(send_email=False)`) qu'il **retourne à l'écran du contrat** — au
> Contract Manager de le transmettre par le canal qu'il juge bon. Le lien est régénérable autant de
> fois qu'il le faut tant que le compte n'a pas servi ; l'écran signale d'ailleurs
> « ce compte ne s'est jamais connecté » (`signature_engine.compte_jamais_connecte`).
> L'adresse `Tiers.contact_email` reste requise, non comme adresse d'expédition mais comme
> **identifiant de connexion** : sans elle, aucune identité, donc aucun espace.

**Ce qui ne bloque pas le cycle** : un moteur PDF indisponible ou un tiers sans contact n'empêchent
pas la transition. Les échecs sont journalisés, affichés sur `/contrat?name=`, et rattrapables par
les boutons « Régénérer le PDF » et « Lien de première connexion ».

**Refus au dépôt** : mauvais format, fichier illisible, contrat hors périmètre, et **le contrat
transmis redéposé tel quel** (comparaison à `hash_document`) — un contrat réputé signé qui ne l'est
pas est la pire des issues. Le fichier reçu est **privé**.

**Le châssis est celui du site, pas un décor à part (Phase 16).** `/signature-accueil` et
`/signature-contrat` se rendent dans le même `vdb-layout` que les écrans d'équipe : barre latérale à
gauche, contenu à droite. Et la barre latérale affichée est **celle de l'utilisateur** — un
cocontractant qui est aussi client due diligence garde ses onglets DD, « Contrats » venant s'y
ajouter et devenir actif ; un cocontractant purement contractuel n'a que ses écrans à lui. Sans
cela, cliquer « Contrats » depuis le portail DD le déposait sur une page sans navigation, comme s'il
avait changé de site.

**Atterrissage** : `role_home_page` envoie `CT Client` sur `/signature-accueil` ; le portail équipe
l'y renvoie s'il ouvre une page qui n'est pas la sienne (un Website User sur `/app` n'aurait qu'un
refus) ; un visiteur non connecté est redirigé vers `/vconnexion` **avec retour sur la page
demandée, query encodée** — un lien partagé vise un contrat précis, et la connexion y ramène.

### Accès autorisés (`portal_common.roles_autorises`)
Rôles `CT *` + `Administrator` / `System Manager` + rôles de pilotage `DD Manager Compliance` / `DD DG` (vue transverse) + valideurs `DD Financier` / `DD RSSI` / `DD DPO` (écran de validation **uniquement**). La **création** est réservée à `CT_ROLES` + admins : ni les rôles DD de pilotage ni `CT Analyste` (qui vit dans `CT_ROLES_LECTURE`) n'y figurent. L'onglet ouvert page par page se lit dans `portal_common._NAV_PAR_ROLE`, pas ici. La **bibliothèque** (Phase 11) est ouverte à tous les rôles CT — demandeur métier compris, elle lui montre à quoi ressemblera le contrat issu de sa demande — et aux superviseurs DD au titre de leur vue transverse ; elle est fermée aux valideurs DD. **`CT Client` n'y figure pas** : le cocontractant n'a pas d'onglet dans le portail équipe, il a son propre espace (`portal_common.client_context`).

---

## Passerelle entre les deux portails (sans modifier DD, et dissociable)

Les deux applications sont indépendantes : **chaque lien de passage disparaît si l'application d'en face n'est pas là**.

| Sens | Item de menu | Mécanisme | Conditions d'affichage |
|---|---|---|---|
| DD → contrats | **« Passer aux contrats »** → `/contrats` | hook Frappe `update_website_context` (`contract_te/website.py`) : ajoute l'item au `nav_items` de **toute** page portail, après son `get_context` | `contract_te` installée (sinon le hook n'existe pas) **et** utilisateur ayant un rôle de `portal_common.roles_autorises()` |
| contrats → DD | **« Revenir aux due diligences »** → `/vtableau-de-bord` (équipe) ou `/ctableau-de-bord` (client) | `portal_common._nav_retour_due_diligence()`, appelé par `resolve_portal_access` | import de `due_diligence.portal_common` possible (sinon aucun lien) **et** utilisateur ayant un rôle présent dans le `ROLE_NAV` de DD — sinon le lien mènerait à une redirection |

- Le libellé de l'item injecté est volontairement **« Passer aux contrats »** et non « Tableau de bord » : depuis le portail DD, l'utilisateur doit comprendre qu'il change d'application. Le libellé « Tableau de bord » reste celui de `/contrats` **à l'intérieur** du portail contractuel.
- Aucun fichier `due_diligence` n'est modifié.
- **Atterrissage après connexion (Phase 16).** `hooks.role_home_page = {"CT Client": "signature-accueil"}` :
  un cocontractant purement contractuel va droit à son espace de signature. Pour les comptes passant
  par `/vconnexion`, `integrations.due_diligence.install_landing_page_patch()` **enveloppe**
  `due_diligence.www.vconnexion.default_landing_page` sans modifier un seul fichier DD, et ne
  remplace que son repli `/app` : un `DD Client` garde `/ctableau-de-bord`, un rôle d'équipe DD garde
  `/vtableau-de-bord`, et seul un compte que DD ne sait pas placer est dirigé vers `/contrats` (rôle
  d'équipe CT) ou `/signature-accueil` (`CT Client`).
- **Un compte qui cumule `CT Client` et `DD Client`** atterrit donc sur le portail client DD : c'est
  là que l'onglet **« Contrats »** lui est ajouté par `inject_contract_nav`, et c'est son seul chemin
  vers ses contrats à signer.
- ⚠️ Réserve : les pages `www/` de `contract_te` **incluent** les templates de design DD (`v_base_style`, `v_sidebar`, `v_table_style`) — le portail contractuel ne peut donc pas s'afficher sans `due_diligence` installée. Seuls les **liens** de navigation sont dissociés ; la dissociation complète du design system reste à faire si le besoin se présente.

---

## Système de notifications (Notification Log + realtime)

Mêmes canaux que `due_diligence` (helpers `approval_circuit._cloche` / `_active_users_of_role`, réutilisés par le moteur d'échéances) :
1. **`Notification Log`** — persisté, visible dans la cloche du desk
2. **`frappe.publish_realtime("notification", after_commit=True, user=...)`** — badge temps réel (payload **absent**, seul format reconnu par le client v16)
3. **email** best-effort (`frappe.sendmail`) — nécessite un compte SMTP sortant

S'y ajoutent **neuf `Notification` natives** livrées en fixtures (`fixtures/notification.json`) : trois
sur `Contract Request` (soumission au juridique, prise en charge, rejet — événement *Value Change*
sur `workflow_state`) et six sur `Contract` (informations complémentaires, rédaction, signature,
signé, résilié, expiré — sur `statut`). Leurs liens pointent vers les routes du
portail, pas vers le Desk. Aucune notification native sur l'état `Rejeté` du contrat : le circuit
notifie déjà le rejet **avec l'argumentaire du refus**, qu'une notification générique n'aurait pas.

| Événement | Destinataire |
|---|---|
| Dossier arrivé à une étape de validation | Valideur (ou membres actifs du rôle) de l'étape « En cours » |
| Circuit de validation terminé (favorable) | CT Manager Juridique + CT Juriste Senior + juriste assigné |
| Contrat rejeté par un valideur | Demandeur + juriste + owner (avec l'argumentaire du refus) |
| Échéance approchant (J-180…30) | CT Contract Manager + juriste assigné (+ escalade CT Manager Juridique si contrat à risque Élevé/Critique) |
| Obligation en retard | Responsable (repli CT Contract Manager) (+ escalade si criticité Élevée/Critique) |

---

## Points d'attention

- **Ce qu'on travaille, c'est le contrat.** La demande n'est qu'une fiche de besoin : dès la prise en charge, tout — Due Diligence, clauses, validations, échéances — se rattache au `Contract`. Un nouveau lien de portail, un nouveau destinataire de notification ou un nouveau document enfant se clé sur `contrat`, jamais sur `contract_request`.
- **Toujours utiliser les boutons d'action du workflow**, jamais l'édition directe des champs `workflow_state` / `statut` : les hooks (`before_workflow_action`, circuit, moteurs) ne se déclenchent que par l'action.
- **`montant_total_engagement`** n'est pas calculé automatiquement (écart pré-existant) : criticité et risque emploient un repli sur `montant_estime` — voir backlog dans PROGRESS.md.
- Le **mapping des 9 dimensions de risque** est une v1 assumée (brief source absent) — à faire relire par le métier.
- Les moteurs (`_safe_evaluer`, envelopes try/except + `frappe.log_error`) ne bloquent **jamais** l'événement porteur en cas d'erreur de calcul.
