import frappe

from contract_te.api import mes_etapes_a_valider
from contract_te.portal_common import base_context

login_required = True
no_cache = 1

# Rôles ayant une vue transverse sur TOUS les circuits (et pas seulement sur leurs propres étapes).
_ROLES_SUIVI = {"CT Juriste Senior", "CT Manager Juridique", "CT Contract Manager",
				"DD Manager Compliance", "DD DG", "Administrator", "System Manager"}

_PILL_STATUT = {
	"Validé": "ok", "Validé sous réserves": "ok", "Refusé": "ko",
	"En cours": "cur", "En attente": "wait", "Ignoré": "skip",
}

# Colonnes reprises de la demande portée par chaque étape : le valideur décide au vu de l'objet et
# de la criticité, les relire une par une sur la fiche demande serait inutilisable en liste.
_CHAMPS_DEMANDE = ["objet", "tiers", "categorie_criticite", "score_criticite", "workflow_state"]


def _enrichir(etapes):
	"""Complète chaque étape avec l'essentiel de sa demande (un seul aller-retour en base)."""
	noms = list({e["contract_request"] for e in etapes})
	if not noms:
		return etapes
	demandes = {
		d.name: d for d in frappe.get_all(
			"Contract Request", filters={"name": ["in", noms]},
			fields=["name"] + _CHAMPS_DEMANDE, ignore_permissions=True)
	}
	for e in etapes:
		d = demandes.get(e["contract_request"]) or {}
		e["objet"] = d.get("objet")
		e["tiers"] = d.get("tiers")
		e["criticite"] = d.get("categorie_criticite")
		e["score"] = d.get("score_criticite") or 0
		e["etat_demande"] = d.get("workflow_state")
		e["pill"] = _PILL_STATUT.get(e.get("statut"), "wait")
	return etapes


def get_context(context):
	base_context(context, active_page="contrats-validations", title="Validations")

	roles = set(frappe.get_roles(frappe.session.user))
	context.a_traiter = _enrichir(mes_etapes_a_valider())

	# Suivi transverse : réservé aux rôles de pilotage, sinon un valideur ponctuel (DD Financier,
	# DD RSSI…) verrait l'intégralité des dossiers alors qu'il n'est appelé que sur les siens.
	context.suivi = []
	if roles.intersection(_ROLES_SUIVI):
		context.suivi = _enrichir(frappe.get_all(
			"Contract Approval",
			fields=["name", "contract_request", "ordre", "etape", "role", "valideur", "statut",
					"avis", "argumentaire", "decideur", "date_decision"],
			order_by="modified desc", page_length=500, ignore_permissions=True,
		))

	context.statuts = ["En attente", "En cours", "Validé", "Validé sous réserves", "Refusé", "Ignoré"]
