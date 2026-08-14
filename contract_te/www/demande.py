import json

import frappe
from frappe.utils import flt, fmt_money

from contract_te.api import peut_decider, peut_generer_contrat, transitions_disponibles
from contract_te.contract_te.contract_lifecycle_engine import ETATS_GENERATION
from contract_te.portal_common import base_context

login_required = True
no_cache = 1

# Ligne de vie principale d'une demande (Contract Request Workflow, champ workflow_state).
_ORDRE_ETATS = [
	"Brouillon", "Soumise au Juridique", "En cours d'analyse", "En Due Diligence",
	"En rédaction", "En validation", "À signer", "Signée", "Clôturée",
]
_ETAT_INFOS = "Informations complémentaires demandées"
_ETAT_REJETE = "Rejetée"

_COULEUR_CRITICITE = {
	"Faible": "#16a34a", "Modérée": "#d97706", "Élevée": "#ea580c", "Critique": "#dc2626",
}
_PILL_STATUT = {
	"Validé": "ok", "Validé sous réserves": "ok", "Refusé": "ko",
	"En cours": "cur", "En attente": "wait", "Ignoré": "skip",
}


def get_context(context):
	base_context(context, active_page="contrats-demandes", title="Demande")

	name = frappe.form_dict.get("name")
	if not name or not frappe.db.exists("Contract Request", name):
		frappe.local.flags.redirect_location = "/contrats"
		raise frappe.Redirect

	cr = frappe.get_doc("Contract Request", name)
	context.title = f"{cr.name} — Demande"
	etat = cr.workflow_state or "Brouillon"

	# --- Avancement (stepper) ---
	exceptionnel = None
	if etat in _ORDRE_ETATS:
		idx = _ORDRE_ETATS.index(etat)
	elif etat == _ETAT_INFOS:
		idx = _ORDRE_ETATS.index("En cours d'analyse")
		exceptionnel = _ETAT_INFOS
	elif etat == _ETAT_REJETE:
		idx = -1
		exceptionnel = _ETAT_REJETE
	else:
		idx = 0
	etapes = []
	for i, lib in enumerate(_ORDRE_ETATS):
		e = "done" if (idx >= 0 and i < idx) else ("current" if i == idx else "todo")
		etapes.append({"label": lib, "etat": e})

	# --- Circuit de validation (Contract Approval) ---
	approvals = frappe.get_all(
		"Contract Approval", filters={"contract_request": name},
		fields=["name", "ordre", "etape", "role", "valideur", "statut", "avis", "argumentaire",
				"decideur", "date_decision"],
		order_by="ordre asc",
	)
	for a in approvals:
		a["pill"] = _PILL_STATUT.get(a["statut"], "wait")

	# Étape que l'utilisateur courant peut trancher depuis cette page. Le circuit n'est plus un
	# simple compte rendu : le valideur décide là où il consulte le dossier, sans passer par le Desk
	# ni repasser par la liste /contrats-validations.
	ma_validation = next((a for a in approvals if peut_decider(a)), None)

	# --- Criticité (détail explicable) ---
	criteres_appliques = []
	try:
		for d in json.loads(cr.detail_criticite or "[]"):
			if d.get("applique"):
				criteres_appliques.append(d)
	except Exception:
		pass

	# --- Clauses imposées ---
	clauses = [
		{"clause": r.clause, "origine": r.origine, "obligatoire": r.obligatoire}
		for r in (cr.get("clauses_imposees") or [])
	]

	# --- Contrat résultant éventuel ---
	contrat = frappe.get_all("Contract", filters={"contract_request": name}, pluck="name")

	devise = cr.devise or "XOF"
	context.update({
		"cr": cr,
		"etat": etat,
		"exceptionnel": exceptionnel,
		"etapes": etapes,
		"approvals": approvals,
		"ma_validation": ma_validation,
		"criticite": cr.categorie_criticite,
		"criticite_color": _COULEUR_CRITICITE.get(cr.categorie_criticite, "#64748b"),
		"score_criticite": cr.score_criticite or 0,
		"criteres_appliques": criteres_appliques,
		"dd_requise": cr.dd_requise,
		"dd_decision": cr.dd_decision,
		"dd_score": cr.dd_score,
		"dd_categorie_risque": cr.dd_categorie_risque,
		"clauses": clauses,
		# Actions de workflow ouvertes à l'utilisateur courant sur cette demande : la page cesse
		# d'être un simple compte rendu, on avance la demande depuis le portail (api.avancer_demande).
		"transitions": transitions_disponibles(cr),
		"contrat_lie": contrat[0] if contrat else None,
		# Bouton « Générer le contrat » : seulement si l'état le permet, qu'aucun contrat n'est
		# encore lié (la génération automatique à « Signée » a pu déjà jouer) et que l'utilisateur
		# en a le droit (cf. contract_te.api.peut_generer_contrat).
		"peut_generer_contrat": (
			not contrat and etat in ETATS_GENERATION and peut_generer_contrat()
		),
		"montant_fmt": fmt_money(flt(cr.montant_total_engagement), currency=devise) if cr.montant_total_engagement else (
			fmt_money(flt(cr.montant_estime), currency=devise) if cr.montant_estime else "—"),
	})
