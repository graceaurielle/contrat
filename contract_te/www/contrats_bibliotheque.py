"""Bibliothèque contractuelle : les trames par catégorie et le corpus de clauses qui les compose.

Nom de fichier en *underscore* alors que la route est `/contrats-bibliotheque` : Frappe importe le
contrôleur d'une page www par son chemin Python, où le tiret est illégal — un `contrats-bibliotheque.py`
ne serait jamais chargé et la page se rendrait sans contexte (piège déjà rencontré sur ce portail).

L'écran est en lecture pour tous ceux qui y accèdent, et en écriture pour les juristes et le
contract manager : ce sont eux qui tiennent le corpus, et leur demander de sortir du portail pour
ajouter une clause de trois lignes au moment où ils composent était un frein réel. Les trois points
d'entrée d'écriture vivent dans `contract_te.api` (creer_clause / creer_trame / creer_variable) et
revérifient l'habilitation côté serveur — le drapeau ci-dessous ne fait que cacher les boutons.
"""

import frappe

from contract_te.api import (CRITICITES_OBLIGATION, FREQUENCES_OBLIGATION, PARTIES_OBLIGATION,
							 peut_editer_bibliotheque)
from contract_te.contract_te import clause_variables
from contract_te.portal_common import base_context

login_required = True
no_cache = 1

# Ordre de lecture d'un contrat : gouverne l'affichage des familles de clauses, pour que la
# bibliothèque se parcoure dans l'ordre où les articles apparaissent au contrat.
_ORDRE_CATEGORIES = [
	"Générale", "Financière", "Responsabilité", "Conformité", "Données", "Cyber", "PI",
	"Résiliation", "Litiges",
]

# Les trois variantes, dans l'ordre d'engagement croissant.
_ORDRE_VARIANTES = ["Simplifié", "Standard", "Renforcé"]

_CLASSE_RISQUE = {
	"Faible": "ct-c-faible", "Modérée": "ct-c-moderee", "Moyen": "ct-c-moderee",
	"Élevé": "ct-c-elevee", "Critique": "ct-c-critique",
}
_CLASSE_NEGO = {
	"Non négociable": "ko", "Négociable sous conditions": "warn", "Librement négociable": "ok",
}


def _variante(nom):
	"""Variante portée par le nom de la trame (« SaaS - Renforcé » -> « Renforcé »)."""
	for v in _ORDRE_VARIANTES:
		if nom.endswith(v):
			return v
	return ""


def get_context(context):
	base_context(context, active_page="contrats-bibliotheque", title="Bibliothèque contractuelle")

	exemple = clause_variables.contexte_exemple()
	# Vocabulaire fondu (natif + variables déclarées par les juristes) : lu une fois pour l'écran.
	vocabulaire = clause_variables.vocabulaire()

	clauses = frappe.get_all(
		"Contract Clause",
		fields=["name", "code", "titre", "categorie", "sous_categorie", "texte", "negociabilite",
				"niveau_risque", "version", "statut", "validateur", "description_fonctionnelle"],
		page_length=0, ignore_permissions=True)

	par_code = {}
	for c in clauses:
		c["apercu"] = clause_variables.rendre(c.texte, exemple)
		c["variables"] = [vocabulaire[v][0] for v in clause_variables.variables_utilisees(c.texte)]
		c["classe_risque"] = _CLASSE_RISQUE.get(c.niveau_risque, "ct-c-none")
		c["classe_nego"] = _CLASSE_NEGO.get(c.negociabilite, "wait")
		# Le corpus est produit par l'outil : tant qu'aucun juriste n'a signé la clause, l'écran le
		# dit clause par clause plutôt que de laisser croire à un texte validé.
		c["a_viser"] = not c.validateur
		par_code[c.name] = c

	# Familles de clauses, dans l'ordre de lecture d'un contrat ; une catégorie vide ne s'affiche pas.
	familles = []
	for cat in _ORDRE_CATEGORIES:
		membres = sorted([c for c in clauses if c.categorie == cat], key=lambda c: c.titre)
		if membres:
			familles.append({"categorie": cat, "clauses": membres})

	trames = frappe.get_all(
		"Contract Template",
		fields=["name", "nom", "categorie_contrat", "description", "statut", "version",
				"validateur", "statut_reglementaire"],
		page_length=0, ignore_permissions=True)

	lignes = frappe.get_all(
		"Contract Template Clause",
		filters={"parent": ["in", [t.name for t in trames]]} if trames else {"parent": ""},
		fields=["parent", "clause", "ordre", "obligatoire"],
		order_by="parent asc, ordre asc", page_length=0, ignore_permissions=True)

	par_trame = {}
	for l in lignes:
		clause = par_code.get(l.clause)
		if not clause:
			# Une trame citant une clause supprimée doit se voir dans l'écran, pas se taire.
			continue
		par_trame.setdefault(l.parent, []).append({
			"code": clause.code, "titre": clause.titre, "categorie": clause.categorie,
			"negociabilite": clause.negociabilite, "classe_nego": clause.classe_nego,
			"niveau_risque": clause.niveau_risque, "classe_risque": clause.classe_risque,
			"obligatoire": l.obligatoire, "ordre": l.ordre,
		})

	obligations = frappe.get_all(
		"Contract Template Obligation",
		filters={"parent": ["in", [t.name for t in trames]]} if trames else {"parent": ""},
		fields=["parent", "libelle", "partie", "clause_source", "frequence", "criticite", "delai_jours"],
		order_by="parent asc, idx asc", page_length=0, ignore_permissions=True)
	oblig_par_trame = {}
	for o in obligations:
		oblig_par_trame.setdefault(o.parent, []).append(o)

	for t in trames:
		t["clauses"] = par_trame.get(t.name, [])
		t["obligations"] = oblig_par_trame.get(t.name, [])
		t["variante"] = _variante(t.nom)
		t["nb_obligatoires"] = len([c for c in t["clauses"] if c["obligatoire"]])
		t["a_viser"] = not t.validateur

	categories = [c.name for c in frappe.get_all(
		"Contract Category", filters={"actif": 1}, fields=["name"], order_by="name asc",
		ignore_permissions=True)]
	rang_cat = {c: i for i, c in enumerate(categories)}
	rang_var = {v: i for i, v in enumerate(_ORDRE_VARIANTES)}
	trames.sort(key=lambda t: (rang_cat.get(t.categorie_contrat, 99),
							   rang_var.get(t.variante, 99), t.nom))

	context.trames = trames
	context.familles = familles
	context.categories = categories
	context.variantes = _ORDRE_VARIANTES
	context.nb_clauses = len(clauses)
	# Le vocabulaire fond le natif et les variables ajoutées par les juristes : l'écran doit montrer
	# ce qu'une clause peut réellement nommer, pas seulement ce que l'app a livré.
	natives = set(clause_variables.VARIABLES)
	context.vocabulaire = [(nom, libelle, ex, nom in natives) for nom, (libelle, ex) in
						   sorted(vocabulaire.items(),
								  key=lambda kv: (kv[0] not in natives, kv[1][0]))]

	# Écriture : réservée aux juristes et au contract manager (cf. api._ROLES_BIBLIOTHEQUE).
	context.peut_editer = peut_editer_bibliotheque()
	context.codes_clauses = sorted(
		[{"code": c.code, "titre": c.titre, "categorie": c.categorie or ""} for c in clauses],
		key=lambda c: (c["categorie"], c["titre"]))
	context.categories_clause = _ORDRE_CATEGORIES
	context.negociabilites = ["Non négociable", "Négociable sous conditions", "Librement négociable"]
	context.niveaux_risque = ["Faible", "Moyen", "Élevé", "Critique"]
	context.sources_variable = ["Valeur fixe", "Contrat", "Demande", "Tiers"]
	# Obligations d'un modèle : mêmes listes que la création d'obligation contrat par contrat.
	context.parties_obligation = PARTIES_OBLIGATION
	context.frequences_obligation = FREQUENCES_OBLIGATION
	context.criticites_obligation = CRITICITES_OBLIGATION
