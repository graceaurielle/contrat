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
	# Les 14 états du Contract Lifecycle Workflow : depuis la Phase 12 le contrat existe dès la
	# prise en charge de la demande, la liste couvre donc aussi l'instruction et la rédaction.
	context.statuts = ["En instruction", "Informations complémentaires demandées",
					   "En rédaction", "En validation", "En attente de signature", "Signé",
					   "En cours d'exécution", "Suspendu", "En renouvellement", "Résilié",
					   "Expiré", "Archivé", "Rejeté"]
	context.niveaux = ["Très faible", "Faible", "Modéré", "Élevé", "Critique"]
