# Intégration du cahier de charge dans la logique de programmation

Ce document traduit les écarts relevés dans
[02-CONFORMITE-CAHIER-DE-CHARGE.md](02-CONFORMITE-CAHIER-DE-CHARGE.md) en **phases de développement
ordonnées**, dans la continuité des phases 1 à 8 déjà livrées.

> **Aucun code n'a été modifié pour produire ce dossier.** Conformément à la règle de travail du
> projet, chaque phase ci-dessous n'est ouverte que sur un **« OK Phase N »** explicite, et se
> termine par un `bench --site compliance migrate` suivi de la présentation du diff.

## Principes de conception à respecter (rappel, ils encadrent toutes les phases)

- `due_diligence` reste **en lecture seule** ; toute extension passe par des Custom Field déclarés
  en fixtures dans `contract_te`, et tout accès passe par
  `contract_te/integrations/due_diligence.py`.
- **Jamais d'`eval()`** sur les conditions de règle : dispatch explicite d'opérateurs, comme dans
  `rule_engine.py`.
- **Tout texte visible en français**, et **Frappe-natif d'abord** (workflows, permissions,
  scheduler, Notification Log) avant tout mécanisme maison.
- **L'intégration est à sens unique depuis la Phase 16** : `contract_te` *lit* `due_diligence` pour
  s'en éclairer (dossiers clôturés d'un cocontractant), et rien de plus — plus de création de
  `DD Request`, plus d'étape ni de verrou de due diligence dans le cycle contractuel
  (cf. divergence **D1** dans [02-CONFORMITE-CAHIER-DE-CHARGE.md](02-CONFORMITE-CAHIER-DE-CHARGE.md)).
  Toute phase ultérieure qui voudrait recâbler un déclenchement doit d'abord faire trancher D1.
- **Les deux apps doivent s'installer séparément** : tout appel à `due_diligence` est gardé par
  `is_available()` et se replie sur une liste vide / `None`. Aucun écran, workflow ou règle de
  `contract_te` ne peut dépendre de l'existence d'un dossier de conformité — c'est aussi pourquoi le
  référentiel des cocontractants du portail s'appuie sur le rôle `CT Client` (`contract_te/clients.py`)
  et non sur `DD Client`.
- Le portail doit rester **dissociable** : si `contract_te` tourne sans `due_diligence`, les liens
  de navigation disparaissent proprement. *(Réserve connue et documentée en
  [`WORKFLOW.md:218`](../WORKFLOW.md) : les gabarits de style `v_base_style` / `v_sidebar` /
  `v_table_style` sont encore empruntés à `due_diligence` — à traiter si la dissociation doit
  devenir réelle et pas seulement logique.)*

---

## Phase 9 — Le chaînon demande → contrat *(écart É1)*

**La plus petite phase, et la plus bloquante.** Sans elle, la moitié aval de l'application reste
inatteignable et trois écrans du portail restent vides.

**Ce qu'elle fait** : à l'entrée de la demande dans l'état **« Signée »**, créer automatiquement le
`Contract` correspondant, en reprenant `tiers`, `categorie_contrat`, l'objet, le montant et la
criticité instruite ; positionner le contrat en **« En préparation »** ; renseigner le lien
`contract_request` ; puis générer les échéances de fin de contrat et de dénonciation via
`deadline_engine`.

**Deux décisions à acter avant de coder :**

1. **Le déclencheur** — « Signée » (recommandé : le contrat existe juridiquement dès la signature,
   et « Clôturée » n'est qu'un classement administratif) ou « Clôturée » ?
2. **Les clauses** — le contrat reprend-il les clauses portées par la demande, ou sont-elles
   re-sélectionnées à la préparation ? *(Cette réponse conditionne la Phase 11 : le moteur de
   négociation travaille sur les clauses du contrat.)*

**Effet de bord bienvenu** : cela rend enfin vraie la mention
« Clôturée — demande clôturée (contrat créé) » de [`WORKFLOW.md:57`](../WORKFLOW.md), **aujourd'hui
inexacte**. La ligne devra être corrigée ou honorée — cette phase l'honore.

---

## Phase 10 — Mise à niveau des moteurs existants *(É3, É4, É7)*

Trois ajustements courts sur du code déjà écrit et testé. Regroupés parce qu'ils ne touchent que des
paramètres et des gardes.

- **É4 — paliers J-15 et J-7** : ajouter deux entrées à `deadline_engine.PALIERS`, avec leurs champs
  marqueurs d'idempotence `alerte_j15` / `alerte_j7` sur `Contract Deadline`. Le mécanisme
  anti-double-envoi existe déjà, il n'y a rien à réinventer.
- **É3 — pondérations de risque** : acter §9.3 (aucun changement de code) ou §9.12.3 (repondération
  par `Contract Risk Config`, plus l'ajout d'une dimension *fiscal* si cette table est retenue).
- **É7 — avenants** : rendre le recalcul d'impact **obligatoire avant signature** de l'avenant
  (garde à la transition, sur le modèle de `circuit_is_complete()` qui bloque déjà « Transmettre à
  la signature »).

---

## Phase 11 — Réserves suivies *(É5)*

Aujourd'hui, « Valider sous réserves » n'écrit qu'un texte libre dans `argumentaire` : la réserve
n'engage personne et ne bloque rien. Le cahier de charge (Ch. 2, Acteur 4) en fait un **objet de
suivi** — description, motif, catégorie, responsable, date limite, justificatifs — **bloquant la
signature tant qu'il n'est pas levé**.

Nouveau DocType `Contract Reserve`, lié à `Contract Approval`, plus une garde supplémentaire dans
`approval_circuit` : le circuit n'est complet que si **toutes les réserves sont levées**. Un écran
de levée est à ajouter au portail, réservé aux rôles concernés.

---

## Phase 12 — Bibliothèque contractuelle vivante *(É6)*

La structure du Ch. 3 est **déjà entièrement modélisée** (`Contract Template`, `Contract Clause`,
`Contract Clause Version`, `Contract Template Clause`, `Contract Imposed Clause`) — elle est
simplement **vide**. Cette phase est donc d'abord une phase de **données** puis de **workflow** :

1. peupler un jeu initial de modèles et de clauses (fixtures) ;
2. brancher le moteur d'assemblage SI/ALORS sur `rule_engine.py`, qui sait déjà évaluer des
   conditions sans `eval` ;
3. ajouter la **détection d'incompatibilités entre clauses** et le workflow de gouvernance des
   clauses.

---

## Phase 13 — Moteur de négociation *(É2)* — **le gros morceau**

C'est le Ch. 4 du cahier de charge, p. 78-161 : à lui seul, le tiers du document. Il est
**intégralement absent** du code. À découper en sous-phases, il ne peut pas être livré d'un bloc :

| Sous-phase | Contenu |
|---|---|
| 13a | Espace de négociation par contrat + **versions officielles** |
| 13b | Discussion **par clause** : commentaires à cycle de vie complet |
| 13c | **Propositions / contre-propositions** avec filiation (15 → 15.1 → 15.2) |
| 13d | **Analyse d'impact automatique** d'une proposition |
| 13e | **Arbitrages** escaladés + délégations (dont temporaires) et détection de conflits d'intérêts |
| 13f | **Comparaison intelligente** à 3 niveaux (textuel / structurel / juridique), avec criticité Faible / Modéré / Élevé / **Critique = blocage du workflow** |

Le point 13f a une conséquence directe sur le workflow existant : une divergence jugée *Critique*
doit **empêcher la transition** vers la signature, exactement comme le fait déjà
`circuit_is_complete()`. Le mécanisme de garde est donc réutilisable.

---

## Phase 14 — Archivage probant *(É9)*

Ch. 11. Les champs `hash_document` et `date_archivage` existent sur `Contract` mais **ne sont jamais
alimentés**. À construire : calcul et scellement du **hash SHA-256** du dossier, **horodatage
qualifié**, **legal hold** (blocage de toute modification et de toute purge), et journal
d'auditabilité. C'est la phase qui compte le jour d'un contentieux.

---

## Phase 15 — Assistant de création guidé *(É10)*

Ch. 2, Étape 1 : remplacer le formulaire unique de `/contrat-nouveau` par un **parcours
multi-étapes** avec **brouillon auto-sauvegardé**. Le DocType ne change pas — c'est un travail de
portail. *(Si un écran figma/maquette est fourni, appliquer d'abord
`/.claude/skills/figma-to-code/SKILL.md`, comme l'impose le `CLAUDE.md` du dépôt.)*

---

## Phases 16 et 17 — IA contractuelle *(É8)* et pilotage stratégique *(É11)*

Volontairement en dernier : ce sont des **couches de valeur ajoutée** qui s'appuient sur des données
que le système ne produit pas encore. Un tableau de bord prédictif (Ch. 12) sans historique de
contrats n'a rien à prédire ; une IA de comparaison (Ch. 10) sans moteur de négociation n'a rien à
comparer.

Contrainte à ne jamais perdre de vue, posée par le cahier de charge lui-même : **l'IA n'est jamais
décisionnelle**. Elle recommande, elle explique, et **un humain valide**.

---

## Ordre recommandé, en une ligne

**9** (débloque tout) → **10** (ajustements courts) → **11** et **12** (en parallèle possible) →
**13** (long, découpé) → **14** → **15** → **16/17**.

## Dette déjà connue, à traiter en cours de route

Reprise de [`PROGRESS.md`](../PROGRESS.md) et de [`WORKFLOW.md`](../WORKFLOW.md) — indépendante du
cahier de charge mais à ne pas perdre :

- corriger la mention inexacte « (contrat créé) » de [`WORKFLOW.md:57`](../WORKFLOW.md) — **honorée
  par la Phase 9** ;
- formule de `montant_total_engagement`, non calculée ;
- déclencheurs de risque déclarés mais non branchés ;
- filtrer les seuils d'alerte selon le **type** d'échéance (un préavis de dénonciation et une date
  de livraison n'appellent pas la même anticipation) ;
- configurer le **SMTP sortant** du site (les notifications sont aujourd'hui neutralisées en test) ;
- comptes de rôles manquants : `CT Juriste Senior` et `CT Contract Manager` n'ont pas de compte
  portail dédié ;
- ménage des données de test : `DEM-2026-00001` et le `Tiers` parasite nommé `'` ;
- les phases 1 à 7 ne sont **pas encore committées** (choix assumé, dépôt laissé propre en attente
  de la demande explicite).
