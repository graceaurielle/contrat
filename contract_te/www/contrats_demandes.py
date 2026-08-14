import frappe

from contract_te.portal_common import base_context

login_required = True
no_cache = 1


def get_context(context):
	base_context(context, active_page="contrats-demandes", title="Demandes contractuelles")
	context.demandes = frappe.get_all(
		"Contract Request",
		fields=["name", "objet", "tiers", "workflow_state", "categorie_criticite",
				"score_criticite", "dd_requise"],
		order_by="modified desc", page_length=2000, ignore_permissions=True,
	)
	context.etats = ["Brouillon", "Soumise au Juridique", "En cours d'analyse",
					 "Informations complémentaires demandées", "En Due Diligence", "En rédaction",
					 "En validation", "À signer", "Signée", "Clôturée", "Rejetée"]
	context.criticites = ["Faible", "Modérée", "Élevée", "Critique"]
