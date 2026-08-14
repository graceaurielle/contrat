import frappe
from frappe.utils import date_diff, getdate, nowdate

from contract_te.api import peut_suivre_execution
from contract_te.contract_te.permissions import filtre_contrat
from contract_te.portal_common import base_context

login_required = True
no_cache = 1

_STATUTS = ["À venir", "Alertée", "En traitement", "Traitée", "Échue", "Annulée"]
_STATUTS_TERMINES = {"Traitée", "Annulée"}
_PILL = {
	"Traitée": "ok", "Annulée": "skip", "Échue": "ko",
	"Alertée": "warn", "En traitement": "cur", "À venir": "wait",
}


def get_context(context):
	base_context(context, active_page="contrats-echeances", title="Échéances contractuelles")

	user = frappe.session.user
	echeances = frappe.get_all(
		"Contract Deadline", filters=filtre_contrat(user),
		fields=["name", "contrat", "type_echeance", "date_echeance", "statut"],
		order_by="date_echeance asc", page_length=1000, ignore_permissions=True)

	aujourd = getdate(nowdate())
	proches = urgentes = 0
	for e in echeances:
		e["pill"] = _PILL.get(e.get("statut"), "wait")
		e["actionnable"] = e.get("statut") not in _STATUTS_TERMINES
		# Jours restants : c'est l'information qui déclenche l'action (préavis, dénonciation), bien
		# plus qu'une date brute — le moteur d'alertes raisonne d'ailleurs en J-180/120/90/60/30.
		e["jours"] = date_diff(e["date_echeance"], aujourd) if e.get("date_echeance") else None
		if e["actionnable"] and e["jours"] is not None:
			if e["jours"] < 0:
				urgentes += 1
			elif e["jours"] <= 90:
				proches += 1

	# Types réels du DocType — jamais recopiés à la main, ils suivent l'évolution du modèle.
	types = [t for t in (frappe.get_meta("Contract Deadline").get_field("type_echeance").options or "").split("\n") if t]

	context.echeances = echeances
	context.statuts = _STATUTS
	context.types = types
	context.kpis = [
		{"label": "Échéances suivies", "value": sum(1 for e in echeances if e["actionnable"])},
		{"label": "Sous 90 jours", "value": proches},
		{"label": "Dépassées", "value": urgentes},
	]
	context.peut_agir = peut_suivre_execution(user)
	context.aucun_contrat = not frappe.db.count("Contract")
