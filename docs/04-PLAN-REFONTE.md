# Refonte : le workflow appartient au contrat

Plan de référence des **phases 10 à 15**, arbitré avec le métier le 2026-08-21. Il remplace, pour
tout ce qu'il recouvre, les phases 10-17 esquissées dans
[03-PLAN-INTEGRATION.md](03-PLAN-INTEGRATION.md).

> Règle de travail inchangée : **une phase n'est ouverte que sur un « OK Phase N » explicite**, et se
> termine par `bench --site compliance migrate`, présentation du diff, puis attente.
> `due_diligence` reste en **lecture seule**. Jamais d'`eval()`. Tout texte visible en français.

---

## 0. Le changement de modèle, en une image

Le constat de départ : **on ne signe pas une demande, on signe un contrat.** Aujourd'hui le cycle
complet (analyse → DD → rédaction → validation → signature) vit sur `Contract Request`, et le
`Contract` n'apparaît qu'à la toute fin, une fois tout joué. C'est l'inverse qu'il faut.

```
AVANT                                     APRÈS
─────                                     ─────
Contract Request  (11 états)              Contract Request  (4 états)
  Brouillon                                 Brouillon
  Soumise au Juridique                      Soumise au Juridique
  En cours d'analyse                        Prise en charge      ── terminal
  Informations complémentaires              Rejetée              ── terminal
  En Due Diligence
  En rédaction                            Contract  (13 états + Rejeté)
  En validation                             En instruction        ◄── créé ici
  À signer                                  Informations complémentaires demandées
  Signée                                    En Due Diligence
  Clôturée                                  En rédaction
  Rejetée                                   En validation
                                            En attente de signature   ◄── PDF + espace client
Contract  (7 états)                         Signé
  En préparation   ◄── créé ici             En cours d'exécution      ◄── obligations générées
  En cours d'exécution                      Suspendu
  Suspendu                                  En renouvellement
  En renouvellement                         Résilié
  Résilié                                   Expiré
  Expiré                                    Archivé
  Archivé                                   Rejeté
```

**La demande redevient ce qu'elle est** : un formulaire de besoin, soumis puis clos. **Le contrat
devient le dossier vivant** — il naît au moment où le juriste prend le dossier en charge et choisit
un modèle dans la bibliothèque, et il porte tout le reste de sa vie.

---

## Phase 10 — Rôles, soumission et champs conditionnels

*Petite, sans risque, indépendante du reste. Elle nettoie le terrain avant la bascule.*

### 10.1 Rôle `CT Analyste` (remplace l'usage de `DD Analyste`)

`DD Analyste` est aujourd'hui le seul rôle `due_diligence` utilisé côté contrat **sans jouer aucune
étape de circuit** : simple lecture sur `Contract Request` + filtre `dd_requise = 1` dans
[`permissions.py:28`](../contract_te/contract_te/permissions.py). L'analyste des due diligences et
l'analyste contractuel ne sont pas la même personne.

Le précédent existe déjà : `DD Juridique` (juriste DD) n'a jamais été réutilisé — on a créé
`CT Juriste Senior`. On applique la même règle.

- Nouveau `Role` `CT Analyste` en fixture (`desk_access = 1`), **portée : lecture transverse
  uniquement**.
- DocPerm `read` (sans write/create/submit) sur `Contract Request`, `Contract`, `Contract Approval`,
  `Contract Obligation`, `Contract Deadline`, `Contract Incident`, `Contract Risk Assessment`,
  `Tiers`.
- `permissions.py` : `CT Analyste` rejoint `_ROLES_PORTEFEUILLE` (il voit tout) ; la branche
  `DD Analyste` est **supprimée**, `DD Analyste` disparaît des DocPerm de `Contract Request`.
- `portal_common.py` : entrée dans `ROLE_LABELS` (« Analyste contractuel ») et dans `_NAV_PAR_ROLE`
  avec `_NAV_COMPLET − {"contrat-nouveau"}` — il consulte, il ne crée pas.

### 10.2 Le créateur soumet, quel que soit son rôle

Aujourd'hui deux verrous se contredisent : le portail autorise les 4 rôles CT à créer
(`api._ROLES_CREATION`), mais le DocPerm `create` n'existe que pour `CT Demandeur Métier` et la
transition « Soumettre au juridique » n'est ouverte qu'à lui. Un juriste qui crée une demande depuis
le portail ne peut donc pas la soumettre.

- DocPerm `create` accordé aux 4 rôles CT sur `Contract Request` (`if_owner` conservé pour le
  demandeur métier).
- Transition « Soumettre au juridique » dupliquée pour chaque rôle CT, avec la condition
  `doc.owner == frappe.session.user` — **c'est le créateur qui soumet**, pas n'importe quel porteur
  du rôle. (`frappe.session` est exposé dans les globals sûrs de l'évaluation des conditions de
  workflow ; à vérifier au moment du câblage, repli sur `doc.demandeur`.)

### 10.3 Champs conditionnellement obligatoires (RGPD)

Sur `Contract Request`, section « Données traitées » :

| Déclencheur | Devient obligatoire |
|---|---|
| `transferts_internationaux` coché | `reglementations` **et** `categories_donnees` |
| `pays_hebergement` renseigné | `reglementations` **et** `categories_donnees` |

Double implémentation, comme partout ailleurs dans l'app :
- `mandatory_depends_on` sur les deux champs, pour le retour immédiat dans le Desk ;
- garde serveur dans `ContractRequest.validate()`, parce que le portail écrit en
  `ignore_permissions` et que `mandatory_depends_on` ne couvre pas les `Table MultiSelect` de façon
  fiable.
- Le formulaire `/contrat-nouveau` applique la même règle côté navigateur (message explicite plutôt
  qu'un `frappe.throw` brut).

---

## Phase 11 — La bibliothèque contractuelle

*Prérequis de la Phase 13 : sans bibliothèque, rien à choisir à la prise en charge.*

`Contract Template` existe et n'a **jamais été alimenté** (0 enregistrement). Le contenu d'un modèle
n'est pas un bloc de texte : c'est un **assemblage ordonné de `Contract Clause`**
(`Contract Template Clause` : `clause`, `ordre`, `obligatoire`), chaque clause portant son propre
`texte` (Text Editor) et sa `negociabilite`. Le modèle retenu — **trames structurées à clauses
réelles**.

### 11.1 Corpus de clauses

Aujourd'hui : **7 clauses**, toutes des clauses *renforcées* imposées par les règles DD (DPA,
transferts, sécurité, audit, résiliation, conformité, cyber). Il manque tout le socle contractuel
ordinaire.

À produire : **~60 `Contract Clause`** en fixtures, réparties par `categorie` (Générale, Financière,
Responsabilité, Conformité, Données, Résiliation, …), chacune avec :
- un `texte` juridique court mais véritable, à **variables Jinja** (`{{ tiers }}`, `{{ montant }}`,
  `{{ duree_mois }}`, `{{ date_prise_effet }}`, `{{ entreprise }}`) ;
- `negociabilite`, `niveau_risque`, `version`, `statut = Validée`.

> ⚠️ Le texte produit est une **base de travail rédigée par l'outil, pas un conseil juridique**. Le
> `statut` reste modifiable et le `validateur` de chaque clause doit être renseigné par un juriste
> avant usage réel. À dire explicitement dans l'écran de bibliothèque.

### 11.2 Les 27 modèles

**3 modèles par `Contract Category`**, pour les 9 catégories existantes (SaaS, Prestation de
services, Fourniture de biens, Sous-traitance, Partenariat, Bail immobilier, Consultant, Licence
logicielle, Autre). La déclinaison en trois suit une logique constante :

| Variante | Profil |
|---|---|
| **Standard** | Le cas courant, équilibré |
| **Renforcé** | Données personnelles / criticité élevée : DPA, audit, sécurité, réversibilité |
| **Simplifié** | Faible montant, courte durée, engagement limité |

Soit `9 × 3 = 27` `Contract Template` en fixtures, chacun avec 10-15 `Contract Template Clause`
ordonnées.

### 11.3 Écran portail

Nouvelle page `/contrats-bibliotheque` (contrôleur `contrats_bibliotheque.py` — **underscore
obligatoire**, cf. le piège documenté) : modèles filtrables par catégorie, aperçu des clauses,
lecture pour tous les rôles CT, écriture pour `CT Juriste Senior` / `CT Manager Juridique`.

---

## Phase 12 — La bascule du workflow sur le contrat

*Le cœur de la refonte. Toutes les autres phases en dépendent ou s'y appuient.*

### 12.1 `Contract Request Workflow` réduit à 4 états

| État | `doc_status` | Sens |
|---|---|---|
| `Brouillon` | 0 | Saisie du besoin |
| `Soumise au Juridique` | 1 | Envoyée, en file d'attente du juridique |
| `Prise en charge` | 1 | **Terminal** — un `Contract` a été créé, la demande est close |
| `Rejetée` | 1 | **Terminal** — le juridique refuse d'instruire |

Transitions : `Soumettre au juridique` (créateur, cf. 10.2) · `Prendre en charge` (CT Juriste
Senior, **crée le contrat**) · `Rejeter la demande` (CT Juriste Senior).

Les 7 états supprimés (`En cours d'analyse`, `Informations complémentaires demandées`,
`En Due Diligence`, `En rédaction`, `En validation`, `À signer`, `Signée`, `Clôturée`) migrent
**tels quels** sur le contrat — les `Workflow State` correspondants sont conservés en fixtures, ils
changent simplement de workflow.

### 12.2 `Contract Lifecycle Workflow` étendu à 13 états

| # | État | `doc_status` | Éditeur | Ce qui s'y joue |
|---|---|---|---|---|
| 1 | `En instruction` | 0 | CT Juriste Senior | Le contrat vient d'être créé depuis un modèle |
| 2 | `Informations complémentaires demandées` | 0 | CT Juriste Senior | Le demandeur (owner de la demande) est notifié et répond |
| 3 | `En Due Diligence` | 0 | CT Juriste Senior | Mission DD déclenchée, **verrou de progression** |
| 4 | `En rédaction` | 0 | CT Juriste Senior | Adaptation des clauses, négociation |
| 5 | `En validation` | 1 | CT Manager Juridique | **Circuit `Contract Approval`** généré ici |
| 6 | `En attente de signature` | 1 | CT Contract Manager | **PDF + espace client** (Phase 15) |
| 7 | `Signé` | 1 | CT Contract Manager | Contrat signé revenu et vérifié |
| 8 | `En cours d'exécution` | 1 | CT Contract Manager | **Obligations générées** (Phase 14) |
| 9 | `Suspendu` | 1 | CT Manager Juridique | |
| 10 | `En renouvellement` | 1 | CT Contract Manager | |
| 11 | `Résilié` | 1 | CT Manager Juridique | |
| 12 | `Expiré` | 1 | CT Contract Manager | |
| 13 | `Archivé` | 1 | System Manager | |
| — | `Rejeté` | 1 | CT Manager Juridique | Terminal, depuis l'instruction ou la validation |

La bascule `doc_status 0 → 1` se fait à l'entrée en **`En validation`** : tant qu'on rédige, le
document reste modifiable ; une fois le circuit lancé, il est figé et seuls les champs
`allow_on_submit` bougent.

> **Piège Frappe déjà payé, à ne pas reproduire** : `validate()` n'est **pas** rejoué après
> `docstatus = 1`. Tout verrou portant sur les transitions ≥ 5 doit vivre dans
> `before_update_after_submit()`. Et `before_workflow_action` **n'existe pas côté serveur**.

### 12.3 Ce qui déménage de la demande vers le contrat

| Mécanisme | Aujourd'hui | Après |
|---|---|---|
| **Criticité** (`criticality_engine`) | calculée et stockée sur `Contract Request` | **reste calculée sur la demande** (ses champs y sont), puis **reportée** sur le contrat à la création (`score_criticite`, `categorie_criticite`, `detail_criticite` ajoutés à `Contract`) |
| **Circuit de validation** (`approval_circuit`) | `Contract Approval.contract_request` | champ `contrat` ajouté ; le circuit se construit à l'entrée du **contrat** en `En validation` ; `circuit_is_complete()` verrouille « Transmettre à la signature » |
| **Déclenchement DD** (`integrations/due_diligence`) | à l'entrée de la demande en `En Due Diligence` | à l'entrée du **contrat** dans ce même état ; `DD Request.contrat_lie` (Custom Field) devient le lien principal, `sync_dd_result` écrit sur le contrat |
| **Verrou DD** (`_verrou_due_diligence`) | `ContractRequest` | `Contract` — mêmes règles, y compris la dérogation DG sur NO GO |
| **Moteurs risque / échéances** | déjà sur `Contract` | inchangés |
| **Génération du contrat** (`contract_lifecycle_engine`) | à l'entrée en `Signée` | à la **prise en charge**, avec choix du modèle (Phase 13) |

### 12.4 Portail

- `/demande?name=` devient une **fiche de besoin en lecture**, avec un lien proéminent vers le
  contrat issu de la demande. Plus aucune action de workflow au-delà de la soumission.
- `/contrat?name=` devient **l'écran de travail principal** : stepper 13 états, barre d'actions de
  workflow, circuit de validation, criticité, DD, clauses, risque, échéances, obligations.
- `/contrats-demandes` devient la **file d'attente du juridique** (les demandes `Soumise au
  Juridique` en tête, avec le bouton « Prendre en charge »).

### 12.5 Reprise des données existantes

Volume réel en base : **2 `Contract Request`**, **1 `Contract`**, **1 `Contract Approval`**. Un
`patch` de reprise suffit :

| Existant | Devient |
|---|---|
| `DEM-2026-00001` (`Clôturée`) | `Prise en charge`, rattachée à `CTR-2026-00001` |
| `DEM-2026-00002` (`Soumise au Juridique`) | inchangée |
| `CTR-2026-00001` (`En préparation`) | `En instruction` |
| `Contract Approval` orphelin | `contrat = CTR-2026-00001` |

---

## Phase 13 — Prise en charge : créer le contrat depuis la bibliothèque

C'est le geste qui remplace l'ancienne création automatique.

Depuis la file d'attente, le juriste ouvre une demande `Soumise au Juridique` et arrive sur un écran
de prise en charge (`/contrat-preparer?demande=`) qui :

1. rappelle le besoin instruit (objet, tiers, montants, criticité calculée, DD requise ou non) ;
2. affiche **la bibliothèque filtrée sur la `categorie_contrat` de la demande** — les 3 modèles de
   cette catégorie, avec leurs clauses en aperçu ;
3. laisse **trois voies** :
   - **partir d'un modèle** → les `Contract Template Clause` sont instanciées en
     `Contract Clause Instance` (`texte_final` = texte de la clause avec variables résolues,
     `origine = Auto`, `version_clause` figée) ;
   - **partir d'un modèle et l'adapter** → même instanciation, puis édition clause par clause
     (`origine` bascule à `Négociée` dès qu'un texte est modifié) ;
   - **partir de zéro** → contrat vide, clauses ajoutées à la main depuis le catalogue ;
4. crée le `Contract` en `En instruction`, ajoute les **clauses imposées** par les Contract Rule
   (mécanisme existant `append_clauses_imposees_depuis_regles`, transposé), et fait passer la demande
   en `Prise en charge`.

`contract_lifecycle_engine.creer_contrat_depuis_demande()` est réécrit autour de ce parcours et reste
**idempotent** (une demande ne donne jamais deux contrats).

---

## Phase 14 — Les obligations naissent du contrat

Aujourd'hui une `Contract Obligation` ne se crée qu'à la main
(`api.ajouter_obligation`). Elle porte pourtant déjà un champ `clause_source` (Link vers
`Contract Clause`) : le modèle de données anticipait la génération, personne ne l'a branchée.

- Nouveau child table **`Contract Clause Obligation`** sur `Contract Clause` : `libelle`,
  `partie` (Notre entreprise / Cocontractant), `frequence`, `delai_jours` (compté depuis la prise
  d'effet), `criticite`, `preuves_attendues`, `consequences_non_respect`.
- Les clauses du corpus (Phase 11) portent ces obligations types — une clause « Reporting mensuel »
  génère une obligation mensuelle, une clause « Assurance RC professionnelle » génère une obligation
  annuelle avec attestation en preuve.
- **Génération à l'entrée du contrat en `En cours d'exécution`** : pour chaque
  `Contract Clause Instance`, on matérialise les obligations de sa clause source
  (`date_execution = date_prise_effet + delai_jours`, `responsable` = le `CT Contract Manager` du
  dossier par défaut). **Idempotent** — on ne régénère jamais une obligation déjà créée pour le
  couple (contrat, clause, libellé).
- Le moteur d'échéances (Phase 6) prend le relais sans modification : retards, récurrence et
  notifications fonctionnent déjà.

---

## Phase 15 — PDF, espace client et retour de signature

*La plus grosse phase. Elle s'ouvre sur l'état `En attente de signature`.*

> **Livrée le 2026-08-22** — voir [`PROGRESS.md` § Phase 15](../PROGRESS.md). Deux écarts assumés
> avec ce qui est spécifié ci-dessous :
> 1. **Pas de Print Format** mais un fichier de gabarit (`templates/pdf/contrat.html`) rendu par
>    `frappe.render_template` puis converti par `get_pdf` : une mise en page de plusieurs centaines
>    de lignes tient mal dans le champ `html` d'une fixture, et le rendu Print Format traîne avec lui
>    l'en-tête de lettre et les styles d'impression du Desk. Bénéfice de côté : le **même** gabarit
>    sert l'aperçu écran du client, donc aucune divergence entre ce qu'on lit et ce qu'on signe.
> 2. **L'identité de l'entreprise ne vient pas de `Website Settings`** en premier mais d'un DocType
>    Single **`Contract Settings`** (raison sociale, forme juridique, capital, RCCM, NIF, siège,
>    logo, mentions de pied, signataire). `Website Settings` ne porte ni RCCM ni siège — un contrat
>    en a besoin. Le repli sur `Website Settings.app_logo` / `app_name` reste en second, et la
>    constante `ENTREPRISE_PAR_DEFAUT` en dernier : aucun chemin ni aucune raison sociale en dur.

### 15.1 Le PDF du contrat

- **Print Format** `Contrat` (Jinja + `frappe.utils.pdf.get_pdf`), en-tête portant le **logo de
  l'entreprise** lu dans `Website Settings.app_logo`
  (aujourd'hui `/files/Nouveau_logo_AMOAMAN_2025-removebg-preview.png`) — pas de chemin codé en dur.
- Contenu : identification des parties (nous / le `Tiers`), objet, durée et dates, montant,
  **les clauses dans l'ordre** (`Contract Clause Instance.texte_final`, variables résolues), bloc
  signatures (`Contract Signataire`), pied de page avec la référence `CTR-…` et la pagination.
- Le PDF est **figé** à la transmission : généré une fois, attaché au contrat (`File`), avec son
  empreinte **SHA-256** stockée dans `hash_document` (champ existant, jamais alimenté). Ce qu'on
  envoie au client et ce qu'on relit plus tard sont ainsi prouvablement le même document.

### 15.2 Rôle et espace client

- Nouveau `Role` **`CT Client`**, `desk_access = 0` — étanche vis-à-vis de `DD Client`, pour qu'un
  cocontractant purement contractuel n'hérite jamais d'un rôle due diligence.
- Compte créé depuis le contact du `Tiers` à la transmission, **e-mail d'invitation** contenant le
  lien du contrat. Connexion par la page partagée `/vconnexion`.
- Deux pages `www/` — routes explicites pour ne pas entrer en collision avec le préfixe `c*` déjà
  détenu par `due_diligence` sur le même site, contrôleurs en **underscore** :

| Route | Contrôleur | Contenu |
|---|---|---|
| `/signature-accueil` | `signature_accueil.py` | Les contrats qui attendent la signature de ce client, et l'historique des signés |
| `/signature-contrat?name=` | `signature_contrat.py` | Le contrat en lecture, **téléchargement du PDF**, **dépôt du contrat signé**, suivi de l'état |

- Cloisonnement strict : un `CT Client` ne voit que les contrats dont le `Tiers` est le sien, en
  lecture seule, et **jamais** la criticité, le score de risque, la due diligence ni le circuit
  interne de validation. À poser dans `permission_query_conditions` **et** dans le contrôleur — pas
  seulement dans le gabarit.

### 15.3 Le retour

1. Le client dépose le contrat signé (électroniquement ou scanné) — `Attach` sur le contrat, champ
   `allow_on_submit` puisque le document est alors `docstatus = 1`.
2. Le `CT Contract Manager` est notifié (cloche + realtime + e-mail best-effort, canaux existants
   d'`approval_circuit._cloche`).
3. Il vérifie, renseigne `date_signature` et les `Contract Signataire`, et joue
   **« Confirmer la signature »** → `Signé`, puis **« Activer le contrat »** → `En cours
   d'exécution`, ce qui déclenche la génération des obligations (Phase 14).
4. Le moteur de risques et le moteur d'échéances prennent le relais, comme aujourd'hui.

---

## Ordre et dépendances

```
10 (rôles, soumission, champs)      ── indépendante, peut passer en premier
      │
11 (bibliothèque : clauses + 27 modèles)
      │
12 (BASCULE DU WORKFLOW)            ── le cœur ; 13, 14, 15 en dépendent
      ├── 13 (prise en charge depuis un modèle)   ← a besoin de 11 et 12
      ├── 14 (obligations depuis les clauses)     ← a besoin de 11 et 12
      └── 15 (PDF + espace client + retour)       ← a besoin de 12
```

## Dette existante à traiter au passage

Reprise de [PROGRESS.md](../PROGRESS.md) et [03-PLAN-INTEGRATION.md](03-PLAN-INTEGRATION.md) :

- `PROGRESS.md` et `WORKFLOW.md` sont **en retard sur le code** (ils s'arrêtent à la phase 7 alors
  que 8 et 9 sont livrées, et ne mentionnent ni les 4 écrans de suivi d'exécution du portail ni le
  patch d'atterrissage post-connexion). À remettre à jour en fin de Phase 12.
- `montant_total_engagement` n'est calculé nulle part → criticité et risque se replient sur
  `montant_estime`. La bascule sur le contrat est le bon moment pour trancher la formule.
- Déclencheurs de risque déclarés mais non branchés : Avenant, Renouvellement, Évolution
  réglementaire, Recalcul planifié.
- Paliers d'alerte d'échéance non filtrés par type (J-180 n'a pas de sens pour une révision
  tarifaire).
- SMTP sortant non configuré : les e-mails sont neutralisés, la cloche fonctionne.
- Données de test à nettoyer : le `Tiers` parasite nommé `'`.
- Comptes portail manquants pour `CT Juriste Senior` et `CT Contract Manager` — bloquant pour
  tester les phases 12 et 13 de bout en bout.
