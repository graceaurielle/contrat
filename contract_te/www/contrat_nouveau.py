"""Formulaire de demande contractuelle — /contrat-nouveau (création) et
/contrat-nouveau?demande=DEM-… (reprise).

Un seul écran pour les deux gestes, parce que c'est la même fiche de besoin : ce qu'on dépose et ce
qu'on corrige ont exactement les mêmes champs, et les tenir dans deux pages, c'est s'engager à les
faire diverger. Ce qui change d'un mode à l'autre : qui y a droit (le demandeur métier dépose, le
contract manager et le manager juridique reprennent, cf. api.ROLES_DEMANDE et
api.ROLES_MODIFICATION_ETENDUE), et le fait que la catégorie de contrat, socle du dossier, ne se
modifie plus une fois la demande déposée.
"""

import frappe

from contract_te.api import (
	ROLES_DEMANDE,
	ROLES_MODIFICATION_ETENDUE,
	formes_juridiques,
	peut_creer_tiers,
	peut_modifier_demande,
	peut_repondre_infos,
)
from contract_te.contract_te import clients
from contract_te.contract_te.permissions import demande_visible
from contract_te.portal_common import base_context

login_required = True
no_cache = 1


def get_context(context):
	demande_name = (frappe.form_dict.get("demande") or "").strip()
	demande = None
	if demande_name:
		if not frappe.db.exists("Contract Request", demande_name):
			frappe.local.flags.redirect_location = "/contrats-demandes"
			raise frappe.Redirect
		demande = frappe.get_doc("Contract Request", demande_name)
		# Un brouillon ne se reprend pas à la place de son auteur : il ne lui a pas encore échappé.
		if not demande_visible(demande):
			frappe.local.flags.redirect_location = "/contrats-demandes"
			raise frappe.Redirect

	# Le contrôle d'accès dépend du geste, pas de la page : déposer une demande est réservé au
	# métier (Phase 17), la reprendre au contract manager et au manager juridique. `base_context`
	# reçoit donc le jeu de rôles du mode courant — l'API refera respecter le même partage.
	roles_admis = set(ROLES_MODIFICATION_ETENDUE) if demande else set(ROLES_DEMANDE)
	# S'y ajoute le demandeur à qui le juridique vient de réclamer un complément : c'est sa fiche,
	# et on ne peut pas lui demander de la compléter en lui fermant l'écran. `peut_repondre_infos`
	# juge sur le document (auteur + état), l'élargissement ne profite donc qu'à lui, et seulement
	# sur cette demande-là ; api.modifier_demande rejoue exactement le même test.
	if demande and peut_repondre_infos(demande):
		roles_admis |= set(ROLES_DEMANDE)
	base_context(context, active_page="contrats-demandes" if demande else "contrat-nouveau",
				 title=f"{demande.name} — Modifier la demande" if demande else "Nouvelle demande contractuelle",
				 allowed_roles=sorted(roles_admis),
				 fallback_redirect=f"/demande?name={demande.name}" if demande else "/contrats")

	context.demande = demande
	context.mode_modification = bool(demande)
	context.peut_modifier_demande = peut_modifier_demande(cr=demande) if demande else peut_modifier_demande()
	# Valeurs pré-remplies du formulaire, à plat : le template les lit sans avoir à connaître la
	# différence entre un champ de la fiche et une table de qualification.
	context.valeurs = _valeurs(demande)

	context.categories = frappe.get_all("Contract Category", filters={"actif": 1}, pluck="name") \
		if frappe.db.has_column("Contract Category", "actif") else frappe.get_all("Contract Category", pluck="name")
	context.tiers = frappe.get_all("Tiers", fields=["name", "raison_sociale"], order_by="raison_sociale asc")
	# Cocontractants déjà connus du portail (porteurs du rôle CT Client — un contrat leur a déjà été
	# transmis à la signature) mais pas encore au référentiel : ils sont proposés à la sélection et
	# matérialisés en Tiers à ce moment-là (api.importer_tiers_client). La liste ne dépend plus du
	# rôle DD Client : contract_te doit savoir qui sont ses cocontractants même installée seule.
	context.tiers_clients = clients.clients_non_materialises()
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


def _valeurs(demande):
	"""Valeurs du formulaire : celles de la demande en reprise, les défauts de dépôt sinon."""
	if not demande:
		return frappe._dict({"devise": "XOF", "categories_donnees": [], "reglementations": []})

	valeurs = frappe._dict({
		champ: demande.get(champ) for champ in (
			"objet", "description_besoin", "categorie_contrat", "tiers", "tiers_nouveau",
			"montant_estime", "devise", "duree_mois", "date_debut_souhaitee", "date_fin_souhaitee",
			"niveau_urgence", "criticite_metier", "impact_operationnel", "pays_hebergement",
			"transferts_internationaux",
		)
	})
	valeurs.categories_donnees = [r.categorie for r in (demande.get("categories_donnees") or []) if r.categorie]
	valeurs.reglementations = [r.reglementation for r in (demande.get("reglementations") or []) if r.reglementation]
	return valeurs
