# Conformité au cahier de charge, chapitre par chapitre

Source : « Spécifications fonctionnelles du module gestion des contrats », Version 1.0, rédigé par
Christ YAO (Juriste TIC), AMOAMAN & ASSOCIÉS — 255 pages, 12 chapitres.
Confronté au code de `contract_te` au 13 août 2026 (phases 1 à 8 livrées).

> **Addendum du 22 août 2026 (Phase 16).** Une décision métier écarte volontairement le module de la
> lettre du cahier de charge sur un point : **l'étape de due diligence sort du cycle contractuel**.
> Elle est tracée en « **Divergences assumées** » en fin de document — ce n'est pas un écart à
> résorber, c'est un arbitrage à confirmer.

---

## Verdict d'ensemble

**Le modèle décrit dans [01-MODELE-METIER.md](01-MODELE-METIER.md) est bien celui du cahier de
charge.** Ce n'est pas une ressemblance vague : sur les points structurants, la correspondance est
littérale.

Quatre preuves directes :

1. **Ch. 1 §1.2** — le cycle de vie « commence au besoin métier, pas à la rédaction », et le contrat
   y est décrit comme un **« objet métier vivant »**, distinct de la demande qui l'a fait naître.
2. **Ch. 2, Acteur 1 (Demandeur Métier)** — son tableau de bord comporte **deux rubriques
   séparées** : « Mes demandes contractuelles en cours » **et** « Mes contrats actifs », avec des
   jeux de champs différents. Le cahier de charge sépare donc lui-même les deux notions à l'écran.
3. **Les deux listes de statuts du Ch. 2 sont reprises à l'identique dans le code** :
   - demande : Brouillon, Soumise au Juridique, En cours d'analyse, Informations complémentaires
     demandées, En rédaction, En validation, À signer, Signée, Clôturée, Rejetée ;
   - contrat : En préparation, En cours d'exécution, Suspendu, En renouvellement, Résilié, Expiré,
     Archivé.
4. **Ch. 1 §1.1** — chaque contrat doit disposer de « son propre dossier numérique » contenant *la
   demande initiale*, les analyses précontractuelles, les validations, les négociations, les
   obligations, les incidents, les avenants. La demande est donc bien **une pièce du dossier du
   contrat**, et non le contrat.

La conclusion pratique est double : ce qui est construit est **juste**, et ce qui manque est
**identifiable précisément**. Le tableau ci-dessous fait le partage.

---

## Tableau de conformité

Légende : ✅ conforme · 🟡 partiel · ❌ absent · ⚠️ divergence assumée

| Ch. | Exigence du cahier de charge | État | Où, dans le code |
|---|---|---|---|
| 1 | Cycle démarrant au besoin métier ; contrat = objet vivant | ✅ | `Contract Request` → `Contract`, deux workflows |
| 1 | Dossier numérique unique par contrat | 🟡 | les objets existent et sont liés, mais aucun contrat n'est créé (voir É1) |
| 2 | Statuts de la demande (10) | ✅ | `Contract Request Workflow`, 11 états (+ `Annulée`) |
| 2 | Statuts du contrat (7) | ✅ | `Contract Lifecycle Workflow`, champ `statut` |
| 2 | Assistant de création guidé multi-étapes, brouillon auto-sauvegardé | ❌ | `/contrat-nouveau` est un formulaire unique (É10) |
| 2 | Scoring de criticité /100 du Juriste | ✅ | voir la vérification chiffrée ci-dessous |
| 2 | Déclenchement de la due diligence, score DD pondéré | ⚠️ | **Retiré sur décision métier (Phase 16)** — voir « Divergences assumées ». Le contrat n'ouvre plus de dossier et ne s'y arrête plus ; il en reçoit un *éclairage* en lecture (`integrations/due_diligence.dd_cloturees_pour_tiers`) |
| 2 | Trois décisions : Valider / Rejeter / Valider sous réserve | ✅ | `approval_circuit._DECISIONS` ; rejet ⇒ argumentaire obligatoire ⇒ retour juriste |
| 2 | La **réserve** est un objet suivi (motif, responsable, date limite, justificatifs) et **bloque la signature** | ❌ | aujourd'hui simple texte libre `argumentaire` (É5) |
| 3 | Bibliothèque contractuelle, clause = objet versionné | 🟡 | `Contract Template`, `Contract Clause`, `Contract Clause Version`, `Contract Template Clause`, `Contract Imposed Clause` existent — **0 enregistrement** (É6) |
| 3 | Moteur d'assemblage SI/ALORS, détection d'incompatibilités | 🟡 | `rule_engine.py` couvre les règles SI/ALORS (sans `eval`) ; assemblage documentaire et incompatibilités non couverts |
| 4 | **Moteur de négociation** : versions, commentaires par clause, propositions/contre-propositions avec filiation, arbitrages, comparaison à 3 niveaux | ❌ | **aucun DocType** (É2) — c'est le plus gros écart |
| 5 | Obligations : responsable, partie, date, fréquence, criticité, preuves, conséquences | ✅ | `Contract Obligation` : champs identiques |
| 5 | Suivi des retards, récurrence | ✅ | `deadline_engine.traiter_obligations()` |
| 6 | Incidents : 5 familles ; cycle Déclaration → Qualification → Analyse → Traitement → Validation → Clôture | ✅ | `Contract Incident` + `Contract Incident Type` |
| 7 | Avenants : typologie, analyse d'impact, **recalcul complet avant signature** | 🟡 | `Contract Amendment` existe ; le recalcul obligatoire n'est pas verrouillé (É7) |
| 8 | Surveillance des dates ; alertes **J-180/120/90/60/30/15/7** | 🟡 | `deadline_engine.PALIERS` s'arrête à J-30 : **J-15 et J-7 manquent** (É4) |
| 8 | Évaluation préalable au renouvellement | ❌ | non couvert |
| 9 | Moteur de risques /100, 9 dimensions pondérées | ✅ | pondérations **identiques à §9.3** (vérifié ci-dessous) |
| 9 | Échelle 0-20 / 21-40 / 41-60 / 61-80 / 81-100 | ✅ | seuils en base : 20 / 40 / 60 / 80 |
| 9 | **Explicabilité obligatoire** du score | ✅ | `risk_engine.compute()` retourne par dimension : score, poids, contribution, **facteurs retenus** |
| 9 | Facteurs aggravants/atténuants, recalcul partiel, cartographie | 🟡 | facteurs présents ; cartographie et recalcul partiel absents |
| 10 | IA contractuelle (rédaction, analyse, comparaison, assistant), jamais décisionnelle | ❌ | non implémentée (É8) |
| 11 | Archivage probant : hash SHA-256+, horodatage qualifié, legal hold | 🟡 | champs `hash_document` / `date_archivage` seulement ; ni calcul, ni horodatage, ni legal hold (É9) |
| 12 | Pilotage DG, performance, prédictif, What-if | ❌ | non implémenté (É11) |

---

## Vérifications chiffrées

Les nombres ci-dessous ont été relevés **dans la base du site `compliance`**, pas dans la
documentation — ce sont donc les valeurs réellement appliquées.

### Criticité (Ch. 2, Acteur 2) — conforme

| Critère du cahier de charge | Pts attendus | Règle en base | Pts |
|---|---|---|---|
| Montant > 200M FCFA | 25 | « Montant d'engagement élevé (> 200M FCFA) » | **25** |
| Données personnelles sensibles | 20 | idem | **20** |
| Impact opérationnel critique | 20 | idem | **20** |
| Obligations réglementaires majeures | 15 | « Cumul RGPD + AML + Cybersécurité » | **15** |
| Fournisseur stratégique | 15 | idem | **15** |
| Fournisseur unique | 10 | idem | **10** |
| Hébergement hors UEMOA | 10 | idem | **10** |

Seuils de catégorie en base : **25 / 50 / 75** → correspond exactement au découpage
0-24 *Faible* · 25-49 *Modérée* · 50-74 *Élevée* · 75+ *Critique* du cahier de charge.

*Seule nuance* : le critère « obligations réglementaires majeures » est implémenté sous la forme
d'un **cumul RGPD + AML + Cybersécurité**. C'est une interprétation défendable, à faire confirmer
par le métier — mais le poids (15) est le bon.

### Risque (Ch. 9 §9.3) — conforme

| Dimension | §9.3 | `Contract Risk Config` (défaut) |
|---|---|---|
| Juridique | 20 | **20** |
| Financier | 15 | **15** |
| Opérationnel | 15 | **15** |
| Cybersécurité | 15 | **15** |
| RGPD | 10 | **10** |
| AML / Compliance | 10 | **10** |
| ESG | 5 | **5** |
| Réputationnel | 5 | **5** |
| Fournisseur | 5 | **5** |

**Correspondance parfaite, dimension par dimension.** Ceci lève une réserve inscrite dans
[`WORKFLOW.md:243`](../WORKFLOW.md) — « le mapping des 9 dimensions de risque est une v1 assumée
(brief source absent) ». Le brief source, c'est ce cahier de charge, et le mapping est bon.

> ⚠️ **Un point d'arbitrage subsiste.** Le cahier de charge donne **deux tables de pondération
> différentes** : §9.3 (celle implémentée) et §9.12.3 (juridique 20, financier 20, fiscal 10, cyber
> 15, RGPD 10, AML 10, ESG 5, réputationnel 10 — sans dimension *fournisseur*, avec une dimension
> *fiscal*). Il faut trancher avec le métier laquelle fait foi. Le code n'a pas à changer si §9.3
> est retenue ; si c'est §9.12.3, l'ajustement se fait **par paramétrage** (`Contract Risk Config`)
> pour les poids, mais l'ajout d'une dimension *fiscal* demanderait du code.

---

## Les 11 écarts, par ordre de gravité

| # | Écart | Impact | Effort |
|---|---|---|---|
| **É1** | **Aucun `Contract` n'est jamais créé** — la passerelle demande → contrat est câblée mais jamais empruntée | **Bloquant** : tout l'aval (obligations, échéances, incidents, avenants, risque courant) est inatteignable | Faible |
| **É2** | **Moteur de négociation (Ch. 4) entièrement absent** — versions, commentaires par clause, propositions/contre-propositions, filiation, arbitrages, comparaison | Majeur : c'est le chapitre le plus volumineux du cahier de charge (p. 78-161) | **Élevé** |
| **É3** | Arbitrage §9.3 vs §9.12.3 sur les pondérations de risque | Faible techniquement, mais c'est une **décision métier** à acter | Nul (paramétrage) |
| **É4** | Paliers d'alerte **J-15 et J-7 manquants** | Modéré : les rappels de dernière minute n'existent pas | Très faible |
| **É5** | Les **réserves** ne sont pas des objets suivis et ne bloquent pas la signature | Modéré : « valider sous réserve » n'a aujourd'hui pas d'effet contraignant | Moyen |
| **É6** | `Contract Template` **vide** (0 enregistrement) — la bibliothèque du Ch. 3 est une coquille | Modéré : pas de rédaction assistée possible | Faible (données) |
| **É7** | Avenants : **recalcul complet non verrouillé** avant signature | Modéré | Faible |
| **É8** | **IA contractuelle (Ch. 10)** absente | Confort ; explicitement non décisionnelle dans le cahier de charge | Élevé |
| **É9** | **Archivage probant (Ch. 11)** : hash, horodatage qualifié, legal hold | Fort en cas de contentieux | Moyen |
| **É10** | `/contrat-nouveau` n'est pas l'**assistant guidé multi-étapes** du Ch. 2 | Ergonomie | Moyen |
| **É11** | **Pilotage stratégique / prédictif (Ch. 12)** absent | Direction générale | Élevé |

Le séquencement proposé pour résorber ces écarts est dans
[03-PLAN-INTEGRATION.md](03-PLAN-INTEGRATION.md).

---

## Divergences assumées

À distinguer des écarts ci-dessus : un écart est du périmètre non construit, une divergence est un
choix métier de **ne pas** construire ce que le cahier de charge décrit.

### D1 — L'étape de due diligence sort du cycle contractuel *(Ch. 2 et §5.3 — Phase 16)*

**Ce que prévoit le cahier de charge.** Un état « En Due Diligence » dans le cycle du contrat,
déclenché automatiquement par des seuils (montant d'engagement ≥ 50 M FCFA, tiers jamais
contractualisé, durée supérieure à 5 ans), bloquant la rédaction tant que le dossier n'est pas
clôturé, avec un **NO GO** bloquant définitivement sauf dérogation.

**Ce qui est en place.** Rien de tout cela. Sur instruction métier — « *on ne fait pas d'analyse de
due diligence dans le contrat* » — ont été supprimés : l'état, ses deux transitions, la condition
`dd_requise` sur « Passer en rédaction », le champ `dd_requise` lui-même, le déclenchement
automatique, le verrou de progression et les trois `Contract Rule` de seuil.

**Ce qui le remplace.** Un **éclairage**, jamais un verrou :

- sur `/demande?name=…`, une carte liste **tous** les dossiers de due diligence clôturés du
  cocontractant, quels que soient leur type et leur criticité (décision, score résiduel, catégorie,
  réserves, date de clôture) ;
- à l'entrée de la demande en « Soumise au Juridique », une cloche et un e-mail préviennent les
  `CT Juriste Senior` et `CT Manager Juridique` qu'un tel dossier existe.

Le juriste se fait ainsi une idée ; la décision reste la sienne, et le contrat n'attend rien.

**Ce qui subsiste du lien.** Un dossier peut toujours être **explicitement rattaché** à un contrat
(`Contract.dd_request`) : la fiche l'affiche alors en lecture seule, sous la mention « information
de conformité, reportée pour mémoire : elle ne conditionne aucune étape du contrat », et la règle
« Clauses renforcées — GO sous réserve DD » continue de s'appliquer. Ce rattachement est manuel.

**Deuxième motif, structurant.** Les deux applications doivent pouvoir s'installer séparément. Tant
que le cycle contractuel contenait une étape de due diligence, `contract_te` seule était un produit
incomplet. Elle ne l'est plus : tout accès à `due_diligence` passe par `is_available()` et se replie
en silence.

**À confirmer par le métier :** cette divergence est-elle définitive, ou faut-il réintroduire un
déclenchement — éventuellement manuel, à l'initiative du juriste, plutôt qu'automatique par seuils ?

---

## Ce qu'il faut retenir

Le cœur métier — **le modèle d'objets, les deux cycles de vie, le scoring de criticité, le circuit
de validation, le moteur de risques et son explicabilité, les obligations** — est **conforme au
cahier de charge, y compris dans les chiffres**. Ce n'est pas une conformité approximative : les
sept règles de criticité et les neuf pondérations de risque tombent exactement juste.

Ce qui manque n'est pas une erreur de conception, c'est **du périmètre non encore construit** : le
chaînon de bascule vers le contrat (É1, petit et bloquant), puis le grand chapitre absent de la
négociation (É2).

Et ce qui a été **retiré** l'a été sciemment : l'étape de due diligence (D1) n'est pas un oubli, c'est
un arbitrage métier — le contrat s'éclaire de la conformité, il ne l'instruit pas.
