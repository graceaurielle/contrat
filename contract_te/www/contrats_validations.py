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

# Colonnes reprises du contrat porté par chaque étape : depuis la Phase 12 la validation porte sur
# un texte contractuel rédigé, pas sur une demande — c'est son intitulé et sa criticité que le
# valideur doit voir en liste, les relire un par un sur chaque fiche serait inutilisable.
_CHAMPS_CONTRAT = ["intitule_officiel", "tiers", "categorie_criticite", "score_criticite", "statut"]


def _enrichir(etapes):
	"""Complète chaque étape avec l'essentiel de son contrat (un seul aller-retour en base)."""
	noms = list({e["contrat"] for e in etapes if e.get("contrat")})
	if not noms:
		return etapes
	contrats = {
		c.name: c for c in frappe.get_all(
			"Contract", filters={"name": ["in", noms]},
			fields=["name"] + _CHAMPS_CONTRAT, ignore_permissions=True)
	}
	for e in etapes:
		c = contrats.get(e.get("contrat")) or {}
		e["objet"] = c.get("intitule_officiel")
		e["tiers"] = c.get("tiers")
		e["criticite"] = c.get("categorie_criticite")
		e["score"] = c.get("score_criticite") or 0
		e["etat_contrat"] = c.get("statut")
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
			fields=["name", "contrat", "contract_request", "ordre", "etape", "role", "valideur",
					"statut", "avis", "argumentaire", "decideur", "date_decision"],
			order_by="modified desc", page_length=500, ignore_permissions=True,
		))

	context.statuts = ["En attente", "En cours", "Validé", "Validé sous réserves", "Refusé", "Ignoré"]
