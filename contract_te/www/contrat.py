import json

import frappe
from frappe.utils import flt, fmt_money, getdate

from contract_te.api import (
	CRITICITES_OBLIGATION,
	FREQUENCES_OBLIGATION,
	PARTIES_OBLIGATION,
	peut_ajouter_obligation,
	peut_completer_contrat,
	transitions_disponibles,
)
from contract_te.portal_common import base_context, responsables_ct

login_required = True
no_cache = 1

# Ligne de vie principale du contrat (Contract Lifecycle Workflow, champ statut).
_ORDRE_STATUT = ["En préparation", "En cours d'exécution", "En renouvellement", "Expiré", "Archivé"]
_STATUTS_EXCEPTIONNELS = {"Suspendu", "Résilié"}

_COULEUR_NIVEAU = {
	"Très faible": "#16a34a", "Faible": "#65a30d", "Modéré": "#d97706",
	"Élevé": "#ea580c", "Critique": "#dc2626",
}
_COULEUR_CRITICITE = {
	"Faible": "#16a34a", "Modérée": "#d97706", "Élevée": "#ea580c", "Critique": "#dc2626",
}


def get_context(context):
	base_context(context, active_page="contrats-liste", title="Contrat")

	name = frappe.form_dict.get("name")
	if not name or not frappe.db.exists("Contract", name):
		frappe.local.flags.redirect_location = "/contrats"
		raise frappe.Redirect

	contract = frappe.get_doc("Contract", name)
	context.title = f"{contract.name} — Contrat"

	cr = frappe.get_doc("Contract Request", contract.contract_request) if contract.contract_request else None
	devise = (cr.devise if cr else None) or "XOF"

	# --- Avancement (stepper) ---
	statut = contract.statut or "En préparation"
	exceptionnel = statut if statut in _STATUTS_EXCEPTIONNELS else None
	statut_ref = statut if statut in _ORDRE_STATUT else "En cours d'exécution"
	idx_courant = _ORDRE_STATUT.index(statut_ref) if statut_ref in _ORDRE_STATUT else 0
	etapes = []
	for i, lib in enumerate(_ORDRE_STATUT):
		etat = "done" if i < idx_courant else ("current" if i == idx_courant else "todo")
		etapes.append({"label": lib, "etat": etat})

	# --- Risque : dernière évaluation + détail des 9 dimensions ---
	dimensions = []
	tendance = None
	if contract.derniere_evaluation_risque and frappe.db.exists(
		"Contract Risk Assessment", contract.derniere_evaluation_risque):
		assess = frappe.get_doc("Contract Risk Assessment", contract.derniere_evaluation_risque)
		tendance = assess.tendance
		try:
			detail = json.loads(assess.detail_scoring or "{}")
			dimensions = detail.get("dimensions", [])
		except Exception:
			dimensions = []

	niveau = contract.niveau_risque_courant or ""

	# --- Échéances / obligations / clauses ---
	echeances = frappe.get_all(
		"Contract Deadline", filters={"contrat": name},
		fields=["name", "type_echeance", "date_echeance", "statut"], order_by="date_echeance asc",
	)
	obligations = frappe.get_all(
		"Contract Obligation", filters={"contrat": name},
		fields=["name", "libelle", "responsable", "date_execution", "statut", "criticite"],
		order_by="date_execution asc",
	)
	clauses = [
		{"clause": c.clause, "origine": c.origine, "obligatoire": c.obligatoire,
		 "statut_negociation": c.statut_negociation}
		for c in (contract.get("clauses") or [])
	]

	# --- Complétion du contrat (Phase 9b) : dates/montant/signataires/clauses, réservée au Contract
	# Manager tant que le contrat est « En préparation » (cf. contract_te.api._assert_completion).
	peut_completer = statut == "En préparation" and peut_completer_contrat()
	deja_presentes = {c.clause for c in (contract.get("clauses") or [])}
	suggerees = {c.clause for c in (cr.get("clauses_imposees") or [])} if cr else set()
	catalogue_clauses = [
		{
			"name": c.name, "titre": c.titre, "categorie": c.categorie,
			"deja_presente": c.name in deja_presentes,
			"suggeree": c.name in suggerees and c.name not in deja_presentes,
		}
		for c in frappe.get_all(
			"Contract Clause", filters={"statut": "Validée"},
			fields=["name", "titre", "categorie"], order_by="categorie asc, titre asc",
		)
	]

	context.update({
		"contract": contract,
		"cr": cr,
		"statut": statut,
		"exceptionnel": exceptionnel,
		"etapes": etapes,
		"niveau": niveau,
		"niveau_color": _COULEUR_NIVEAU.get(niveau, "#64748b"),
		"score_risque": contract.score_risque_courant or 0,
		"tendance": tendance,
		"dimensions": dimensions,
		"criticite": (cr.categorie_criticite if cr else None),
		"criticite_color": _COULEUR_CRITICITE.get(cr.categorie_criticite if cr else None, "#64748b"),
		"dd_decision": (cr.dd_decision if cr else None),
		"montant_fmt": fmt_money(flt(contract.montant_engage), currency=devise) if contract.montant_engage else "—",
		"echeances": echeances,
		"obligations": obligations,
		"clauses": clauses,
		# Transitions du Contract Lifecycle Workflow (ex. « Activer le contrat ») réellement
		# ouvertes au rôle de l'utilisateur dans l'état courant — même fonction générique que sur
		# /demande, transitions_disponibles ne présume pas du doctype.
		"transitions": transitions_disponibles(contract),
		"peut_completer": peut_completer,
		"catalogue_clauses": catalogue_clauses,
		"peut_ajouter_obligation": statut != "Archivé" and peut_ajouter_obligation(),
		"responsables": responsables_ct(),
		"parties_obligation": PARTIES_OBLIGATION,
		"frequences_obligation": FREQUENCES_OBLIGATION,
		"criticites_obligation": CRITICITES_OBLIGATION,
	})
