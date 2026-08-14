# Contract Te — Workflow & Rôles

**Projet :** Application Frappe `contract_te` (Contract Lifecycle Management) — Cabinet AMOAMAN & ASSOCIÉS
**Dernière mise à jour :** 2026-08-13

---

## Rôles du système

### Rôles applicatifs `contract_te`
| Rôle Frappe | Qui | Accès desk |
|---|---|---|
| `CT Demandeur Métier` | Direction/service métier qui initie la demande | Oui |
| `CT Juriste Senior` | Juriste qui instruit et rédige | Oui |
| `CT Manager Juridique` | Responsable juridique (validation hiérarchique) | Oui |
| `CT Contract Manager` | Gestionnaire du cycle de vie (signature, exécution) | Oui |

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

`contract_te` distingue le **cycle amont** (la demande, jusqu'à la signature) du **cycle aval** (le contrat signé, en exécution).

| Workflow | DocType | Champ d'état |
|---|---|---|
| **Contract Request Workflow** | `Contract Request` | `workflow_state` |
| **Contract Lifecycle Workflow** | `Contract` | `statut` |

---

## 1. Contract Request Workflow (la demande)

### États
| # | État | Signification |
|---|---|---|
| 1 | **Brouillon** | Saisie en cours, non soumise |
| 2 | **Soumise au Juridique** | Envoyée, en attente de prise en charge |
| 3 | **En cours d'analyse** | Instruction par le juriste |
| 4 | **Informations complémentaires demandées** | Retour au demandeur pour compléments |
| 5 | **En Due Diligence** | Mission DD déclenchée (verrou de progression actif) |
| 6 | **En rédaction** | Rédaction du contrat |
| 7 | **En validation** | Circuit de validation dynamique généré et en cours |
| 8 | **À signer** | Circuit favorable, transmis à la signature |
| 9 | **Signée** | Contrat signé |
| 10 | **Clôturée** | Demande clôturée (contrat créé) |
| — | **Rejetée** | Demande refusée (état terminal) |

### Transitions
```
[CT Demandeur Métier]
    Brouillon ──Soumettre au juridique──► Soumise au Juridique

[CT Juriste Senior]
    Soumise au Juridique ──Prendre en charge──► En cours d'analyse
    En cours d'analyse ──Demander des informations complémentaires──► Informations complémentaires demandées
    En cours d'analyse ──Déclencher la Due Diligence──► En Due Diligence
    En cours d'analyse ──Passer en rédaction──► En rédaction
    En cours d'analyse ──Rejeter la demande──► Rejetée
    En Due Diligence ──Due Diligence clôturée — passer en rédaction──► En rédaction
    En rédaction ──Transmettre pour validation──► En validation

[CT Demandeur Métier]
    Informations complémentaires demandées ──Compléter et renvoyer au juriste──► En cours d'analyse

[CT Manager Juridique]
    En validation ──Transmettre à la signature──► À signer        (bloqué tant que le circuit n'est pas favorable)
    En validation ──Rejeter la demande──► Rejetée

[CT Contract Manager]
    À signer ──Marquer comme signée──► Signée
    Signée ──Clôturer la demande──► Clôturée
```

### Verrous métier
- **Due Diligence** : si une DD est requise et non clôturée, la demande ne progresse pas au-delà de « En Due Diligence » ; un **NO GO** bloque définitivement, sauf `Contract Derogation` validée par la DG (`before_update_after_submit`, cf. Bug #1 dans PROGRESS.md).
- **Transmission à la signature** : bloquée tant que **toutes** les étapes obligatoires du circuit ne sont pas favorables (`ContractRequest._verrou_circuit_validation`, joué dans `validate()` et `before_update_after_submit()`).
  > ⚠️ Ce verrou vivait initialement dans `before_workflow_action()` — **hook uniquement client** (`frappe/public/js/frappe/form/workflow.js` → `script_manager.trigger`, qui ne joue que des scripts JS). Il n'était donc jamais exécuté côté serveur, ni au Desk ni ailleurs. Déplacé dans le cycle de sauvegarde, il couvre désormais Desk, portail et appels programmatiques. Ne jamais remettre un verrou métier dans `before_workflow_action`.

---

## 2. Circuit de validation **dynamique** (à l'état « En validation »)

Le circuit n'est **pas** une suite d'états figés : il **découle** de la criticité de la demande **et** des Contract Rule « Imposer validation ». Il est matérialisé par des documents `Contract Approval` (un par étape, champ `ordre`), générés une seule fois à l'entrée en « En validation » (`approval_circuit.build_circuit`, idempotent) et parcourus séquentiellement.

### Étapes de base par catégorie de criticité
| Criticité | Étapes (dans l'ordre) |
|---|---|
| **Faible** | CT Juriste Senior *(Validation juridique)* |
| **Modérée** | + CT Manager Juridique *(Validation hiérarchique juridique)* |
| **Élevée** | + DD Manager Compliance *(Validation Compliance)* + DD Financier *(Validation financière)* |
| **Critique** | + DD DG *(Validation Direction Générale)* |

- **Étape cybersécurité** : `DD RSSI` *(Revue cybersécurité)* insérée juste avant la DG pour un circuit **Critique** impliquant des données personnelles ou des SI.
- **Étapes imposées par règle** : toute Contract Rule « Imposer validation » ajoute son rôle (ex. la règle *SaaS + transferts hors UEMOA* impose `DD DPO` et `DD RSSI`). Déduplication par rôle en conservant l'ordre.

### Décisions du valideur
`Valider` / `Valider sous réserves` / `Refuser` — horodatées et signées (`decideur`).
- Une décision favorable active l'étape suivante (`En attente` → `En cours`) et notifie son rôle.
- Un **refus** fait passer toutes les étapes restantes en « Ignoré » et bascule la demande en **Rejetée**.
- Quand toutes les étapes obligatoires sont favorables → la demande peut être transmise à la signature.

### Statuts d'une étape (`Contract Approval.statut`)
`En attente` → `En cours` → `Validé` / `Validé sous réserves` / `Refusé` / `Ignoré`

---

## 3. Contract Lifecycle Workflow (le contrat signé)

### États
| État | Signification |
|---|---|
| **En préparation** | Contrat créé, pas encore actif |
| **En cours d'exécution** | Contrat actif |
| **Suspendu** | Exécution mise en pause (peut reprendre) |
| **En renouvellement** | Période de renouvellement en cours |
| **Résilié** | Contrat résilié (terminal avant archivage) |
| **Expiré** | Contrat arrivé à terme (terminal avant archivage) |
| **Archivé** | Clôture définitive |

### Transitions
```
[CT Contract Manager]
    En préparation ──Activer le contrat──► En cours d'exécution
    En cours d'exécution ──Mettre en renouvellement──► En renouvellement
    En renouvellement ──Reconduire──► En cours d'exécution
    Suspendu ──Reprendre──► En cours d'exécution
    En cours d'exécution ──Constater l'expiration──► Expiré
    En renouvellement ──Constater l'expiration──► Expiré

[CT Manager Juridique]
    En cours d'exécution ──Suspendre──► Suspendu
    En cours d'exécution ──Résilier──► Résilié
    En renouvellement ──Résilier──► Résilié

[System Manager]
    Résilié ──Archiver──► Archivé
    Expiré ──Archiver──► Archivé
```

---

## Moteurs automatiques greffés sur le cycle de vie

| Moteur | Déclenchement | Effet |
|---|---|---|
| **Criticité** (`criticality_engine.py`) | `validate` / `before_update_after_submit` de Contract Request | Calcule `score_criticite` / `categorie_criticite` → alimente le circuit |
| **Déclenchement DD** (`integrations/due_diligence.py`) | Entrée en « En Due Diligence » | Crée une `DD Request` (idempotent) |
| **Retour DD** | `on_dd_updated` (hook sur DD Request) | Reporte décision/score, applique les clauses renforcées, relance le risque |
| **Risque** (`risk_engine.py`) | Contract `after_insert` (Création), `Contract Incident` `after_insert` (Incident), Mise à jour DD | Crée une `Contract Risk Assessment`, met à jour score/niveau/historique du Contract |
| **Échéances & obligations** (`deadline_engine.py`) | `scheduler_events["daily"]` + Contract `after_insert`/`on_update` | Alertes J-180…30, retards d'obligations, récurrence, auto-génération des échéances |

---

## Portail web (`www/`)

Réutilise le design system et la connexion `/vconnexion` du portail `due_diligence` (voir PROGRESS.md — Phase 7).

| Route | Contrôleur (`.py` en underscore) | Rôle |
|---|---|---|
| `/contrats` | `contrats.py` | Tableau de bord contractuel |
| `/contrat?name=` | `contrat.py` | Détail contrat (avancement + risque 9 dimensions + échéances/obligations/clauses) |
| `/demande?name=` | `demande.py` | Détail demande (avancement workflow + circuit de validation) **+ actions de workflow** |
| `/contrat-nouveau` | `contrat_nouveau.py` | Création d'une demande (→ `contract_te.api.creer_demande`) |
| `/contrats-liste` | `contrats_liste.py` | Liste filtrable des contrats |
| `/contrats-demandes` | `contrats_demandes.py` | Liste filtrable des demandes |

> **Convention Frappe** : le fichier HTML porte la route (avec tirets), le contrôleur `.py` **doit** être en underscore, sinon Frappe ne l'importe pas et le `get_context` ne s'exécute pas.

### Avancement du workflow depuis le portail (`/demande?name=`)

La page ne se contente plus d'afficher l'avancement : elle **fait avancer** la demande, tout le cycle étant utilisable sans ouvrir le Desk.

| Couche | Rôle |
|---|---|
| `api.transitions_disponibles(cr)` | délègue à `frappe.model.workflow.get_transitions` — filtrage par état courant, par rôle (`Workflow Transition.allowed`) et par condition. Renvoie `[]` plutôt que de casser la page si le workflow est inactif. |
| `api.avancer_demande(data)` | `{name, action}` → `frappe.model.workflow.apply_workflow`. **Pas d'`ignore_permissions`** : contrairement à la création, l'avancement doit respecter les DocPerm (notamment le `if_owner` du Demandeur métier). |
| `demande.html` | barre « Actions » sous le stepper, un bouton par transition ouverte ; masquée d'elle-même sur un état terminal ou pour un simple lecteur. Les `frappe.throw` métier sont relus depuis `_server_messages` et affichés tels quels (« Due Diligence en cours », « Validation incomplète »). |

Aucune règle n'est réimplémentée côté portail : `apply_workflow` rejoue `get_transitions()` côté serveur et refuse toute action non ouverte au rôle de l'appelant. Les verrous métier s'appliquent d'eux-mêmes puisqu'ils vivent dans le cycle de sauvegarde du document.

### Champ « Tiers (client / cocontractant) » du formulaire de demande
Trois sources, dans une seule liste déroulante filtrable :

1. les enregistrements du référentiel `Tiers` ;
2. les **clients connus des due diligences**, affichés « *nom du client* — client des due diligences ». `due_diligence` n'a pas de référentiel de tiers : le client y est un utilisateur porteur du rôle `DD Client` (`DD Request.client_user`), désigné par son nom (`User.full_name`) — les champs `tiers_*` d'une `DD Request`, eux, décrivent la contrepartie examinée et ne sont donc pas repris. Ils sont lus par `integrations/due_diligence.clients_dd_non_materialises()` (liste vide si DD absente) et **matérialisés en `Tiers` à la sélection** via `contract_te.api.importer_tiers_dd` — le navigateur n'envoie que l'e-mail, le nom est relu côté serveur ;
3. la création à la volée (« + Nouveau tiers » → `contract_te.api.creer_tiers`).

La case « Tiers nouveau (jamais contractualisé) » est un **simple drapeau** sur la demande : elle ne crée aucun `Tiers`.

### Accès autorisés (`portal_common.roles_autorises`)
Rôles `CT *` + `Administrator` / `System Manager` + rôles de pilotage `DD Manager Compliance` / `DD DG` (vue transverse). La **création** est réservée aux rôles `CT *` + admins (les rôles DD de pilotage sont en lecture).

---

## Passerelle entre les deux portails (sans modifier DD, et dissociable)

Les deux applications sont indépendantes : **chaque lien de passage disparaît si l'application d'en face n'est pas là**.

| Sens | Item de menu | Mécanisme | Conditions d'affichage |
|---|---|---|---|
| DD → contrats | **« Passer aux contrats »** → `/contrats` | hook Frappe `update_website_context` (`contract_te/website.py`) : ajoute l'item au `nav_items` de **toute** page portail, après son `get_context` | `contract_te` installée (sinon le hook n'existe pas) **et** utilisateur ayant un rôle de `portal_common.roles_autorises()` |
| contrats → DD | **« Revenir aux due diligences »** → `/vtableau-de-bord` (équipe) ou `/ctableau-de-bord` (client) | `portal_common._nav_retour_due_diligence()`, appelé par `resolve_portal_access` | import de `due_diligence.portal_common` possible (sinon aucun lien) **et** utilisateur ayant un rôle présent dans le `ROLE_NAV` de DD — sinon le lien mènerait à une redirection |

- Le libellé de l'item injecté est volontairement **« Passer aux contrats »** et non « Tableau de bord » : depuis le portail DD, l'utilisateur doit comprendre qu'il change d'application. Le libellé « Tableau de bord » reste celui de `/contrats` **à l'intérieur** du portail contractuel.
- Aucun fichier `due_diligence` n'est modifié.
- ⚠️ Réserve : les pages `www/` de `contract_te` **incluent** les templates de design DD (`v_base_style`, `v_sidebar`, `v_table_style`) — le portail contractuel ne peut donc pas s'afficher sans `due_diligence` installée. Seuls les **liens** de navigation sont dissociés ; la dissociation complète du design system reste à faire si le besoin se présente.

---

## Système de notifications (Notification Log + realtime)

Mêmes canaux que `due_diligence` (helpers `approval_circuit._cloche` / `_active_users_of_role`, réutilisés par le moteur d'échéances) :
1. **`Notification Log`** — persisté, visible dans la cloche du desk
2. **`frappe.publish_realtime("notification", after_commit=True, user=...)`** — badge temps réel (payload **absent**, seul format reconnu par le client v16)
3. **email** best-effort (`frappe.sendmail`) — nécessite un compte SMTP sortant

| Événement | Destinataire |
|---|---|
| Dossier arrivé à une étape de validation | Valideur (ou membres actifs du rôle) de l'étape « En cours » |
| Circuit de validation terminé (favorable) | CT Manager Juridique + CT Juriste Senior + juriste assigné |
| Demande rejetée | Demandeur + juriste + owner |
| Échéance approchant (J-180…30) | CT Contract Manager + juriste assigné (+ escalade CT Manager Juridique si contrat à risque Élevé/Critique) |
| Obligation en retard | Responsable (repli CT Contract Manager) (+ escalade si criticité Élevée/Critique) |

---

## Points d'attention

- **Toujours utiliser les boutons d'action du workflow**, jamais l'édition directe des champs `workflow_state` / `statut` : les hooks (`before_workflow_action`, circuit, moteurs) ne se déclenchent que par l'action.
- **`montant_total_engagement`** n'est pas calculé automatiquement (écart pré-existant) : criticité et risque emploient un repli sur `montant_estime` — voir backlog dans PROGRESS.md.
- Le **mapping des 9 dimensions de risque** est une v1 assumée (brief source absent) — à faire relire par le métier.
- Les moteurs (`_safe_evaluer`, envelopes try/except + `frappe.log_error`) ne bloquent **jamais** l'événement porteur en cas d'erreur de calcul.
