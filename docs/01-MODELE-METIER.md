# Le modèle métier : demande, contrat, obligation

Ce document répond à une question simple et légitime : *tout ce que j'ai fait jusqu'ici concernait la
demande contractuelle — mais alors, le contrat, c'est quoi ?*

---

## 1. Deux objets, deux vies

L'application manipule **deux objets centraux qu'il ne faut jamais confondre**.

| | **Contract Request** (la demande) | **Contract** (le contrat) |
|---|---|---|
| Ce que c'est | Le **dossier d'instruction** d'un besoin | **L'engagement signé** lui-même |
| La question posée | « **Devons-nous** nous engager ? À quelles conditions ? » | « **Qu'avons-nous signé**, et le respectons-nous ? » |
| Qui la porte | Le Demandeur Métier, puis le Juridique | Le Contract Manager, puis toute l'entreprise |
| Durée de vie | Quelques semaines | Plusieurs **années** |
| Ce qui la termine | Une **décision** (signer / renoncer) | Une **fin** (expiration, résiliation, archivage) |
| Workflow | `Contract Request Workflow`, **11 états**, champ `workflow_state` | `Contract Lifecycle Workflow`, **7 états**, champ `statut` |

**L'analogie qui marche** : la demande est le *dossier de montage d'un prêt* (on rassemble les
pièces, on analyse, on décide) ; le contrat est *le prêt lui-même* (il court, il faut le rembourser,
il peut être renégocié, il finit un jour).

Une fois la demande « Clôturée », **son travail est fini**. Elle ne « devient » pas le contrat : elle
**donne naissance** au contrat, puis reste au dossier comme pièce justificative — la trace de
*pourquoi* on s'est engagé.

### Les 11 états de la demande

`Brouillon` → `Soumise au Juridique` → `En cours d'analyse` → (`Informations complémentaires
demandées`) → `En rédaction` → `En validation` → `À signer` → `Signée` → `Clôturée`
— avec deux issues négatives possibles : `Rejetée`, `Annulée`.

### Les 7 états du contrat

`En préparation` → `En cours d'exécution` → (`Suspendu` / `En renouvellement`) → `Résilié` /
`Expiré` → `Archivé`.

Remarquez que **les deux listes ne se ressemblent pas du tout** : c'est le signe le plus net qu'il
s'agit de deux objets différents. On ne « suspend » pas une demande, on ne « rejette » pas un
contrat signé.

---

## 2. La preuve par les champs

Ce ne sont pas deux copies du même formulaire. Voici les champs qui **n'existent que sur le
contrat**, parce qu'ils n'ont aucun sens avant la signature :

```
date_signature, date_prise_effet, date_expiration,
montant_engage, montant_consomme, reste_a_engager,
signataires, clauses, version_courante, hash_document,
score_risque_courant, niveau_risque_courant, historique_risque,
date_archivage
```

Autrement dit : **une demande n'a pas de date de signature, pas de montant consommé, pas de
signataires, pas de clauses négociées.** Elle n'en a pas besoin. Le contrat, si.

Inversement, le contrat **hérite** de la demande ce qui a été instruit en amont — via le champ de
liaison `contract_request` et deux `fetch_from` (`tiers`, `categorie_contrat`) définis dans
[`contract.json`](../contract_te/contract_te/doctype/contract/contract.json). Le lien existe donc
déjà dans le modèle de données.

---

## 3. Les objets satellites : ils appartiennent **au contrat**, jamais à la demande

C'est le point qui explique pourquoi vos écrans « Obligations », « Échéances » et « Incidents »
sont vides.

| Objet | Ce que c'est, en une phrase | Exemple concret |
|---|---|---|
| **Contract Obligation** | Une **promesse précise** contenue dans le contrat, avec un responsable, une date, une preuve attendue | « Le prestataire livre le rapport d'audit **avant le 31 mars**, preuve = PV de recette » |
| **Contract Deadline** | Une **date à ne pas rater** dans la vie du contrat | « Dénonciation tacite au **30 septembre**, sinon reconduction automatique pour 3 ans » |
| **Contract Incident** | Un **manquement constaté** pendant l'exécution | « Fuite de données chez le prestataire le 12 juin » |
| **Contract Amendment** | Un **avenant** : le contrat change en cours de route | « Le montant passe de 150M à 220M FCFA » |
| **Contract Approval** | Une **étape du circuit de validation** de la demande | « Le RSSI doit valider avant transmission à la signature » |

**Les quatre premiers portent tous un champ `contrat`. Aucun ne porte de champ `demande`.**

C'est une règle de conception, pas un hasard : on ne peut pas être en retard sur une obligation
qu'on ne s'est pas encore engagé à tenir. Tant qu'il n'y a pas de contrat signé, il n'y a
mécaniquement ni obligation, ni échéance, ni incident.

Seul **Contract Approval** est rattaché à la demande — parce que la validation, elle, se joue *avant*
la signature.

---

## 4. L'état réel du système aujourd'hui

Relevé en base, sur le site `compliance` :

```
Contract Request        : 1     → DEM-2026-00001 « moi », état « Clôturée », criticité Faible
Contract Approval       : 1
Contract                : 0     ←  ici
Contract Obligation     : 0
Contract Deadline       : 0
Contract Incident       : 0
Contract Amendment      : 0
Contract Risk Assessment: 0
Contract Template       : 0
```

Vous avez donc parcouru **tout le cycle amont** — de la saisie du besoin jusqu'à la clôture, en
passant par le circuit de validation — et c'est un parcours complet et fonctionnel.

Mais **aucun contrat n'a été créé**, et les écrans d'exécution n'ont donc rien à afficher. Les trois
contrôleurs concernés l'anticipent d'ailleurs proprement, chacun se terminant par :

```python
context.aucun_contrat = not frappe.db.count("Contract")
```

Ils ne sont pas cassés : ils sont **vides parce que l'aval n'a pas encore commencé**.

---

## 5. Le chaînon manquant, identifié

La passerelle demande → contrat est **câblée mais jamais empruntée**.

- Le champ de liaison existe (`contract_request` sur `Contract`), les `fetch_from` existent, le
  champ est même indexé dans les `search_fields` du DocType.
- Mais **aucune ligne de code ne crée jamais un `Contract`**. Recherche exhaustive dans l'app :

  ```
  grep -rn 'new_doc("Contract")|get_doc({"doctype": "Contract"' --include=*.py contract_te/
  → 0 résultat
  ```

Conséquence directe : [`WORKFLOW.md:57`](../WORKFLOW.md) affirme *« Clôturée — demande clôturée
(contrat créé) »*. **Cette parenthèse est fausse aujourd'hui** : rien ne crée le contrat. C'est une
promesse de la documentation que le code ne tient pas encore.

C'est l'objet de la **Phase 9** proposée dans [03-PLAN-INTEGRATION.md](03-PLAN-INTEGRATION.md) : à
l'entrée dans l'état « Signée », créer automatiquement le `Contract` à partir de la demande, et
basculer ainsi le dossier de l'amont vers l'aval.

---

## 6. Le cycle complet, vu de haut

```
   BESOIN MÉTIER
        │
        ▼
┌───────────────────────────────────────────────┐
│  CONTRACT REQUEST — « devons-nous signer ? »  │   quelques semaines
│  Brouillon → Analyse → Rédaction →            │
│  Validation (Contract Approval) → Signée      │
└───────────────────┬───────────────────────────┘
                    │  ◄── PHASE 9 : le chaînon à construire
                    ▼
┌───────────────────────────────────────────────┐
│  CONTRACT — « qu'avons-nous signé ? »         │   plusieurs années
│  En préparation → En cours d'exécution →      │
│  … → Expiré → Archivé                         │
│                                               │
│   ├── Contract Obligation   (qui fait quoi)   │
│   ├── Contract Deadline     (quand)           │
│   ├── Contract Incident     (ce qui a raté)   │
│   ├── Contract Amendment    (ce qui a changé) │
│   └── Contract Risk Assessment (le risque)    │
└───────────────────────────────────────────────┘
```

Tout ce qui est au-dessus du chaînon est **livré et testé** (phases 1 à 8). Tout ce qui est en
dessous **existe en modèle de données mais n'a jamais été alimenté**.
