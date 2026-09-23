"""Écran de prise en charge — /contrat-preparer?demande=… (ou ?contrat=… en reprise)

Le geste que la Phase 12 avait laissé implicite. Prendre une demande en charge, c'est décider de
quoi le contrat sera fait : le juriste arrive ici depuis la file d'attente, relit le besoin, choisit
une trame de la bibliothèque (celles de la catégorie de la demande d'abord), l'adapte ou compose
librement, puis crée le contrat. Avant la Phase 13 le contrat naissait vide et il fallait aller
rechercher chaque clause depuis l'écran de complétion.

Deux portes d'entrée, un seul écran :

* `?demande=DEM-…` — la demande est encore « Soumise au Juridique » : valider ici la prend en charge
  ET compose le contrat qui en naît (api.prendre_en_charge) ;
* `?contrat=CTR-…` — le contrat existe déjà et n'est pas encore transmis pour validation : on
  (re)compose son corps (api.composer_contrat). C'est aussi la reprise des contrats nés vides.

Nom de fichier en *underscore* alors que la route porte un tiret : Frappe importe le contrôleur
d'une page www par son chemin Python, où le tiret est illégal (piège déjà payé sur ce portail).
"""

import frappe
from frappe.utils import flt, fmt_money

from contract_te.api import (
	contrat_modifiable,
	peut_generer_contrat,
)
from contract_te.contract_te import composition_engine, contract_lifecycle_engine
from contract_te.portal_common import base_context

login_required = True
no_cache = 1

# Ordre de lecture d'un contrat : gouverne l'affichage des familles de clauses du catalogue, comme
# sur l'écran de bibliothèque — le juriste retrouve le même classement d'un écran à l'autre.
_ORDRE_CATEGORIES = [
	"Générale", "Financière", "Responsabilité", "Conformité", "Données", "Cyber", "PI",
	"Résiliation", "Litiges",
]

_ROLES_PAGE = ["CT Juriste Senior", "CT Manager Juridique", "CT Contract Manager",
			   "Administrator", "System Manager"]

_ETAT_A_PRENDRE = "Soumise au Juridique"


def _redirige(vers):
	frappe.local.flags.redirect_location = vers
	raise frappe.Redirect


def get_context(context):
	base_context(context, active_page="contrats-demandes", title="Prise en charge",
				 allowed_roles=_ROLES_PAGE)

	demande_name = (frappe.form_dict.get("demande") or "").strip()
	contrat_name = (frappe.form_dict.get("contrat") or "").strip()

	demande = contrat = None
	if contrat_name:
		if not frappe.db.exists("Contract", contrat_name):
			_redirige("/contrats-liste")
		contrat = frappe.get_doc("Contract", contrat_name)
		if not contrat_modifiable(contrat):
			# Un contrat transmis pour validation ne se recompose plus — sauf pour le contract
			# manager et le manager juridique, qui en répondent une fois la rédaction close
			# (Phase 17). Clos (résilié, expiré, archivé, rejeté), il ne se rouvre pour personne.
			_redirige(f"/contrat?name={contrat.name}")
		if contrat.contract_request and frappe.db.exists("Contract Request", contrat.contract_request):
			demande = frappe.get_doc("Contract Request", contrat.contract_request)
	elif demande_name:
		if not frappe.db.exists("Contract Request", demande_name):
			_redirige("/contrats-demandes")
		demande = frappe.get_doc("Contract Request", demande_name)
		if not peut_generer_contrat():
			_redirige(f"/demande?name={demande.name}")
		# Déjà prise en charge : le dossier vit sur son contrat, c'est là qu'on compose.
		deja = contract_lifecycle_engine.contrat_lie(demande.name)
		if deja:
			_redirige(f"/contrat-preparer?contrat={deja}")
		# « Prise en charge » sans contrat : le rattrapage passe par le même écran, la composition
		# n'a pas de raison d'être différente parce que le contrat a manqué à l'appel.
		if demande.workflow_state not in (_ETAT_A_PRENDRE,
										  contract_lifecycle_engine.ETAT_PRISE_EN_CHARGE):
			_redirige(f"/demande?name={demande.name}")
	else:
		_redirige("/contrats-demandes")

	categorie = (contrat.categorie_contrat if contrat else None) or \
		(demande.categorie_contrat if demande else None)

	# --- Ce que la sélection doit déjà contenir ---
	# En reprise, les clauses du contrat ; dans tous les cas, ce que les règles imposent — le juriste
	# doit voir avant de créer ce qui s'ajoutera de toute façon (clause DPA sur un SaaS avec
	# transferts internationaux, par exemple).
	deja_au_contrat = [
		{"clause": c.clause, "obligatoire": c.obligatoire, "origine": c.origine,
		 "negociee": 1 if c.origine == composition_engine.ORIGINE_NEGOCIEE else 0}
		for c in (contrat.get("clauses") or [])
	] if contrat else []
	imposees = composition_engine.clauses_imposees_par_les_regles(demande)

	# --- Catalogue et trames ---
	utiles = [c["clause"] for c in deja_au_contrat] + imposees
	clauses = composition_engine.catalogue_clauses(codes_utiles=utiles)
	par_code = {c.name: c for c in clauses}

	familles = []
	for cat in _ORDRE_CATEGORIES:
		membres = [c for c in clauses if c.categorie == cat]
		if membres:
			familles.append({"categorie": cat, "clauses": membres})
	autres = [c for c in clauses if c.categorie not in _ORDRE_CATEGORIES]
	if autres:
		familles.append({"categorie": "Autres", "clauses": autres})

	trames = composition_engine.trames_pour_categorie(categorie)
	for t in trames:
		lignes = []
		for l in t["lignes"]:
			clause = par_code.get(l.clause)
			if not clause:
				# Une trame citant une clause supprimée doit se voir, pas se taire.
				continue
			lignes.append({"clause": l.clause, "titre": clause.titre, "categorie": clause.categorie,
						   "obligatoire": l.obligatoire, "negociabilite": clause.negociabilite,
						   "niveau_risque": clause.niveau_risque})
		t["lignes"] = lignes
		t["nb_clauses"] = len(lignes)

	context.update({
		"mode": "contrat" if contrat else "demande",
		"demande": demande,
		"contrat": contrat,
		"categorie": categorie,
		"trames": trames,
		"trames_categorie": [t for t in trames if not t["hors_categorie"]],
		"trames_autres": [t for t in trames if t["hors_categorie"]],
		"familles": familles,
		"clauses_par_code": {c.name: {"titre": c.titre, "categorie": c.categorie,
									  "negociabilite": c.negociabilite,
									  "niveau_risque": c.niveau_risque} for c in clauses},
		"deja_au_contrat": deja_au_contrat,
		"imposees": [{"clause": code, "titre": (par_code.get(code) or {}).get("titre") or code}
					 for code in imposees],
		"nb_clauses": len(clauses),
		"montant_fmt": fmt_money(flt(demande.montant_estime), currency=demande.devise or "XOF")
					   if (demande and demande.montant_estime) else "—",
		"retour": f"/contrat?name={contrat.name}" if contrat
				  else f"/demande?name={demande.name}",
		"titre_page": f"{contrat.name} — Composition" if contrat
					  else f"{demande.name} — Prise en charge",
	})
	context.title = context["titre_page"]

	# La composition se joue côté navigateur (cocher, décocher, réordonner) avant d'être envoyée en
	# un seul appel : le catalogue et les trames y sont donc sérialisés une fois pour toutes plutôt
	# que rechargés à chaque clic.
	context.data_json = frappe.as_json({
		"mode": context["mode"],
		"demande": demande.name if demande else None,
		"contrat": contrat.name if contrat else None,
		"categorie": categorie,
		"clauses": context["clauses_par_code"],
		"trames": {t.name: t["lignes"] for t in trames},
		"imposees": imposees,
		"initiale": deja_au_contrat,
		"modele_initial": (contrat.modele_source if contrat else None) or None,
	})
