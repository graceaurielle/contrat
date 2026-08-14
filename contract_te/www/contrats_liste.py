import frappe

from contract_te.portal_common import base_context

login_required = True
no_cache = 1


def get_context(context):
	base_context(context, active_page="contrats-liste", title="Contrats")
	context.contrats = frappe.get_all(
		"Contract",
		fields=["name", "intitule_officiel", "tiers", "statut", "niveau_risque_courant",
				"score_risque_courant", "date_expiration"],
		order_by="modified desc", page_length=2000, ignore_permissions=True,
	)
	context.statuts = ["En préparation", "En cours d'exécution", "Suspendu", "En renouvellement",
					   "Résilié", "Expiré", "Archivé"]
	context.niveaux = ["Très faible", "Faible", "Modéré", "Élevé", "Critique"]
