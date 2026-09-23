"""Fiche de besoin — /demande?name=…

Depuis la Phase 12 cette page n'est plus l'écran de travail du dossier : la demande exprime un
besoin, le qualifie et s'arrête à « Prise en charge ». Tout ce qui suit — rédaction,
circuit de validation, signature — se pilote sur /contrat?name=…, vers lequel cette page renvoie dès
que le contrat existe. Ce qui reste ici : ce que le demandeur a déclaré, la criticité qui en découle,
et les trois seules actions de workflow encore ouvertes (soumettre, prendre en charge, rejeter).

C'est aussi ici — et nulle part dans le contrat — qu'apparaît l'**éclairage due diligence** : si le
cocontractant présenté a déjà un ou plusieurs dossiers clôturés côté conformité, le juriste les voit
avant d'instruire. Lecture seule, aucun effet sur le parcours, et rien du tout si l'app
due_diligence n'est pas installée (cf. integrations.due_diligence.dd_cloturees_pour_tiers).
"""

import json

import frappe
from frappe.utils import flt, fmt_money

from contract_te.api import (
	ACTION_DEMANDE_INFOS,
	ETAT_DEMANDE_INFOS,
	dernier_motif_infos,
	peut_generer_contrat,
	peut_modifier_demande,
	transitions_disponibles,
)
from contract_te.contract_te.contract_lifecycle_engine import ETATS_GENERATION
from contract_te.contract_te.permissions import demande_visible
from contract_te.integrations import due_diligence as dd_integration
from contract_te.portal_common import base_context, est_demandeur_seul

login_required = True
no_cache = 1

# Ligne de vie de la demande (Contract Request Workflow, champ workflow_state). Trois étapes : la
# quatrième, « Rejetée », est une sortie et non une progression — elle s'affiche en bandeau.
_ORDRE_ETATS = ["Brouillon", "Soumise au Juridique", "Prise en charge"]
_ETAT_REJETE = "Rejetée"

_COULEUR_CRITICITE = {
	"Faible": "#16a34a", "Modérée": "#d97706", "Élevée": "#ea580c", "Critique": "#dc2626",
}


def get_context(context):
	base_context(context, active_page="contrats-demandes", title="Demande")

	name = frappe.form_dict.get("name")
	if not name or not frappe.db.exists("Contract Request", name):
		frappe.local.flags.redirect_location = "/contrats"
		raise frappe.Redirect

	cr = frappe.get_doc("Contract Request", name)

	# Le demandeur métier ne lit que ce qu'il a lui-même demandé. L'onglet ne lui propose déjà que
	# ses demandes, mais une fiche s'ouvre aussi par son URL — et un numéro de demande se devine.
	# Redirection plutôt que message d'erreur : lui dire « accès refusé » sur DEM-2026-00042
	# confirmerait que ce dossier existe. Même règle que permissions.contract_request_query, qui
	# gouverne la même lecture côté Desk et listes.
	if est_demandeur_seul() and frappe.session.user not in (cr.demandeur, cr.owner):
		frappe.local.flags.redirect_location = "/contrats-demandes"
		raise frappe.Redirect

	# Un brouillon n'appartient qu'à son auteur, quel que soit le profil du visiteur : tant qu'il
	# n'a pas été soumis, il n'a été adressé à personne. Même redirection silencieuse, pour la même
	# raison — et même règle que permissions.demande_visible, qui la tient côté Desk.
	if not demande_visible(cr):
		frappe.local.flags.redirect_location = "/contrats-demandes"
		raise frappe.Redirect

	context.title = f"{cr.name} — Demande"
	etat = cr.workflow_state or "Brouillon"

	# --- Avancement (stepper) ---
	exceptionnel = None
	if etat in _ORDRE_ETATS:
		idx = _ORDRE_ETATS.index(etat)
	elif etat == ETAT_DEMANDE_INFOS:
		# Parenthèse dans l'instruction, pas un recul : la demande est toujours au juridique, qui
		# attend un complément avant de trancher. Le stepper reste donc sur « Soumise au
		# Juridique » et c'est le bandeau qui dit ce qui se passe (même parti pris que contrat.py).
		idx = _ORDRE_ETATS.index("Soumise au Juridique")
		exceptionnel = ETAT_DEMANDE_INFOS
	elif etat == _ETAT_REJETE:
		idx = -1
		exceptionnel = _ETAT_REJETE
	else:
		# États hérités d'avant la Phase 12 (« En cours d'analyse », « Signée »…) : le patch de
		# reprise les a normalisés, mais un document resté en l'état ne doit pas casser la page.
		idx = len(_ORDRE_ETATS) - 1
		exceptionnel = etat
	etapes = []
	for i, lib in enumerate(_ORDRE_ETATS):
		e = "done" if (idx >= 0 and i < idx) else ("current" if i == idx else "todo")
		etapes.append({"label": lib, "etat": e})

	# --- Criticité (détail explicable) ---
	criteres_appliques = []
	try:
		for d in json.loads(cr.detail_criticite or "[]"):
			if d.get("applique"):
				criteres_appliques.append(d)
	except Exception:
		pass

	# --- Qualification déclarée par le demandeur ---
	categories_donnees = [r.categorie for r in (cr.get("categories_donnees") or []) if r.categorie]
	reglementations = [r.reglementation for r in (cr.get("reglementations") or []) if r.reglementation]

	# --- Contrat résultant ---
	contrat = frappe.get_all("Contract", filters={"contract_request": name},
							 fields=["name", "statut"], limit=1)
	contrat = contrat[0] if contrat else None

	devise = cr.devise or "XOF"
	context.update({
		"cr": cr,
		"etat": etat,
		"exceptionnel": exceptionnel,
		"etapes": etapes,
		"criticite": cr.categorie_criticite,
		"criticite_color": _COULEUR_CRITICITE.get(cr.categorie_criticite, "#64748b"),
		"score_criticite": cr.score_criticite or 0,
		"criteres_appliques": criteres_appliques,
		"categories_donnees": categories_donnees,
		"reglementations": reglementations,
		# Éclairage : les due diligences déjà clôturées sur ce cocontractant, quelles que soient leur
		# criticité et leur nature. Liste vide si due_diligence n'est pas installée.
		"eclairage_dd": dd_integration.dd_cloturees_pour_tiers(cr.tiers),
		# Actions de workflow ouvertes à l'utilisateur courant : soumettre son brouillon, prendre en
		# charge ou rejeter une demande soumise. Rien d'autre — le reste vit sur le contrat.
		"transitions": transitions_disponibles(cr),
		"contrat_lie": contrat.name if contrat else None,
		"contrat_statut": contrat.statut if contrat else None,
		# Rattrapage : une demande prise en charge dont le contrat n'aurait pas été créé (la création
		# est normalement automatique, cf. ContractRequest._maybe_generer_contrat).
		"peut_generer_contrat": (
			not contrat and etat in ETATS_GENERATION and peut_generer_contrat()
		),
		# Reprise de la fiche de besoin (Phase 17). Le droit affiché est celui que
		# api.modifier_demande refera respecter : l'écran n'ouvre rien de son côté.
		"peut_modifier_demande": peut_modifier_demande(cr=cr),
		# Renvoi pour complément : ce que le juriste a demandé, et à qui de jouer. Le motif est lu
		# quel que soit l'état — une fois la demande repartie, il reste la trace de l'échange.
		"etat_infos": etat == ETAT_DEMANDE_INFOS,
		"motif_infos": dernier_motif_infos(cr.name),
		# Le template doit reconnaître ce bouton-là parmi les transitions pour lui ouvrir la zone
		# de saisie : le libellé vient d'ici, il n'est pas réécrit côté JS.
		"action_infos": ACTION_DEMANDE_INFOS,
		"montant_fmt": fmt_money(flt(cr.montant_total_engagement), currency=devise) if cr.montant_total_engagement else (
			fmt_money(flt(cr.montant_estime), currency=devise) if cr.montant_estime else "—"),
	})
