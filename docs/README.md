# Documentation fonctionnelle — `contract_te`

Ce dossier explique **ce que fait l'application et pourquoi**, en regard du cahier de charge
« Spécifications fonctionnelles du module gestion des contrats » (Version 1.0, AMOAMAN & ASSOCIÉS).

> **Confidentialité** — le cahier de charge source est marqué *« Document confidentiel — propriété
> intellectuelle exclusive d'AMOAMAN & ASSOCIÉS »*. Les documents de ce dossier en citent des
> exigences pour justifier des choix techniques ; ils ne le reproduisent pas et restent internes au
> dépôt.

## Sommaire

| Document | À lire quand… |
|---|---|
| [01-MODELE-METIER.md](01-MODELE-METIER.md) | vous vous demandez ce qu'est une **demande**, un **contrat**, une **obligation**, une **échéance**, un **incident**, un **avenant** — et pourquoi ce sont des objets différents |
| [02-CONFORMITE-CAHIER-DE-CHARGE.md](02-CONFORMITE-CAHIER-DE-CHARGE.md) | vous voulez savoir, chapitre par chapitre, **ce qui est déjà conforme** au cahier de charge et **ce qui manque** |
| [03-PLAN-INTEGRATION.md](03-PLAN-INTEGRATION.md) | vous voulez la **suite du chantier** : les phases restantes pour couvrir le cahier de charge, dans l'ordre |
| [04-PLAN-REFONTE.md](04-PLAN-REFONTE.md) | vous cherchez le raisonnement derrière la **refonte du cycle** (la bascule du workflow sur le contrat, phases 12 et suivantes) |

Documents connexes, à la racine de l'app :

- [`../WORKFLOW.md`](../WORKFLOW.md) — les deux workflows, état par état, transition par transition
- [`../PROGRESS.md`](../PROGRESS.md) — journal de ce qui a été livré, phase par phase

## Réponse courte à la question posée

> *« C'est quoi les demandes ? C'est quoi le contrat, l'obligation ? »*

Une **demande** est le **dossier d'instruction** : « devons-nous nous engager ? ». Elle vit quelques
semaines et meurt quand la décision est prise.
Un **contrat** est **l'engagement signé** : « qu'avons-nous signé, et le respectons-nous ? ». Il vit
plusieurs années.
Une **obligation** est **une promesse précise contenue dans ce contrat**, avec un responsable et une
date.

> *« Est-ce que c'est ce que dit le cahier de charge ? »*

**Oui.** Le cahier de charge distingue explicitement les deux objets, avec deux listes de statuts
distinctes qui correspondent, mot pour mot, aux deux workflows implémentés. Le détail des preuves
est dans [02-CONFORMITE-CAHIER-DE-CHARGE.md](02-CONFORMITE-CAHIER-DE-CHARGE.md).

> *« Et la due diligence, dans tout ça ? »*

Depuis la Phase 16, **le contrat ne l'instruit plus** : il s'en éclaire. Si le cocontractant a déjà
un dossier de due diligence clôturé, le juriste en est averti — sur la fiche de la demande et par
notification — mais rien n'attend, rien ne bloque. Les deux applications s'installent séparément.
C'est une divergence assumée avec le cahier de charge, tracée en **D1** dans
[02-CONFORMITE-CAHIER-DE-CHARGE.md](02-CONFORMITE-CAHIER-DE-CHARGE.md).
