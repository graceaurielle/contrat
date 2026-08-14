import frappe

from contract_te.api import peut_declarer_incident
from contract_te.contract_te.permissions import filtre_contrat, perimetre_contrats
from contract_te.portal_common import base_context

login_required = True
no_cache = 1

_GRAVITES = ["Faible", "Modérée", "Élevée", "Critique"]
_PILL_GRAVITE = {"Faible": "ok", "Modérée": "warn", "Élevée": "ko", "Critique": "ko"}


def get_context(context):
	base_context(context, active_page="contrats-incidents", title="Incidents contractuels")

	user = frappe.session.user
	incidents = frappe.get_all(
		"Contract Incident", filters=filtre_contrat(user),
		fields=["name", "objet", "contrat", "type_incident", "gravite", "declarant",
				"date_incident", "workflow_state", "impacts"],
		order_by="date_incident desc", page_length=1000, ignore_permissions=True)

	for i in incidents:
		i["pill"] = _PILL_GRAVITE.get(i.get("gravite"), "wait")

	# Contrats proposés à la déclaration : ceux du périmètre de l'utilisateur, jamais la liste
	# complète — on ne déclare pas un incident sur un contrat qu'on n'a pas le droit de voir.
	perimetre = perimetre_contrats(user)
	filtres_contrat = {} if perimetre is None else {"name": ["in", perimetre or [""]]}
	context.contrats = frappe.get_all(
		"Contract", filters=filtres_contrat, fields=["name", "intitule_officiel"],
		order_by="modified desc", page_length=500, ignore_permissions=True)

	context.incidents = incidents
	context.gravites = _GRAVITES
	context.types_incident = frappe.get_all("Contract Incident Type", pluck="name", order_by="name asc")
	context.etats = sorted({i.workflow_state for i in incidents if i.workflow_state})
	context.peut_declarer = bool(peut_declarer_incident(user) and context.contrats)
	context.aucun_contrat = not frappe.db.count("Contract")
