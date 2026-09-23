"""Composition du corps du contrat depuis la bibliothèque contractuelle (Phase 13).

La Phase 11 a posé la bibliothèque — 62 clauses, 27 trames, trois variantes par catégorie — et la
Phase 12 a fait naître le contrat à la prise en charge. Il manquait le geste qui relie les deux :
jusqu'ici le contrat naissait **vide**, et le juriste devait aller repêcher ses clauses une à une
depuis l'écran de complétion. La prise en charge demande désormais de quoi le contrat est fait,
avant de le créer.

Trois voies, une seule mécanique (cf. docs/04-PLAN-REFONTE.md §13) :

* **partir d'une trame** — les `Contract Template Clause` de la trame deviennent des
  `Contract Clause Instance` sur le contrat ;
* **partir d'une trame et l'adapter** — mêmes lignes, décochées ou complétées depuis le catalogue ;
* **partir de zéro** — aucune trame, les clauses choisies une à une.

Ce que la composition fige au passage : le **texte** de chaque clause, variables résolues
(`clause_variables`), et sa **version**. Une clause du corpus qui évolue après coup ne réécrit pas
un contrat déjà composé — c'est tout l'intérêt d'instancier plutôt que de pointer.

Les clauses **imposées par les Contract Rule** (DPA sur un SaaS avec transferts internationaux, par
exemple) ne sont pas un quatrième choix : elles s'ajoutent à ce que le juriste a retenu, quelle que
soit la voie, et l'écran de préparation les annonce avant la création.
"""

import frappe
from frappe import _

from contract_te.contract_te import clause_variables, rule_engine

# Origine portée par une Contract Clause Instance (cf. le Select du DocType) :
# — « Auto » : la clause vient d'une trame ou d'une règle, son texte est celui du corpus ;
# — « Manuelle » : le juriste l'a ajoutée clause à clause ;
# — « Négociée » : son texte a divergé du corpus en cours de négociation. Jamais posée ici — c'est
#   l'édition du texte qui la produit — mais lue à la recomposition, où elle protège la ligne.
ORIGINE_TRAME = "Auto"
ORIGINE_MANUELLE = "Manuelle"
ORIGINE_NEGOCIEE = "Négociée"

# Statuts de clause proposables : une clause obsolète ou archivée ne doit plus entrer dans un
# contrat neuf. Les brouillons restent offerts — le corpus est jeune et la plupart des clauses
# attendent encore le visa d'un juriste (cf. l'indicateur « à viser » de la bibliothèque).
_STATUTS_CLAUSE_OFFERTS = ("Validée", "En validation", "Brouillon")

# Statuts de trame proposables, même raison.
_STATUTS_TRAME_OFFERTS = ("Validée", "En validation", "Brouillon")

_TYPES_ACTION_CLAUSE = ("Insérer clause", "Rendre clause obligatoire")


# ------------------------------------------------------------------
# Lecture de la bibliothèque
# ------------------------------------------------------------------
def catalogue_clauses(codes_utiles=None):
	"""Le corpus proposable, enrichi de ce qu'il faut pour choisir : famille, négociabilité, risque.

	`codes_utiles` force la présence de clauses qui ne seraient plus offertes (une clause devenue
	obsolète mais déjà présente sur le contrat qu'on recompose) : une ligne du contrat ne doit
	jamais disparaître de l'écran qui prétend la montrer."""
	filtres = {"statut": ["in", _STATUTS_CLAUSE_OFFERTS]}
	clauses = frappe.get_all(
		"Contract Clause", filters=filtres,
		fields=["name", "code", "titre", "categorie", "sous_categorie", "texte", "version",
				"negociabilite", "niveau_risque", "statut", "description_fonctionnelle"],
		order_by="categorie asc, titre asc", page_length=0, ignore_permissions=True)

	connus = {c.name for c in clauses}
	manquants = [c for c in (codes_utiles or []) if c not in connus]
	if manquants:
		clauses += frappe.get_all(
			"Contract Clause", filters={"name": ["in", manquants]},
			fields=["name", "code", "titre", "categorie", "sous_categorie", "texte", "version",
					"negociabilite", "niveau_risque", "statut", "description_fonctionnelle"],
			page_length=0, ignore_permissions=True)
	return clauses


def trames_pour_categorie(categorie):
	"""Les trames de la bibliothèque, celles de `categorie` d'abord, chacune avec ses clauses.

	Les autres catégories ne sont pas masquées mais reléguées (`hors_categorie`) : une prestation
	atypique se compose parfois mieux sur la trame d'une catégorie voisine, et l'écran doit le
	permettre sans renvoyer le juriste au Desk."""
	trames = frappe.get_all(
		"Contract Template", filters={"statut": ["in", _STATUTS_TRAME_OFFERTS]},
		fields=["name", "nom", "categorie_contrat", "description", "statut", "version",
				"validateur", "statut_reglementaire"],
		page_length=0, ignore_permissions=True)
	if not trames:
		return []

	lignes = frappe.get_all(
		"Contract Template Clause", filters={"parent": ["in", [t.name for t in trames]]},
		fields=["parent", "clause", "ordre", "obligatoire", "idx"],
		order_by="parent asc, ordre asc, idx asc", page_length=0, ignore_permissions=True)

	par_trame = {}
	for l in lignes:
		par_trame.setdefault(l.parent, []).append(l)

	for t in trames:
		t["lignes"] = par_trame.get(t.name, [])
		t["nb_clauses"] = len(t["lignes"])
		t["nb_obligatoires"] = len([l for l in t["lignes"] if l.obligatoire])
		t["hors_categorie"] = 1 if (categorie and t.categorie_contrat != categorie) else 0

	trames.sort(key=lambda t: (t["hors_categorie"], t.categorie_contrat or "", t.nom))
	return trames


def clauses_imposees_par_les_regles(demande):
	"""Codes de clause que les Contract Rule imposent pour cette demande, dans l'ordre des règles.

	Même dispatch que `Contract.append_clauses_imposees_depuis_regles`, mais joué *avant* la
	création du contrat : l'écran de préparation doit pouvoir annoncer ces clauses au juriste au
	moment où il compose, et non les lui faire découvrir sur le contrat créé."""
	if demande is None:
		return []
	codes, vus = [], set()
	for type_action in _TYPES_ACTION_CLAUSE:
		for action in rule_engine.get_actions(demande, type_action):
			if action.cible_doctype != "Contract Clause" or not action.cible or action.cible in vus:
				continue
			vus.add(action.cible)
			codes.append(action.cible)
	return codes


# ------------------------------------------------------------------
# Composition
# ------------------------------------------------------------------
def composer(contrat, selection, modele=None, save=True):
	"""Écrit le corps de `contrat` (Document Contract) à partir de `selection`.

	`selection` : liste ordonnée de dicts `{clause, obligatoire?}` — l'ordre de la liste est l'ordre
	des articles au contrat (l'`idx` natif de la table enfant, aucun champ à créer). `None` avec un
	`modele` signifie « appliquer la trame telle quelle » ; une liste **vide** reste un choix
	explicite (le juriste a tout décoché), elle vide le corps.

	Ce qui est préservé d'une composition à l'autre :

	* une clause **déjà présente et conservée** garde sa ligne — donc son texte négocié, son statut
	  de négociation et sa version figée. Recomposer ne réécrit pas ce qui a été discuté ;
	* une clause **négociée que la nouvelle sélection abandonne** n'est pas supprimée : un texte
	  négocié est un travail, pas un brouillon. Elle est reléguée en fin de contrat et retournée
	  dans `conservees` pour que l'appelant le dise à l'écran.

	Retourne `{"ajoutees": [...], "retirees": [...], "conservees": [...]}`."""
	existantes = {row.clause: row for row in (contrat.get("clauses") or [])}
	# Ce qui vient d'une trame porte l'origine « Auto », que l'appelant l'ait dit ou non : l'origine
	# est un fait vérifiable côté serveur, pas une déclaration de l'écran.
	lignes_trame = selection_depuis_trame(modele) if modele else []
	de_la_trame = {l["clause"] for l in lignes_trame}
	if selection is None:
		selection = lignes_trame
	voulues = []
	vus = set()
	for item in (selection or []):
		code = (item.get("clause") if isinstance(item, dict) else item) or ""
		if not code or code in vus or not frappe.db.exists("Contract Clause", code):
			continue
		vus.add(code)
		voulues.append({
			"clause": code,
			"obligatoire": 1 if (isinstance(item, dict) and item.get("obligatoire")) else 0,
			"origine": ORIGINE_TRAME if code in de_la_trame else ORIGINE_MANUELLE,
		})

	# Les négociations en cours que la sélection laisse tomber : conservées, en fin de contrat.
	conservees = [code for code, row in existantes.items()
				  if code not in vus and row.origine == ORIGINE_NEGOCIEE]
	retirees = [code for code in existantes if code not in vus and code not in conservees]

	contexte = clause_variables.contexte_depuis_contrat(contrat)
	textes = {c.name: (c.texte, c.version) for c in frappe.get_all(
		"Contract Clause", filters={"name": ["in", list(vus) + conservees]} if (vus or conservees)
		else {"name": ""}, fields=["name", "texte", "version"], ignore_permissions=True)}

	contrat.set("clauses", [])
	ajoutees = []
	for item in voulues:
		ancienne = existantes.get(item["clause"])
		if ancienne:
			# Reprise à l'identique : le texte figé et la négociation en cours l'emportent sur le
			# corpus, qui a pu bouger depuis. Seul le caractère obligatoire suit la nouvelle trame.
			contrat.append("clauses", {
				"clause": ancienne.clause,
				"version_clause": ancienne.version_clause,
				"texte_final": ancienne.texte_final,
				"origine": ancienne.origine,
				"obligatoire": item["obligatoire"] or ancienne.obligatoire,
				"statut_negociation": ancienne.statut_negociation or "Ouverte",
			})
			continue
		texte, version = textes.get(item["clause"], ("", ""))
		contrat.append("clauses", {
			"clause": item["clause"],
			"version_clause": version,
			"texte_final": clause_variables.rendre(texte, contexte),
			"origine": item["origine"],
			"obligatoire": item["obligatoire"],
			"statut_negociation": "Ouverte",
		})
		ajoutees.append(item["clause"])

	for code in conservees:
		ancienne = existantes[code]
		contrat.append("clauses", {
			"clause": ancienne.clause,
			"version_clause": ancienne.version_clause,
			"texte_final": ancienne.texte_final,
			"origine": ancienne.origine,
			"obligatoire": ancienne.obligatoire,
			"statut_negociation": ancienne.statut_negociation or "Ouverte",
		})

	if modele:
		contrat.modele_source = modele

	if save:
		contrat.save()
	return {"ajoutees": ajoutees, "retirees": retirees, "conservees": conservees}


def selection_depuis_trame(modele):
	"""Sélection par défaut d'une trame : ses clauses, dans son ordre, avec leur obligation."""
	lignes = frappe.get_all(
		"Contract Template Clause", filters={"parent": modele},
		fields=["clause", "obligatoire", "ordre", "idx"],
		order_by="ordre asc, idx asc", ignore_permissions=True)
	return [{"clause": l.clause, "obligatoire": l.obligatoire, "origine": ORIGINE_TRAME}
			for l in lignes]


# ------------------------------------------------------------------
# Enrichir la bibliothèque depuis un contrat
# ------------------------------------------------------------------
def enregistrer_comme_trame(nom, categorie, selection, description=None):
	"""Crée une `Contract Template` en **Brouillon** à partir d'une composition.

	Quand aucune trame ne convient, le juriste compose la sienne — et il n'y a aucune raison que ce
	travail ne serve qu'une fois. La trame naît en Brouillon, sans validateur : elle est réutilisable
	immédiatement par son auteur, mais l'écran de bibliothèque continue de la signaler « à viser »
	tant qu'un juriste ne l'a pas validée. Le corpus ne se laisse pas enrichir en silence."""
	nom = (nom or "").strip()
	if not nom:
		frappe.throw(_("Le nom du nouveau modèle est obligatoire."))
	if frappe.db.exists("Contract Template", nom):
		frappe.throw(_("Un modèle nommé « {0} » existe déjà dans la bibliothèque.").format(nom))

	trame = frappe.new_doc("Contract Template")
	trame.nom = nom
	trame.categorie_contrat = categorie
	trame.description = description or None
	trame.statut = "Brouillon"
	trame.proprietaire = frappe.session.user
	trame.juriste_referent = frappe.session.user
	for ordre, item in enumerate(selection or [], start=1):
		code = item.get("clause") if isinstance(item, dict) else item
		if not code:
			continue
		trame.append("clauses", {
			"clause": code, "ordre": ordre,
			"obligatoire": 1 if (isinstance(item, dict) and item.get("obligatoire")) else 0,
		})
	trame.insert()
	return trame
