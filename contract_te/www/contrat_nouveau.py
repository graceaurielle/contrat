import frappe

from contract_te.api import formes_juridiques, peut_creer_tiers
from contract_te.integrations import due_diligence as dd
from contract_te.portal_common import CT_ROLES, base_context

login_required = True
no_cache = 1

_ROLES_CREATION = CT_ROLES + ["Administrator", "System Manager"]


def get_context(context):
	# Réservé aux profils habilités à créer (les rôles DD de pilotage en lecture sont exclus).
	base_context(context, active_page="contrat-nouveau", title="Nouvelle demande contractuelle",
				 allowed_roles=_ROLES_CREATION, fallback_redirect="/contrats")

	context.categories = frappe.get_all("Contract Category", filters={"actif": 1}, pluck="name") \
		if frappe.db.has_column("Contract Category", "actif") else frappe.get_all("Contract Category", pluck="name")
	context.tiers = frappe.get_all("Tiers", fields=["name", "raison_sociale"], order_by="raison_sociale asc")
	# Clients déjà connus des due diligences mais pas encore au référentiel contractuel : ils sont
	# proposés à la sélection et matérialisés en Tiers à ce moment-là (api.importer_tiers_dd).
	context.tiers_dd = dd.clients_dd_non_materialises()
	# Création d'un tiers directement depuis le formulaire (cf. contract_te.api.creer_tiers).
	context.peut_creer_tiers = peut_creer_tiers()
	context.formes_juridiques = formes_juridiques()
	context.data_categories = frappe.get_all("Contract Data Category", filters={"actif": 1}, pluck="name")
	context.reglementations = frappe.get_all("Contract Regulation", filters={"actif": 1}, pluck="name") \
		if frappe.db.has_column("Contract Regulation", "actif") else frappe.get_all("Contract Regulation", pluck="name")
	context.pays = frappe.get_all("Country", pluck="name", order_by="name asc")
	context.urgences = ["Faible", "Normale", "Prioritaire", "Urgente", "Critique"]
	context.criticites_metier = ["Non critique", "Importante", "Critique", "Vitale"]
	context.impacts = ["Faible", "Moyen", "Élevé", "Critique"]
